"""IEEE-CIS Fraud Detection (Kaggle, Vesta) -> daily fraud cube.

Source: https://www.kaggle.com/competitions/ieee-fraud-detection (train_transaction.csv,
train_identity.csv). The files are not redistributed; download them yourself after accepting the
competition rules and place them in data/raw/ieee-cis/.

TransactionDT is a seconds offset from an undisclosed reference time. We anchor day 1 at
2017-12-01, the widely used community assumption. Weekday alignment is therefore assumed too.
Only the date labels depend on it; the same-weekday baseline compares days 7 apart, so the
detection itself does not.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, time, timedelta
from pathlib import Path

import duckdb
import pandas as pd

from kf.datasets.base import Dataset

NAME = "ieee-cis"
CUBE = "cube_ieee_cis_daily"
ANCHOR = date(2017, 11, 30)  # TransactionDT // 86400 == 1  ->  2017-12-01
DIMS = ["product_cd", "card_network", "card_type", "device_type", "email_domain", "amount_band"]
TX_COLS = ["TransactionID", "isFraud", "TransactionDT", "TransactionAmt", "ProductCD", "card4",
           "card6", "P_emaildomain"]  # fmt: skip
ID_COLS = ["TransactionID", "DeviceType"]

# Dimension bucketing. Labels avoid digits so they never collide with the number linter.
_SQL = """
WITH t AS (
  SELECT {tx_cols} FROM read_csv(?, header = true, all_varchar = true)
),
i AS (
  SELECT {id_cols} FROM read_csv(?, header = true, all_varchar = true)
),
j AS (
  SELECT
    DATE '{anchor}' + CAST(floor(CAST(t.TransactionDT AS DOUBLE) / 86400) AS INTEGER) AS date,
    CASE WHEN t.ProductCD IN ('W','C','R','H','S') THEN t.ProductCD ELSE 'unknown' END
      AS product_cd,
    CASE lower(t.card4)
      WHEN 'visa' THEN 'visa' WHEN 'mastercard' THEN 'mastercard'
      WHEN 'american express' THEN 'amex' WHEN 'discover' THEN 'discover'
      ELSE 'missing' END AS card_network,
    CASE WHEN t.card6 IS NULL THEN 'missing'
         WHEN lower(t.card6) IN ('debit', 'credit') THEN lower(t.card6)
         ELSE 'other' END AS card_type,
    CASE WHEN i.TransactionID IS NULL THEN 'no_identity'
         WHEN lower(i.DeviceType) IN ('mobile', 'desktop') THEN lower(i.DeviceType)
         ELSE 'unknown' END AS device_type,
    CASE
      WHEN t.P_emaildomain IS NULL THEN 'missing'
      WHEN t.P_emaildomain = 'gmail.com' THEN 'gmail'
      WHEN t.P_emaildomain LIKE 'yahoo.%' OR t.P_emaildomain = 'ymail.com' THEN 'yahoo'
      WHEN t.P_emaildomain LIKE 'hotmail.%' OR t.P_emaildomain LIKE 'outlook.%'
        OR t.P_emaildomain LIKE 'live.%' OR t.P_emaildomain = 'msn.com' THEN 'microsoft'
      WHEN t.P_emaildomain IN ('icloud.com', 'me.com', 'mac.com') THEN 'apple'
      WHEN t.P_emaildomain IN ('aol.com', 'aim.com') THEN 'aol'
      WHEN t.P_emaildomain = 'anonymous.com' THEN 'anonymous'
      WHEN t.P_emaildomain IN ('comcast.net', 'att.net', 'verizon.net', 'sbcglobal.net',
        'cox.net', 'charter.net', 'bellsouth.net', 'optonline.net', 'earthlink.net',
        'centurylink.net', 'frontier.com', 'frontiernet.net', 'roadrunner.com', 'twc.com',
        'windstream.net', 'cfl.rr.com', 'embarqmail.com') THEN 'isp'
      ELSE 'other' END AS email_domain,
    CASE
      WHEN CAST(t.TransactionAmt AS DOUBLE) < 25 THEN 'micro'
      WHEN CAST(t.TransactionAmt AS DOUBLE) < 50 THEN 'small'
      WHEN CAST(t.TransactionAmt AS DOUBLE) < 100 THEN 'medium'
      WHEN CAST(t.TransactionAmt AS DOUBLE) < 250 THEN 'large'
      ELSE 'xlarge' END AS amount_band,
    CAST(t.isFraud AS INTEGER) AS is_fraud,
    CAST(t.TransactionAmt AS DOUBLE) AS amt,
    (i.TransactionID IS NOT NULL) AS has_identity
  FROM t LEFT JOIN i USING (TransactionID)
)
"""

AMOUNT_BANDS = {"micro": "< 25", "small": "25–50", "medium": "50–100", "large": "100–250",
                "xlarge": "≥ 250"}  # fmt: skip


def _hash(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in paths:
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def find_files(raw_dir: Path) -> tuple[Path, Path]:
    tx, idf = raw_dir / "train_transaction.csv", raw_dir / "train_identity.csv"
    missing = [p.name for p in (tx, idf) if not p.exists()]
    if missing:
        raise FileNotFoundError(
            f"missing {', '.join(missing)} in {raw_dir}. Download them from "
            "https://www.kaggle.com/competitions/ieee-fraud-detection/data "
            "after accepting the competition rules."
        )
    return tx, idf


def ingest(raw_dir: Path) -> Dataset:
    tx, idf = find_files(raw_dir)
    con = duckdb.connect()
    sql = _SQL.format(
        tx_cols=", ".join(f'"{c}"' for c in TX_COLS),
        id_cols=", ".join(f'"{c}"' for c in ID_COLS),
        anchor=ANCHOR.isoformat(),
    )
    params = [str(tx), str(idf)]
    cube = con.execute(
        sql
        + f"""SELECT date, {", ".join(DIMS)}, count(*) AS txns, sum(is_fraud) AS frauds,
                     sum(amt) AS amount, sum(is_fraud * amt) AS fraud_amount
              FROM j GROUP BY ALL ORDER BY ALL""",
        params,
    ).df()
    per_day = con.execute(
        sql
        + """SELECT date, count(*) AS transactions, sum(CAST(has_identity AS INTEGER)) AS identity
             FROM j GROUP BY date ORDER BY date""",
        params,
    ).df()
    con.close()
    for df in (cube, per_day):
        df["date"] = pd.to_datetime(df["date"]).dt.date
    for c in ("txns", "frauds"):
        cube[c] = cube[c].astype("int64")
    start, end = min(per_day["date"]), max(per_day["date"])
    days = (end - start).days + 1
    all_days = [start + timedelta(days=k) for k in range(days)]
    per_day = per_day.set_index("date").reindex(all_days, fill_value=0)
    parts = pd.concat(
        [
            pd.DataFrame({"date": all_days, "source": src, "rows_loaded": per_day[src].to_numpy()})
            for src in ("transactions", "identity")
        ],
        ignore_index=True,
    )
    return Dataset(
        name=NAME,
        start=start,
        days=days,
        as_of=datetime.combine(end + timedelta(days=1), time()),
        cubes={CUBE: cube},
        partitions=parts,
        source_hash=_hash([tx, idf]),
        notes=f"IEEE-CIS train split; dates assume TransactionDT day 1 = {ANCHOR + timedelta(1)}.",
    )
