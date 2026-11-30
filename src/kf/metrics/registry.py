"""Metric registry (SPEC §5, R9). The only module that turns registry entries into arithmetic.

Every ratio is computed as sum(numerator) / sum(denominator) over additive cube counts.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from functools import lru_cache
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from kf import config


class Metric(BaseModel):
    name: str
    cube: str
    numerator: str
    denominator: str
    numerator_truth: str | None = None
    tree: list[str] = Field(default_factory=list)
    maturity_hours: float | None = None
    dims: list[str]
    direction: Literal["higher_is_better", "lower_is_better"] = "higher_is_better"
    sources: list[str] = Field(default_factory=list)
    calendar: list[str] = Field(default_factory=list)
    owner: str = "product"

    def tree_steps(self) -> list[tuple[str, str]]:
        out = []
        for s in self.tree:
            num, den = (p.strip() for p in s.split("/"))
            out.append((num, den))
        return out

    def count_columns(self) -> list[str]:
        cols = [self.numerator, self.denominator]
        if self.numerator_truth:
            cols.append(self.numerator_truth)
        for n, d in self.tree_steps():
            cols += [n, d]
        return list(dict.fromkeys(cols))


@lru_cache(maxsize=4)
def registry() -> dict[str, Metric]:
    raw = config.load_yaml(config.CONFIG_DIR / "metrics.yaml")
    return {name: Metric(name=name, **spec) for name, spec in raw.items()}


def get_metric(name: str) -> Metric:
    reg = registry()
    if name not in reg:
        raise KeyError(f"unknown metric {name!r}; known: {sorted(reg)}")
    return reg[name]


def ratio(num: float, den: float) -> float:
    return float(num) / float(den) if den else float("nan")


def num_den(metric: Metric, df: pd.DataFrame, truth: bool = False) -> tuple[float, float]:
    ncol = metric.numerator_truth if truth and metric.numerator_truth else metric.numerator
    return float(df[ncol].sum()), float(df[metric.denominator].sum())


def value(metric: Metric, df: pd.DataFrame, truth: bool = False) -> float:
    n, d = num_den(metric, df, truth)
    return ratio(n, d)


def daily(
    metric: Metric, cube: pd.DataFrame, all_dates: Sequence[date], truth: bool = False
) -> pd.DataFrame:
    """Daily num/den/value for every date in the window (missing days -> 0 counts)."""
    ncol = metric.numerator_truth if truth and metric.numerator_truth else metric.numerator
    g = cube.groupby("date")[[ncol, metric.denominator]].sum()
    g = g.reindex(list(all_dates), fill_value=0)
    out = pd.DataFrame(
        {
            "date": list(all_dates),
            "num": g[ncol].to_numpy(float),
            "den": g[metric.denominator].to_numpy(float),
        }
    )
    with np.errstate(divide="ignore", invalid="ignore"):
        out["value"] = np.where(out["den"] > 0, out["num"] / out["den"], np.nan)
    return out


def segment_counts(
    metric: Metric, df: pd.DataFrame, dims: Sequence[str], truth: bool = False
) -> pd.DataFrame:
    """Per-segment numerator and denominator (columns: dims..., num, den)."""
    ncol = metric.numerator_truth if truth and metric.numerator_truth else metric.numerator
    g = df.groupby(list(dims), dropna=False)[[ncol, metric.denominator]].sum().reset_index()
    return g.rename(columns={ncol: "num", metric.denominator: "den"})


def step_counts(metric: Metric, df: pd.DataFrame) -> list[tuple[str, float, float]]:
    """Funnel-tree steps as (label, numerator sum, denominator sum)."""
    return [(f"{n}/{d}", float(df[n].sum()), float(df[d].sum())) for n, d in metric.tree_steps()]


def client_server(metric: Metric, df: pd.DataFrame) -> tuple[float, float]:
    """(client numerator, server-truth numerator) sums."""
    if not metric.numerator_truth:
        raise ValueError(f"{metric.name} has no numerator_truth")
    return float(df[metric.numerator].sum()), float(df[metric.numerator_truth].sum())
