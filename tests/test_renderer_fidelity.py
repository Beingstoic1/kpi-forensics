"""R4: every rendered value equals its ledger value after formatting."""

import re
from datetime import date

from kf.agent.deterministic import run_deterministic
from kf.agent.engine import Investigation
from kf.generator import world as W
from kf.ledger.evidence import Ledger
from kf.ledger.renderer import fmt, render
from kf.memo.memo import template_memo, to_markdown


def test_formats() -> None:
    led = Ledger()
    a = led.register("rate", 0.12345, "pct", "f", {}, "r", "t")
    b = led.register("delta", -0.0345, "pp", "f", {}, "r", "t")
    c = led.register("n", 1234567.0, "count", "f", {}, "r", "t")
    assert render(f"{{{{ev:{a}}}}} {{{{ev:{b}}}}} {{{{ev:{c}}}}}", led) == "12.3% -3.5 pp 1,234,567"


def test_dedupe_and_hash_stability() -> None:
    led = Ledger()
    x = led.register("rate", 0.5, "pct", "f", {"a": 1}, "r", "t")
    assert led.register("rate", 0.5, "pct", "f", {"a": 1}, "r", "t") == x
    assert led.register("rate", 0.5, "pct", "f", {"a": 2}, "r", "t") != x


def test_memo_numbers_match_ledger(world: W.World) -> None:
    inv = Investigation(world, "activation_rate_48h", date(2026, 3, 11))
    run = run_deterministic(inv, "fid")
    memo = template_memo(run)
    for ev in re.findall(r"\{\{ev:(\d{4})\}\}", memo.prose()):
        e = run.ledger.get(ev)
        assert render("{{ev:" + ev + "}}", run.ledger) == fmt(e)
    md = to_markdown(memo, run)
    assert "{{ev:" not in md
    assert memo.lint_violations == []
