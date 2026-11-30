"""Incident memo (SPEC §8): schema, deterministic template, Markdown rendering.
Prose fields hold {{ev:NNNN}} placeholders only; the renderer substitutes ledger values."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from kf.agent import models as M
from kf.agent.engine import filter_label
from kf.agent.tools import Run
from kf.ledger.linter import Violation, lint
from kf.ledger.renderer import fmt, render

P = "{{{{ev:{}}}}}"


def ph(n: M.Num | None) -> str:
    return P.format(n.ev_id) if n is not None else "n/a"


class Memo(BaseModel):
    run_id: str
    metric: str
    date: str
    cls: str
    title: str
    tldr: str
    verdict: dict[str, str]
    what_moved: list[str]
    where: list[str]
    why: list[str] = Field(default_factory=list)
    ruled_out: list[str]
    unverified_leads: list[str] = Field(default_factory=list)
    source: Literal["template", "llm"] = "template"
    lint_violations: list[Violation] = Field(default_factory=list)

    def prose(self) -> str:
        """All text written by the template or the LLM (what the linter must gate)."""
        parts = [
            self.title,
            self.tldr,
            *self.verdict.values(),
            *self.what_moved,
            *self.where,
            *self.why,
            *self.ruled_out,
            *self.unverified_leads,
        ]
        return "\n".join(parts)


TLDR = {
    "DATA_PIPELINE": "The move is a data artefact (incomplete partition or immature cohort), not a product change.",
    "INSTRUMENTATION": "The drop is a tracking artefact: client events went missing while the server ledger held steady.",
    "NO_ANOMALY": "The move is inside normal daily noise; no action needed.",
    "CALENDAR_EXPECTED": "The move matches the usual calendar effect for this day.",
    "MIX_SHIFT": "Segment rates held; the aggregate moved because traffic mix shifted.",
    "MULTI_CAUSE": "More than one independent cause moved the metric.",
    "RATE_CHANGE_LOCALIZED": "A real rate change, concentrated in a small segment.",
    "RATE_CHANGE_BROAD": "A real rate change spread across segments, with no single segment responsible.",
    "INCONCLUSIVE": "The checks do not support a single explanation; abstaining.",
}


def _results(run: Run) -> dict[str, Any]:
    inv = run.inv
    return {
        "alert": inv.get_alert(f"{inv.m.name}:{inv.date}"),
        "anom": inv.detect_anomaly(),
        "comp": inv.check_completeness(),
        "cal": inv.check_calendar(),
        "rec": inv.reconcile_client_server(),
        "fun": inv.decompose_funnel(),
    }


def template_memo(run: Run) -> Memo:
    assert run.verdict is not None, "classify must run before the memo"
    v = run.verdict
    inv = run.inv
    r = _results(run)
    a: M.AnomalyResult = r["anom"]
    title = f"[{v.cls}] {inv.m.name} moved {ph(a.delta_rel)} vs baseline on {inv.date.isoformat()}"
    tldr = TLDR[v.cls]
    if v.root_segments and v.cls in (
        "RATE_CHANGE_LOCALIZED",
        "INSTRUMENTATION",
        "MULTI_CAUSE",
        "MIX_SHIFT",
    ):
        tldr += (
            " Top segment: "
            + filter_label(v.root_segments[0].segment_filter)
            + f", explaining {ph(v.root_segments[0].explained_share)} of the move."
        )
    verdict = {
        "class": v.cls,
        "confidence": v.confidence,
        "owner": v.owner,
        "action": v.action,
        "explained_share": ph(v.explained_share) if v.explained_share else "n/a",
    }
    what = [
        f"Actual {ph(a.value)} vs baseline {ph(a.baseline)} (change {ph(a.delta_abs)}, relative {ph(a.delta_rel)}).",
        f"Robust z {ph(a.z)}; binomial z {ph(a.z_binomial)}; daily noise σ {ph(a.sigma)}.",
        f"CUSUM down {ph(a.cusum_down)}, up {ph(a.cusum_up)}; alarm: {'yes' if a.cusum_alarm else 'no'}.",
    ]
    fun: M.FunnelDecomp = r["fun"]
    if fun.applicable and fun.top_step:
        st = next(s for s in fun.steps if s.step == fun.top_step)
        what.append(
            f"Funnel step that moved most: {st.step}, from {ph(st.rate_baseline)} to {ph(st.rate_actual)} ({ph(st.share)} of the log change)."
        )
    where = [
        f"{filter_label(c.segment_filter)}: explains {ph(c.explained_share)} of the move; users affected {ph(c.users_affected_share)}."
        for c in v.root_segments
    ] or ["No segment-level candidate applies to this class."]
    ruled = _ruled_out(run, r)
    why = []
    if v.cls == "INSTRUMENTATION" and r["rec"].applicable:
        rec: M.ReconcileResult = r["rec"]
        why.append(
            f"Client/server gap {ph(rec.gap)} vs trailing mean {ph(rec.gap_mean)} ({ph(rec.gap_excess_sigmas)}); {ph(rec.top_share)} of the excess gap sits in {filter_label(rec.top_segment or {})}."
        )
    memo = Memo(
        run_id=run.run_id,
        metric=inv.m.name,
        date=inv.date.isoformat(),
        cls=v.cls,
        title=title,
        tldr=tldr,
        verdict=verdict,
        what_moved=what,
        where=where,
        why=why,
        ruled_out=ruled,
        unverified_leads=[filter_label(u) for u in run.unverified],
    )
    memo.lint_violations = lint(memo.prose(), run.allowlist())
    return memo


def _ruled_out(run: Run, r: dict[str, Any]) -> list[str]:
    comp: M.CompletenessResult = r["comp"]
    out = [
        f"Partition {s.source}: completeness ratio {ph(s.ratio)} — {'INCOMPLETE' if s.flag else 'complete'}."
        for s in comp.sources
    ]
    out.append(
        "Cohort maturity: "
        + ("IMMATURE (inside the maturity window)." if comp.immature else "mature.")
    )
    rec: M.ReconcileResult = r["rec"]
    if rec.applicable:
        out.append(
            f"Client/server reconciliation: gap {ph(rec.gap)} vs mean {ph(rec.gap_mean)} ({ph(rec.gap_excess_sigmas)}); "
            + (
                "tracking loss concentrated in " + filter_label(rec.top_segment or {})
                if rec.flag
                else "no concentrated tracking loss"
            )
            + "."
        )
    cal: M.CalendarResult = r["cal"]
    if cal.flag:
        band = (
            f"band {ph(cal.band_lo)} to {ph(cal.band_hi)}"
            if cal.band_lo
            else "no prior instance of this calendar type"
        )
        out.append(
            f"Calendar: {', '.join(cal.relevant)}; {band}; inside band: {'yes' if cal.in_band else 'no'}."
        )
    else:
        out.append("Calendar: no relevant bank holiday or payday effect.")
    a: M.AnomalyResult = r["anom"]
    out.append(f"Noise: robust z {ph(a.z)}; alert: {'yes' if a.alert else 'no'}.")
    v = run.verdict
    if v is not None and v.cls not in ("DATA_PIPELINE", "INSTRUMENTATION", "NO_ANOMALY"):
        inv = run.inv
        best = None
        for dim in inv.m.dims:
            mr = inv.mix_rate(dim)
            if best is None or mr.mix_share.value > best.mix_share.value:
                best = mr
        if best is not None:
            out.append(
                f"Traffic mix: largest mix share is in {best.dim} at {ph(best.mix_share)}; segment rates flat: {'yes' if best.all_segments_flat else 'no'}."
            )
    return out


def to_markdown(memo: Memo, run: Run) -> str:
    led = run.ledger

    def R(t: str) -> str:
        return render(t, led)

    lines = [f"# {R(memo.title)}", "", f"**TL;DR:** {R(memo.tldr)}", "", "## Verdict"]
    for k, val in memo.verdict.items():
        lines.append(f"- **{k}:** {R(val)}")
    lines += ["", "## What moved", *[f"- {R(x)}" for x in memo.what_moved]]
    lines += ["", "## Where", *[f"- {R(x)}" for x in memo.where]]
    if memo.why:
        lines += ["", "## Why", *[f"- {R(x)}" for x in memo.why]]
    lines += ["", "## Ruled out", *[f"- {R(x)}" for x in memo.ruled_out]]
    if memo.unverified_leads:
        lines += ["", "## Unverified leads", *[f"- {R(x)}" for x in memo.unverified_leads]]
    lines += [
        "",
        "## Appendix: evidence",
        "",
        "| ev_id | label | value | formula |",
        "|---|---|---|---|",
    ]
    for e in led.items.values():
        lines.append(f"| {e.ev_id} | {e.label} | {fmt(e)} | `{e.formula}` |")
    lines += [
        "",
        "## Appendix: agent trace",
        "",
        "| # | tool | args | ev_ids |",
        "|---|---|---|---|",
    ]
    for n, t in enumerate(run.trace, 1):
        lines.append(f"| {n} | {t.tool} | `{t.args}` | {len(t.ev_ids)} |")
    return "\n".join(lines) + "\n"
