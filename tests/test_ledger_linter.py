"""R5: adversarial linter cases; the fallback path works."""

import pytest

from kf.ledger.linter import lint

ALLOW = {"7.3", "2026-03-18", "BIN_R4", "activation_rate_48h", "S07_ios", "route_2", "51"}


@pytest.mark.parametrize(
    "text",
    [
        "Activation fell 6% on iOS.",
        "Activation fell ~6 points.",
        "Activation fell six percent.",
        "About a third of the drop is iOS.",
        "Declines doubled overnight.",
        "Roughly half of users were affected.",
        "The rate moved by {{ev:0001}} or 0.4 pp.",
        "Twice as many failures as usual.",
        "A 3x spike in code 05.",
    ],
)
def test_rejects(text: str) -> None:
    assert lint(text, ALLOW), text


@pytest.mark.parametrize(
    "text",
    [
        "iOS 7.3 lost client events on 2026-03-18 ({{ev:0012}}).",
        "BIN_R4 online declines explain {{ev:0003}} of the move.",
        "activation_rate_48h fell {{ev:0001}} vs baseline {{ev:0002}}.",
        "Decline code 51 rose on route_2.",
        "One segment explains the move.",
    ],
)
def test_accepts(text: str) -> None:
    assert lint(text, ALLOW) == [], text


def test_placeholder_digits_are_not_violations() -> None:
    assert lint("{{ev:0042}} {{ev:9999}}", set()) == []


def test_fallback_to_template(base) -> None:  # type: ignore[no-untyped-def]
    """An LLM that keeps writing digits is replaced by the template memo after 2 retries."""
    from datetime import date

    from kf.agent.engine import Investigation
    from kf.agent.llm_agent import run_llm
    from kf.generator import world as W
    from kf.llm.client import LLMResponse, ToolCall

    class Stubborn:
        model = "stub"

        def chat(self, system, messages, tools):  # type: ignore[no-untyped-def]
            if tools:
                return LLMResponse(tool_calls=[ToolCall(id="c1", name="classify", args={})])
            return LLMResponse(
                text='{"tldr": "Activation fell 6% today.", "why": [], "unverified_leads": []}'
            )

    inv = Investigation(W.realize(base), "activation_rate_48h", date(2026, 3, 11))
    run, memo, _ = run_llm(inv, "t", Stubborn())
    assert memo.source == "template" and memo.lint_violations == []
    assert len(run.lint_log) == 3


def test_signed_calendar_keys_are_single_tokens() -> None:
    # 'payday+1' is a categorical calendar key; '+' must not split it into a bare digit
    assert lint("Calendar: payday+1; inside band: yes.", {"payday+1"}) == []
    assert lint("Calendar: payday-1.", {"payday-1"}) == []
    # a signed number that is not allowlisted is still a violation
    assert [v.token for v in lint("rate fell by +5 today", {"payday+1"})] == ["+5"]
