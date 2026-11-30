"""`fintech-demo`: a complete synthetic warehouse export, and the SQL that turns it into cubes.

`export()` realizes one 90-day world containing several incidents at once (a "season", see
scenarios/season/) and writes it as the raw tables a fintech data team would actually have:

    users.parquet            one row per signup with its attributes
    server_events.parquet    backend funnel events (source of truth)
    client_events.parquet    app-SDK activation events (what the dashboard counts)
    auth_transactions.parquet one row per card authorisation attempt
    pipeline_loads.parquet   rows loaded per source partition per day
    context/*.csv            deploys, experiments, campaigns, vendor incidents, holidays,
                             plus the season's incident-specific notes
    answer_key.yaml          what was planted (used only for scoring `kf demo`)

`ingest()` reads only those raw tables (never the generator) and rebuilds the daily cubes with
DuckDB, so the engine runs on files exactly as it would on a real warehouse extract.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import yaml

from kf import config
from kf.agent import context as ctx
from kf.datasets.base import Dataset
from kf.generator import world as W
from kf.inject.injector import flatten, injected_mods
from kf.inject.schema import Scenario, load_scenario

NAME = "fintech-demo"
SEASON = config.SCENARIO_DIR / "season" / "fintech_q1_2026.yaml"
RAW_DIR = config.ROOT / "data" / "raw" / NAME
STEP_EVENTS = W.STEPS  # kyc_submitted, kyc_passed, card_ordered, card_activated


# ----------------------------------------------------------------------------- season
def load_season(path: Path = SEASON) -> tuple[dict[str, Any], list[Scenario], list[Scenario]]:
    s = yaml.safe_load(path.read_text())
    dev = config.SCENARIO_DIR / "dev"
    planted = [load_scenario(dev / f"{i}.yaml") for i in s["planted"]]
    natural = [load_scenario(dev / f"{i}.yaml") for i in s.get("natural", [])]
    return s, planted, natural


def season_mods(planted: list[Scenario]) -> W.Mods:
    """All planted injections at once; each keeps its own RNG key, as in the dev eval."""
    mods = W.Mods()
    for sc in planted:
        one = injected_mods(flatten(sc.injections), sc.id)
        for f in ("shifts", "outages", "client_drops", "late", "auth_spikes", "extra"):
            getattr(mods, f).extend(getattr(one, f))
    return mods


# ----------------------------------------------------------------------------- export
def _ts(start: date, hours: np.ndarray) -> pd.DatetimeIndex:
    base = pd.Timestamp(start)
    return base + pd.to_timedelta(np.round(hours * 3_600_000_000).astype("int64"), unit="us")


def raw_tables(base: W.BaseWorld, mods: W.Mods) -> dict[str, pd.DataFrame]:
    gp = base.gp
    base_fun = W.realize_funnel(base, W.Mods())
    fun = W.realize_funnel(base, mods)
    auth = W.realize_auth(base, base_fun, mods)
    parts = W._partitions(base, fun, auth, mods)

    n = fun["day"].size
    uid = np.arange(1, n + 1)
    users = pd.DataFrame({"user_id": uid, "signup_ts": _ts(gp.start, fun["signup_h"])})
    for d in W.FUNNEL_DIMS:
        users[d] = fun[d].astype(str)

    ev = []
    for step in STEP_EVENTS:
        m = fun[step]
        ev.append(
            pd.DataFrame(
                {"user_id": uid[m], "event": step, "event_ts": _ts(gp.start, fun[f"{step}_h"][m])}
            )
        )
    server = pd.concat(ev, ignore_index=True).sort_values(["event_ts", "user_id"])
    cm = fun["card_activated"] & fun["client_logged"]
    client = pd.DataFrame(
        {
            "user_id": uid[cm],
            "event": "card_activated",
            "event_ts": _ts(gp.start, fun["card_activated_h"][cm]),
        }
    ).sort_values(["event_ts", "user_id"])

    # one row per authorisation attempt; outcome = approved or a decline code
    outcomes = ["approved", *W.DECLINE_CODES]
    counts = np.stack(
        [
            auth["approvals"].to_numpy(),
            *[auth[f"declines_{k}"].to_numpy() for k in W.DECLINE_CODES],
        ],
        axis=1,
    ).astype(np.int64)
    rep_cell = np.repeat(np.arange(len(auth)), counts.sum(axis=1))
    rep_out = np.concatenate([np.repeat(np.arange(len(outcomes)), row) for row in counts])
    rng = W.stream(base.seed, "raw_export", "auth_ts")
    day = auth["day"].to_numpy()[rep_cell]
    tx = pd.DataFrame(
        {
            "txn_id": np.arange(1, rep_cell.size + 1),
            "txn_ts": _ts(gp.start, day * 24.0 + rng.random(rep_cell.size) * 24.0),
        }
    )
    for d in W.AUTH_DIMS:
        tx[d] = auth[d].astype(str).to_numpy()[rep_cell]
    out = np.array(outcomes, dtype=object)[rep_out]
    approved = out == "approved"
    tx["approved"] = approved
    tx["decline_code"] = pd.Series(np.where(approved, None, out), dtype=object)
    tx = tx.sort_values(["txn_ts", "txn_id"]).reset_index(drop=True)
    tx["txn_id"] = np.arange(1, len(tx) + 1)

    loads = parts[["date", "source", "rows_loaded", "loaded_at"]].copy()
    return {
        "users": users,
        "server_events": server.reset_index(drop=True),
        "client_events": client.reset_index(drop=True),
        "auth_transactions": tx,
        "pipeline_loads": loads,
    }


def _context_rows(scs: list[Scenario]) -> list[dict[str, Any]]:
    rows = []
    for sc in scs:
        for n, e in enumerate(sc.context_events or [], start=1):
            rows.append({"id": f"{sc.id[:3]}-CTX-{n:02d}", **{k: str(v) for k, v in e.items()}})
    return rows


def answer_key(planted: list[Scenario], natural: list[Scenario]) -> list[dict[str, Any]]:
    out = []
    for origin, group in (("planted", planted), ("natural", natural)):
        for sc in group:
            days = {sc.incident_date}
            for inj in flatten(sc.injections):
                if inj.window:
                    s0, e0 = inj.window.start, inj.window.end
                    s0 = s0.date() if isinstance(s0, datetime) else s0
                    e0 = e0.date() if isinstance(e0, datetime) else e0
                    days |= {s0 + timedelta(k) for k in range((e0 - s0).days + 1)}
            out.append(
                {
                    "id": sc.id,
                    "origin": origin,
                    "metric": sc.metric,
                    "incident_date": sc.incident_date.isoformat(),
                    "affected_days": sorted(d.isoformat() for d in days),
                    "expected": sc.expected.model_dump(by_alias=True, exclude_none=True),
                    "template": sc.template,
                }
            )
    return out


def export(out_dir: Path = RAW_DIR, season: Path = SEASON, csv: bool = False) -> Path:
    s, planted, natural = load_season(season)
    base = W.build_base(int(s["seed"]))
    tables = raw_tables(base, season_mods(planted))
    if out_dir.exists():
        shutil.rmtree(out_dir)
    (out_dir / "context").mkdir(parents=True)
    for name, df in tables.items():
        df.to_parquet(out_dir / f"{name}.parquet", index=False)
        if csv:
            df.to_csv(out_dir / f"{name}.csv", index=False)
    for p in sorted(config.CONTEXT_DIR.glob("*.csv")):
        shutil.copy(p, out_dir / "context" / p.name)
    pd.DataFrame(_context_rows(planted + natural)).to_csv(
        out_dir / "context" / "incident_notes.csv", index=False
    )
    (out_dir / "answer_key.yaml").write_text(
        yaml.safe_dump(
            {"season": s["id"], "incidents": answer_key(planted, natural)}, sort_keys=False
        )
    )
    meta = {
        "name": NAME,
        "season": s["id"],
        "seed": int(s["seed"]),
        "window_start": base.gp.start.isoformat(),
        "days": base.gp.days,
        "as_of": base.gp.as_of.isoformat(),
        "rows": {k: len(v) for k, v in tables.items()},
    }
    (out_dir / "export_meta.json").write_text(json.dumps(meta, indent=2))
    return out_dir


# ----------------------------------------------------------------------------- ingest
_FUNNEL_SQL = """
WITH s AS (
  SELECT user_id,
         bool_or(event = 'kyc_submitted') AS kyc_submitted,
         bool_or(event = 'kyc_passed')    AS kyc_passed,
         bool_or(event = 'card_ordered')  AS card_ordered,
         min(CASE WHEN event = 'card_activated' THEN event_ts END) AS activated_ts
  FROM read_parquet(?) GROUP BY user_id
),
c AS (SELECT user_id, min(event_ts) AS client_ts FROM read_parquet(?)
      WHERE event = 'card_activated' GROUP BY user_id)
SELECT CAST(u.signup_ts AS DATE) AS date, {dims},
       count(*)::BIGINT AS signups,
       sum(coalesce(s.kyc_submitted, false)::INT)::BIGINT AS kyc_submitted,
       sum(coalesce(s.kyc_passed, false)::INT)::BIGINT AS kyc_passed,
       sum(coalesce(s.card_ordered, false)::INT)::BIGINT AS card_ordered,
       sum((c.client_ts IS NOT NULL AND s.activated_ts IS NOT NULL
            AND epoch_us(s.activated_ts) - epoch_us(u.signup_ts) <= 172800000000::BIGINT)::INT
          )::BIGINT AS activated_48h_client,
       sum((s.activated_ts IS NOT NULL
            AND epoch_us(s.activated_ts) - epoch_us(u.signup_ts) <= 172800000000::BIGINT)::INT
          )::BIGINT AS activated_48h_server
FROM read_parquet(?) u LEFT JOIN s USING (user_id) LEFT JOIN c USING (user_id)
GROUP BY ALL ORDER BY ALL
"""

_AUTH_SQL = """
SELECT CAST(txn_ts AS DATE) AS date, {dims},
       count(*)::BIGINT AS attempts,
       sum(approved::INT)::BIGINT AS approvals,
       {declines}
FROM read_parquet(?) GROUP BY ALL HAVING count(*) > 0 ORDER BY ALL
"""


def ingest(raw_dir: Path = RAW_DIR) -> Dataset:
    need = ["users", "server_events", "client_events", "auth_transactions", "pipeline_loads"]
    missing = [n for n in need if not (raw_dir / f"{n}.parquet").exists()]
    if missing:
        raise FileNotFoundError(
            f"missing {', '.join(missing)} in {raw_dir}; run `kf demo-data` to generate them"
        )
    meta = json.loads((raw_dir / "export_meta.json").read_text())
    p = {n: str(raw_dir / f"{n}.parquet") for n in need}
    con = duckdb.connect()
    funnel = con.execute(
        _FUNNEL_SQL.format(dims=", ".join(f"u.{d}" for d in W.FUNNEL_DIMS)),
        [p["server_events"], p["client_events"], p["users"]],
    ).df()
    decl = ", ".join(
        f"sum((decline_code = '{k}')::INT)::BIGINT AS declines_{k}" for k in W.DECLINE_CODES
    )
    auth = con.execute(
        _AUTH_SQL.format(dims=", ".join(W.AUTH_DIMS), declines=decl), [p["auth_transactions"]]
    ).df()
    loads = con.execute(
        "SELECT * FROM read_parquet(?) ORDER BY source, date", [p["pipeline_loads"]]
    ).df()
    con.close()
    for df in (funnel, auth, loads):
        df["date"] = pd.to_datetime(df["date"]).dt.date
    ctx_dir = raw_dir / "context"
    notes = (
        [
            {str(k): v for k, v in r.items()}
            for r in pd.read_csv(ctx_dir / "incident_notes.csv", dtype=str)
            .fillna("")
            .to_dict("records")
        ]
        if (ctx_dir / "incident_notes.csv").exists()
        else []
    )
    events = sorted([*ctx.corpus(ctx_dir), *ctx.scenario_events(NAME, notes)], key=lambda e: e.ts)
    context = [e.model_dump() for e in events]
    hashes = "".join(
        hashlib.sha256((raw_dir / f"{n}.parquet").read_bytes()).hexdigest() for n in need
    )
    return Dataset(
        name=NAME,
        start=date.fromisoformat(meta["window_start"]),
        days=int(meta["days"]),
        as_of=datetime.fromisoformat(meta["as_of"]),
        cubes={"cube_funnel_daily": funnel, "cube_auth_daily": auth},
        partitions=loads,
        source_hash=hashlib.sha256(hashes.encode()).hexdigest(),
        notes=f"synthetic warehouse export, season {meta['season']}, seed {meta['seed']}",
        context=context,
    )
