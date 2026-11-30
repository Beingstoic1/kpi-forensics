"""Provider-neutral LLM interface (SPEC §2): AnthropicClient, GeminiClient and a replay cache.
Model names come only from env vars (KF_AGENT_MODEL, KF_CHEAP_MODEL)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, Field

from kf import config


class ToolCall(BaseModel):
    id: str
    name: str
    args: dict[str, Any] = Field(default_factory=dict)


class LLMResponse(BaseModel):
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0


class Message(BaseModel):
    role: str  # user | assistant | tool
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None


class LLMClient(Protocol):
    model: str

    def chat(
        self, system: str, messages: list[Message], tools: list[dict[str, Any]]
    ) -> LLMResponse: ...


def model_from_env(kind: str = "cheap") -> str:
    var = "KF_AGENT_MODEL" if kind == "agent" else "KF_CHEAP_MODEL"
    model = os.environ.get(var)
    if not model:
        raise RuntimeError(f"set {var} to choose a model (no model names are hard-coded)")
    return model


def _json_schema(params: dict[str, str]) -> dict[str, Any]:
    types = {
        "string": {"type": "string"},
        "array": {"type": "array", "items": {"type": "string"}},
        "object": {"type": "object"},
    }
    return {"type": "object", "properties": {k: types[v] for k, v in params.items()}}


class AnthropicClient:
    def __init__(self, model: str | None = None, max_tokens: int = 1200) -> None:
        import anthropic

        self.model = model or model_from_env()
        self.max_tokens = max_tokens
        self._c = anthropic.Anthropic()

    def chat(
        self, system: str, messages: list[Message], tools: list[dict[str, Any]]
    ) -> LLMResponse:
        msgs: list[dict[str, Any]] = []
        for m in messages:
            if m.role == "tool":
                block = {"type": "tool_result", "tool_use_id": m.tool_call_id, "content": m.content}
                if msgs and msgs[-1]["role"] == "user" and isinstance(msgs[-1]["content"], list):
                    msgs[-1]["content"].append(block)
                else:
                    msgs.append({"role": "user", "content": [block]})
            elif m.role == "assistant":
                content: list[dict[str, Any]] = (
                    [{"type": "text", "text": m.content}] if m.content else []
                )
                content += [
                    {"type": "tool_use", "id": t.id, "name": t.name, "input": t.args}
                    for t in m.tool_calls
                ]
                msgs.append({"role": "assistant", "content": content})
            else:
                msgs.append({"role": "user", "content": m.content})
        resp = self._c.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            tools=[
                {
                    "name": t["name"],
                    "description": t["description"],
                    "input_schema": _json_schema(t["params"]),
                }
                for t in tools
            ],
            messages=msgs,
        )
        out = LLMResponse(tokens_in=resp.usage.input_tokens, tokens_out=resp.usage.output_tokens)
        for b in resp.content:
            if b.type == "text":
                out.text += b.text
            elif b.type == "tool_use":
                out.tool_calls.append(ToolCall(id=b.id, name=b.name, args=dict(b.input)))
        return out


class GeminiClient:
    def __init__(self, model: str | None = None) -> None:
        from google import genai

        self.model = model or model_from_env()
        self._c = genai.Client()

    def chat(
        self, system: str, messages: list[Message], tools: list[dict[str, Any]]
    ) -> LLMResponse:
        from google.genai import types

        contents = []
        for m in messages:
            if m.role == "tool":
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(
                                name=m.name or "tool", response={"result": m.content}
                            )
                        ],
                    )
                )
            elif m.role == "assistant":
                parts = [types.Part.from_text(text=m.content)] if m.content else []
                parts += [
                    types.Part.from_function_call(name=t.name, args=t.args) for t in m.tool_calls
                ]
                contents.append(types.Content(role="model", parts=parts))
            else:
                contents.append(
                    types.Content(role="user", parts=[types.Part.from_text(text=m.content)])
                )
        decls = [
            types.FunctionDeclaration(
                name=t["name"], description=t["description"], parameters=_json_schema(t["params"])
            )
            for t in tools
        ]
        resp = self._c.models.generate_content(
            model=self.model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system, tools=[types.Tool(function_declarations=decls)]
            ),
        )
        out = LLMResponse()
        um = resp.usage_metadata
        if um:
            out.tokens_in, out.tokens_out = (
                um.prompt_token_count or 0,
                um.candidates_token_count or 0,
            )
        for n, part in enumerate(resp.candidates[0].content.parts if resp.candidates else []):
            if part.function_call:
                out.tool_calls.append(
                    ToolCall(
                        id=f"call_{n}",
                        name=part.function_call.name,
                        args=dict(part.function_call.args or {}),
                    )
                )
            elif part.text:
                out.text += part.text
        return out


class CacheMiss(RuntimeError):
    pass


class ReplayClient:
    """Caches responses by sha256(model + prompt + tools) so CI runs offline (SPEC R8).
    mode='replay' never calls the inner client; mode='record' calls it on a miss and stores."""

    def __init__(
        self,
        inner: LLMClient | None,
        model: str,
        cache_dir: Path | None = None,
        mode: str = "replay",
    ) -> None:
        self.inner = inner
        self.model = model
        self.mode = mode
        self.dir = cache_dir or (config.EVAL_DIR / "llm_cache")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.hits = self.misses = 0

    @staticmethod
    def key(model: str, system: str, messages: list[Message], tools: list[dict[str, Any]]) -> str:
        blob = json.dumps(
            {
                "model": model,
                "system": system,
                "messages": [m.model_dump() for m in messages],
                "tools": tools,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(blob.encode()).hexdigest()

    def chat(
        self, system: str, messages: list[Message], tools: list[dict[str, Any]]
    ) -> LLMResponse:
        k = self.key(self.model, system, messages, tools)
        p = self.dir / f"{k}.json"
        if p.exists():
            self.hits += 1
            return LLMResponse.model_validate_json(p.read_text())
        self.misses += 1
        if self.mode == "replay" or self.inner is None:
            raise CacheMiss(f"no cached response for {k[:12]} (record with an API key first)")
        resp = self.inner.chat(system, messages, tools)
        p.write_text(resp.model_dump_json(indent=1))
        return resp


def make_client(provider: str, mode: str, kind: str = "cheap") -> ReplayClient:
    model = os.environ.get("KF_AGENT_MODEL" if kind == "agent" else "KF_CHEAP_MODEL", "unset-model")
    inner: LLMClient | None = None
    if mode == "record":
        inner = AnthropicClient(model) if provider == "anthropic" else GeminiClient(model)
    return ReplayClient(inner, model, mode=mode)
