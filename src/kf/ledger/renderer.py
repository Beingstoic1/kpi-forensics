"""Placeholder renderer (SPEC R4): {{ev:NNNN}} -> formatted ledger value."""

from __future__ import annotations

import re

from kf.ledger.evidence import Evidence, Ledger

PLACEHOLDER = re.compile(r"\{\{ev:(\d{4})\}\}")


def fmt(e: Evidence) -> str:
    v = e.value
    if e.unit == "pct":
        return f"{v * 100:.1f}%"
    if e.unit == "pp":
        return f"{v * 100:+.1f} pp"
    if e.unit == "count":
        return f"{round(v):,}"
    if e.unit == "z":
        return f"{v:+.1f}σ"
    if e.unit == "hours":
        return f"{v:.0f}h"
    return f"{v:.2f}"


class UnknownEvidence(KeyError):
    pass


def render(text: str, ledger: Ledger) -> str:
    def sub(m: re.Match[str]) -> str:
        ev = m.group(1)
        if ev not in ledger:
            raise UnknownEvidence(ev)
        return fmt(ledger.get(ev))

    return PLACEHOLDER.sub(sub, text)


def render_html_spans(text: str, ledger: Ledger) -> str:
    """Same as render, but wraps each value so the web app can show ev_id/formula on hover."""

    def sub(m: re.Match[str]) -> str:
        e = ledger.get(m.group(1))
        return f"[[{e.ev_id}|{fmt(e)}]]"

    return PLACEHOLDER.sub(sub, text)


def placeholders(text: str) -> list[str]:
    return PLACEHOLDER.findall(text)
