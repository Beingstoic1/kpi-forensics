"""Synthetic UK/EU neobank (SPEC §4).

Design: every random draw that decides an outcome is a *common random number* fixed before
any injection is applied (per-user uniforms and lags, per-cell binomial draws). Injections
only change probabilities (funnel) or thin counts with their own seeded streams (auth), so the
counterfactual world (same seed, no injection) differs from the injected world only where the
injection acts. That makes ground-truth labels computable by diffing the two worlds.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import brentq

from kf import config

STEPS: tuple[str, ...] = ("kyc_submitted", "kyc_passed", "card_ordered", "card_activated")
FUNNEL_DIMS: tuple[str, ...] = (
    "country",
    "platform",
    "app_version",
    "channel",
    "device_tier",
    "kyc_vendor",
)
AUTH_DIMS: tuple[str, ...] = (
    "country",
    "bin_range",
    "txn_type",
    "mcc_group",
    "three_ds",
    "acquirer_route",
)
DECLINE_CODES: tuple[str, ...] = ("51", "05", "91", "54", "57", "14")
SOURCES: tuple[str, ...] = (
    "signups",
    "kyc_events",
    "client_events",
    "card_status_changes",
    "auth_txns",
)

Filter = dict[str, list[str]]
Arr = np.ndarray[Any, Any]


def _stable_int(key: object) -> int:
    return int.from_bytes(hashlib.sha256(str(key).encode()).digest()[:4], "little")


def stream(seed: int, *key: object) -> np.random.Generator:
    """Independent, reproducible RNG stream for (seed, key...)."""
    return np.random.default_rng(np.random.SeedSequence([seed, *[_stable_int(k) for k in key]]))


# --------------------------------------------------------------------------- modifiers


@dataclass
class LogitShift:
    step: int
    filter: Filter
    start: int
    end: int
    shift: float
    ramp_days: int = 0


@dataclass
class Outage:
    vendor: str
    step: int
    start_h: float
    end_h: float


@dataclass
class ClientDrop:
    filter: Filter
    start: int
    end: int
    magnitude: float


@dataclass
class LateData:
    source: str
    day: int
    completeness: float


@dataclass
class AuthSpike:
    filter: Filter
    start: int
    end: int
    code: str
    magnitude: float
    key: str


@dataclass
class ExtraTraffic:
    filter: Filter
    start: int
    end: int
    magnitude: float
    key: str


@dataclass
class Mods:
    shifts: list[LogitShift] = field(default_factory=list)
    outages: list[Outage] = field(default_factory=list)
    client_drops: list[ClientDrop] = field(default_factory=list)
    late: list[LateData] = field(default_factory=list)
    auth_spikes: list[AuthSpike] = field(default_factory=list)
    extra: list[ExtraTraffic] = field(default_factory=list)
    disabled_calendar_days: set[int] = field(default_factory=set)


# --------------------------------------------------------------------------- helpers


def _sigmoid(x: Arr) -> Arr:
    out: Arr = 1.0 / (1.0 + np.exp(-x))
    return out


def _choice(rng: np.random.Generator, shares: dict[str, float], n: int) -> Arr:
    keys = list(shares)
    p = np.array([shares[k] for k in keys], dtype=float)
    idx = rng.choice(len(keys), size=n, p=p / p.sum())
    return np.array(keys, dtype=object)[idx]


def mask_filter(table: dict[str, Arr] | pd.DataFrame, flt: Filter, n: int) -> Arr:
    m = np.ones(n, dtype=bool)
    for dim, vals in flt.items():
        col = np.asarray(table[dim])
        m &= np.isin(col, [str(v) for v in vals])
    return m


def _rollout_frac(days_since: Arr, rollout: list[list[float]]) -> Arr:
    frac = np.zeros(days_since.shape, dtype=float)
    for d0, f in rollout:
        frac = np.where(days_since >= d0, f, frac)
    return np.where(days_since < 0, 0.0, frac)


@dataclass
class GenParams:
    cfg: dict[str, Any]
    start: date
    days: int
    beta0: Arr
    as_of_h: float
    holidays: dict[str, set[int]]
    paydays: list[int]

    @property
    def as_of(self) -> datetime:
        return datetime.combine(self.start, time()) + timedelta(hours=self.as_of_h)


def _effects_matrix(cfg: dict[str, Any], table: dict[str, Arr]) -> Arr:
    n = len(table["country"])
    eff = np.zeros((n, len(STEPS)))
    for dim, by_val in cfg["funnel"]["effects"].items():
        col = table[dim]
        for val, steps in by_val.items():
            m = col == val
            for step, v in steps.items():
                eff[m, STEPS.index(step)] += float(v)
    return eff


def _p48(cfg: dict[str, Any]) -> float:
    """P(signup->activation lag <= 48h) by deterministic Monte Carlo."""
    rng = np.random.default_rng(0)
    total = np.zeros(400_000)
    for step in STEPS:
        lp = cfg["funnel"]["lags_hours"][step]
        total += np.exp(np.log(lp["median"]) + lp["sigma"] * rng.standard_normal(total.size))
    return float(np.mean(total <= 48.0))


def calibrate_beta0(cfg: dict[str, Any]) -> Arr:
    """Solve intercepts so population-average step rates hit the configured targets."""
    sh = cfg["shares"]
    rows: list[dict[str, Any]] = []
    for c, wc in sh["country"].items():
        for ch, wch in sh["channel"].items():
            for pf, wp in sh["platform"].items():
                tiers = {"n/a": 1.0} if pf == "web" else sh["device_tier"]
                for t, wt in tiers.items():
                    rows.append(
                        {"country": c, "channel": ch, "device_tier": t, "w": wc * wch * wp * wt}
                    )
    tab = {k: np.array([r[k] for r in rows], dtype=object) for k in rows[0]}
    w = np.array([r["w"] for r in rows], dtype=float)
    eff = _effects_matrix(
        cfg,
        {"country": tab["country"], "channel": tab["channel"], "device_tier": tab["device_tier"]},
    )
    targets = dict(cfg["funnel"]["target_rates"])
    rel = float(cfg["funnel"]["client_event_reliability"])
    # card_activated target is the client-visible 48h rate: eventual * P48 * reliability
    targets["card_activated"] = targets["card_activated"] / (_p48(cfg) * rel)
    beta = np.zeros(len(STEPS))
    for k, step in enumerate(STEPS):
        tgt = float(targets[step])

        def f(b: float, k: int = k, tgt: float = tgt) -> float:
            return float(np.sum(w * _sigmoid(b + eff[:, k])) / w.sum() - tgt)

        beta[k] = brentq(f, -10, 15)
    return beta


def gen_params() -> GenParams:
    cfg = config.generator_config()
    start = config.start_date()
    days = config.n_days()
    hol = config.bank_holidays()
    holidays: dict[str, set[int]] = {}
    for _, r in hol.iterrows():
        i = (r["date"] - start).days
        if 0 <= i < days:
            holidays.setdefault(str(r["country"]), set()).add(i)
    pdays = [
        (d - start).days
        for d in config.uk_paydays(start, start + timedelta(days=days))
        if 0 <= (d - start).days < days + 5
    ]
    return GenParams(
        cfg=cfg,
        start=start,
        days=days,
        beta0=calibrate_beta0(cfg),
        as_of_h=days * 24.0,
        holidays=holidays,
        paydays=pdays,
    )


# --------------------------------------------------------------------------- users


def sample_users(
    gp: GenParams,
    rng: np.random.Generator,
    n_per_day: Arr,
    forced: Filter | None = None,
) -> dict[str, Arr]:
    cfg = gp.cfg
    sh = cfg["shares"]
    day = np.repeat(np.arange(len(n_per_day)), n_per_day)
    n = day.size
    t: dict[str, Arr] = {"day": day}
    t["signup_h"] = day * 24.0 + rng.random(n) * 24.0
    t["country"] = _choice(rng, sh["country"], n)
    t["platform"] = _choice(rng, sh["platform"], n)
    t["channel"] = _choice(rng, sh["channel"], n)
    t["device_tier"] = _choice(rng, sh["device_tier"], n)
    t["u_roll"] = rng.random(n)
    t["u"] = rng.random((n, len(STEPS)))
    z = rng.standard_normal((n, len(STEPS)))
    lags = np.zeros((n, len(STEPS)))
    for k, step in enumerate(STEPS):
        lp = cfg["funnel"]["lags_hours"][step]
        lags[:, k] = np.exp(np.log(lp["median"]) + lp["sigma"] * z[:, k])
    t["lag"] = lags
    t["u_client"] = rng.random(n)
    t["u_late"] = rng.random(n)
    if forced:
        for dim, vals in forced.items():
            if dim in ("country", "platform", "channel", "device_tier"):
                t[dim] = np.array(vals, dtype=object)[rng.integers(0, len(vals), n)]
            elif dim == "kyc_vendor":
                cmap = cfg["kyc_vendor_by_country"]
                countries = [c for c, v in cmap.items() if v in vals]
                t["country"] = np.array(countries, dtype=object)[rng.integers(0, len(countries), n)]
    _derive(gp, t, forced)
    return t


def _derive(gp: GenParams, t: dict[str, Arr], forced: Filter | None) -> None:
    cfg = gp.cfg
    n = t["day"].size
    hier = config.dimensions_config()["hierarchies"]["app_version"]["map"]
    if forced and "app_version" in forced:
        vals = [str(v) for v in forced["app_version"]]
        t["app_version"] = np.array(vals, dtype=object)[np.zeros(n, dtype=int)]
        t["platform"] = np.array([hier[v] for v in t["app_version"]], dtype=object)
    else:
        ver = np.full(n, "n/a", dtype=object)
        for pf in ("ios", "android"):
            rel = cfg["releases"][pf]
            m = t["platform"] == pf
            v = np.full(n, rel["initial"], dtype=object)
            for name, d in rel["schedule"]:
                dd = d if isinstance(d, date) else date.fromisoformat(str(d))
                since = t["day"] - (dd - gp.start).days
                hit = t["u_roll"] < _rollout_frac(since, cfg["releases"]["rollout"])
                v = np.where(hit, str(name), v)
            ver = np.where(m, v, ver)
        t["app_version"] = ver
    t["device_tier"] = np.where(t["platform"] == "web", "n/a", t["device_tier"])
    vmap = cfg["kyc_vendor_by_country"]
    t["kyc_vendor"] = np.array([vmap[c] for c in t["country"]], dtype=object)
    t["base_logit"] = gp.beta0[None, :] + _effects_matrix(cfg, t)
    hol = np.zeros(n, dtype=bool)
    for c, days in gp.holidays.items():
        hol |= (t["country"] == c) & np.isin(t["day"], list(days))
    t["holiday"] = hol


@dataclass
class BaseWorld:
    gp: GenParams
    seed: int
    users: dict[str, Arr]
    day_eff: Arr
    auth_day_eff: Arr


def build_base(seed: int) -> BaseWorld:
    gp = gen_params()
    cfg = gp.cfg
    rng = stream(seed, "signups")
    dow = np.array(cfg["signups"]["dow_multipliers"])
    dows = np.array([(gp.start + timedelta(days=i)).weekday() for i in range(gp.days)])
    eps = rng.lognormal(0.0, cfg["signups"]["noise_sigma"], gp.days)
    n_per_day = rng.poisson(cfg["signups"]["base"] * dow[dows] * eps)
    users = sample_users(gp, stream(seed, "users"), n_per_day)
    day_eff = stream(seed, "day_eff").normal(
        0.0, cfg["funnel"]["day_effect_sigma"], (gp.days, len(STEPS))
    )
    auth_day_eff = stream(seed, "auth_day_eff").normal(
        0.0, cfg["auth"]["day_effect_sigma"], gp.days
    )
    return BaseWorld(gp=gp, seed=seed, users=users, day_eff=day_eff, auth_day_eff=auth_day_eff)


def _extra_users(base: BaseWorld, ex: ExtraTraffic) -> dict[str, Arr]:
    gp = base.gp
    total = np.bincount(base.users["day"], minlength=gp.days)
    rng = stream(base.seed, "extra", ex.key)
    lam = np.where(
        (np.arange(gp.days) >= ex.start) & (np.arange(gp.days) <= ex.end),
        total * ex.magnitude,
        0.0,
    )
    n = rng.poisson(lam)
    return sample_users(gp, rng, n, forced=ex.filter)


def _concat(a: dict[str, Arr], b: dict[str, Arr]) -> dict[str, Arr]:
    return {k: np.concatenate([a[k], b[k]]) for k in a}


# --------------------------------------------------------------------------- realization


@dataclass
class World:
    seed: int
    start: date
    days: int
    as_of: datetime
    cube_funnel: pd.DataFrame
    cube_auth: pd.DataFrame
    partitions: pd.DataFrame

    def cube(self, name: str) -> pd.DataFrame:
        return {"cube_funnel_daily": self.cube_funnel, "cube_auth_daily": self.cube_auth}[name]

    def provenance(self) -> dict[str, Any]:
        return {"seed": self.seed}


def realize_funnel(base: BaseWorld, mods: Mods) -> dict[str, Arr]:
    gp = base.gp
    cfg = gp.cfg
    t = base.users
    for ex in mods.extra:
        t = _concat(t, _extra_users(base, ex))
    n = t["day"].size
    d = t["day"]
    logit = t["base_logit"] + base.day_eff[d]
    for s in mods.shifts:
        m = mask_filter(t, s.filter, n) & (d >= s.start) & (d <= s.end)
        f = np.ones(n) if s.ramp_days <= 0 else np.clip((d - s.start + 1) / s.ramp_days, 0, 1)
        logit[m, s.step] += s.shift * f[m]
    conv = t["u"] < _sigmoid(logit)
    lag = t["lag"].copy()
    hol = t["holiday"] & ~np.isin(d, list(mods.disabled_calendar_days))
    lag[hol, 1] += float(cfg["funnel"]["holiday_kyc_extra_lag_hours"])
    reached = np.ones(n, dtype=bool)
    tt = t["signup_h"].copy()
    out: dict[str, Arr] = {k: t[k] for k in ("day", *FUNNEL_DIMS)}
    for k, step in enumerate(STEPS):
        ok = conv[:, k]
        for o in mods.outages:
            if o.step == k:
                ok = ok & ~((t["kyc_vendor"] == o.vendor) & (tt >= o.start_h) & (tt < o.end_h))
        reached = reached & ok
        tt = tt + lag[:, k]
        out[step] = reached & (tt <= gp.as_of_h)
        out[f"{step}_h"] = np.where(out[step], tt, np.nan)  # event time, for raw exports
    out["signup_h"] = t["signup_h"]
    out["act_time_h"] = np.where(out["card_activated"], tt, np.nan)
    server = out["card_activated"] & (tt - t["signup_h"] <= 48.0)
    keep = t["u_client"] < float(cfg["funnel"]["client_event_reliability"])
    for cd in mods.client_drops:
        m = mask_filter(t, cd.filter, n) & (d >= cd.start) & (d <= cd.end)
        keep = keep & ~(
            m & (t["u_client"] >= cfg["funnel"]["client_event_reliability"] * (1 - cd.magnitude))
        )
    for ld in mods.late:
        if ld.source == "client_events":
            keep = keep & ~((d == ld.day) & (t["u_late"] >= ld.completeness))
    out["activated_48h_server"] = server
    out["activated_48h_client"] = server & keep
    out["client_logged"] = keep  # the app SDK delivered this user's activation event
    return out


def _cell_table(cfg: dict[str, Any]) -> pd.DataFrame:
    a = cfg["auth"]["shares"]
    rows = []
    for b, wb in a["bin_range"].items():
        for tx, wt in a["txn_type"].items():
            tds = a["three_ds_online"] if tx == "online" else {"n/a": 1.0}
            for td, wd in tds.items():
                for mc, wm in a["mcc_group"].items():
                    for rt, wr in a["acquirer_route"].items():
                        rows.append(
                            {
                                "bin_range": b,
                                "txn_type": tx,
                                "three_ds": td,
                                "mcc_group": mc,
                                "acquirer_route": rt,
                                "w": wb * wt * wd * wm * wr,
                            }
                        )
    return pd.DataFrame(rows)


def realize_auth(base: BaseWorld, base_funnel: dict[str, Arr], mods: Mods) -> pd.DataFrame:
    """Card authorizations. Volume is driven by the *base* world's activations (so funnel
    injections never perturb auth draws); approvals use per-cell binomials then thinning."""
    gp = base.gp
    cfg = gp.cfg
    ac = cfg["auth"]
    countries = list(cfg["shares"]["country"])
    cells = _cell_table(cfg)
    rng = stream(base.seed, "auth")
    act_day = np.floor(base_funnel["act_time_h"] / 24.0)
    dows = np.array([(gp.start + timedelta(days=i)).weekday() for i in range(gp.days)])
    dowm = np.array(ac["dow_multipliers"])[dows]
    pay: set[int] = set()
    for pday in gp.paydays:
        pay.update({pday, pday + 1})
    frames = []
    for c in countries:
        act = base_funnel["country"] == c
        acts = np.bincount(act_day[act & ~np.isnan(act_day)].astype(int), minlength=gp.days + 3)[
            : gp.days
        ]
        active = ac["existing_active_users"] * cfg["shares"]["country"][c] + np.concatenate(
            [[0], np.cumsum(acts)[:-1]]
        )
        mult = dowm.copy()
        if c == "UK":
            mult = mult * np.array(
                [ac["payday_multiplier"] if i in pay else 1.0 for i in range(gp.days)]
            )
        tot = rng.poisson(active * ac["txn_rate_per_user"] * mult)
        counts = rng.multinomial(tot, cells["w"].to_numpy() / cells["w"].sum())
        df = pd.DataFrame(
            {
                "day": np.repeat(np.arange(gp.days), len(cells)),
                "country": c,
                "attempts": counts.ravel(),
            }
        )
        for col in ("bin_range", "txn_type", "three_ds", "mcc_group", "acquirer_route"):
            df[col] = np.tile(cells[col].to_numpy(), gp.days)
        frames.append(df)
    a = pd.concat(frames, ignore_index=True)
    p = (
        ac["base_approval"]
        + a["bin_range"].map(ac["bin_effect_pp"]).astype(float)
        + a["txn_type"].map(ac["txn_type_effect_pp"]).astype(float)
    ).to_numpy()
    lp = np.log(p / (1 - p)) + base.auth_day_eff[a["day"].to_numpy()]
    p = _sigmoid(lp)
    att = a["attempts"].to_numpy()
    appr = rng.binomial(att, p)
    mix = np.array([ac["decline_mix"][k] for k in DECLINE_CODES], dtype=float)
    dec = rng.multinomial(att - appr, mix / mix.sum())
    codes = {k: dec[:, i].copy() for i, k in enumerate(DECLINE_CODES)}
    day = a["day"].to_numpy()
    # pre-payday rise in code 51 (one stream per day keeps counterfactuals exact)
    for pd_i in gp.paydays:
        for j in range(1, int(ac["pre_payday_days"]) + 1):
            di = pd_i - j
            if not (0 <= di < gp.days) or di in mods.disabled_calendar_days:
                continue
            extra = (
                ac["pre_payday_max_extra_51"]
                * (ac["pre_payday_days"] + 1 - j)
                / ac["pre_payday_days"]
            )
            m = day == di
            moved = stream(base.seed, "prepayday", di).binomial(
                appr[m], np.minimum(extra / p[m], 1)
            )
            appr[m] -= moved
            codes["51"][m] += moved
    for sp in mods.auth_spikes:
        m = mask_filter(a, sp.filter, len(a)) & (day >= sp.start) & (day <= sp.end)
        moved = stream(base.seed, "spike", sp.key).binomial(appr[m], sp.magnitude)
        appr[m] -= moved
        codes[sp.code][m] += moved
    for ld in mods.late:
        if ld.source == "auth_txns":
            m = day == ld.day
            r = stream(base.seed, "late_auth", ld.day)
            appr[m] = r.binomial(appr[m], ld.completeness)
            for k in DECLINE_CODES:
                codes[k][m] = r.binomial(codes[k][m], ld.completeness)
    a["approvals"] = appr
    for k in DECLINE_CODES:
        a[f"declines_{k}"] = codes[k]
    a["attempts"] = appr + sum(codes[k] for k in DECLINE_CODES)
    return a


def _partitions(
    base: BaseWorld, fun: dict[str, Arr], auth: pd.DataFrame, mods: Mods
) -> pd.DataFrame:
    gp = base.gp
    pc = gp.cfg["partitions"]
    rng = stream(base.seed, "partitions")
    base_users = np.bincount(base.users["day"], minlength=gp.days)
    active_users = gp.cfg["auth"]["existing_active_users"] + np.concatenate(
        [[0], np.cumsum(base_users)[:-1]]
    )
    day = fun["day"]

    def by_day(x: Arr) -> Arr:
        out: Arr = np.bincount(day, weights=x.astype(float), minlength=gp.days)
        return out

    funnel_client = sum(by_day(fun[s]) for s in STEPS[:3]) + by_day(fun["activated_48h_client"])
    rows = {
        "signups": np.bincount(day, minlength=gp.days).astype(float),
        "kyc_events": rng.poisson(active_users * 0.05)
        + by_day(fun["kyc_submitted"])
        + by_day(fun["kyc_passed"]),
        "client_events": rng.poisson(active_users * pc["client_events_per_active_user"])
        + funnel_client,
        "card_status_changes": rng.poisson(active_users * pc["card_status_changes_per_active_card"])
        + by_day(fun["activated_48h_server"]),
        "auth_txns": auth.groupby("day")["attempts"].sum().reindex(range(gp.days)).to_numpy(),
    }
    recs = []
    late = {(ld.source, ld.day): ld.completeness for ld in mods.late}
    for src in SOURCES:
        vals = rows[src]
        for i in range(gp.days):
            c = late.get((src, i), 1.0)
            d0 = datetime.combine(gp.start + timedelta(days=i + 1), time(2, 0))
            recs.append(
                {
                    "date": gp.start + timedelta(days=i),
                    "source": src,
                    "rows_loaded": round(float(vals[i]) * c),
                    "loaded_at": d0 + (timedelta(days=1, hours=7) if c < 1.0 else timedelta()),
                }
            )
    return pd.DataFrame(recs)


def build_cubes(
    gp: GenParams, fun: dict[str, Arr], auth: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    users = pd.DataFrame({k: fun[k] for k in ("day", *FUNNEL_DIMS)})
    for col in (*STEPS[:3], "activated_48h_client", "activated_48h_server"):
        users[col] = fun[col].astype(np.int64)
    users["date"] = pd.to_datetime(gp.start) + pd.to_timedelta(users["day"], unit="D")
    auth = auth.copy()
    auth["date"] = pd.to_datetime(gp.start) + pd.to_timedelta(auth["day"], unit="D")
    con = duckdb.connect()
    con.register("users", users)
    con.register("auth", auth)
    dims = ", ".join(FUNNEL_DIMS)
    funnel = con.execute(
        f"""
        SELECT CAST(date AS DATE) AS date, {dims},
               COUNT(*)::BIGINT AS signups,
               SUM(kyc_submitted)::BIGINT AS kyc_submitted,
               SUM(kyc_passed)::BIGINT AS kyc_passed,
               SUM(card_ordered)::BIGINT AS card_ordered,
               SUM(activated_48h_client)::BIGINT AS activated_48h_client,
               SUM(activated_48h_server)::BIGINT AS activated_48h_server
        FROM users GROUP BY ALL ORDER BY ALL
        """
    ).df()
    adims = ", ".join(AUTH_DIMS)
    decl = ", ".join(f"SUM(declines_{k})::BIGINT AS declines_{k}" for k in DECLINE_CODES)
    cube_auth = con.execute(
        f"""
        SELECT CAST(date AS DATE) AS date, {adims},
               SUM(attempts)::BIGINT AS attempts, SUM(approvals)::BIGINT AS approvals, {decl}
        FROM auth GROUP BY ALL HAVING SUM(attempts) > 0 ORDER BY ALL
        """
    ).df()
    con.close()
    for df in (funnel, cube_auth):
        df["date"] = pd.to_datetime(df["date"]).dt.date
    return funnel, cube_auth


def realize(base: BaseWorld, mods: Mods | None = None) -> World:
    mods = mods or Mods()
    base_fun = realize_funnel(base, Mods())
    fun = realize_funnel(base, mods)
    auth = realize_auth(base, base_fun, mods)
    cf, ca = build_cubes(base.gp, fun, auth)
    parts = _partitions(base, fun, auth, mods)
    return World(
        seed=base.seed,
        start=base.gp.start,
        days=base.gp.days,
        as_of=base.gp.as_of,
        cube_funnel=cf,
        cube_auth=ca,
        partitions=parts,
    )


def generate(seed: int) -> World:
    return realize(build_base(seed))
