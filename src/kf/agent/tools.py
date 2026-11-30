"""Tool registry (SPEC §7.1). Every tool is deterministic and returns Pydantic models whose numbers
carry ledger ev_ids. Tools run inside a Run, which owns the Investigation, ledger and trace."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import date
from typing import Any

from pydantic import BaseModel

from kf.agent import models as M
from kf.agent.engine import Investigation, normalise
from kf.ledger.evidence import Ledger


def _ev_ids(obj: Any) -> list[str]:
    out: list[str] = []
    if isinstance(obj, BaseModel):
        obj = obj.model_dump()
    if isinstance(obj, dict):
        if set(obj) >= {"ev_id", "value", "unit"}:
            out.append(str(obj["ev_id"]))
        for v in obj.values():
            out += _ev_ids(v)
    elif isinstance(obj, list):
        for v in obj:
            out += _ev_ids(v)
    return out


def compact(obj: Any) -> str:
    def conv(o: Any) -> Any:
        if isinstance(o, BaseModel):
            return conv(o.model_dump(by_alias=True, exclude_none=True))
        if isinstance(o, dict):
            if set(o) == {"ev_id", "value", "unit"}:
                return {"ev": o["ev_id"], "v": round(float(o["value"]), 4), "u": o["unit"]}
            return {k: conv(v) for k, v in o.items()}
        if isinstance(o, list):
            return [conv(v) for v in o]
        if isinstance(o, date):
            return o.isoformat()
        return o

    return json.dumps(conv(obj), separators=(",", ":"), ensure_ascii=False)


TOOL_SPECS: dict[str, dict[str, Any]] = {
    "get_alert": {
        "description": "Fetch the alert: metric value, baseline and relative change.",
        "params": {"alert_id": "string"},
    },
    "check_completeness": {
        "description": "Partition completeness and cohort maturity for the metric on the date.",
        "params": {},
    },
    "check_calendar": {
        "description": "Calendar types for the date (bank holiday, payday window) and whether the move is inside the historical band.",
        "params": {},
    },
    "reconcile_client_server": {
        "description": "Client-event vs server-ledger gap, and whether excess loss is concentrated in one platform/app_version.",
        "params": {},
    },
    "detect_anomaly": {
        "description": "Robust z, binomial z and CUSUM for the metric on the date.",
        "params": {},
    },
    "decompose_funnel": {
        "description": "Log-decomposition of the metric into funnel steps.",
        "params": {},
    },
    "mix_rate": {
        "description": "Mix vs rate decomposition along one dimension.",
        "params": {"dim": "string"},
    },
    "localize": {
        "description": "Adtributor localization: ranked candidate segments (optionally restricted to dims).",
        "params": {"dims": "array"},
    },
    "drill_pair": {
        "description": "Cross two dimensions to find a smaller segment that explains as much.",
        "params": {"dim_a": "string", "dim_b": "string"},
    },
    "search_context": {
        "description": "Search deploys, experiments, campaigns and vendor incidents between two dates.",
        "params": {"start": "string", "end": "string", "query": "string"},
    },
    "test_hypothesis": {
        "description": "Test whether a segment explains the move (neutralise it and measure what remains).",
        "params": {"segment_filter": "object"},
    },
    "classify": {
        "description": "Run the deterministic decision table. Must be the final call.",
        "params": {"run_id": "string"},
    },
}


class Run:
    def __init__(self, inv: Investigation, run_id: str) -> None:
        self.inv = inv
        self.run_id = run_id
        self.trace: list[M.TraceStep] = []
        self.verified: list[dict[str, str]] = []
        self.unverified: list[dict[str, str]] = []
        self.verdict: M.Verdict | None = None
        self.categoricals: set[str] = set()
        self.lint_log: list[Any] = []

    @property
    def ledger(self) -> Ledger:
        return self.inv.ledger

    def _impl(self, name: str) -> Callable[..., Any]:
        inv = self.inv
        m = inv.m.name

        def classify(run_id: str = "") -> M.Verdict:
            self.verdict = inv.verdict(self.verified)
            return self.verdict

        def test_hypothesis(segment_filter: dict[str, str]) -> M.HypothesisTest:
            res = inv.test_hypothesis(segment_filter)
            target = self.verified if res.supported else self.unverified
            nf = normalise(res.segment_filter)
            if all(normalise(x) != nf for x in target):
                target.append(res.segment_filter)
            return res

        table: dict[str, Callable[..., Any]] = {
            "get_alert": lambda alert_id="": inv.get_alert(alert_id or f"{m}:{inv.date}"),
            "check_completeness": lambda metric=m, date=None: inv.check_completeness(),
            "check_calendar": lambda date=None: inv.check_calendar(),
            "reconcile_client_server": lambda metric=m, date=None: inv.reconcile_client_server(),
            "detect_anomaly": lambda metric=m, date=None: inv.detect_anomaly(),
            "decompose_funnel": lambda metric=m, date=None: inv.decompose_funnel(),
            "mix_rate": lambda dim, metric=m, date=None: inv.mix_rate(dim),
            "localize": lambda dims=None, metric=m, date=None: inv.localize(dims or None),
            "drill_pair": lambda dim_a, dim_b, metric=m, date=None: inv.drill_pair(dim_a, dim_b),
            "search_context": lambda start, end, query="": inv.search_context(start, end, query),
            "test_hypothesis": lambda segment_filter, metric=m, date=None: test_hypothesis(
                segment_filter
            ),
            "classify": classify,
        }
        if name not in table:
            raise KeyError(f"unknown tool {name}")
        return table[name]

    def call(self, name: str, args: dict[str, Any] | None = None, tokens: int = 0) -> Any:
        args = dict(args or {})
        t0 = time.perf_counter()
        inv = self.inv
        inv.tool = name
        try:
            result = self._impl(name)(**args)
        finally:
            inv.tool = "engine"
        self._collect_categoricals(result)
        self.trace.append(
            M.TraceStep(
                tool=name,
                args=args,
                ev_ids=sorted(set(_ev_ids(result))),
                tokens=tokens,
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
        )
        return result

    def _collect_categoricals(self, obj: Any) -> None:
        if isinstance(obj, BaseModel):
            obj = obj.model_dump(by_alias=True)
        if isinstance(obj, dict):
            if set(obj) >= {"ev_id", "value", "unit"}:
                return
            for k, v in obj.items():
                if k in (
                    "ts",
                    "date",
                    "event_id",
                    "segment_filter",
                    "top_segment",
                    "value",
                    "source",
                    "version",
                    "platform",
                    "step",
                    "top_step",
                    "dim",
                    "keys",
                    "relevant",
                    "prior_instances",
                    "fields",
                    "metric",
                    "alert_id",
                    "owner",
                    "action",
                    "action_keyword",
                    "class",
                    "reasons",
                ):
                    self._add_strings(v)
                self._collect_categoricals(v)
        elif isinstance(obj, list):
            for v in obj:
                self._collect_categoricals(v)

    def _add_strings(self, v: Any) -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                self.categoricals.add(str(k))
                self._add_strings(x)
        elif isinstance(v, list):
            for x in v:
                self._add_strings(x)
        elif isinstance(v, (str, date)):
            s = v.isoformat() if isinstance(v, date) else v
            self.categoricals.add(s)
            self.categoricals.update(
                p
                for p in s.replace(",", " ").replace(";", " ").split()
                if any(c.isdigit() for c in p)
            )

    def allowlist(self) -> set[str]:
        inv = self.inv
        base = {inv.m.name, inv.date.isoformat(), self.run_id, *inv.m.dims, *inv.m.tree}
        for e in inv.context_events:
            base.add(e.event_id)
        return base | self.categoricals
