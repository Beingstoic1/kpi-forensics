"""Scenario injector with counterfactual ground truth (SPEC §9.2). The injected world and the
counterfactual world share every random draw; labels come from diffing them, never by hand."""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta
from typing import Any

from pydantic import BaseModel

from kf import config
from kf.detect import anomaly as an
from kf.generator import world as W
from kf.inject.schema import Injection, Scenario
from kf.metrics import registry as reg
from kf.triage import calendar as cal

STEP_INDEX = {s: i for i, s in enumerate(W.STEPS)}


def _flt(f: dict[str, Any]) -> W.Filter:
    return {k: [str(x) for x in v] if isinstance(v, list) else [str(v)] for k, v in f.items()}


def _day(d: date | datetime) -> int:
    dd = d.date() if isinstance(d, datetime) else d
    return config.day_index(dd)


def _hours(t: date | datetime, end: bool = False) -> float:
    if not isinstance(t, datetime):
        t = datetime.combine(t, time()) + (timedelta(days=1) if end else timedelta())
    return (t - datetime.combine(config.start_date(), time())).total_seconds() / 3600.0


def flatten(injs: list[Injection]) -> list[Injection]:
    out: list[Injection] = []
    for inj in injs:
        if inj.type == "multi":
            out += flatten(inj.injections)
        elif inj.type != "none":
            out.append(inj)
    return out


def to_mods(injs: list[Injection], key: str = "") -> W.Mods:
    mods = W.Mods()
    for n, inj in enumerate(injs):
        k = f"{key}:{n}"
        win = inj.window
        s = _day(win.start) if win else 0
        e = _day(win.end) if win else config.n_days() - 1
        t = inj.type
        if t == "rate_multiplier":
            assert inj.step and inj.magnitude
            mods.shifts.append(
                W.LogitShift(STEP_INDEX[inj.step], _flt(inj.filter), s, e, math.log(inj.magnitude))
            )
        elif t == "gradual_drift":
            assert inj.step and inj.start and inj.days and inj.total_logit is not None
            mods.shifts.append(
                W.LogitShift(
                    STEP_INDEX[inj.step],
                    _flt(inj.filter),
                    _day(inj.start),
                    config.n_days() - 1,
                    inj.total_logit,
                    inj.days,
                )
            )
        elif t == "traffic_mix":
            assert inj.magnitude is not None
            mods.extra.append(W.ExtraTraffic(_flt(inj.filter), s, e, inj.magnitude, k))
        elif t == "drop_client_event":
            assert inj.magnitude is not None
            mods.client_drops.append(W.ClientDrop(_flt(inj.filter), s, e, inj.magnitude))
        elif t == "vendor_outage":
            assert inj.vendor and win
            mods.outages.append(
                W.Outage(
                    inj.vendor,
                    STEP_INDEX[inj.step or "kyc_passed"],
                    _hours(win.start),
                    _hours(win.end, end=True),
                )
            )
        elif t == "auth_decline_spike":
            assert inj.code and inj.magnitude is not None
            mods.auth_spikes.append(W.AuthSpike(_flt(inj.filter), s, e, inj.code, inj.magnitude, k))
        elif t == "late_data":
            assert inj.source and inj.date and inj.completeness is not None
            mods.late.append(W.LateData(inj.source, _day(inj.date), inj.completeness))
        elif t == "calendar":
            pass  # the calendar effect lives in the base world; only the counterfactual removes it
        else:
            raise ValueError(f"unsupported injection {t}")
    return mods


def counterfactual_mods(injs: list[Injection], removed: set[int], key: str = "") -> W.Mods:
    # each injection keeps its own RNG key whether or not others are removed
    mods_kept = W.Mods()
    for n, inj in enumerate(injs):
        if n in removed:
            if inj.type == "calendar" and inj.date:
                mods_kept.disabled_calendar_days.add(_day(inj.date))
            continue
        one = to_mods([inj], f"{key}:{n}")
        for f in ("shifts", "outages", "client_drops", "late", "auth_spikes", "extra"):
            getattr(mods_kept, f).extend(getattr(one, f))
    return mods_kept


def injected_mods(injs: list[Injection], key: str = "") -> W.Mods:
    return counterfactual_mods(injs, set(), key)


def apply(base: W.BaseWorld, sc: Scenario) -> W.World:
    return W.realize(base, injected_mods(flatten(sc.injections), sc.id))


class InjectionTruth(BaseModel):
    type: str
    filter: dict[str, Any]
    explained_share: float
    affected_share: float


class GroundTruth(BaseModel):
    scenario_id: str
    value_injected: float
    value_counterfactual: float
    baseline_injected: float
    explained_share: float | None
    effect_sigmas: float
    affected_share: float
    computed_tier: str
    per_injection: list[InjectionTruth]


def _value_on(world: W.World, metric: reg.Metric, d: date) -> tuple[float, float, float]:
    cube = world.cube_funnel if metric.cube == "cube_funnel_daily" else world.cube_auth
    dates = [world.start + timedelta(days=i) for i in range(world.days)]
    s = reg.daily(metric, cube, dates)
    i = (d - world.start).days
    excl = cal.excluded_days(world.start, world.days, metric.calendar) - {i}
    st = an.analyse(s["value"].tolist(), s["num"].tolist(), s["den"].tolist(), i, excl)
    return st.value, st.baseline, st.sigma


def _share(world: W.World, metric: reg.Metric, d: date, flt: dict[str, Any]) -> float:
    cube = world.cube_funnel if metric.cube == "cube_funnel_daily" else world.cube_auth
    rows = cube[cube["date"] == d]
    usable = {k: v for k, v in _flt(flt).items() if k in rows.columns}
    if not usable:
        return 1.0
    m = W.mask_filter(rows, usable, len(rows))
    den = float(rows[metric.denominator].sum())
    return float(rows.loc[m, metric.denominator].sum()) / den if den else 0.0


def ground_truth(base: W.BaseWorld, sc: Scenario, world: W.World | None = None) -> GroundTruth:
    metric = reg.get_metric(sc.metric)
    injs = flatten(sc.injections)
    world = world or W.realize(base, injected_mods(injs, sc.id))
    d = sc.incident_date
    x, xhat, _ = _value_on(world, metric, d)
    cf = W.realize(base, counterfactual_mods(injs, set(range(len(injs))), sc.id))
    x_cf, _, sigma_cf = _value_on(cf, metric, d)
    delta = x - xhat
    total = (x - x_cf) / delta if injs and delta else None
    per = []
    for n, inj in enumerate(injs):
        cf_n = W.realize(base, counterfactual_mods(injs, {n}, sc.id)) if len(injs) > 1 else cf
        x_n, _, _ = _value_on(cf_n, metric, d)
        flt = dict(inj.filter)
        if inj.type == "vendor_outage" and inj.vendor:
            flt = {"kyc_vendor": inj.vendor}
        per.append(
            InjectionTruth(
                type=inj.type,
                filter=flt,
                explained_share=(x - x_n) / delta if delta else 0.0,
                affected_share=_share(world, metric, d, flt),
            )
        )
    eff = abs(x - x_cf) / sigma_cf if sigma_cf else 0.0
    aff = max((p.affected_share for p in per), default=1.0)
    if not injs:
        tier = "n/a"
    else:
        confounded = any({"country", "kyc_vendor"} & set(p.filter) for p in per)
        drift = any(i.type == "gradual_drift" for i in injs)
        if eff < 3 or aff < 0.05 or confounded or drift:
            tier = "hard"
        elif eff >= 6 and aff >= 0.20:
            tier = "easy"
        else:
            tier = "medium"
    return GroundTruth(
        scenario_id=sc.id,
        value_injected=x,
        value_counterfactual=x_cf,
        baseline_injected=xhat,
        explained_share=total,
        effect_sigmas=eff,
        affected_share=aff,
        computed_tier=tier,
        per_injection=per,
    )
