"""Evidence ledger (SPEC R3): every number a tool produces is registered here."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Literal

from pydantic import BaseModel

Unit = Literal["pct", "pp", "count", "z", "ratio", "hours"]


class Evidence(BaseModel):
    ev_id: str
    label: str
    value: float
    unit: Unit
    formula: str
    inputs_hash: str
    inputs: dict[str, Any] = {}
    sql_or_code_ref: str
    created_by_tool: str


def _clean(x: Any) -> Any:
    if isinstance(x, float):
        return None if math.isnan(x) else round(x, 12)
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


def inputs_hash(inputs: dict[str, Any]) -> str:
    blob = json.dumps(_clean(inputs), sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


class Ledger:
    def __init__(self) -> None:
        self.items: dict[str, Evidence] = {}
        self._keys: dict[tuple[str, str, str], str] = {}

    def register(
        self,
        label: str,
        value: float,
        unit: Unit,
        formula: str,
        inputs: dict[str, Any],
        ref: str,
        tool: str,
    ) -> str:
        h = inputs_hash(inputs)
        key = (label, formula, h)
        if key in self._keys:
            return self._keys[key]
        ev_id = f"{len(self.items) + 1:04d}"
        v = float(value)
        self.items[ev_id] = Evidence(
            ev_id=ev_id,
            label=label,
            value=0.0 if math.isnan(v) else v,
            unit=unit,
            formula=formula,
            inputs_hash=h,
            inputs=_clean(inputs),
            sql_or_code_ref=ref,
            created_by_tool=tool,
        )
        self._keys[key] = ev_id
        return ev_id

    def get(self, ev_id: str) -> Evidence:
        return self.items[ev_id]

    def __contains__(self, ev_id: object) -> bool:
        return ev_id in self.items

    def dump(self) -> list[dict[str, Any]]:
        return [e.model_dump() for e in self.items.values()]
