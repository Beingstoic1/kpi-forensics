"""LLM agent loop (SPEC §7.2, §7.4). The LLM routes tools, forms hypotheses and writes memo prose
with placeholders only. Verdicts come from `classify` (R6); prose passes the linter (R5)."""

from __future__ import annotations

import json
import re
from typing import Any

from kf.agent.engine import Investigation
from kf.agent.tools import TOOL_SPECS, Run, compact
from kf.engine_config import cfg
from kf.ledger.linter import lint
from kf.llm.client import LLMClient, Message
from kf.memo.memo import Memo, template_memo

RULES = """R1 All math is deterministic Python/SQL. The LLM never computes, estimates, rounds or converts a number.
R2 The LLM never sees raw rows. It only receives typed tool outputs (Pydantic v2 models).
R3 Evidence ledger. Every number a tool produces is registered as Evidence{ev_id, label, value, unit, formula, inputs_hash, sql_or_code_ref, created_by_tool}. Tool outputs show values to the LLM with their ev_id.
R4 Placeholder-only output. LLM prose references numbers only as {{ev:0042}}. A renderer substitutes formatted values (pct to 1dp, pp to 1dp, counts with thousands separators).
R5 Number linter (hard gate). After generation, scan the LLM's raw text. Any digit outside a {{ev:NNNN}} placeholder fails, unless it appears in a run-specific allowlist built from categorical values in tool outputs (app versions like 7.3, ISO dates, BIN-range labels). On failure: regenerate (max 2 retries), then fall back to the deterministic template memo. Log every violation.
R6 Verdicts are deterministic. Classification, confidence and recommended action come from the decision table. The LLM may explain or order them but cannot override them.
R7 Hypotheses must be verified. An LLM hypothesis appears in the "Root cause" section only if a test_hypothesis tool call returned evidence supporting it. Anything else goes under "Unverified leads"."""

SYSTEM = f"""You are KPI Forensics, a root-cause analyst for fintech product metrics. Rules (verbatim):
{RULES}

How to work:
- Tool results are compact JSON. A number appears as {{"ev":"0042","v":0.123,"u":"pct"}}. You may READ v to reason, but you may only WRITE it as {{{{ev:0042}}}}.
- Triage first (completeness, reconciliation, anomaly, calendar), then decompose and localize. Use search_context for deploys, experiments, campaigns and vendor incidents near the date, and drill the segments they name.
- Confirm every hypothesis with test_hypothesis before you rely on it. A context event that coincides with the date is not evidence by itself.
- You have at most {{budget}} tool calls. classify must be your final call.
- Never write digits or number words (no "6%", "six percent", "a third", "doubled"). Categorical labels such as versions, dates and BIN labels are fine."""

MEMO_PROMPT = """Write the memo prose as JSON with keys "tldr" (one sentence), "why" (list of short bullets citing verified evidence and context event IDs) and "unverified_leads" (list of short bullets).
Use only {{ev:NNNN}} placeholders for numbers. The verdict is fixed: class {cls}, action "{action}". Explain it; do not change it.
Verified segments: {verified}. Unverified hypotheses: {unverified}. Return only the JSON object."""


def _tools() -> list[dict[str, Any]]:
    return [{"name": n, **spec} for n, spec in TOOL_SPECS.items()]


def _parse_json(text: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in memo response")
    out: dict[str, Any] = json.loads(m.group(0))
    return out


def run_llm(inv: Investigation, run_id: str, client: LLMClient) -> tuple[Run, Memo, int]:
    run = Run(inv, run_id)
    budget = int(cfg()["agent"]["max_tool_calls"])
    system = SYSTEM.replace("{budget}", str(budget))
    alert = run.call("get_alert", {"alert_id": run_id})
    messages = [
        Message(
            role="user",
            content=f"Investigate alert {run_id}. Window of data ends {inv.world.as_of.date().isoformat()}.\nget_alert -> {compact(alert)}",
        )
    ]
    tokens = 0
    calls = 1
    tools = _tools()
    while calls < budget and run.verdict is None:
        resp = client.chat(system, messages, tools)
        tokens += resp.tokens_in + resp.tokens_out
        messages.append(Message(role="assistant", content=resp.text, tool_calls=resp.tool_calls))
        if not resp.tool_calls:
            messages.append(
                Message(role="user", content="Call a tool. classify must be the final call.")
            )
            continue
        for tc in resp.tool_calls:
            if calls >= budget - 1 and tc.name != "classify":
                content = json.dumps({"error": "tool budget exhausted; call classify now"})
            else:
                try:
                    content = compact(
                        run.call(tc.name, tc.args, tokens=resp.tokens_in + resp.tokens_out)
                    )
                except Exception as exc:  # tool errors go back to the model, not up the stack
                    content = json.dumps({"error": f"{type(exc).__name__}: {exc}"})
                calls += 1
            messages.append(Message(role="tool", content=content, tool_call_id=tc.id, name=tc.name))
            if run.verdict is not None:
                break
    if run.verdict is None:
        run.call("classify", {"run_id": run_id})
    memo = template_memo(run)
    v = run.verdict
    assert v is not None
    prompt = MEMO_PROMPT.format(
        cls=v.cls,
        action=v.action,
        verified=run.verified or "none",
        unverified=run.unverified or "none",
    )
    allow = run.allowlist()
    mmsgs = [*messages, Message(role="user", content=prompt)]
    violations_log: list[Any] = []
    for _attempt in range(int(cfg()["agent"]["max_memo_retries"]) + 1):
        resp = client.chat(system, mmsgs, [])
        tokens += resp.tokens_in + resp.tokens_out
        try:
            data = _parse_json(resp.text)
            cand = memo.model_copy(deep=True)
            cand.tldr = str(data.get("tldr", memo.tldr))
            cand.why = [str(x) for x in data.get("why", [])] or memo.why
            cand.unverified_leads = [
                str(x) for x in data.get("unverified_leads", [])
            ] or memo.unverified_leads
            cand.source = "llm"
            viol = lint("\n".join([cand.tldr, *cand.why, *cand.unverified_leads]), allow)
            bad_ph = [
                p for p in re.findall(r"\{\{ev:(\d{4})\}\}", cand.prose()) if p not in run.ledger
            ]
        except (ValueError, json.JSONDecodeError) as exc:
            violations_log.append(str(exc))
            mmsgs += [
                Message(role="assistant", content=resp.text),
                Message(role="user", content="Return only the JSON object."),
            ]
            continue
        if not viol and not bad_ph:
            cand.lint_violations = []
            run.lint_log = violations_log
            return run, cand, tokens
        violations_log.append(
            [x.model_dump() for x in viol] + [{"kind": "unknown_ev", "token": p} for p in bad_ph]
        )
        fix = "; ".join(f"{x.kind}: {x.token}" for x in viol) + (
            "; unknown ev ids: " + ", ".join(bad_ph) if bad_ph else ""
        )
        mmsgs += [
            Message(role="assistant", content=resp.text),
            Message(
                role="user", content=f"Linter violations: {fix}. Rewrite with placeholders only."
            ),
        ]
    run.lint_log = violations_log
    memo.why = [
        *memo.why,
        "LLM prose rejected by the number linter after retries; deterministic template used (violations logged in the run).",
    ]
    memo.lint_violations = lint(memo.prose(), allow)
    return run, memo, tokens
