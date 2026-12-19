"""Async client for Ollama's OpenAI-compatible API.

Uses httpx directly (no OpenAI SDK) to keep the stack small and avoid native
extension issues on locked-down Windows machines.
"""
from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator

import httpx

from jarvis_local.config import settings

log = logging.getLogger(__name__)


class LLMClient:
    def __init__(self) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.ollama_model

    def _payload(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        stream: bool,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": settings.llm_temperature,
            "max_tokens": settings.llm_max_tokens,
            "stream": stream,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        return payload

    async def warm_model(self) -> None:
        """Pre-warm the model so first real request is fast."""
        try:
            base = self.base_url.replace("/v1", "")
            # Ollama's native API parses keep_alive as a Go duration. "-1" is
            # shorthand we expose in .env; translate it to "-1m" (load forever).
            keep_alive = settings.ollama_keep_alive
            if keep_alive.strip() == "-1":
                keep_alive = "-1m"
            async with httpx.AsyncClient(timeout=30.0) as http:
                await http.post(
                    f"{base}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": "ping",
                        "keep_alive": keep_alive,
                        "stream": False,
                    },
                )
            log.info("Model %s warmed (keep_alive=%s)", self.model, settings.ollama_keep_alive)
        except Exception as e:
            log.warning("Model warm-up failed (Ollama may not be running yet): %s", e)

    async def chat_stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Yield text deltas and accumulated tool calls from a streaming completion."""
        payload = self._payload(messages, tools, stream=True)
        tool_calls: dict[int, dict[str, Any]] = {}
        done_emitted = False

        async with httpx.AsyncClient(timeout=settings.llm_request_timeout) as http:
            async with http.stream("POST", f"{self.base_url}/chat/completions", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if raw == "[DONE]":
                        break
                    try:
                        chunk = json.loads(raw)
                    except json.JSONDecodeError:
                        continue

                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    delta = choice.get("delta") or {}
                    finish = choice.get("finish_reason")

                    content = delta.get("content")
                    if content:
                        yield {"type": "text", "content": content}

                    for tc in delta.get("tool_calls") or []:
                        idx = int(tc.get("index", 0))
                        if idx not in tool_calls:
                            tool_calls[idx] = {"id": tc.get("id") or "", "name": "", "arguments": ""}
                        if tc.get("id"):
                            tool_calls[idx]["id"] = tc["id"]
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            tool_calls[idx]["name"] = fn["name"]
                        if fn.get("arguments"):
                            tool_calls[idx]["arguments"] += fn["arguments"]

                    if finish == "tool_calls" and tool_calls:
                        for tc in tool_calls.values():
                            try:
                                args = json.loads(tc["arguments"]) if tc["arguments"] else {}
                            except json.JSONDecodeError:
                                args = {"_raw": tc["arguments"]}
                            yield {"type": "tool_call", "id": tc["id"], "name": tc["name"], "arguments": args}
                        tool_calls.clear()

                    if finish in ("stop", "length") and not done_emitted:
                        done_emitted = True
                        yield {"type": "done"}

        if not done_emitted:
            # Flush any remaining tool calls and signal completion.
            for tc in tool_calls.values():
                try:
                    args = json.loads(tc["arguments"]) if tc["arguments"] else {}
                except json.JSONDecodeError:
                    args = {"_raw": tc["arguments"]}
                yield {"type": "tool_call", "id": tc["id"], "name": tc["name"], "arguments": args}
            yield {"type": "done"}

    async def chat_complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Non-streaming completion, kept for tool follow-ups if needed."""
        payload = self._payload(messages, tools, stream=False)
        async with httpx.AsyncClient(timeout=settings.llm_request_timeout) as http:
            resp = await http.post(f"{self.base_url}/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()

        message = (data.get("choices") or [{}])[0].get("message") or {}
        result: dict[str, Any] = {"content": message.get("content") or "", "tool_calls": []}
        for tc in message.get("tool_calls") or []:
            fn = tc.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"_raw": fn.get("arguments")}
            result["tool_calls"].append(
                {"id": tc.get("id"), "name": fn.get("name"), "arguments": args}
            )
        return result
