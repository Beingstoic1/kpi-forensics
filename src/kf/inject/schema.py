"""Scenario schema (SPEC §9.1)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

InjectionType = Literal[
    "rate_multiplier",
    "traffic_mix",
    "drop_client_event",
    "vendor_outage",
    "auth_decline_spike",
    "late_data",
    "gradual_drift",
    "calendar",
    "multi",
    "none",
]


class Window(BaseModel):
    start: dt.date | dt.datetime
    end: dt.date | dt.datetime


class Injection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: InjectionType
    step: str | None = None
    event: str | None = None
    filter: dict[str, str | list[str]] = Field(default_factory=dict)
    magnitude: float | None = None
    window: Window | None = None
    vendor: str | None = None
    code: str | None = None
    source: str | None = None
    date: dt.date | None = None
    completeness: float | None = None
    start: dt.date | None = None
    days: int | None = None
    total_logit: float | None = None
    injections: list[Injection] = Field(default_factory=list)

    @field_validator("filter", mode="before")
    @classmethod
    def _str_values(cls, v: Any) -> Any:
        if isinstance(v, dict):
            return {
                k: [str(x) for x in val] if isinstance(val, list) else str(val)
                for k, val in v.items()
            }
        return v

    @field_validator("code", mode="before")
    @classmethod
    def _code(cls, v: Any) -> Any:
        return None if v is None else f"{int(v):02d}" if str(v).isdigit() else str(v)


class Expected(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    cls: str = Field(alias="class")
    root_segments: list[dict[str, str]] = Field(default_factory=list)
    explained_share: float | None = None
    action_keyword: str | None = None

    @field_validator("root_segments", mode="before")
    @classmethod
    def _str(cls, v: Any) -> Any:
        return [{k: str(x) for k, x in d.items()} for d in (v or [])]


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    split: Literal["dev", "holdout"]
    metric: str
    incident_date: dt.date
    tier: Literal["easy", "medium", "hard"]
    template: str | None = None
    seed: int | None = None
    injections: list[Injection]
    context_events: list[dict[str, Any]] = Field(default_factory=list)
    expected: Expected


def load_scenario(path: Path) -> Scenario:
    with path.open() as fh:
        return Scenario.model_validate(yaml.safe_load(fh))


def load_split(directory: Path) -> list[Scenario]:
    return [load_scenario(p) for p in sorted(directory.glob("*.yaml"))]
