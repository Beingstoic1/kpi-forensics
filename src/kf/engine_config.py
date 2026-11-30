"""Engine thresholds (config/engine.yaml)."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from kf import config


@lru_cache(maxsize=1)
def cfg() -> dict[str, Any]:
    out: dict[str, Any] = config.load_yaml(config.CONFIG_DIR / "engine.yaml")
    return out
