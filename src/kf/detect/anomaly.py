"""Baseline, robust z, binomial z and two-sided CUSUM (SPEC §6.2). Pure functions on day-indexed
arrays; index i is a day offset from the window start."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from kf.engine_config import cfg


def baseline_days(i: int, excluded: set[int], weeks: int | None = None) -> list[int]:
    """Same weekday over the prior `weeks` weeks, minus excluded (calendar-flagged) days."""
    weeks = weeks or int(cfg()["anomaly"]["baseline_weeks"])
    return [
        i - 7 * w for w in range(1, weeks + 1) if i - 7 * w >= 0 and (i - 7 * w) not in excluded
    ]


def baseline_value(values: Sequence[float], i: int, excluded: set[int]) -> float:
    days = [j for j in baseline_days(i, excluded) if not math.isnan(values[j])]
    if len(days) < int(cfg()["anomaly"]["min_baseline_points"]):
        return float("nan")
    return float(np.median([values[j] for j in days]))


def residuals(values: Sequence[float], i: int, excluded: set[int]) -> list[float]:
    """x_t - x̂_t for t in the trailing window before i (excluded days and days without baseline skipped)."""
    win = int(cfg()["anomaly"]["residual_window_days"])
    out = []
    for t in range(max(0, i - win), i):
        if t in excluded or math.isnan(values[t]):
            continue
        b = baseline_value(values, t, excluded)
        if not math.isnan(b):
            out.append(values[t] - b)
    return out


def robust_sigma(res: Sequence[float]) -> float:
    if len(res) == 0:
        return float("nan")
    r = np.asarray(res, dtype=float)
    mad = float(np.median(np.abs(r - np.median(r))))
    return float(cfg()["anomaly"]["mad_scale"]) * mad


def robust_z(x: float, xhat: float, sigma: float) -> float:
    if not sigma or math.isnan(sigma):
        return float("nan")
    return (x - xhat) / sigma


def binomial_z(p_hat: float, p0: float, n: float) -> float:
    if n <= 0 or p0 <= 0 or p0 >= 1:
        return float("nan")
    return (p_hat - p0) / math.sqrt(p0 * (1 - p0) / n)


def cusum(devs: Sequence[float], k: float | None = None) -> tuple[list[float], list[float]]:
    """Two-sided CUSUM over standardized deviations dev_t = (x_t - x̂_t)/σ.
    S⁻_t = max(0, S⁻_{t-1} - dev_t - k)  (downward)   S⁺_t = max(0, S⁺_{t-1} + dev_t - k)."""
    k = float(cfg()["anomaly"]["cusum_k"]) if k is None else k
    lo, hi = [], []
    s_lo = s_hi = 0.0
    for d in devs:
        s_lo = max(0.0, s_lo - d - k)
        s_hi = max(0.0, s_hi + d - k)
        lo.append(s_lo)
        hi.append(s_hi)
    return lo, hi


@dataclass
class AnomalyStats:
    value: float
    baseline: float
    delta_abs: float
    delta_rel: float
    sigma: float
    z: float
    z_binomial: float
    cusum_down: float
    cusum_up: float
    cusum_alarm: bool
    alert: bool
    baseline_days: list[int]
    n_residuals: int


def analyse(
    values: Sequence[float],
    nums: Sequence[float],
    dens: Sequence[float],
    i: int,
    excluded: set[int],
) -> AnomalyStats:
    c = cfg()["anomaly"]
    x = float(values[i])
    xhat = baseline_value(values, i, excluded)
    res = residuals(values, i, excluded)
    sigma = robust_sigma(res)
    z = robust_z(x, xhat, sigma)
    bdays = [j for j in baseline_days(i, excluded) if not math.isnan(values[j])]
    p0 = sum(nums[j] for j in bdays) / max(1.0, sum(dens[j] for j in bdays))
    zb = binomial_z(x, p0, float(dens[i]))
    win = int(c["residual_window_days"])
    devs = []
    for t in range(max(0, i - win + 1), i + 1):
        if t in excluded and t != i:
            continue
        b = baseline_value(values, t, excluded)
        if not math.isnan(b) and not math.isnan(values[t]) and sigma and not math.isnan(sigma):
            devs.append((values[t] - b) / sigma)
    lo, hi = cusum(devs)
    s_lo = lo[-1] if lo else 0.0
    s_hi = hi[-1] if hi else 0.0
    alarm = max(s_lo, s_hi) >= float(c["cusum_h"])
    rel = (x - xhat) / xhat if xhat else float("nan")
    alert = bool(
        (
            not math.isnan(z)
            and abs(z) >= float(c["z_threshold"])
            and abs(rel) >= float(c["min_rel_change"])
        )
        or alarm
    )
    return AnomalyStats(
        value=x,
        baseline=xhat,
        delta_abs=x - xhat,
        delta_rel=rel,
        sigma=sigma,
        z=z,
        z_binomial=zb,
        cusum_down=s_lo,
        cusum_up=s_hi,
        cusum_alarm=alarm,
        alert=alert,
        baseline_days=bdays,
        n_residuals=len(res),
    )
