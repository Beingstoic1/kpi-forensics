"""`kf demo`: scan a whole dataset, investigate every alert, and score against an answer key.

This is the realistic loop. Nobody hands the engine an incident date. It finds alert days by
itself, and the answer key is consulted only afterwards to score what it found.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from kf.datasets.base import Dataset
from kf.datasets.run import AlertDay, investigate, scan
from kf.eval.runner import RunRecord, segment_score


def _top(rec: RunRecord) -> dict[str, str] | None:
    roots = rec.verdict.get("root_segments") or []
    return roots[0]["segment_filter"] if roots else None


def run_demo(
    ds: Dataset, metrics: list[str], key_path: Path | None
) -> tuple[dict[str, Any], list[RunRecord]]:
    key = yaml.safe_load(key_path.read_text())["incidents"] if key_path else []
    records: dict[tuple[str, date], RunRecord] = {}
    alerts: dict[str, list[AlertDay]] = {}

    def rec_for(metric: str, d: date) -> RunRecord:
        if (metric, d) not in records:
            records[(metric, d)] = investigate(ds, metric, d)
        return records[(metric, d)]

    for m in metrics:
        alerts[m] = scan(ds, m)
        for a in alerts[m]:
            if a.kind != "cusum_ongoing":
                rec_for(m, a.date)

    incidents = []
    covered: dict[str, set[date]] = {m: set() for m in metrics}
    for inc in key:
        m = inc["metric"]
        if m not in metrics:
            continue
        days = {date.fromisoformat(x) for x in inc["affected_days"]}
        covered[m] |= days
        hit = [a for a in alerts[m] if a.date in days]
        d0 = date.fromisoformat(inc["incident_date"])
        rec = rec_for(m, d0)
        exp = inc["expected"]
        rec.expected = exp  # lets the web app show the answer-key verdict next to the run
        roots = exp.get("root_segments") or []
        top = _top(rec)
        incidents.append(
            {
                "id": inc["id"],
                "origin": inc["origin"],
                "metric": m,
                "date": inc["incident_date"],
                "detected": bool(hit),
                "alert_kinds": sorted({a.kind for a in hit}),
                "expected": exp["class"],
                "predicted": rec.verdict["class"],
                "class_correct": rec.verdict["class"] == exp["class"],
                "top_segment": top,
                "expected_segments": roots,
                "top1": max((segment_score(top, r) for r in roots), default=0.0)
                if roots and top
                else None,
                "run_id": rec.scenario_id,
            }
        )

    unexplained = []
    ongoing = 0
    for m in metrics:
        for a in alerts[m]:
            if a.date in covered[m]:
                continue
            if a.kind == "cusum_ongoing":
                ongoing += 1  # tail of an earlier alarm, not a new alert
                continue
            row: dict[str, Any] = {"metric": m, "date": a.date.isoformat(), "kind": a.kind,
                                   "z": round(a.z, 2), "delta_rel": round(a.delta_rel, 4)}  # fmt: skip
            if (m, a.date) in records:
                r = records[(m, a.date)]
                row.update(predicted=r.verdict["class"], top_segment=_top(r), run_id=r.scenario_id)
            unexplained.append(row)

    n = len(incidents)
    top1s = [i["top1"] for i in incidents if i["top1"] is not None]
    lint = sum(int(r.scores["lint_violations"]) for r in records.values())
    report = {
        "dataset": ds.name,
        "notes": ds.notes,
        "window": [ds.start.isoformat(), ds.days],
        "summary": {
            "incidents": n,
            "detected": sum(i["detected"] for i in incidents),
            "class_correct": sum(i["class_correct"] for i in incidents),
            "top1_mean": round(sum(top1s) / len(top1s), 4) if top1s else None,
            "alert_days": {m: len(a) for m, a in alerts.items()},
            "unexplained_alert_days": len(unexplained),
            "ongoing_cusum_days": ongoing,
            "investigations": len(records),
            "linter_violations": lint,
            "memo_fidelity": all(bool(r.scores["fidelity_ok"]) for r in records.values()),
        },
        "incidents": incidents,
        "unexplained_alerts": unexplained,
    }
    return report, list(records.values())


def markdown(rep: dict[str, Any]) -> str:
    s = rep["summary"]
    lines = [
        f"# KPI Forensics demo: {rep['dataset']}",
        "",
        f"{rep['notes']}. The engine scanned every day by itself; the answer key was used only "
        "to score what it found.",
        "",
        f"- Incidents in the answer key: **{s['incidents']}**",
        f"- Detected (an alert on an affected day): **{s['detected']}/{s['incidents']}**",
        f"- Class correct on the incident day: **{s['class_correct']}/{s['incidents']}**",
        f"- Top-1 segment score (incidents with a known segment): **{s['top1_mean']}**",
        f"- Alert days per metric: {s['alert_days']}",
        f"- New alert days outside the answer key: **{s['unexplained_alert_days']}** "
        f"(plus {s['ongoing_cusum_days']} days where CUSUM was still above h from an earlier "
        "alarm)",
        f"- Investigations run: {s['investigations']}; linter violations: "
        f"{s['linter_violations']}; memo fidelity: {s['memo_fidelity']}",
        "",
        "| Incident | Origin | Date | Detected | Expected | Predicted | Top segment |",
        "|---|---|---|---|---|---|---|",
    ]
    for i in rep["incidents"]:
        mark = "✓" if i["class_correct"] else "✗"
        top = " × ".join(f"{k}={v}" for k, v in (i["top_segment"] or {}).items()) or "—"
        det = "yes" if i["detected"] else "no"
        lines.append(
            f"| {i['id']} | {i['origin']} | {i['date']} | {det} | {i['expected']} | "
            f"{mark} {i['predicted']} | {top} |"
        )
    if rep["unexplained_alerts"]:
        lines += ["", "## New alerts outside the answer key", "",
                  "Pre-payday declines span several days, so a CALENDAR_EXPECTED verdict here "
                  "is usually right even though the key lists one date per payday.", "",
                  "| Metric | Date | Kind | z | Engine verdict |", "|---|---|---|---|---|"]  # fmt: skip
        for u in rep["unexplained_alerts"]:
            lines.append(
                f"| {u['metric']} | {u['date']} | {u['kind']} | {u['z']} | {u['predicted']} |"
            )
    return "\n".join(lines) + "\n"


def write(rep: dict[str, Any], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"demo_{rep['dataset']}.json"
    p.write_text(json.dumps(rep, indent=2, default=str))
    p.with_suffix(".md").write_text(markdown(rep))
    return p
