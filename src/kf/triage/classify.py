"""Decision table (SPEC §6.8): evaluated in order, first match wins. Pure function of facts."""

from __future__ import annotations

from dataclasses import dataclass, field

from kf.engine_config import cfg

CLASSES = (
    "DATA_PIPELINE",
    "INSTRUMENTATION",
    "NO_ANOMALY",
    "CALENDAR_EXPECTED",
    "MIX_SHIFT",
    "MULTI_CAUSE",
    "RATE_CHANGE_LOCALIZED",
    "RATE_CHANGE_BROAD",
    "INCONCLUSIVE",
)


@dataclass
class Cand:
    label: str
    share: float
    users_share: float  # share of users on the incident day
    lift_base: float = float("nan")  # smaller of baseline and actual share (population at risk)

    @property
    def lift(self) -> float:
        base = self.users_share if self.lift_base != self.lift_base else self.lift_base
        return self.share / base if base > 0 else float("inf")


@dataclass
class MixDim:
    dim: str
    mix_share: float
    all_flat: bool


@dataclass
class Facts:
    completeness_flag: bool = False
    immature: bool = False
    reconcile_flag: bool = False
    alert: bool = False
    calendar_flag: bool = False
    calendar_in_band: bool = False
    mix_dims: list[MixDim] = field(default_factory=list)
    top: Cand | None = None
    second: Cand | None = None
    second_residual_sigmas: float = 0.0
    min_rate_share: float = float("nan")


@dataclass
class Decision:
    cls: str
    rule: int
    reasons: list[str]


def decide(f: Facts) -> Decision:
    d = cfg()["decision"]
    if f.completeness_flag or f.immature:
        why = "partition incomplete" if f.completeness_flag else "cohort immature"
        return Decision("DATA_PIPELINE", 1, [why])
    if f.reconcile_flag:
        return Decision("INSTRUMENTATION", 2, ["client/server gap concentrated in one segment"])
    if not f.alert:
        return Decision("NO_ANOMALY", 3, ["no robust-z alert and no CUSUM alarm"])
    if f.calendar_flag and f.calendar_in_band:
        return Decision("CALENDAR_EXPECTED", 4, ["calendar day, move inside historical band"])
    for m in f.mix_dims:
        if m.mix_share >= float(d["mix_share"]) and m.all_flat:
            return Decision(
                "MIX_SHIFT", 5, [f"mix effect dominates in {m.dim}, segment rates flat"]
            )
    lift = float(d["min_lift"])
    ms = float(d["multi_min_share"])
    if (
        f.top is not None
        and f.second is not None
        and f.top.share >= ms
        and f.second.share >= ms
        and f.top.lift >= lift
        and f.second.lift >= lift
        and f.second_residual_sigmas >= float(d["multi_residual_sigmas"])
    ):
        return Decision("MULTI_CAUSE", 6, [f"two disjoint causes: {f.top.label}; {f.second.label}"])
    if (
        f.top is not None
        and f.top.share >= float(d["localized_min_share"])
        and f.top.users_share <= float(d["localized_max_users"])
    ):
        return Decision("RATE_CHANGE_LOCALIZED", 7, [f"top candidate {f.top.label} is localized"])
    if f.min_rate_share == f.min_rate_share and f.min_rate_share >= float(d["rate_dominates"]):
        return Decision("RATE_CHANGE_BROAD", 8, ["rate effect dominates, no localized candidate"])
    return Decision("INCONCLUSIVE", 9, ["no rule matched"])


def confidence(
    explained_share: float, top_surprise: float, runner_up_surprise: float, single_class: bool
) -> str:
    c = cfg()["confidence"]
    ratio = top_surprise / runner_up_surprise if runner_up_surprise > 0 else float("inf")
    if (
        explained_share >= float(c["high_share"])
        and ratio >= float(c["high_surprise_ratio"])
        and single_class
    ):
        return "high"
    if explained_share >= float(c["medium_share"]):
        return "medium"
    return "low"
