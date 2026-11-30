"""`kf` command line: generate, investigate, eval, calibrate, export-demo."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Annotated

import typer

from kf import config

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="KPI Forensics: root-cause analysis behind a numeric firewall.",
)


@app.command()
def generate(seed: Annotated[int, typer.Option(help="world seed")] = 42) -> None:
    """Generate the synthetic world and write cubes to data/cubes/."""
    from kf.cubes import store
    from kf.generator import world as W
    from kf.metrics import registry as reg

    w = W.generate(seed)
    paths = store.save(w)
    f = w.cube_funnel
    mature = f[f["date"] <= f["date"].max() - __import__("datetime").timedelta(days=2)]
    typer.echo(f"seed {seed}: {len(w.cube_funnel):,} funnel rows, {len(w.cube_auth):,} auth rows")
    m = reg.get_metric("activation_rate_48h")
    for lab, n, d in reg.step_counts(m, mature):
        typer.echo(f"  {lab:38s} {n / d:.4f}")
    typer.echo(f"  {'activation_rate_48h':38s} {reg.value(m, mature):.4f}")
    typer.echo(
        f"  {'card_auth_rate':38s} {reg.value(reg.get_metric('card_auth_rate'), w.cube_auth):.4f}"
    )
    for name, h in store.world_hashes(w).items():
        typer.echo(f"  {name}: sha256 {h[:16]}  -> {paths[name].relative_to(config.ROOT)}")


def _client(provider: str, record: bool, kind: str = "cheap"):  # type: ignore[no-untyped-def]
    from kf.llm.client import make_client

    return make_client(provider, "record" if record else "replay", kind)


@app.command()
def investigate(
    scenario: Annotated[str, typer.Argument(help="scenario id (or prefix) in scenarios/dev")],
    agent: str = "deterministic",
    provider: str = "anthropic",
    record: bool = False,
) -> None:
    """Run one scenario end to end and print the rendered memo."""
    from kf.eval.runner import run_one
    from kf.generator import world as W
    from kf.inject.schema import load_scenario

    p = next((config.SCENARIO_DIR / "dev").glob(f"{scenario}*.yaml"), None)
    if p is None:
        raise typer.BadParameter(f"no scenario matching {scenario}")
    sc = load_scenario(p)
    rec = run_one(
        W.build_base(sc.seed or int(config.generator_config()["seed"])),
        sc,
        agent,
        _client(provider, record) if agent == "llm" else None,
    )
    typer.echo(rec.memo_markdown)
    typer.echo(f"scores: {json.dumps(rec.scores)}")


@app.command(name="eval")
def eval_cmd(
    split: str = "dev",
    agent: Annotated[str, typer.Option(help="deterministic | llm | both")] = "deterministic",
    provider: str = "anthropic",
    record: bool = False,
    kind: Annotated[str, typer.Option(help="cheap | agent model env var")] = "cheap",
) -> None:
    """Evaluate on a split; writes eval/reports/{split}_{timestamp}.json and .md."""
    from kf.eval.runner import evaluate

    agents = ["deterministic", "llm"] if agent == "both" else [agent]
    rep = evaluate(split, agents, llm=_client(provider, record, kind) if "llm" in agents else None)
    gate_fail = False
    for a, body in rep["agents"].items():
        typer.echo(f"== {a}")
        for t in body["targets"]:
            mark = "ok " if t["met"] else "-- " if t["met"] is None else "MISS"
            typer.echo(f"  {mark} {t['metric']:30s} {t['value']}  (target {t['target']})")
        s = body["summary"]
        gate_fail |= s["linter_violations"] > 0 or (s["memo_fidelity"] or 0) < 1.0
    typer.echo(f"report: {rep['_path']}")
    if gate_fail:
        typer.echo("HARD GATE FAILED: linter violations or memo fidelity", err=True)
        raise typer.Exit(1)


@app.command()
def calibrate(days: int = 200) -> None:
    """Null calibration: alert rate on pure-noise days vs the threshold's binomial 95% CI."""
    from kf.eval.calibration import null_calibration

    r = {k: (float(v) if hasattr(v, "item") else v) for k, v in null_calibration(days).items()}
    out = config.EVAL_DIR / "reports" / "calibration.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=2))
    typer.echo(json.dumps(r, indent=2))
    if not r["inside_ci"]:
        raise typer.Exit(1)


GALLERY = [
    "S01_ios_sdk_loss_7_3",
    "S04_android_kyc_crash_5_4",
    "S29_distractor_deploy_vendor",
    "S07_paid_social_burst_uk",
    "S09_bin4_3ds_failure",
    "S11_prepayday_51_mar",
    "S15_late_partition_client_events",
    "S24_crash_plus_vendor",
]


@app.command(name="export-demo")
def export_demo(out: Path = config.ROOT / "web" / "public") -> None:
    """Write static run JSON for the web demo (web/public/runs, web/public/evals)."""
    from kf.eval.runner import evaluate, run_one
    from kf.generator import world as W
    from kf.inject.schema import load_scenario
    from kf.ledger.renderer import placeholders

    runs = out / "runs"
    evals = out / "evals"
    if runs.exists():
        shutil.rmtree(runs)
    runs.mkdir(parents=True, exist_ok=True)
    evals.mkdir(parents=True, exist_ok=True)
    base = W.build_base(int(config.generator_config()["seed"]))
    index = []
    for sid in GALLERY:
        sc = load_scenario(config.SCENARIO_DIR / "dev" / f"{sid}.yaml")
        rec = run_one(base, sc, "deterministic")
        (runs / f"{sid}.json").write_text(rec.model_dump_json())
        v = rec.verdict
        alert_ev = next(e for e in rec.evidence if e["label"] == "relative change vs baseline")
        cited = set(placeholders(rec.memo["tldr"]))
        index.append(
            {
                "id": sid,
                "metric": rec.metric,
                "date": rec.date,
                "class": v["class"],
                "confidence": v["confidence"],
                "delta_rel": alert_ev,
                "tldr": rec.memo["tldr"],
                "owner": v["owner"],
                "evidence": [e for e in rec.evidence if e["ev_id"] in cited],
            }
        )
    (runs / "index.json").write_text(json.dumps(index, indent=1))
    reports = sorted((config.EVAL_DIR / "reports").glob("dev_*.json"))
    if not reports:
        evaluate("dev", ["deterministic"])
        reports = sorted((config.EVAL_DIR / "reports").glob("dev_*.json"))
    shutil.copy(reports[-1], evals / "dev.json")
    hold = sorted((config.EVAL_DIR / "reports").glob("holdout_*.json"))
    if hold:
        shutil.copy(hold[-1], evals / "holdout.json")
    elif (evals / "holdout.json").exists():
        (evals / "holdout.json").unlink()
    cal = config.EVAL_DIR / "reports" / "calibration.json"
    if cal.exists():
        shutil.copy(cal, evals / "calibration.json")
    typer.echo(f"exported {len(index)} runs and eval reports to {out}")


if __name__ == "__main__":
    app()
