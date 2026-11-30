"""Persist and hash cubes (Parquet). Cubes hold additive counts only (SPEC §4.6)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

from kf import config
from kf.generator.world import World

TABLES = ("cube_funnel_daily", "cube_auth_daily", "partitions")


def tables(world: World) -> dict[str, pd.DataFrame]:
    return {
        "cube_funnel_daily": world.cube_funnel,
        "cube_auth_daily": world.cube_auth,
        "partitions": world.partitions,
    }


def frame_hash(df: pd.DataFrame) -> str:
    h = hashlib.sha256()
    h.update(",".join(map(str, df.columns)).encode())
    h.update(pd.util.hash_pandas_object(df.astype(str), index=False).to_numpy().tobytes())
    return h.hexdigest()


def world_hashes(world: World) -> dict[str, str]:
    return {name: frame_hash(df) for name, df in tables(world).items()}


def save(world: World, out_dir: Path | None = None) -> dict[str, Path]:
    out_dir = out_dir or config.CUBES_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, df in tables(world).items():
        p = out_dir / f"{name}.parquet"
        df.to_parquet(p, index=False)
        paths[name] = p
    return paths
