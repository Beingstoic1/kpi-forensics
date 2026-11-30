"""Funnel log-decomposition (§6.5), mix/rate decomposition (§6.6) and adapted Adtributor (§6.7).
Pure functions on numpy arrays; no knowledge of metric names."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from kf.engine_config import cfg

Arr = np.ndarray


# ----------------------------------------------------------------------------- funnel §6.5


@dataclass
class FunnelSteps:
    labels: list[str]
    rate0: list[float]
    rate1: list[float]
    dlog: list[float]
    shares: list[float] | None
    dlog_total: float
    degenerate: bool


def funnel_log_decomp(
    labels: Sequence[str], n0: Sequence[tuple[float, float]], n1: Sequence[tuple[float, float]]
) -> FunnelSteps:
    """Δln M = Σ_k Δln r_k ; share_k = Δln r_k / Δln M. n0/n1 are (num, den) per step."""
    r0 = [a / b if b > 0 else float("nan") for a, b in n0]
    r1 = [a / b if b > 0 else float("nan") for a, b in n1]
    degenerate = any(not (r > 0) for r in r0 + r1)
    if degenerate:
        return FunnelSteps(list(labels), r0, r1, [float("nan")] * len(r0), None, float("nan"), True)
    dlog = [math.log(b) - math.log(a) for a, b in zip(r0, r1, strict=True)]
    total = float(sum(dlog))
    shares = [d / total for d in dlog] if total != 0 else None
    return FunnelSteps(list(labels), r0, r1, dlog, shares, total, False)


# ----------------------------------------------------------------------------- mix/rate §6.6


@dataclass
class MixRate:
    w0: Arr
    w1: Arr
    r0: Arr
    r1: Arr
    m0: float
    m1: float
    delta: float
    rate_effect: float
    mix_effect: float
    contrib: Arr
    contrib_rate: Arr
    contrib_mix: Arr


def mix_rate(num0: Arr, den0: Arr, num1: Arr, den1: Arr) -> MixRate:
    """ΔM = Σ w̄ Δr (rate) + Σ r̄ Δw (mix), exact. Per-segment attribution uses the centred mix
    term (r̄_s − M̄)Δw_s, which sums to the same mix effect because ΣΔw_s = 0.
    Segments absent in one period take the other period's rate (no rate effect)."""
    num0, den0, num1, den1 = (np.asarray(x, dtype=float) for x in (num0, den0, num1, den1))
    d0, d1 = den0.sum(), den1.sum()
    w0 = den0 / d0 if d0 > 0 else np.zeros_like(den0)
    w1 = den1 / d1 if d1 > 0 else np.zeros_like(den1)
    with np.errstate(divide="ignore", invalid="ignore"):
        r0 = np.where(den0 > 0, num0 / den0, np.nan)
        r1 = np.where(den1 > 0, num1 / den1, np.nan)
    r0 = np.where(np.isnan(r0), r1, r0)
    r1 = np.where(np.isnan(r1), r0, r1)
    r0 = np.nan_to_num(r0)
    r1 = np.nan_to_num(r1)
    m0 = float(num0.sum() / d0) if d0 > 0 else float("nan")
    m1 = float(num1.sum() / d1) if d1 > 0 else float("nan")
    wbar, rbar = (w0 + w1) / 2, (r0 + r1) / 2
    dw, dr = w1 - w0, r1 - r0
    c_rate = wbar * dr
    mbar = (m0 + m1) / 2
    c_mix = (rbar - mbar) * dw
    return MixRate(
        w0=w0,
        w1=w1,
        r0=r0,
        r1=r1,
        m0=m0,
        m1=m1,
        delta=m1 - m0,
        rate_effect=float(c_rate.sum()),
        mix_effect=float((rbar * dw).sum()),
        contrib=c_rate + c_mix,
        contrib_rate=c_rate,
        contrib_mix=c_mix,
    )


# ----------------------------------------------------------------------------- Adtributor §6.7


def js_term(p: float, q: float) -> float:
    """½(p log(2p/(p+q)) + q log(2q/(p+q))) with 0·log 0 = 0."""
    out = 0.0
    if p > 0:
        out += p * math.log(2 * p / (p + q))
    if q > 0:
        out += q * math.log(2 * q / (p + q))
    return 0.5 * out


@dataclass
class Element:
    dim: str
    value: str
    ep: float
    surprise: float
    users_share: float  # baseline denominator share (the segment's normal population)
    users_share_actual: float
    num0: float
    den0: float
    num1: float
    den1: float


@dataclass
class DimResult:
    dim: str
    elements: list[Element]
    selected: list[Element] = field(default_factory=list)
    total_surprise: float = 0.0
    cum_ep: float = 0.0


def element_stats(
    dim: str, values: Sequence[str], num0: Arr, den0: Arr, num1: Arr, den1: Arr
) -> list[Element]:
    """EP_e = c_e/ΔM (ratio metric via mix/rate). Surprise sums the JS terms of every fundamental
    count of the ratio: successes (num), failures (den − num) and volume (den). Failures matter
    for high-rate metrics (card auth ≈ 0.94), where success shares barely move."""
    mr = mix_rate(num0, den0, num1, den1)
    n0, n1 = float(np.sum(num0)), float(np.sum(num1))
    d0, d1 = float(np.sum(den0)), float(np.sum(den1))
    out = []
    for i, v in enumerate(values):
        ep = float(mr.contrib[i] / mr.delta) if mr.delta else 0.0
        s = js_term(num0[i] / n0 if n0 else 0.0, num1[i] / n1 if n1 else 0.0)
        s += js_term(den0[i] / d0 if d0 else 0.0, den1[i] / d1 if d1 else 0.0)
        f0, f1 = d0 - n0, d1 - n1
        s += js_term(
            (den0[i] - num0[i]) / f0 if f0 > 0 else 0.0, (den1[i] - num1[i]) / f1 if f1 > 0 else 0.0
        )
        out.append(
            Element(
                dim=dim,
                value=str(v),
                ep=ep,
                surprise=s,
                users_share=den0[i] / d0 if d0 else 0.0,
                users_share_actual=den1[i] / d1 if d1 else 0.0,
                num0=float(num0[i]),
                den0=float(den0[i]),
                num1=float(num1[i]),
                den1=float(den1[i]),
            )
        )
    return out


def select(elements: list[Element]) -> DimResult:
    """Sort by surprise; add elements with EP ≥ T_eep until cumulative EP ≥ T_ep."""
    c = cfg()["adtributor"]
    res = DimResult(dim=elements[0].dim if elements else "", elements=elements)
    for e in sorted(elements, key=lambda e: (-e.surprise, e.value)):
        if res.cum_ep >= float(c["t_ep"]):
            break
        if e.ep >= float(c["t_eep"]):
            res.selected.append(e)
            res.cum_ep += e.ep
    res.total_surprise = sum(e.surprise for e in res.selected)
    return res


def collapse(
    res: DimResult,
    parent_dim: str,
    child_to_parent: dict[str, str],
    present: set[str],
    parent_elements: list[Element],
) -> DimResult:
    """Parsimony: children that cover a whole parent (all children present that day) collapse to it."""
    if not res.selected:
        return res
    chosen = {e.value for e in res.selected}
    by_parent: dict[str, set[str]] = {}
    for ch in present:
        by_parent.setdefault(child_to_parent.get(ch, "?"), set()).add(ch)
    pel = {e.value: e for e in parent_elements}
    new_sel: list[Element] = []
    used: set[str] = set()
    for p, kids in sorted(by_parent.items()):
        if len(kids) > 1 and kids <= chosen and p in pel:
            new_sel.append(pel[p])
            used |= kids
    if not new_sel:
        return res
    new_sel += [e for e in res.selected if e.value not in used]
    out = DimResult(dim=res.dim, elements=res.elements, selected=new_sel)
    out.cum_ep = sum(e.ep for e in new_sel)
    out.total_surprise = sum(e.surprise for e in new_sel)
    return out
