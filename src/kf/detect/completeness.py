"""Partition completeness and cohort maturity (SPEC §6.1)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta

import numpy as np

from kf.engine_config import cfg


def completeness_ratio(rows: Sequence[float], i: int) -> float:
    """c_d = rows_d / median(rows_{d-7}, rows_{d-14}, rows_{d-21}, rows_{d-28}) over available weeks."""
    weeks = int(cfg()["completeness"]["history_weeks"])
    hist = [rows[i - 7 * w] for w in range(1, weeks + 1) if i - 7 * w >= 0]
    if not hist:
        return float("nan")
    med = float(np.median(hist))
    return float(rows[i]) / med if med > 0 else float("nan")


def is_incomplete(ratio: float) -> bool:
    return not math.isnan(ratio) and ratio < float(cfg()["completeness"]["min_ratio"])


def is_immature(d: date, as_of: datetime, maturity_hours: float | None) -> bool:
    """A daily cohort is immature if its last signup + maturity window extends past as_of."""
    if not maturity_hours:
        return False
    cohort_end = datetime.combine(d + timedelta(days=1), time())
    return cohort_end > as_of - timedelta(hours=maturity_hours)
