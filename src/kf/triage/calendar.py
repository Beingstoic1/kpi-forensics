"""Calendar effects (SPEC §6.3): bank holidays and the payday window."""

from __future__ import annotations

import math
from datetime import date, timedelta

from kf import config
from kf.engine_config import cfg


def calendar_keys(d: date) -> list[str]:
    """Calendar type keys for a date, e.g. 'bank_holiday:IE', 'payday-1', 'payday+0'."""
    keys = []
    hol = config.bank_holidays()
    countries = sorted(hol.loc[hol["date"] == d, "country"].astype(str))
    if countries:
        keys.append("bank_holiday:" + ",".join(countries))
    c = cfg()["calendar"]
    for p in config.uk_paydays(d - timedelta(days=40), d + timedelta(days=40)):
        off = (d - p).days
        if -int(c["pre_payday_days"]) <= off <= int(c["post_payday_days"]):
            keys.append(f"payday{off:+d}")
    return keys


def family(key: str) -> str:
    return "bank_holiday" if key.startswith("bank_holiday") else "payday"


def relevant_keys(d: date, families: list[str]) -> list[str]:
    return [k for k in calendar_keys(d) if family(k) in families]


def excluded_days(start: date, n_days: int, families: list[str]) -> set[int]:
    return {i for i in range(n_days) if relevant_keys(start + timedelta(days=i), families)}


def historical_band(prior_rel: list[float], sigma_rel: float) -> tuple[float, float]:
    """[min, max] of prior same-type relative moves, widened by band_noise_sigmas·σ_rel."""
    tol = float(cfg()["calendar"]["band_noise_sigmas"]) * (
        0.0 if math.isnan(sigma_rel) else sigma_rel
    )
    return min(prior_rel) - tol, max(prior_rel) + tol
