"""Scan an ingested dataset for alert days and investigate one of them (no ground truth)."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from datetime import date, timedelta

from kf.agent.deterministic import run_deterministic
from kf.agent.engine import Investigation
from kf.agent.models import ContextEvent
from kf.datasets.base import Dataset
from kf.detect import anomaly as an
from kf.engine_config import cfg
from kf.eval.runner import RunRecord, _series, _waterfall, fidelity
from kf.memo.memo import template_memo, to_markdown
from kf.metrics import registry as reg
from kf.triage import calendar as cal


@dataclass
class AlertDay:
    date: date
    value: float
    baseline: float
    delta_rel: float
    z: float
    cusum_alarm: bool
    kind: str  # "z" (z-rule fired), "cusum_onset" (CUSUM newly crossed h), "cusum_ongoing"


def scan(ds: Dataset, metric: str) -> list[AlertDay]:
    """Every day on which get_alert's rule fires, tagged by kind.

    Days whose σ rests on fewer than scan.min_residuals residuals are skipped (too few to
    trust a MAD). CUSUM stays above h for days
    after one large spike, so those days are tagged "cusum_ongoing" instead of counted as new.
    """
    m = reg.get_metric(metric)
    dates = [ds.start + timedelta(days=k) for k in range(ds.days)]
    s = reg.daily(m, ds.cube(m.cube), dates)
    excl = cal.excluded_days(ds.start, ds.days, m.calendar)
    vals, nums, dens = s["value"].tolist(), s["num"].tolist(), s["den"].tolist()
    need = int(cfg()["scan"]["min_residuals"])
    out: list[AlertDay] = []
    prev_alarm = False
    for i in range(ds.days):
        if math.isnan(vals[i]):
            continue
        st = an.analyse(vals, nums, dens, i, excl - {i})
        alarm_before, prev_alarm = prev_alarm, st.cusum_alarm
        if st.n_residuals < need or math.isnan(st.baseline) or not st.alert:
            continue
        z_fired = not math.isnan(st.z) and abs(st.z) >= float(cfg()["anomaly"]["z_threshold"])
        kind = "z" if z_fired else "cusum_ongoing" if alarm_before else "cusum_onset"
        out.append(
            AlertDay(dates[i], st.value, st.baseline, st.delta_rel, st.z, st.cusum_alarm, kind)
        )
    return out


def first_scannable_day(ds: Dataset) -> date:
    """Residuals start once a baseline exists (min_baseline_points weeks in)."""
    need = int(cfg()["scan"]["min_residuals"])
    weeks = int(cfg()["anomaly"]["min_baseline_points"])
    return ds.start + timedelta(days=need + 7 * weeks)


def investigate(ds: Dataset, metric: str, d: date) -> RunRecord:
    t0 = time.perf_counter()
    events = [ContextEvent(**e) for e in ds.context]
    inv = Investigation(ds, metric, d, events)
    run_id = f"{ds.name}_{metric}_{d.isoformat()}"
    run = run_deterministic(inv, run_id)
    assert run.verdict is not None
    memo = template_memo(run)
    fid_ok, n_ph = fidelity(memo, run)
    waterfall = _waterfall(inv, run.verdict.cls)
    segments = [c.model_dump() for c in inv.localize(top_n=8)]
    series = _series(inv)
    return RunRecord(
        scenario_id=run_id,
        agent="deterministic",
        metric=metric,
        date=d.isoformat(),
        tier="real",
        template=None,
        expected={},
        truth={"dataset": ds.name, "notes": ds.notes},
        verdict=run.verdict.model_dump(by_alias=True),
        memo=memo.model_dump(),
        memo_markdown=to_markdown(memo, run),
        evidence=run.ledger.dump(),
        trace=[t.model_dump() for t in run.trace],
        series=series,
        waterfall=waterfall,
        segments=segments,
        scores={
            "lint_violations": len(memo.lint_violations),
            "fidelity_ok": fid_ok,
            "placeholders": n_ph,
            "tool_calls": len(run.trace),
        },
        tokens=0,
        seconds=round(time.perf_counter() - t0, 2),
        context_events=[
            e.model_dump()
            for e in inv.search_context((d - timedelta(days=10)).isoformat(), d.isoformat())
        ],
    )
