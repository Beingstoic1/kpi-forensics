"""IEEE-CIS adapter on a small synthetic file in the Kaggle schema (no real data in tests)."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from kf.datasets import base, ieee_cis
from kf.datasets.run import first_scannable_day, investigate, scan

DAYS, PER_DAY, SPIKE_DAY = 70, 2000, 60


def _write_fixture(d: Path) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    n = DAYS * PER_DAY
    day = np.repeat(np.arange(1, DAYS + 1), PER_DAY)
    prod = rng.choice(list("WCRHS"), n, p=[0.6, 0.15, 0.1, 0.1, 0.05])
    p_fraud = np.full(n, 0.03)
    p_fraud[(day == SPIKE_DAY) & (prod == "C")] = 0.30  # planted incident
    tx = pd.DataFrame(
        {
            "TransactionID": np.arange(n) + 2_987_000,
            "isFraud": (rng.random(n) < p_fraud).astype(int),
            "TransactionDT": day * 86400 + rng.integers(0, 86400, n),
            "TransactionAmt": np.round(rng.lognormal(4, 1, n), 2),
            "ProductCD": prod,
            "card1": rng.integers(1000, 18000, n),
            "card4": rng.choice(["visa", "mastercard", "american express", None], n),
            "card6": rng.choice(["debit", "credit", "charge card", None], n),
            "P_emaildomain": rng.choice(["gmail.com", "yahoo.com", "hotmail.com", None], n),
            "V1": rng.random(n),
        }
    )
    tx.to_csv(d / "train_transaction.csv", index=False)
    ident = tx.sample(frac=0.25, random_state=1)[["TransactionID"]].copy()
    ident["id_01"] = 0.0
    ident["DeviceType"] = rng.choice(["mobile", "desktop", None], len(ident))
    ident.to_csv(d / "train_identity.csv", index=False)
    return tx


@pytest.fixture(scope="module")
def ingested(tmp_path_factory: pytest.TempPathFactory) -> tuple[base.Dataset, pd.DataFrame]:
    raw = tmp_path_factory.mktemp("raw")
    tx = _write_fixture(raw)
    ds = ieee_cis.ingest(raw)
    out = tmp_path_factory.mktemp("cubes")
    ds.save(out)
    return base.load(ieee_cis.NAME, out), tx


def test_missing_files_message(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="accepting the competition rules"):
        ieee_cis.ingest(tmp_path)


def test_cube_totals_and_dims(ingested: tuple[base.Dataset, pd.DataFrame]) -> None:
    ds, tx = ingested
    cube = ds.cube(ieee_cis.CUBE)
    assert int(cube["txns"].sum()) == len(tx)
    assert int(cube["frauds"].sum()) == int(tx["isFraud"].sum())
    assert ds.start == date(2017, 12, 1) and ds.days == DAYS
    assert set(cube["card_network"]) == {"visa", "mastercard", "amex", "missing"}
    assert set(cube["card_type"]) == {"debit", "credit", "other", "missing"}
    assert set(cube["email_domain"]) == {"gmail", "yahoo", "microsoft", "missing"}
    assert "no_identity" in set(cube["device_type"])
    assert not any(ch.isdigit() for dim in ieee_cis.DIMS for v in cube[dim].unique() for ch in v)
    parts = ds.partitions
    assert len(parts) == 2 * DAYS
    ident = parts[parts["source"] == "identity"]["rows_loaded"].sum()
    assert ident == round(0.25 * len(tx))


def test_scan_finds_planted_day(ingested: tuple[base.Dataset, pd.DataFrame]) -> None:
    ds, _ = ingested
    spike = ds.start + timedelta(days=SPIKE_DAY - 1)
    alerts = scan(ds, "fraud_rate")
    by_day = {a.date: a for a in alerts}
    assert by_day[spike].kind == "z" and by_day[spike].delta_rel > 0
    # nothing before the residual window is full
    assert min(a.date for a in alerts) >= first_scannable_day(ds)
    # the spike keeps CUSUM above h afterwards; those days are not new alerts
    after = [a for a in alerts if a.date > spike]
    assert after and all(a.kind in ("z", "cusum_ongoing") for a in after)


def test_investigate_localizes_product(ingested: tuple[base.Dataset, pd.DataFrame]) -> None:
    ds, _ = ingested
    rec = investigate(ds, "fraud_rate", ds.start + timedelta(days=SPIKE_DAY - 1))
    assert rec.verdict["class"] == "RATE_CHANGE_LOCALIZED"
    assert rec.verdict["root_segments"][0]["segment_filter"] == {"product_cd": "C"}
    assert rec.verdict["action_keyword"] == "tighten_fraud_rules"
    assert rec.scores["lint_violations"] == 0 and rec.scores["fidelity_ok"]
    assert rec.evidence[0]["inputs"]["dataset"] == "ieee-cis"
