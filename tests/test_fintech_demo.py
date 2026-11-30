"""fintech-demo: raw warehouse export -> SQL ingest reproduces the generator's cubes exactly,
and the scan-first demo finds and classifies the planted incidents."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from kf.datasets import demo as dm
from kf.datasets import fintech_demo as fd
from kf.generator import world as W

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def raw(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return fd.export(tmp_path_factory.mktemp("raw") / "fintech-demo")


def _same(a: pd.DataFrame, b: pd.DataFrame, keys: list[str]) -> None:
    assert len(a) == len(b)
    m = a.merge(b, on=keys, suffixes=("_a", "_b"), validate="one_to_one")
    assert len(m) == len(a)
    for c in a.columns:
        if c not in keys:
            assert (m[f"{c}_a"] == m[f"{c}_b"]).all(), c


def test_ingest_reproduces_generator_cubes(raw: Path) -> None:
    s, planted, _ = fd.load_season()
    w = W.realize(W.build_base(int(s["seed"])), fd.season_mods(planted))
    ds = fd.ingest(raw)
    _same(w.cube_funnel, ds.cube("cube_funnel_daily"), ["date", *W.FUNNEL_DIMS])
    _same(w.cube_auth, ds.cube("cube_auth_daily"), ["date", *W.AUTH_DIMS])
    _same(
        w.partitions[["date", "source", "rows_loaded"]],
        ds.partitions[["date", "source", "rows_loaded"]],
        ["date", "source"],
    )
    assert any(e["event_id"].startswith("S04-CTX") for e in ds.context)


def test_demo_finds_planted_incidents(raw: Path) -> None:
    ds = fd.ingest(raw)
    rep, records = dm.run_demo(
        ds, ["activation_rate_48h", "card_auth_rate"], raw / "answer_key.yaml"
    )
    planted = [i for i in rep["incidents"] if i["origin"] == "planted"]
    assert planted and all(i["detected"] for i in planted)
    assert all(i["class_correct"] for i in planted), [
        (i["id"], i["predicted"]) for i in planted if not i["class_correct"]
    ]
    assert rep["summary"]["linter_violations"] == 0
    assert rep["summary"]["memo_fidelity"]
    assert all(r.truth["dataset"] == "fintech-demo" for r in records)
