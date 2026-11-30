"""Paths and YAML/CSV loaders shared across the package."""

from __future__ import annotations

import os
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
import yaml


def repo_root() -> Path:
    env = os.environ.get("KF_ROOT")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "config" / "metrics.yaml").exists():
            return parent
    return Path.cwd()


ROOT = repo_root()
CONFIG_DIR = ROOT / "config"
CONTEXT_DIR = ROOT / "data" / "context"
CUBES_DIR = ROOT / "data" / "cubes"
SCENARIO_DIR = ROOT / "scenarios"
EVAL_DIR = ROOT / "eval"


def load_yaml(path: Path) -> Any:
    with path.open() as fh:
        return yaml.safe_load(fh)


@lru_cache(maxsize=8)
def generator_config() -> dict[str, Any]:
    cfg: dict[str, Any] = load_yaml(CONFIG_DIR / "generator.yaml")
    return cfg


@lru_cache(maxsize=8)
def dimensions_config() -> dict[str, Any]:
    cfg: dict[str, Any] = load_yaml(CONFIG_DIR / "dimensions.yaml")
    return cfg


def start_date() -> date:
    d = generator_config()["start_date"]
    return d if isinstance(d, date) else date.fromisoformat(str(d))


def n_days() -> int:
    return int(generator_config()["days"])


def day_index(d: date) -> int:
    return (d - start_date()).days


def index_date(i: int) -> date:
    return start_date() + timedelta(days=i)


@lru_cache(maxsize=8)
def bank_holidays() -> pd.DataFrame:
    df = pd.read_csv(CONTEXT_DIR / "bank_holidays.csv", dtype=str)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def uk_paydays(first: date, last: date) -> list[date]:
    """UK payday: last working day of each month (weekends and UK bank holidays skipped)."""
    hol = bank_holidays()
    uk_hol = set(hol.loc[hol["country"] == "UK", "date"])
    out: list[date] = []
    y, m = first.year, first.month
    while date(y, m, 1) <= last + timedelta(days=40):
        nxt = date(y + (m // 12), m % 12 + 1, 1)
        d = nxt - timedelta(days=1)
        while d.weekday() >= 5 or d in uk_hol:
            d -= timedelta(days=1)
        out.append(d)
        y, m = nxt.year, nxt.month
    return out
