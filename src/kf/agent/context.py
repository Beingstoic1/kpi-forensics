"""Operational context: the committed corpus plus a scenario's own context events."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from kf import config
from kf.agent.models import ContextEvent


@lru_cache(maxsize=4)
def corpus(directory: Path | None = None) -> tuple[ContextEvent, ...]:
    """Context logs (deploys, experiments, campaigns, vendor incidents) from a directory."""
    directory = directory or config.CONTEXT_DIR
    out: list[ContextEvent] = []
    specs = [
        ("deploy_log.csv", "deploy", "ts"),
        ("experiment_log.csv", "experiment", "start"),
        ("marketing_calendar.csv", "campaign", "start"),
        ("vendor_incidents.csv", "vendor_incident", "ts_start"),
    ]
    for fname, src, ts_col in specs:
        p = directory / fname
        if not p.exists():
            continue
        df = pd.read_csv(p, dtype=str).fillna("")
        for _, r in df.iterrows():
            note = r.get("note") or r.get("description") or r.get("status_page_text") or ""
            fields = {
                k: str(v)
                for k, v in r.items()
                if k not in ("event_id", ts_col, "note", "description", "status_page_text")
            }
            out.append(
                ContextEvent(
                    event_id=str(r["event_id"]),
                    source=src,
                    ts=str(r[ts_col]),
                    fields=fields,
                    note=str(note),
                )
            )
    return tuple(out)


def scenario_events(scenario_id: str, events: list[dict[str, Any]]) -> list[ContextEvent]:
    out = []
    for n, e in enumerate(events, start=1):
        fields = {k: str(v) for k, v in e.items() if k not in ("source", "ts", "note", "id")}
        out.append(
            ContextEvent(
                event_id=str(e.get("id", f"CTX-{n:02d}")),
                source=str(e.get("source", "note")),
                ts=str(e.get("ts", "")),
                fields=fields,
                note=str(e.get("note", "")),
            )
        )
    return out


def all_events(
    scenario_id: str = "", events: list[dict[str, Any]] | None = None
) -> list[ContextEvent]:
    return sorted([*corpus(), *scenario_events(scenario_id, events or [])], key=lambda e: e.ts)
