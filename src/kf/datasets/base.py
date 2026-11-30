"""What the engine needs from a data source, and a container for external datasets."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Protocol

import pandas as pd


class DataSource(Protocol):
    """Implemented by the synthetic World and by external Datasets."""

    start: date
    days: int
    as_of: datetime
    partitions: pd.DataFrame

    def cube(self, name: str) -> pd.DataFrame: ...

    def provenance(self) -> dict[str, Any]: ...


@dataclass
class Dataset:
    name: str
    start: date
    days: int
    as_of: datetime
    cubes: dict[str, pd.DataFrame]
    partitions: pd.DataFrame
    source_hash: str
    notes: str = ""
    context: list[dict[str, Any]] = field(default_factory=list)  # incident notes, deploys…

    def cube(self, name: str) -> pd.DataFrame:
        if name not in self.cubes:
            raise KeyError(f"dataset {self.name!r} has no cube {name!r}; has {sorted(self.cubes)}")
        return self.cubes[name]

    def provenance(self) -> dict[str, Any]:
        return {"dataset": self.name, "source_sha": self.source_hash[:16]}

    # ---------------------------------------------------------------- persistence
    def save(self, out_dir: Path) -> Path:
        d = out_dir / self.name
        d.mkdir(parents=True, exist_ok=True)
        for k, df in self.cubes.items():
            df.to_parquet(d / f"{k}.parquet", index=False)
        self.partitions.to_parquet(d / "partitions.parquet", index=False)
        meta = {
            "name": self.name,
            "start": self.start.isoformat(),
            "days": self.days,
            "as_of": self.as_of.isoformat(),
            "cubes": sorted(self.cubes),
            "source_hash": self.source_hash,
            "notes": self.notes,
            "context": self.context,
        }
        (d / "meta.json").write_text(json.dumps(meta, indent=2))
        return d


def load(name: str, root: Path) -> Dataset:
    d = root / name
    if not (d / "meta.json").exists():
        raise FileNotFoundError(f"no ingested dataset at {d}; run `kf ingest {name}` first")
    meta = json.loads((d / "meta.json").read_text())
    cubes = {}
    for k in meta["cubes"]:
        df = pd.read_parquet(d / f"{k}.parquet")
        df["date"] = pd.to_datetime(df["date"]).dt.date
        cubes[k] = df
    parts = pd.read_parquet(d / "partitions.parquet")
    parts["date"] = pd.to_datetime(parts["date"]).dt.date
    return Dataset(
        name=meta["name"],
        start=date.fromisoformat(meta["start"]),
        days=int(meta["days"]),
        as_of=datetime.fromisoformat(meta["as_of"]),
        cubes=cubes,
        partitions=parts,
        source_hash=meta["source_hash"],
        notes=meta.get("notes", ""),
        context=meta.get("context", []),
    )
