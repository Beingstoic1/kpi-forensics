"""Eval harness (SPEC §10): run agents on scenarios, score against injector ground truth."""

from __future__ import annotations

import json
import math
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from kf import config
from kf.agent import context
from kf.agent.deterministic import run_deterministic
from kf.agent.engine import Investigation, normalise
from kf.agent.tools import Run
from kf.generator import world as W
from kf.inject import injector
from kf.inject.schema import Scenario, load_split
from kf.ledger.renderer import fmt, placeholders, render
from kf.memo.memo import Memo, template_memo, to_markdown
from kf.triage.classify import CLASSES

CANDIDATE_CLASSES = {"RATE_CHANGE_LOCALIZED", "INSTRUMENTATION", "MULTI_CAUSE", "MIX_SHIFT"}


class RunRecord(BaseModel):
    scenario_id: str
    agent: str
    metric: str
    date: str
    tier: str
    template: str | None
    expected: dict[str, Any]
    truth: dict[str, Any]
    verdict: dict[str, Any]
    memo: dict[str, Any]
    memo_markdown: str
    evidence: list[dict[str, Any]]
    trace: list[dict[str, Any]]
    series: list[dict[str, Any]]
    waterfall: dict[str, Any]
    segments: list[dict[str, Any]]
    scores: dict[str, Any]
    tokens: int
    seconds: float
    context_events: list[dict[str, Any]]


def segment_score(cand: dict[str, str], root: dict[str, str]) -> float:
    a, b = normalise(cand), normalise(root)
    if a == b:
        return 1.0
    return 0.5 if set(a.items()) & set(b.items()) else 0.0


def fidelity(memo: Memo, run: Run) -> tuple[bool, int]:
    """Every placeholder resolves to a ledger entry and renders to exactly fmt(ledger value)."""
    text = memo.prose()
    ids = placeholders(text)
    ok = True
    for ev in ids:
        if ev not in run.ledger:
            return False, len(ids)
        if render("{{ev:" + ev + "}}", run.ledger) != fmt(run.ledger.get(ev)):
            ok = False
    return ok, len(ids)


def _series(inv: Investigation) -> list[dict[str, Any]]:
    from kf.detect import anomaly as an

    s = inv.series
    vals = s["value"].tolist()
    out = []
    lo = max(0, inv.i - 41)
    for j in range(lo, min(len(vals), inv.i + 3)):
        b = an.baseline_value(vals, j, inv.excluded - {j})
        out.append(
            {
                "date": inv.dates[j].isoformat(),
                "value": None if math.isnan(vals[j]) else round(vals[j], 6),
                "baseline": None if math.isnan(b) else round(b, 6),
                "band": None
                if math.isnan(b) or math.isnan(inv.stats.sigma)
                else round(3 * inv.stats.sigma, 6),
                "incident": j == inv.i,
            }
        )
    return out


def _waterfall(inv: Investigation, cls: str) -> dict[str, Any]:
    f = inv.decompose_funnel()
    if cls != "MIX_SHIFT" and f.applicable and f.steps and f.steps[0].share is not None:
        return {
            "kind": "funnel",
            "items": [
                {"label": s.step, "ev_id": s.share.ev_id, "value": s.share.value}
                for s in f.steps
                if s.share
            ],
        }
    key = "mix_effect" if cls == "MIX_SHIFT" else "rate_effect"
    dcfg = config.dimensions_config()["dimensions"]
    dims = [d for d in inv.m.dims if dcfg.get(d, {}).get("mix_eligible", True)]
    best = max((inv.mix_rate(d) for d in dims), key=lambda r: abs(getattr(r, key).value))
    return {
        "kind": "mixrate",
        "dim": best.dim,
        "items": [
            {
                "label": "rate effect",
                "ev_id": best.rate_effect.ev_id,
                "value": best.rate_effect.value,
            },
            {"label": "mix effect", "ev_id": best.mix_effect.ev_id, "value": best.mix_effect.value},
        ],
    }


def run_one(
    base: W.BaseWorld, sc: Scenario, agent: str = "deterministic", llm: Any = None
) -> RunRecord:
    t0 = time.perf_counter()
    world = injector.apply(base, sc)
    gt = injector.ground_truth(base, sc, world)
    events = context.all_events(sc.id, sc.context_events)
    inv = Investigation(world, sc.metric, sc.incident_date, events)
    run_id = f"{sc.id}:{agent}"
    tokens = 0
    if agent == "deterministic":
        run = run_deterministic(inv, run_id)
        memo = template_memo(run)
    else:
        from kf.agent.llm_agent import run_llm

        run, memo, tokens = run_llm(inv, run_id, llm)
    assert run.verdict is not None
    v = run.verdict
    md = to_markdown(memo, run)
    fid_ok, n_ph = fidelity(memo, run)
    exp = sc.expected
    roots = [c.segment_filter for c in v.root_segments]
    top1 = top3 = None
    if exp.root_segments:
        top1 = (
            max((segment_score(roots[0], r) for r in exp.root_segments), default=0.0)
            if roots
            else 0.0
        )
        top3 = max((segment_score(c, r) for c in roots[:3] for r in exp.root_segments), default=0.0)
    e_hat = v.explained_share.value if v.explained_share else None
    e_true = gt.explained_share
    if v.cls == "MULTI_CAUSE" and roots and gt.per_injection:
        e_true = gt.explained_share
    elif roots and len(gt.per_injection) > 1:
        best = max(
            gt.per_injection,
            key=lambda p: segment_score(
                roots[0], {k: (x[0] if isinstance(x, list) else x) for k, x in p.filter.items()}
            ),
        )
        e_true = best.explained_share
    err = (
        abs(e_hat - e_true)
        if (e_hat is not None and e_true is not None and exp.cls in CANDIDATE_CLASSES)
        else None
    )
    scores = {
        "class_correct": v.cls == exp.cls,
        "top1": top1,
        "top3": top3,
        "action_correct": (v.action_keyword == exp.action_keyword) if exp.action_keyword else None,
        "explained_share_error": err,
        "lint_violations": len(memo.lint_violations),
        "fidelity_ok": fid_ok,
        "placeholders": n_ph,
        "tool_calls": len(run.trace),
        "tier_label": sc.tier,
        "tier_computed": gt.computed_tier,
    }
    # Build chart payloads before dumping the ledger so every ev_id they cite is in it.
    waterfall = _waterfall(inv, v.cls)
    segments = [c.model_dump() for c in inv.localize(top_n=8)]
    series = _series(inv)
    led = run.ledger
    return RunRecord(
        scenario_id=sc.id,
        agent=agent,
        metric=sc.metric,
        date=sc.incident_date.isoformat(),
        tier=sc.tier,
        template=sc.template,
        expected=exp.model_dump(by_alias=True),
        truth=gt.model_dump(),
        verdict=v.model_dump(by_alias=True),
        memo=memo.model_dump(),
        memo_markdown=md,
        evidence=led.dump(),
        trace=[t.model_dump() for t in run.trace],
        series=series,
        waterfall=waterfall,
        segments=segments,
        scores=scores,
        tokens=tokens,
        seconds=round(time.perf_counter() - t0, 2),
        context_events=[
            e.model_dump()
            for e in inv.search_context(
                (sc.incident_date - timedelta(days=10)).isoformat(), sc.incident_date.isoformat()
            )
        ],
    )


def _mean(xs: list[float]) -> float | None:
    return round(sum(xs) / len(xs), 4) if xs else None


def summarize(records: list[RunRecord]) -> dict[str, Any]:
    n = len(records)
    cls_acc = _mean([float(r.scores["class_correct"]) for r in records])
    em = [r for r in records if r.scores["top1"] is not None]
    em_easy = [r for r in em if r.tier in ("easy", "medium")]
    nulls = [r for r in records if r.expected["class"] == "NO_ANOMALY"]
    errs = [
        r.scores["explained_share_error"]
        for r in records
        if r.scores["explained_share_error"] is not None
    ]
    conf: dict[str, Counter[str]] = defaultdict(Counter)
    for r in records:
        conf[r.expected["class"]][r.verdict["class"]] += 1

    def by(key: str) -> dict[str, Any]:
        g: dict[str, list[RunRecord]] = defaultdict(list)
        for r in records:
            g[str(getattr(r, key) if key != "class" else r.expected["class"])].append(r)
        return {
            k: {"n": len(v), "class_accuracy": _mean([float(x.scores["class_correct"]) for x in v])}
            for k, v in sorted(g.items())
        }

    return {
        "n": n,
        "class_accuracy": cls_acc,
        "top1_accuracy_easy_medium": _mean([r.scores["top1"] for r in em_easy]),
        "top1_accuracy_all": _mean([r.scores["top1"] for r in em]),
        "top3_accuracy": _mean([r.scores["top3"] for r in em]),
        "false_alarm_rate": _mean([float(r.verdict["class"] != "NO_ANOMALY") for r in nulls]),
        "explained_share_error_median": round(statistics.median(errs), 4) if errs else None,
        "action_accuracy": _mean(
            [
                float(r.scores["action_correct"])
                for r in records
                if r.scores["action_correct"] is not None
            ]
        ),
        "linter_violations": sum(r.scores["lint_violations"] for r in records),
        "memo_fidelity": _mean([float(r.scores["fidelity_ok"]) for r in records]),
        "tool_calls_mean": _mean([float(r.scores["tool_calls"]) for r in records]),
        "tokens_mean": _mean([float(r.tokens) for r in records]),
        "seconds_mean": _mean([r.seconds for r in records]),
        "by_tier": by("tier"),
        "by_metric": by("metric"),
        "by_class": by("class"),
        "confusion": {k: dict(v) for k, v in conf.items()},
        "classes": list(CLASSES),
        "subsets": {
            name: _mean(
                [
                    float(r.scores["class_correct"])
                    * (r.scores["top1"] if r.scores["top1"] is not None else 1.0)
                    for r in records
                    if r.template == name
                ]
            )
            for name in ("context_only", "distractor_deploy")
        },
        "tier_disagreements": [
            {"id": r.scenario_id, "label": r.tier, "computed": r.scores["tier_computed"]}
            for r in records
            if r.scores["tier_computed"] not in ("n/a", r.tier)
        ],
    }


TARGETS = {
    "class_accuracy": (">=", 0.85),
    "top1_accuracy_easy_medium": (">=", 0.80),
    "top3_accuracy": (">=", 0.90),
    "false_alarm_rate": ("<=", 0.05),
    "explained_share_error_median": ("<=", 0.05),
    "linter_violations": ("<=", 0),
    "memo_fidelity": (">=", 1.0),
}


def target_table(summary: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for k, (op, t) in TARGETS.items():
        v = summary.get(k)
        ok = None if v is None else (v >= t if op == ">=" else v <= t)
        out.append({"metric": k, "value": v, "target": f"{op} {t}", "met": ok})
    return out


def evaluate(
    split: str,
    agents: list[str],
    llm: Any = None,
    out_dir: Path | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    directory = config.ROOT / ("scenarios/dev" if split == "dev" else "eval/holdout")
    scenarios = load_split(directory)
    if not scenarios:
        raise FileNotFoundError(f"no scenarios in {directory}")
    bases: dict[int, W.BaseWorld] = {}
    default_seed = seed if seed is not None else int(config.generator_config()["seed"])
    report: dict[str, Any] = {
        "split": split,
        "created": datetime.now().isoformat(timespec="seconds"),
        "seed": default_seed,
        "agents": {},
    }
    records_all: dict[str, list[RunRecord]] = {}
    for agent in agents:
        recs = []
        for sc in scenarios:
            s = sc.seed if sc.seed is not None else default_seed
            if s not in bases:
                bases[s] = W.build_base(s)
            recs.append(run_one(bases[s], sc, agent, llm))
        records_all[agent] = recs
        summ = summarize(recs)
        report["agents"][agent] = {
            "summary": summ,
            "targets": target_table(summ),
            "scenarios": [
                {
                    "id": r.scenario_id,
                    "metric": r.metric,
                    "tier": r.tier,
                    "expected": r.expected["class"],
                    "predicted": r.verdict["class"],
                    "confidence": r.verdict["confidence"],
                    "top_segment": (
                        r.verdict["root_segments"][0]["segment_filter"]
                        if r.verdict["root_segments"]
                        else None
                    ),
                    "expected_segments": r.expected["root_segments"],
                    "explained_share_pred": (r.verdict["explained_share"] or {}).get("value"),
                    "explained_share_true": r.truth["explained_share"],
                    "effect_sigmas": round(r.truth["effect_sigmas"], 2),
                    "affected_share": round(r.truth["affected_share"], 3),
                    **r.scores,
                }
                for r in recs
            ],
        }
    out_dir = out_dir or (config.EVAL_DIR / "reports")
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    path = out_dir / f"{split}_{stamp}.json"
    path.write_text(json.dumps(report, indent=2, default=str))
    (out_dir / f"{split}_{stamp}.md").write_text(markdown_report(report))
    report["_path"] = str(path)
    report["_records"] = records_all
    return report


def markdown_report(rep: dict[str, Any]) -> str:
    lines = [f"# Eval report: {rep['split']} ({rep['created']}, seed {rep['seed']})", ""]
    for agent, a in rep["agents"].items():
        s = a["summary"]
        lines += [
            f"## Agent: {agent}",
            "",
            "| metric | value | target | met |",
            "|---|---|---|---|",
        ]
        for t in a["targets"]:
            lines.append(
                f"| {t['metric']} | {t['value']} | {t['target']} | {'✅' if t['met'] else '❌' if t['met'] is False else '–'} |"
            )
        lines += [
            "",
            f"Tool calls (mean): {s['tool_calls_mean']} · tokens (mean): {s['tokens_mean']} · seconds (mean): {s['seconds_mean']}",
            "",
        ]
        lines += ["### By tier", "", "| tier | n | class accuracy |", "|---|---|---|"]
        lines += [f"| {k} | {v['n']} | {v['class_accuracy']} |" for k, v in s["by_tier"].items()]
        lines += ["", "### Confusion (expected → predicted)", ""]
        for e, row in s["confusion"].items():
            lines.append(f"- **{e}** → " + ", ".join(f"{p}: {c}" for p, c in row.items()))
        lines += [
            "",
            "### Scenarios",
            "",
            "| id | tier | expected | predicted | top1 | ê | e | σ |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for r in a["scenarios"]:
            ok = "✅" if r["class_correct"] else "❌"
            lines.append(
                f"| {r['id']} | {r['tier']} | {r['expected']} | {ok} {r['predicted']} | {r['top1']} | {r['explained_share_pred'] if r['explained_share_pred'] is None else round(r['explained_share_pred'], 3)} | {r['explained_share_true'] if r['explained_share_true'] is None else round(r['explained_share_true'], 3)} | {r['effect_sigmas']} |"
            )
        if s["tier_disagreements"]:
            lines += ["", "### Tier label vs computed tier (SPEC §9.3)", ""]
            lines += [
                f"- {d['id']}: label {d['label']}, computed {d['computed']}"
                for d in s["tier_disagreements"]
            ]
        lines.append("")
    return "\n".join(lines)
