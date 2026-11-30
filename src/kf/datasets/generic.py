"""Config-driven adapter: any public CSV/Parquet dataset -> daily cube, with no Python.

A mapping file (config/datasets/<name>.yaml) names the raw files and gives DuckDB SQL
expressions for the date, each dimension, each additive measure and (optionally) per-day row
counts used as partitions. The metric itself (numerator / denominator) is defined, as always,
only in config/metrics.yaml. See config/datasets/README.md.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from kf import config
from kf.datasets.base import Dataset

MAPPINGS = config.CONFIG_DIR / "datasets"


class Mapping(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    description: str = ""
    source_url: str = ""
    license: str = ""
    download: str = ""
    files: dict[str, str]  # alias -> file name (glob allowed) under data/raw/<name>/
    cube: str
    metrics: list[str]
    from_: str = Field(alias="from")  # SQL FROM clause over the aliases
    date: str  # SQL expression -> DATE
    dims: dict[str, str]  # dimension -> SQL expression (labels must not contain digits)
    measures: dict[str, str]  # column -> SQL aggregate
    partitions: dict[str, str] = Field(default_factory=dict)  # source -> SQL aggregate per day
    notes: str = ""


def available() -> dict[str, Mapping]:
    out = {}
    for p in sorted(MAPPINGS.glob("*.yaml")):
        m = Mapping(**config.load_yaml(p))
        out[m.name] = m
    return out


def _reader(path: Path) -> str:
    fn = "read_parquet" if path.suffix == ".parquet" else "read_csv"
    opts = "" if fn == "read_parquet" else ", header = true, all_varchar = true"
    return f"{fn}('{path.as_posix()}'{opts})"


def resolve_files(m: Mapping, raw_dir: Path) -> dict[str, Path]:
    out, missing = {}, []
    for alias, pattern in m.files.items():
        hits = sorted(raw_dir.glob(pattern))
        if hits:
            out[alias] = hits[0]
        else:
            missing.append(pattern)
    if missing:
        how = f" {m.download}" if m.download else ""
        raise FileNotFoundError(
            f"missing {', '.join(missing)} in {raw_dir}. Source: {m.source_url}.{how}"
        )
    return out


def ingest_mapping(m: Mapping, raw_dir: Path) -> Dataset:
    files = resolve_files(m, raw_dir)
    ctes = ",\n".join(f"{a} AS (SELECT * FROM {_reader(p)})" for a, p in files.items())
    dims = ", ".join(f"{expr} AS {d}" for d, expr in m.dims.items())
    meas = ", ".join(f"{expr} AS {c}" for c, expr in m.measures.items())
    con = duckdb.connect()
    cube = con.execute(
        f"WITH {ctes}\nSELECT CAST({m.date} AS DATE) AS date, {dims}, {meas} "
        f"FROM {m.from_} GROUP BY ALL ORDER BY ALL"
    ).df()
    parts_sql = (
        ", ".join(f"{expr} AS {s}" for s, expr in m.partitions.items()) or "count(*) AS rows"
    )
    per_day = con.execute(
        f"WITH {ctes}\nSELECT CAST({m.date} AS DATE) AS date, {parts_sql} "
        f"FROM {m.from_} GROUP BY 1 ORDER BY 1"
    ).df()
    con.close()
    for df in (cube, per_day):
        df["date"] = pd.to_datetime(df["date"]).dt.date
    cube = cube.dropna(subset=["date"])
    per_day = per_day.dropna(subset=["date"])
    for d in m.dims:
        cube[d] = cube[d].fillna("missing").astype(str)
    start, end = min(per_day["date"]), max(per_day["date"])
    days = (end - start).days + 1
    all_days = [start + timedelta(days=k) for k in range(days)]
    per_day = per_day.set_index("date").reindex(all_days, fill_value=0)
    parts = pd.concat(
        [
            pd.DataFrame({"date": all_days, "source": s, "rows_loaded": per_day[s].to_numpy()})
            for s in (m.partitions or {"rows": ""})
        ],
        ignore_index=True,
    )
    h = hashlib.sha256()
    for p in files.values():
        h.update(f"{p.name}:{p.stat().st_size}:{p.stat().st_mtime_ns}".encode())
    return Dataset(
        name=m.name,
        start=start,
        days=days,
        as_of=datetime.combine(end + timedelta(days=1), time()),
        cubes={m.cube: cube},
        partitions=parts,
        source_hash=h.hexdigest(),
        notes=m.notes or m.description,
    )


def describe(m: Mapping, raw_root: Path) -> dict[str, Any]:
    d = raw_root / m.name
    present = all(any(d.glob(p)) for p in m.files.values()) if d.exists() else False
    return {"name": m.name, "metrics": m.metrics, "source": m.source_url, "license": m.license,
            "raw_dir": d, "files_present": present}  # fmt: skip
