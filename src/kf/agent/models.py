"""Typed tool outputs (SPEC R2): the LLM only ever sees these models, never raw rows.
Every number is a `Num` carrying the ev_id of its ledger entry (R3)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from pydantic import BaseModel, Field


class Num(BaseModel):
    ev_id: str
    value: float
    unit: str


class Alert(BaseModel):
    alert_id: str
    metric: str
    date: dt.date
    direction: str
    value: Num
    baseline: Num
    delta_rel: Num


class SourceCompleteness(BaseModel):
    source: str
    ratio: Num
    flag: bool


class CompletenessResult(BaseModel):
    sources: list[SourceCompleteness]
    immature: bool
    flag: bool


class CalendarResult(BaseModel):
    date: dt.date
    keys: list[str]
    relevant: list[str]
    flag: bool
    prior_instances: list[dt.date] = Field(default_factory=list)
    delta_rel: Num | None = None
    band_lo: Num | None = None
    band_hi: Num | None = None
    in_band: bool = False


class ReconcileResult(BaseModel):
    applicable: bool
    gap: Num | None = None
    gap_mean: Num | None = None
    gap_excess_sigmas: Num | None = None
    top_segment: dict[str, str] | None = None
    top_share: Num | None = None
    explained_share: Num | None = None
    flag: bool = False


class AnomalyResult(BaseModel):
    value: Num
    baseline: Num
    delta_abs: Num
    delta_rel: Num
    sigma: Num
    z: Num
    z_binomial: Num
    cusum_down: Num
    cusum_up: Num
    cusum_alarm: bool
    alert: bool


class FunnelStep(BaseModel):
    step: str
    rate_baseline: Num
    rate_actual: Num
    share: Num | None


class FunnelDecomp(BaseModel):
    applicable: bool
    steps: list[FunnelStep] = Field(default_factory=list)
    top_step: str | None = None


class SegmentMR(BaseModel):
    value: str
    weight_baseline: Num
    weight_actual: Num
    rate_baseline: Num
    rate_actual: Num
    contribution: Num
    rate_change_sigmas: Num


class MixRateResult(BaseModel):
    dim: str
    delta: Num
    rate_effect: Num
    mix_effect: Num
    mix_share: Num
    all_segments_flat: bool
    segments: list[SegmentMR]


class CandidateCause(BaseModel):
    segment_filter: dict[str, str]
    explained_share: Num
    surprise: Num
    users_affected_share: Num
    ev_ids: list[str]


class ContextEvent(BaseModel):
    event_id: str
    source: str
    ts: str
    fields: dict[str, str] = Field(default_factory=dict)
    note: str


class HypothesisTest(BaseModel):
    segment_filter: dict[str, str]
    supported: bool
    explained_share: Num
    rate_change_sigmas: Num
    gap_excess_share: Num | None = None
    reason: str


class Verdict(BaseModel):
    cls: str = Field(alias="class")
    rule: int
    confidence: str
    owner: str
    action: str
    action_keyword: str
    explained_share: Num | None = None
    root_segments: list[CandidateCause] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    verified_hypotheses: list[dict[str, str]] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


class TraceStep(BaseModel):
    tool: str
    args: dict[str, Any]
    ev_ids: list[str]
    tokens: int = 0
    latency_ms: float = 0.0
