from __future__ import annotations

import pytest

from kf.generator import world as W


@pytest.fixture(scope="session")
def base() -> W.BaseWorld:
    return W.build_base(42)


@pytest.fixture(scope="session")
def world(base: W.BaseWorld) -> W.World:
    return W.realize(base)
