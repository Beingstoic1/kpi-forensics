"""R8: the LLM agent in replay mode reproduces stored verdicts offline."""

from datetime import date
from pathlib import Path

import pytest

from kf.agent.engine import Investigation
from kf.agent.llm_agent import run_llm
from kf.config import day_index
from kf.generator import world as W
from kf.llm.client import CacheMiss, LLMResponse, ReplayClient, ToolCall


class Scripted:
    """Test double standing in for a provider: a fixed investigation plan."""

    model = "scripted"

    def __init__(self) -> None:
        self.step = 0

    def chat(self, system, messages, tools):  # type: ignore[no-untyped-def]
        if not tools:
            return LLMResponse(
                text='{"tldr": "Android 5.4 onboarding broke after the release.", "why": ["test_hypothesis confirmed app_version 5.4 ({{ev:0001}})."], "unverified_leads": []}',
                tokens_in=50,
                tokens_out=20,
            )
        plan = [
            ("check_completeness", {}),
            ("reconcile_client_server", {}),
            ("search_context", {"start": "2026-03-01", "end": "2026-03-08", "query": "android"}),
            ("drill_pair", {"dim_a": "platform", "dim_b": "app_version"}),
            ("test_hypothesis", {"segment_filter": {"platform": "android", "app_version": "5.4"}}),
            ("classify", {"run_id": "r"}),
        ]
        name, args = plan[min(self.step, len(plan) - 1)]
        self.step += 1
        return LLMResponse(
            tool_calls=[ToolCall(id=f"c{self.step}", name=name, args=args)],
            tokens_in=100,
            tokens_out=10,
        )


def _inv(base: W.BaseWorld) -> Investigation:
    d = date(2026, 3, 8)
    i = day_index(d)
    mods = W.Mods(
        shifts=[
            W.LogitShift(1, {"platform": ["android"], "app_version": ["5.4"]}, i - 1, i + 1, -3.0)
        ]
    )
    return Investigation(W.realize(base, mods), "activation_rate_48h", d)


def test_record_then_replay(base: W.BaseWorld, tmp_path: Path) -> None:
    rec = ReplayClient(Scripted(), "scripted", tmp_path, mode="record")
    run1, memo1, tok = run_llm(_inv(base), "r", rec)
    assert tok > 0 and run1.verdict is not None
    assert run1.verified == [{"platform": "android", "app_version": "5.4"}]
    assert run1.trace[-1].tool == "classify"
    rep = ReplayClient(None, "scripted", tmp_path, mode="replay")
    run2, memo2, _ = run_llm(_inv(base), "r", rep)
    assert rep.misses == 0 and rep.hits > 0
    assert run2.verdict == run1.verdict
    assert memo2.prose() == memo1.prose()


def test_replay_miss_raises(base: W.BaseWorld, tmp_path: Path) -> None:
    with pytest.raises(CacheMiss):
        run_llm(_inv(base), "r", ReplayClient(None, "scripted", tmp_path, mode="replay"))


def test_verdict_independent_of_llm_route(base: W.BaseWorld, tmp_path: Path) -> None:
    """R6: the class from classify does not depend on which tools the LLM called."""
    from kf.agent.deterministic import run_deterministic

    det = run_deterministic(_inv(base), "d").verdict
    llm, _, _ = run_llm(
        _inv(base), "r", ReplayClient(Scripted(), "scripted", tmp_path, mode="record")
    )
    assert det is not None and llm.verdict is not None
    assert (det.cls, det.confidence, det.action) == (
        llm.verdict.cls,
        llm.verdict.confidence,
        llm.verdict.action,
    )
