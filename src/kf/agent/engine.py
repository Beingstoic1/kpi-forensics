"""Investigation: the deterministic engine bound to one (world, metric, date). Every number it
hands out is registered in the run's evidence ledger. The verdict is a pure function of the
cubes, never of which tools an LLM chose to call (R6)."""

from __future__ import annotations

import math
from datetime import date, timedelta
from functools import cached_property
from typing import Any

import numpy as np
import pandas as pd

from kf import config
from kf.agent import models as M
from kf.decompose import core as dc
from kf.detect import anomaly as an
from kf.detect import completeness as comp
from kf.engine_config import cfg
from kf.generator.world import World
from kf.ledger.evidence import Ledger, Unit
from kf.metrics import registry as reg
from kf.triage import calendar as cal
from kf.triage import classify as cl
from kf.triage import reconcile as rc

Filter = dict[str, str]


def filter_mask(df: pd.DataFrame, flt: Filter) -> np.ndarray:
    m = np.ones(len(df), dtype=bool)
    for k, v in flt.items():
        m &= (df[k].astype(str) == str(v)).to_numpy()
    return m


def lift_base(e: dc.Element) -> float:
    pos = [x for x in (e.users_share, e.users_share_actual) if x > 0]
    return min(pos) if pos else 0.0


def filter_label(flt: Filter) -> str:
    return " × ".join(f"{k}={v}" for k, v in flt.items())


def normalise(flt: Filter) -> Filter:
    """Add implied parent dims (app_version 7.3 -> platform ios; country DE -> kyc_vendor vendor_b)."""
    out = {k: str(v) for k, v in flt.items()}
    for child, h in config.dimensions_config()["hierarchies"].items():
        if child in out and str(out[child]) in h["map"]:
            out.setdefault(h["parent"], str(h["map"][str(out[child])]))
    return out


def related(a: Filter, b: Filter) -> bool:
    """True if one filter's population contains the other's (hierarchy-aware)."""
    na, nb = set(normalise(a).items()), set(normalise(b).items())
    return na <= nb or nb <= na


class Investigation:
    def __init__(
        self,
        world: World,
        metric: str,
        d: date,
        context_events: list[M.ContextEvent] | None = None,
        ledger: Ledger | None = None,
    ) -> None:
        self.world = world
        self.m = reg.get_metric(metric)
        self.date = d
        self.cube = world.cube_funnel if self.m.cube == "cube_funnel_daily" else world.cube_auth
        self.dates = [world.start + timedelta(days=i) for i in range(world.days)]
        self.i = (d - world.start).days
        if not 0 <= self.i < world.days:
            raise ValueError(f"date {d} outside data window")
        self.excluded = cal.excluded_days(world.start, world.days, self.m.calendar)
        self.excluded.discard(self.i)
        self.series = reg.daily(self.m, self.cube, self.dates)
        self.ledger = ledger or Ledger()
        self.context_events = context_events or []
        self.tool = "engine"

    # ------------------------------------------------------------------ evidence helpers
    def num(
        self, label: str, value: float, unit: Unit, formula: str, inputs: dict[str, Any], ref: str
    ) -> M.Num:
        ev = self.ledger.register(label, value, unit, formula, inputs, ref, self.tool)
        return M.Num(
            ev_id=ev, value=round(float(value), 6) if not math.isnan(value) else 0.0, unit=unit
        )

    def _ctx(self) -> dict[str, Any]:
        return {"metric": self.m.name, "date": str(self.date), "seed": self.world.seed}

    # ------------------------------------------------------------------ frames
    @cached_property
    def stats(self) -> an.AnomalyStats:
        s = self.series
        return an.analyse(
            s["value"].tolist(), s["num"].tolist(), s["den"].tolist(), self.i, self.excluded
        )

    @cached_property
    def actual_rows(self) -> pd.DataFrame:
        return self.cube[self.cube["date"] == self.date]

    @cached_property
    def base_rows(self) -> pd.DataFrame:
        days = {self.dates[j] for j in self.stats.baseline_days}
        return self.cube[self.cube["date"].isin(days)]

    def _cells(self, rows: pd.DataFrame) -> pd.DataFrame:
        cols = self.m.count_columns()
        return rows.groupby(self.m.dims, dropna=False)[cols].sum().reset_index()

    @cached_property
    def base_cells(self) -> pd.DataFrame:
        return self._cells(self.base_rows)

    @cached_property
    def actual_cells(self) -> pd.DataFrame:
        return self._cells(self.actual_rows)

    def delta_pooled(self, actual: pd.DataFrame | None = None) -> float:
        a = self.actual_cells if actual is None else actual
        return reg.value(self.m, a) - reg.value(self.m, self.base_cells)

    # ------------------------------------------------------------------ tools
    def get_alert(self, alert_id: str) -> M.Alert:
        s = self.stats
        ref = "kf.detect.anomaly:analyse"
        return M.Alert(
            alert_id=alert_id,
            metric=self.m.name,
            date=self.date,
            direction="down" if s.delta_abs < 0 else "up",
            value=self.num(
                f"{self.m.name} on {self.date}",
                s.value,
                "pct",
                "sum(num)/sum(den) on date",
                self._ctx(),
                ref,
            ),
            baseline=self.num(
                "baseline (median same weekday, prior 4 weeks)",
                s.baseline,
                "pct",
                "median(x_{d-7k}), k=1..4, calendar days excluded",
                self._ctx(),
                ref,
            ),
            delta_rel=self.num(
                "relative change vs baseline",
                s.delta_rel,
                "pct",
                "(x_d - x̂_d)/x̂_d",
                self._ctx(),
                ref,
            ),
        )

    @cached_property
    def _completeness(self) -> tuple[list[tuple[str, float]], bool]:
        parts = self.world.partitions
        out = []
        for src in self.m.sources:
            rows = parts[parts["source"] == src].sort_values("date")["rows_loaded"].to_numpy(float)
            out.append((src, comp.completeness_ratio(rows.tolist(), self.i)))
        immature = comp.is_immature(self.date, self.world.as_of, self.m.maturity_hours)
        return out, immature

    def check_completeness(self) -> M.CompletenessResult:
        ratios, immature = self._completeness
        srcs = [
            M.SourceCompleteness(
                source=src,
                ratio=self.num(
                    f"completeness {src}",
                    r,
                    "ratio",
                    "rows_d / median(rows_{d-7},…,rows_{d-28})",
                    {**self._ctx(), "source": src},
                    "kf.detect.completeness:completeness_ratio",
                ),
                flag=comp.is_incomplete(r),
            )
            for src, r in ratios
        ]
        return M.CompletenessResult(sources=srcs, immature=immature, flag=any(s.flag for s in srcs))

    @cached_property
    def _calendar(self) -> dict[str, Any]:
        keys = cal.calendar_keys(self.date)
        relevant = [k for k in keys if cal.family(k) in self.m.calendar]
        out: dict[str, Any] = {"keys": keys, "relevant": relevant, "prior": [], "in_band": False}
        if not relevant:
            return out
        vals = self.series["value"].tolist()
        excl = cal.excluded_days(self.world.start, self.world.days, self.m.calendar)
        prior_rel, prior_days = [], []
        for j in range(self.i):
            if set(cal.relevant_keys(self.dates[j], self.m.calendar)) & set(relevant):
                b = an.baseline_value(vals, j, excl - {j})
                if not math.isnan(b) and not math.isnan(vals[j]):
                    prior_rel.append((vals[j] - b) / b)
                    prior_days.append(self.dates[j])
        out["prior"] = prior_days
        s = self.stats
        if prior_rel and s.baseline:
            lo, hi = cal.historical_band(prior_rel, s.sigma / s.baseline)
            out.update(
                band=(lo, hi),
                in_band=bool(lo <= s.delta_rel <= hi),
                raw=(min(prior_rel), max(prior_rel)),
            )
        return out

    def check_calendar(self) -> M.CalendarResult:
        c = self._calendar
        res = M.CalendarResult(
            date=self.date,
            keys=c["keys"],
            relevant=c["relevant"],
            flag=bool(c["relevant"]),
            prior_instances=c["prior"],
            in_band=c["in_band"],
        )
        if "band" in c:
            ref = "kf.triage.calendar:historical_band"
            inp = {**self._ctx(), "prior": [str(p) for p in c["prior"]]}
            res.band_lo = self.num(
                "calendar band low",
                c["band"][0],
                "pct",
                "min(prior same-type Δrel) − 3σ_rel",
                inp,
                ref,
            )
            res.band_hi = self.num(
                "calendar band high",
                c["band"][1],
                "pct",
                "max(prior same-type Δrel) + 3σ_rel",
                inp,
                ref,
            )
            res.delta_rel = self.num(
                "relative change vs baseline",
                self.stats.delta_rel,
                "pct",
                "(x_d - x̂_d)/x̂_d",
                self._ctx(),
                "kf.detect.anomaly:analyse",
            )
        return res

    @cached_property
    def _reconcile(self) -> tuple[rc.ReconcileStats, float, Filter | None] | None:
        if not self.m.numerator_truth:
            return None
        cli = reg.daily(self.m, self.cube, self.dates)
        srv = reg.daily(self.m, self.cube, self.dates, truth=True)
        gaps = [rc.gap(c, s) for c, s in zip(cli["num"], srv["num"], strict=True)]
        win = int(cfg()["anomaly"]["residual_window_days"])
        hist = [gaps[t] for t in range(max(0, self.i - win), self.i)]
        seg_dims = ["platform", "app_version"]
        a = self.actual_rows
        g = a.groupby(seg_dims)[[self.m.numerator, self.m.numerator_truth]].sum().reset_index()
        rows = [
            (
                (str(r[seg_dims[0]]), str(r[seg_dims[1]])),
                float(r[self.m.numerator]),
                float(r[self.m.numerator_truth]),
            )
            for _, r in g.iterrows()
        ]
        st = rc.reconcile(hist, float(cli["num"][self.i]), float(srv["num"][self.i]), rows)
        den = float(cli["den"][self.i])
        gbar = 0.0 if math.isnan(st.gap_mean) else st.gap_mean
        artefact = (
            (float(cli["num"][self.i]) - float(srv["num"][self.i]) * (1 - gbar)) / den
            if den
            else 0.0
        )
        share = artefact / self.stats.delta_abs if self.stats.delta_abs else 0.0
        top = dict(zip(seg_dims, st.top_segment, strict=True)) if st.top_segment else None
        return st, share, top

    def reconcile_client_server(self) -> M.ReconcileResult:
        r = self._reconcile
        if r is None:
            return M.ReconcileResult(applicable=False)
        st, share, top = r
        ref = "kf.triage.reconcile:reconcile"
        ctx = self._ctx()
        return M.ReconcileResult(
            applicable=True,
            gap=self.num("client/server gap", st.gap, "pct", "1 - client/server", ctx, ref),
            gap_mean=self.num(
                "mean gap, trailing 28 days", st.gap_mean, "pct", "mean(g_{d-28..d-1})", ctx, ref
            ),
            gap_excess_sigmas=self.num(
                "gap excess in σ_g", st.gap_excess_sigmas, "z", "(g_d - ḡ)/σ_g", ctx, ref
            ),
            top_segment=top,
            top_share=self.num(
                "share of excess gap in top segment",
                st.top_share,
                "pct",
                "excess_top / Σ excess",
                ctx,
                ref,
            ),
            explained_share=self.num(
                "share of move that is a tracking artefact",
                share,
                "pct",
                "(client_d - server_d(1-ḡ))/den_d / Δx",
                ctx,
                ref,
            ),
            flag=st.flag,
        )

    def detect_anomaly(self) -> M.AnomalyResult:
        s = self.stats
        ref = "kf.detect.anomaly:analyse"
        c = self._ctx()
        return M.AnomalyResult(
            value=self.num(
                f"{self.m.name} on {self.date}", s.value, "pct", "sum(num)/sum(den) on date", c, ref
            ),
            baseline=self.num(
                "baseline (median same weekday, prior 4 weeks)",
                s.baseline,
                "pct",
                "median(x_{d-7k}), k=1..4, calendar days excluded",
                c,
                ref,
            ),
            delta_abs=self.num(
                "absolute change vs baseline", s.delta_abs, "pp", "x_d - x̂_d", c, ref
            ),
            delta_rel=self.num(
                "relative change vs baseline", s.delta_rel, "pct", "(x_d - x̂_d)/x̂_d", c, ref
            ),
            sigma=self.num(
                "robust daily noise σ", s.sigma, "pp", "1.4826·MAD(residuals, trailing 28d)", c, ref
            ),
            z=self.num("robust z", s.z, "z", "(x_d - x̂_d)/(1.4826·MAD)", c, ref),
            z_binomial=self.num(
                "binomial z", s.z_binomial, "z", "(p̂_d - p̂_0)/sqrt(p̂_0(1-p̂_0)/n_d)", c, ref
            ),
            cusum_down=self.num(
                "CUSUM downward statistic",
                s.cusum_down,
                "ratio",
                "S⁻_t = max(0, S⁻_{t-1} + (x̂_t - x_t)/σ - k)",
                c,
                ref,
            ),
            cusum_up=self.num(
                "CUSUM upward statistic",
                s.cusum_up,
                "ratio",
                "S⁺_t = max(0, S⁺_{t-1} + (x_t - x̂_t)/σ - k)",
                c,
                ref,
            ),
            cusum_alarm=s.cusum_alarm,
            alert=s.alert,
        )

    @cached_property
    def _funnel(self) -> dc.FunnelSteps | None:
        if not self.m.tree:
            return None
        b = reg.step_counts(self.m, self.base_cells)
        a = reg.step_counts(self.m, self.actual_cells)
        return dc.funnel_log_decomp(
            [x[0] for x in b], [(x[1], x[2]) for x in b], [(x[1], x[2]) for x in a]
        )

    def decompose_funnel(self) -> M.FunnelDecomp:
        f = self._funnel
        if f is None:
            return M.FunnelDecomp(applicable=False)
        ref = "kf.decompose.funnel:funnel_log_decomp"
        steps = []
        for k, lab in enumerate(f.labels):
            inp = {**self._ctx(), "step": lab}
            share = None
            if f.shares is not None:
                share = self.num(
                    f"share of Δln M from {lab}", f.shares[k], "pct", "Δln r_k / Δln M", inp, ref
                )
            steps.append(
                M.FunnelStep(
                    step=lab,
                    rate_baseline=self.num(
                        f"{lab} baseline",
                        f.rate0[k],
                        "pct",
                        "Σnum/Σden over baseline days",
                        inp,
                        ref,
                    ),
                    rate_actual=self.num(
                        f"{lab} actual", f.rate1[k], "pct", "Σnum/Σden on date", inp, ref
                    ),
                    share=share,
                )
            )
        top = None
        if f.shares is not None:
            top = f.labels[int(np.argmax(f.shares))]
        return M.FunnelDecomp(applicable=True, steps=steps, top_step=top)

    # ------------------------------------------------------------------ mix / rate
    def _seg(self, rows: pd.DataFrame, dims: list[str]) -> pd.DataFrame:
        return reg.segment_counts(self.m, rows, dims)

    @cached_property
    def _structural(self) -> dict[str, tuple[str, dict[str, str]]]:
        """Child dims whose share moves structurally (release rollouts): their expected rate is the
        parent's baseline rate, and their expected volume is the parent's baseline volume split by
        today's child shares (a new version is forecast to behave like its platform)."""
        dcfg = config.dimensions_config()
        out = {}
        for child, h in dcfg["hierarchies"].items():
            if (
                child in self.m.dims
                and not dcfg["dimensions"][child].get("mix_eligible", True)
                and h["parent"] in self.cube.columns
            ):
                out[child] = (str(h["parent"]), {str(k): str(v) for k, v in h["map"].items()})
        return out

    def _counts(
        self, dims: list[str], actual: pd.DataFrame | None = None
    ) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        act = self.actual_cells if actual is None else actual
        a = self._seg(act, dims)
        a["k"] = a[dims].astype(str).agg("\x1f".join, axis=1)
        a = a.groupby("k")[["num", "den"]].sum()
        struct = [d for d in dims if d in self._structural]
        if not struct:
            b = self._seg(self.base_cells, dims)
            b["k"] = b[dims].astype(str).agg("\x1f".join, axis=1)
            b = b.groupby("k")[["num", "den"]].sum()
            keys = sorted(set(b.index) | set(a.index))
            b, a = b.reindex(keys, fill_value=0), a.reindex(keys, fill_value=0)
            return (
                keys,
                b["num"].to_numpy(float),
                b["den"].to_numpy(float),
                a["num"].to_numpy(float),
                a["den"].to_numpy(float),
            )
        pdims = list(dict.fromkeys(self._structural[d][0] if d in struct else d for d in dims))
        bp = self._seg(self.base_cells, pdims)
        bp["pk"] = bp[pdims].astype(str).agg("\x1f".join, axis=1)
        bp = bp.groupby("pk")[["num", "den"]].sum()
        keys = sorted(a.index)
        parts = [k.split("\x1f") for k in keys]

        def pkey(vals: list[str]) -> str:
            m = dict(zip(dims, vals, strict=True))
            for d in struct:
                m[self._structural[d][0]] = self._structural[d][1].get(m[d], m[d])
            return "\x1f".join(m[p] for p in pdims)

        pks = [pkey(v) for v in parts]
        d1 = a["den"].reindex(keys).to_numpy(float)
        n1 = a["num"].reindex(keys).to_numpy(float)
        d1p: dict[str, float] = {}
        for pk, d in zip(pks, d1, strict=True):
            d1p[pk] = d1p.get(pk, 0.0) + d
        d0 = np.array(
            [
                bp["den"].get(pk, 0.0) * (d / d1p[pk] if d1p[pk] else 0.0)
                for pk, d in zip(pks, d1, strict=True)
            ]
        )
        r0 = np.array(
            [
                bp["num"].get(pk, 0.0) / bp["den"].get(pk, 1.0) if bp["den"].get(pk, 0.0) else 0.0
                for pk in pks
            ]
        )
        return keys, d0 * r0, d0, n1, d1

    def _aligned(
        self, dim: str, actual: pd.DataFrame | None = None
    ) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        return self._counts([dim], actual)

    def _segment_sigma(self, dim: str) -> dict[str, float]:
        """Null sd of a segment's rate change: daily-rate sd over the trailing window, widened for the
        pooled baseline, floored at the binomial sd."""
        win = int(cfg()["anomaly"]["residual_window_days"])
        lo = self.dates[max(0, self.i - win)]
        excl = {self.dates[j] for j in self.excluded}
        hist = self.cube[
            (self.cube["date"] >= lo)
            & (self.cube["date"] < self.date)
            & ~self.cube["date"].isin(excl)
        ]
        g = reg.segment_counts(self.m, hist, ["date", dim])
        g = g[g["den"] > 0]
        g["rate"] = g["num"] / g["den"]
        sd = g.groupby(dim)["rate"].std(ddof=1)
        keys, n0, d0, n1, d1 = self._aligned(dim)
        k = max(1, len(self.stats.baseline_days))
        out = {}
        for idx, key in enumerate(keys):
            r = (n0[idx] + n1[idx]) / max(1.0, d0[idx] + d1[idx])
            binom = math.sqrt(
                max(r * (1 - r), 1e-9) * (1 / max(1.0, d1[idx]) + 1 / max(1.0, d0[idx]))
            )
            emp = float(sd.get(key, float("nan")))
            emp = emp * math.sqrt(1 + 1 / k) if not math.isnan(emp) else 0.0
            out[key] = max(binom, emp)
        return out

    def _mixrate(self, dim: str) -> tuple[dc.MixRate, list[str], dict[str, float]]:
        keys, n0, d0, n1, d1 = self._aligned(dim)
        return dc.mix_rate(n0, d0, n1, d1), keys, self._segment_sigma(dim)

    @cached_property
    def _mix_all(self) -> dict[str, tuple[dc.MixRate, list[str], dict[str, float]]]:
        return {dim: self._mixrate(dim) for dim in self.m.dims}

    def mix_rate(self, dim: str, top_n: int = 8) -> M.MixRateResult:
        if dim not in self.m.dims:
            raise ValueError(f"{dim} is not a dimension of {self.m.name}; use one of {self.m.dims}")
        mr, keys, sig = self._mix_all[dim]
        ref = "kf.decompose.mixrate:mix_rate"
        inp = {**self._ctx(), "dim": dim}
        flat = self._all_flat(dim)
        order = np.argsort(-np.abs(mr.contrib))[:top_n]
        segs = []
        for idx in order:
            key = keys[idx]
            si = {**inp, "segment": key}
            dr_sig = (mr.r1[idx] - mr.r0[idx]) / sig[key] if sig[key] else 0.0
            segs.append(
                M.SegmentMR(
                    value=key,
                    weight_baseline=self.num(
                        f"{dim}={key} baseline share",
                        mr.w0[idx],
                        "pct",
                        "n_s/n (baseline)",
                        si,
                        ref,
                    ),
                    weight_actual=self.num(
                        f"{dim}={key} actual share", mr.w1[idx], "pct", "n_s/n (date)", si, ref
                    ),
                    rate_baseline=self.num(
                        f"{dim}={key} baseline rate",
                        mr.r0[idx],
                        "pct",
                        "Σnum_s/Σden_s (baseline)",
                        si,
                        ref,
                    ),
                    rate_actual=self.num(
                        f"{dim}={key} actual rate",
                        mr.r1[idx],
                        "pct",
                        "Σnum_s/Σden_s (date)",
                        si,
                        ref,
                    ),
                    contribution=self.num(
                        f"{dim}={key} contribution to ΔM",
                        mr.contrib[idx],
                        "pp",
                        "w̄Δr + (r̄−M̄)Δw",
                        si,
                        ref,
                    ),
                    rate_change_sigmas=self.num(
                        f"{dim}={key} rate change in σ_s", dr_sig, "z", "Δr_s/σ_s", si, ref
                    ),
                )
            )
        share = mr.mix_effect / mr.delta if mr.delta else 0.0
        return M.MixRateResult(
            dim=dim,
            delta=self.num("ΔM (pooled baseline)", mr.delta, "pp", "M_1 - M_0", inp, ref),
            rate_effect=self.num(
                f"rate effect ({dim})", mr.rate_effect, "pp", "Σ w̄_s Δr_s", inp, ref
            ),
            mix_effect=self.num(f"mix effect ({dim})", mr.mix_effect, "pp", "Σ r̄_s Δw_s", inp, ref),
            mix_share=self.num(f"mix share of ΔM ({dim})", share, "pct", "mix/ΔM", inp, ref),
            all_segments_flat=flat,
            segments=segs,
        )

    def _all_flat(self, dim: str) -> bool:
        mr, keys, sig = self._mix_all[dim]
        k = float(cfg()["decision"]["flat_sigmas"])
        return all(
            abs(mr.r1[i] - mr.r0[i]) < k * sig[key]
            for i, key in enumerate(keys)
            if mr.w1[i] > 0 or mr.w0[i] > 0
        )

    # ------------------------------------------------------------------ localization
    def _dim_results(self, actual: pd.DataFrame, dims: list[str]) -> list[dc.DimResult]:
        hier = config.dimensions_config()["hierarchies"]
        stats = {}
        for dim in dims:
            keys, n0, d0, n1, d1 = self._aligned(dim, actual)
            stats[dim] = dc.element_stats(dim, keys, n0, d0, n1, d1)
        results = []
        for dim in dims:
            res = dc.select(stats[dim])
            h = hier.get(dim)
            if h and h["parent"] in self.m.dims:
                parent_els = stats.get(h["parent"])
                if parent_els is None:
                    keys, n0, d0, n1, d1 = self._aligned(h["parent"], actual)
                    parent_els = dc.element_stats(h["parent"], keys, n0, d0, n1, d1)
                present = {e.value for e in stats[dim] if e.den1 > 0}
                res = dc.collapse(
                    res,
                    h["parent"],
                    {str(k): str(v) for k, v in h["map"].items()},
                    present,
                    parent_els,
                )
            results.append(res)
        order = {d: n for n, d in enumerate(self.m.dims)}
        return sorted(results, key=lambda r: (-r.total_surprise, order.get(r.dim, 99)))

    def _pair(self, actual: pd.DataFrame, a: str, b: str) -> list[dc.Element]:
        keys, n0, d0, n1, d1 = self._counts([a, b], actual)
        els = dc.element_stats(f"{a}×{b}", keys, n0, d0, n1, d1)
        return dc.select(els).selected

    @staticmethod
    def _el_filter(e: dc.Element) -> Filter:
        if "×" in e.dim:
            a, b = e.dim.split("×")
            va, vb = e.value.split("\x1f")
            return {a: va, b: vb}
        return {e.dim: e.value}

    def _ranked(
        self, actual: pd.DataFrame, dims: list[str] | None = None
    ) -> tuple[list[tuple[Filter, dc.Element]], list[dc.DimResult]]:
        dims = dims or list(self.m.dims)
        res = self._dim_results(actual, dims)
        out: list[tuple[Filter, dc.Element]] = []
        for r in res:
            for e in r.selected:
                f = self._el_filter(e)
                if all(f != g for g, _ in out):
                    out.append((f, e))
        with_sel = [r for r in res if r.selected]
        if len(with_sel) >= 2 and out:
            pairs = self._pair(actual, with_sel[0].dim, with_sel[1].dim)
            if pairs:
                p = pairs[0]
                top = out[0][1]
                tol = float(cfg()["adtributor"]["pair_ep_tolerance"])
                # the pair must explain at least as much as the top candidate AND as each single
                # element it refines; otherwise the singles are the better (separate) explanations
                eps = {(e.dim, e.value): e.ep for r in res for e in r.elements}
                parts = self._el_filter(p)
                singles = max((eps.get((k, v), 0.0) for k, v in parts.items()), default=0.0)
                if (
                    p.ep >= max(top.ep, singles) - tol
                    and p.users_share_actual < top.users_share_actual
                ):
                    out.insert(0, (self._el_filter(p), p))
        return out, res

    @cached_property
    def _localized(self) -> tuple[list[tuple[Filter, dc.Element]], list[dc.DimResult]]:
        return self._ranked(self.actual_cells)

    def _cand(self, f: Filter, e: dc.Element) -> M.CandidateCause:
        ref = "kf.decompose.adtributor:element_stats"
        inp = {**self._ctx(), "segment": f}
        lab = filter_label(f)
        nums = [
            self.num(f"{lab} explained share", e.ep, "pct", "EP_e = c_e/ΔM", inp, ref),
            self.num(
                f"{lab} surprise", e.surprise, "ratio", "JS(num shares) + JS(den shares)", inp, ref
            ),
            self.num(
                f"{lab} users affected", e.users_share_actual, "pct", "den_e/den (date)", inp, ref
            ),
        ]
        return M.CandidateCause(
            segment_filter=f,
            explained_share=nums[0],
            surprise=nums[1],
            users_affected_share=nums[2],
            ev_ids=[n.ev_id for n in nums],
        )

    def localize(self, dims: list[str] | None = None, top_n: int = 5) -> list[M.CandidateCause]:
        if dims:
            bad = [d for d in dims if d not in self.m.dims]
            if bad:
                raise ValueError(f"unknown dims {bad}; use {self.m.dims}")
            ranked, _ = self._ranked(self.actual_cells, list(dims))
        else:
            ranked, _ = self._localized
        return [self._cand(f, e) for f, e in ranked[:top_n]]

    def drill_pair(self, dim_a: str, dim_b: str, top_n: int = 5) -> list[M.CandidateCause]:
        for d in (dim_a, dim_b):
            if d not in self.m.dims:
                raise ValueError(f"unknown dim {d}; use {self.m.dims}")
        return [
            self._cand(self._el_filter(e), e)
            for e in self._pair(self.actual_cells, dim_a, dim_b)[:top_n]
        ]

    # ------------------------------------------------------------------ explain-away
    def neutralize(self, flt: Filter, actual: pd.DataFrame | None = None) -> pd.DataFrame:
        """Reset a segment to its baseline rate and baseline share; other cells untouched."""
        a = (self.actual_cells if actual is None else actual).copy()
        b = self.base_cells
        cols = self.m.count_columns()
        ma, mb = filter_mask(a, flt), filter_mask(b, flt)
        struct = [d for d in flt if d in self._structural]
        if struct:
            gdims = [d for d in self.m.dims if d not in struct]
            br = b.groupby(gdims)[cols].sum()
            seg = a.loc[ma].copy()
            j = seg[gdims].merge(br.reset_index(), on=gdims, how="left")
            den = self.m.denominator
            for c in cols:
                if c == den:
                    continue
                rate = (j[c] / j[den]).to_numpy(float)
                cur = seg[c].to_numpy(float)
                seg[c] = np.where(np.isnan(rate), cur, seg[den].to_numpy(float) * rate)
            rest = a.loc[~ma].copy()
            rest[cols] = rest[cols].astype(float)
            seg[cols] = seg[cols].astype(float)
            return pd.concat([rest, seg], ignore_index=True)
        den = self.m.denominator
        den_b_seg, den_b = float(b.loc[mb, den].sum()), float(b[den].sum())
        w0 = den_b_seg / den_b if den_b else 0.0
        den_a_rest = float(a.loc[~ma, den].sum())
        target = w0 / (1 - w0) * den_a_rest if w0 < 1 else float(a.loc[ma, den].sum())
        scale = target / den_b_seg if den_b_seg else 0.0
        seg = b.loc[mb].copy()
        seg[cols] = seg[cols].astype(float) * scale
        rest = a.loc[~ma].copy()
        rest[cols] = rest[cols].astype(float)
        return pd.concat([rest, seg], ignore_index=True)

    @cached_property
    def _second(self) -> tuple[cl.Cand | None, float, Filter | None]:
        ranked, _ = self._localized
        if not ranked:
            return None, 0.0, None
        f0 = ranked[0][0]
        a2 = self.neutralize(f0)
        d0 = self.delta_pooled()
        d1 = self.delta_pooled(a2)
        sig = self.stats.sigma
        resid = abs(d1) / sig if sig and not math.isnan(sig) else 0.0
        r2, _ = self._ranked(a2)
        for f, e in r2:
            if related(f, f0):
                continue
            share = e.ep * d1 / d0 if d0 else 0.0
            return cl.Cand(filter_label(f), share, e.users_share_actual, lift_base(e)), resid, f
        return None, resid, None

    # ------------------------------------------------------------------ hypotheses
    def test_hypothesis(self, flt: Filter) -> M.HypothesisTest:
        for k in flt:
            if k not in self.m.dims:
                raise ValueError(f"unknown dim {k}; use {self.m.dims}")
        flt = {k: str(v) for k, v in flt.items()}
        d0 = self.delta_pooled()
        a2 = self.neutralize(flt)
        d1 = self.delta_pooled(a2)
        share = (d0 - d1) / d0 if d0 else 0.0
        a, b = self.actual_cells, self.base_cells
        ma, mb, m2 = filter_mask(a, flt), filter_mask(b, flt), filter_mask(a2, flt)
        r1 = reg.value(self.m, a.loc[ma])
        r0 = reg.value(
            self.m, a2.loc[m2]
        )  # expected rate (baseline, or parent baseline for new versions)
        n1 = float(a.loc[ma, self.m.denominator].sum())
        n0 = max(float(b.loc[mb, self.m.denominator].sum()), n1)
        p = r0 if not math.isnan(r0) else 0.0
        se = math.sqrt(max(p * (1 - p), 1e-9) * (1 / max(n1, 1.0) + 1 / max(n0, 1.0)))
        sig = ((r1 - r0) / se) if not (math.isnan(r1) or math.isnan(r0)) else 0.0
        gap_share = None
        ref = "kf.agent.engine:test_hypothesis"
        inp = {**self._ctx(), "segment": flt}
        lab = filter_label(flt)
        h = cfg()["hypothesis"]
        supported = share >= float(h["min_share"]) and abs(sig) >= float(h["min_sigmas"])
        reason = (
            "segment explains the move"
            if supported
            else "segment does not explain enough of the move"
        )
        rec = self._reconcile
        if rec is not None and rec[0].flag and rec[2] is not None and related(flt, rec[2]):
            gap_share = self.num(
                f"{lab} tracking-artefact share",
                rec[1],
                "pct",
                "(client_d - server_d(1-ḡ))/den_d / Δx",
                inp,
                ref,
            )
            supported = True
            reason = "client/server gap concentrated in this segment (tracking loss)"
        return M.HypothesisTest(
            segment_filter=flt,
            supported=supported,
            explained_share=self.num(
                f"{lab} share explained if neutralised",
                share,
                "pct",
                "(ΔM - ΔM_without_segment)/ΔM",
                inp,
                ref,
            ),
            rate_change_sigmas=self.num(
                f"{lab} rate change in σ", sig, "z", "(r_1 - r_0)/se", inp, ref
            ),
            gap_excess_share=gap_share,
            reason=reason,
        )

    # ------------------------------------------------------------------ facts & verdict
    def facts(self) -> cl.Facts:
        ratios, immature = self._completeness
        rec = self._reconcile
        calr = self._calendar
        f = cl.Facts(
            completeness_flag=any(comp.is_incomplete(r) for _, r in ratios),
            immature=immature,
            reconcile_flag=bool(rec and rec[0].flag),
            alert=self.stats.alert,
            calendar_flag=bool(calr["relevant"]),
            calendar_in_band=bool(calr["in_band"]),
        )
        if f.completeness_flag or f.immature or f.reconcile_flag or not f.alert:
            return f
        dcfg = config.dimensions_config()["dimensions"]
        for dim in self.m.dims:
            if not dcfg.get(dim, {}).get("mix_eligible", True):
                continue
            mr, _, _ = self._mix_all[dim]
            share = mr.mix_effect / mr.delta if mr.delta else 0.0
            ksig = float(cfg()["decision"]["flat_sigmas"]) * self.stats.sigma
            joint_flat = abs(mr.rate_effect) < ksig if not math.isnan(ksig) else True
            f.mix_dims.append(cl.MixDim(dim, share, self._all_flat(dim) and joint_flat))
        rate_shares = [
            mr.rate_effect / mr.delta
            for dim, (mr, _, _) in self._mix_all.items()
            if mr.delta and dcfg.get(dim, {}).get("mix_eligible", True)
        ]
        f.min_rate_share = min(rate_shares) if rate_shares else float("nan")
        ranked, _ = self._localized
        if ranked:
            fl, e = ranked[0]
            f.top = cl.Cand(filter_label(fl), e.ep, e.users_share_actual, lift_base(e))
            sec, resid, _ = self._second
            f.second, f.second_residual_sigmas = sec, resid
        return f

    def verdict(self, verified: list[Filter] | None = None) -> M.Verdict:
        f = self.facts()
        dec = cl.decide(f)
        dims_cfg = config.dimensions_config()
        owners = {k: v["owner"] for k, v in dims_cfg["dimensions"].items()}
        ranked, dimres = self._localized if f.top else ([], [])
        roots: list[M.CandidateCause] = []
        share: M.Num | None = None
        ref = "kf.triage.classify:decide"
        ctx = self._ctx()
        sur = [*sorted((r.total_surprise for r in dimres), reverse=True), 0.0, 0.0]
        conf = "low"
        cls_ = dec.cls
        if cls_ == "DATA_PIPELINE":
            owner, action, kw = (
                "data-platform",
                "Wait or re-run after backfill; no product action",
                "wait_backfill",
            )
            ratios, immature = self._completeness
            if immature:
                conf = "high"
            else:
                cmin = min(r for _, r in ratios)
                s = self.stats
                if s.alert and s.baseline != s.value:
                    e = (s.value / cmin - s.value) / (s.baseline - s.value)
                    share = self.num(
                        "share of move explained by missing rows",
                        e,
                        "pct",
                        "(x/c - x)/(x̂ - x)",
                        ctx,
                        ref,
                    )
                conf = (
                    "high" if cmin < float(cfg()["completeness"]["min_ratio"]) - 0.1 else "medium"
                )
        elif cls_ == "INSTRUMENTATION":
            st, e, top = self._reconcile  # type: ignore[misc]
            seg = top or {}
            owner = owners["app_version"]
            action = f"Fix tracking in {filter_label(seg)}; no rollback"
            kw = "fix_tracking"
            share = self.num(
                "share of move that is a tracking artefact",
                e,
                "pct",
                "(client_d - server_d(1-ḡ))/den_d / Δx",
                ctx,
                "kf.triage.reconcile:reconcile",
            )
            second = st.segments[1].excess if len(st.segments) > 1 else 0.0
            conf = cl.confidence(
                e, st.segments[0].excess if st.segments else 0.0, max(second, 0.0), True
            )
            ma = filter_mask(self.actual_cells, seg)
            users = float(self.actual_cells.loc[ma, self.m.denominator].sum()) / float(
                self.actual_cells[self.m.denominator].sum()
            )
            sur_n = self.num(
                f"{filter_label(seg)} excess-gap share",
                st.top_share,
                "pct",
                "excess_top / Σ excess",
                ctx,
                "kf.triage.reconcile:reconcile",
            )
            u_n = self.num(
                f"{filter_label(seg)} users affected", users, "pct", "den_e/den (date)", ctx, ref
            )
            roots = [
                M.CandidateCause(
                    segment_filter=seg,
                    explained_share=share,
                    surprise=sur_n,
                    users_affected_share=u_n,
                    ev_ids=[share.ev_id, sur_n.ev_id, u_n.ev_id],
                )
            ]
        elif cls_ == "NO_ANOMALY":
            owner, action, kw = self.m.owner, "Ignore", "ignore"
            s = self.stats
            conf = (
                "high"
                if (
                    abs(s.z) < 2
                    and max(s.cusum_down, s.cusum_up) < float(cfg()["anomaly"]["cusum_h"]) / 2
                )
                else "medium"
            )
        elif cls_ == "CALENDAR_EXPECTED":
            owner, action, kw = self.m.owner, "Ignore; annotate dashboard", "ignore"
            raw = self._calendar.get("raw")
            conf = "high" if raw and raw[0] <= self.stats.delta_rel <= raw[1] else "medium"
        elif cls_ == "MIX_SHIFT":
            mix = next(
                m
                for m in f.mix_dims
                if m.mix_share >= float(cfg()["decision"]["mix_share"]) and m.all_flat
            )
            owner, action, kw = (
                owners[mix.dim],
                f"Alert {owners[mix.dim]}: traffic mix shifted in {mix.dim}; no product action",
                "alert_growth",
            )
            share = self.num(
                f"mix share of ΔM ({mix.dim})",
                mix.mix_share,
                "pct",
                "mix/ΔM",
                {**ctx, "dim": mix.dim},
                "kf.decompose.mixrate:mix_rate",
            )
            mr, keys, _ = self._mix_all[mix.dim]
            j = int(np.argmax(mr.w1 - mr.w0))
            fl = {mix.dim: keys[j]}
            roots = [self._cand(fl, e) for g, e in ranked if g == fl] or roots
            conf = cl.confidence(mix.mix_share, sur[0], sur[1], True)
        elif cls_ == "MULTI_CAUSE":
            sec, _, f2 = self._second
            fl0, e0 = ranked[0]
            roots = [self._cand(fl0, e0)]
            if f2 is not None and sec is not None:
                s2 = self.num(
                    f"{filter_label(f2)} explained share (after explaining away {filter_label(fl0)})",
                    sec.share,
                    "pct",
                    "EP'_e · ΔM'/ΔM",
                    {**ctx, "segment": f2},
                    "kf.agent.engine:_second",
                )
                u2 = self.num(
                    f"{filter_label(f2)} users affected",
                    sec.users_share,
                    "pct",
                    "den_e/den (date)",
                    {**ctx, "segment": f2},
                    ref,
                )
                roots.append(
                    M.CandidateCause(
                        segment_filter=f2,
                        explained_share=s2,
                        surprise=s2,
                        users_affected_share=u2,
                        ev_ids=[s2.ev_id, u2.ev_id],
                    )
                )
            tot = e0.ep + (sec.share if sec else 0.0)
            share = self.num(
                "explained share, all causes", tot, "pct", "Σ explained shares", ctx, ref
            )
            owners_l = sorted({owners[k] for r in roots for k in r.segment_filter})
            owner, action, kw = (
                ", ".join(owners_l),
                "Escalate each owner: " + "; ".join(filter_label(r.segment_filter) for r in roots),
                "escalate_owners",
            )
            conf = cl.confidence(tot, sur[0], sur[1], False)
        elif cls_ == "RATE_CHANGE_LOCALIZED":
            fl0, e0 = ranked[0]
            roots = [self._cand(fl, e) for fl, e in ranked[:3]]
            dim0 = next(iter(fl0))
            owner = owners[dim0]
            kw = str(dims_cfg["action_keywords"].get(dim0, "escalate_owner"))
            action = f"Route to {owner}: {filter_label(fl0)} ({kw})"
            share = roots[0].explained_share
            conf = cl.confidence(e0.ep, sur[0], sur[1], True)
        elif cls_ == "RATE_CHANGE_BROAD":
            fu = self._funnel
            if fu is not None and fu.shares is not None:
                step = fu.labels[int(np.argmax(fu.shares))]
                owner = str(dims_cfg["step_owners"].get(step, self.m.owner))
            else:
                owner = self.m.owner
            action, kw = f"Escalate to {owner}", "escalate_product_owner"
            share = self.num(
                "rate share of ΔM (min over dims)",
                f.min_rate_share,
                "pct",
                "min_D rate_D/ΔM",
                ctx,
                ref,
            )
            conf = cl.confidence(f.min_rate_share, sur[0], sur[1], True)
            roots = [self._cand(fl, e) for fl, e in ranked[:3]]
        else:
            owner, action, kw = self.m.owner, "Abstain; see checks run", "abstain"
            roots = [self._cand(fl, e) for fl, e in ranked[:3]]
        verified_l: list[dict[str, str]] = []
        if verified:
            ver_roots = [
                r
                for r in roots
                if any(normalise(r.segment_filter) == normalise(v) for v in verified)
            ]
            roots = ver_roots + [r for r in roots if r not in ver_roots]
            verified_l = [dict(v) for v in verified]
        return M.Verdict(
            cls=cls_,
            rule=dec.rule,
            confidence=conf,
            owner=owner,
            action=action,
            action_keyword=kw,
            explained_share=share,
            root_segments=roots,
            reasons=dec.reasons,
            verified_hypotheses=verified_l,
        )

    # ------------------------------------------------------------------ context
    def search_context(self, start: str, end: str, query: str = "") -> list[M.ContextEvent]:
        words = [w.lower() for w in query.replace(",", " ").split() if w.strip()]
        out = []
        for ev in self.context_events:
            ts = ev.ts[:10]
            if not (start[:10] <= ts <= end[:10]):
                continue
            hay = (ev.note + " " + " ".join(ev.fields.values()) + " " + ev.source).lower()
            if words and not any(w in hay for w in words):
                continue
            out.append(ev)
        return out[:15]
