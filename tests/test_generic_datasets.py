"""Config-driven adapter on small files in the PaySim and Sparkov schemas (no real data)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from kf.datasets import generic
from kf.datasets.run import investigate, scan

DAYS, PER_DAY, SPIKE = 60, 1500, 50


def _paysim(d: Path) -> pd.DataFrame:
    rng = np.random.default_rng(3)
    n = DAYS * PER_DAY
    day = np.repeat(np.arange(DAYS), PER_DAY)
    typ = rng.choice(["PAYMENT", "TRANSFER", "CASH_OUT", "CASH_IN", "DEBIT"], n)
    p = np.full(n, 0.02)
    p[(day == SPIKE) & (typ == "TRANSFER")] = 0.25
    df = pd.DataFrame(
        {
            "step": day * 24 + rng.integers(1, 25, n),
            "type": typ,
            "amount": np.round(rng.lognormal(9, 1.5, n), 2),
            "nameOrig": "C1",
            "nameDest": np.where(rng.random(n) < 0.4, "M42", "C7"),
            "isFraud": (rng.random(n) < p).astype(int),
            "isFlaggedFraud": 0,
        }
    )
    df.to_csv(d / "PS_20174392719_1491204439457_log.csv", index=False)
    return df


def _sparkov(d: Path) -> pd.DataFrame:
    rng = np.random.default_rng(4)
    n = DAYS * PER_DAY
    day = np.repeat(np.arange(DAYS), PER_DAY)
    cat = rng.choice(["grocery_pos", "shopping_net", "gas_transport", "misc_net"], n)
    p = np.full(n, 0.02)
    p[(day == SPIKE) & (cat == "shopping_net")] = 0.25
    ts = [datetime(2019, 1, 1) + timedelta(days=int(k), seconds=int(s))
          for k, s in zip(day, rng.integers(0, 86400, n), strict=True)]  # fmt: skip
    df = pd.DataFrame(
        {
            "trans_date_trans_time": [t.strftime("%Y-%m-%d %H:%M:%S") for t in ts],
            "category": cat,
            "amt": np.round(rng.lognormal(4, 1, n), 2),
            "gender": rng.choice(["F", "M"], n),
            "state": rng.choice(["NY", "CA", "TX", "OH"], n),
            "is_fraud": (rng.random(n) < p).astype(int),
        }
    )
    df.to_csv(d / "fraudTrain.csv", index=False)
    return df


@pytest.mark.parametrize(
    ("name", "writer", "start", "seg"),
    [
        ("paysim", _paysim, date(2026, 1, 1), {"txn_type": "transfer"}),
        ("sparkov-cc", _sparkov, date(2019, 1, 1), {"category": "shopping_net"}),
    ],
)
def test_mapping_end_to_end(name, writer, start, seg, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    m = generic.available()[name]
    src = writer(tmp_path)
    ds = generic.ingest_mapping(m, tmp_path)
    cube = ds.cube(m.cube)
    assert int(cube["txns"].sum()) == len(src)
    assert ds.start == start and ds.days == DAYS
    for d in m.dims:
        assert not any(ch.isdigit() for v in cube[d].unique() for ch in str(v)), d
    spike = start + timedelta(days=SPIKE)
    assert spike in {a.date for a in scan(ds, m.metrics[0]) if a.kind == "z"}
    rec = investigate(ds, m.metrics[0], spike)
    assert rec.verdict["class"] == "RATE_CHANGE_LOCALIZED"
    assert rec.verdict["root_segments"][0]["segment_filter"] == seg
    assert rec.scores["lint_violations"] == 0 and rec.scores["fidelity_ok"]


def test_missing_files_names_the_source(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match=r"kaggle\.com/datasets/ealaxi/paysim1"):
        generic.ingest_mapping(generic.available()["paysim"], tmp_path)
