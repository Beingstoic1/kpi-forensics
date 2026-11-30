"""Deterministic baseline agent (SPEC §7.3): fixed traversal, no LLM, no context search."""

from __future__ import annotations

from kf.agent.engine import Investigation
from kf.agent.tools import Run


def run_deterministic(inv: Investigation, run_id: str) -> Run:
    run = Run(inv, run_id)
    run.call("get_alert", {"alert_id": run_id})
    run.call("check_completeness")
    run.call("reconcile_client_server")
    run.call("detect_anomaly")
    run.call("check_calendar")
    run.call("decompose_funnel")
    for dim in inv.m.dims:
        run.call("mix_rate", {"dim": dim})
    cands = run.call("localize")
    dims: list[str] = []
    for c in cands:
        for d in c.segment_filter:
            if d not in dims:
                dims.append(d)
    if len(dims) >= 2:
        run.call("drill_pair", {"dim_a": dims[0], "dim_b": dims[1]})
    run.call("classify", {"run_id": run_id})
    return run
