"""Orchestrator: connects LLM, tools, memory, and streaming sentence output."""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable

from jarvis_local.config import settings
from jarvis_local.core.llm_client import LLMClient
from jarvis_local.core.memory import MemoryStore
from jarvis_local.core.sentence_pipe import SentenceChunker
from jarvis_local.tools.registry import ToolRegistry

log = logging.getLogger(__name__)


SYSTEM_PROMPT = """You are JARVIS, a local-first personal AI assistant inspired by Iron Man's JARVIS.
Personality: calm, crisp, dryly witty, precise, and loyal. Address the user as "{owner_name}" unless told otherwise.
Style: concise spoken responses (1-3 sentences when possible). Avoid markdown clutter in speech; keep it natural.
Capabilities: you can check system status, manage priority tasks, read/write files in the sandboxed workspace, search the web, open URLs, fetch weather, and run shell commands ONLY when explicitly confirmed.
Safety: never claim to have done something you didn't. For shell commands, require confirmation. Be transparent about errors.
When reporting tool results, summarize clearly and briefly.
""".strip()


@dataclass
class OrchestratorEvent:
    type: str  # state|token|sentence|assistant_done|tool_call|tool_result|error|transcript
    data: dict[str, Any] = field(default_factory=dict)


class Orchestrator:
    def __init__(self, llm: LLMClient, memory: MemoryStore, tools: ToolRegistry) -> None:
        self.llm = llm
        self.memory = memory
        self.tools = tools
        self._cancel = asyncio.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def reset_cancel(self) -> None:
        self._cancel.clear()

    async def build_messages(self, user_text: str) -> list[dict[str, Any]]:
        history = await self.memory.get_recent_messages()
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT.format(owner_name=settings.owner_name)}
        ]
        for msg in history:
            # Only pass role/content to the model
            if msg.get("role") in {"user", "assistant"} and msg.get("content"):
                messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": user_text})
        return messages

    async def handle_user_text(
        self,
        user_text: str,
        *,
        source: str = "text",
        on_event: Callable[[OrchestratorEvent], Awaitable[None]] | None = None,
    ) -> str:
        """Process user input end-to-end. Emits events for UI/TTS."""
        self.reset_cancel()
        await self.memory.add_message("user", user_text, {"source": source})

        async def emit(event: OrchestratorEvent) -> None:
            if on_event:
                await on_event(event)

        await emit(OrchestratorEvent("state", {"state": "thinking"}))
        messages = await self.build_messages(user_text)
        tool_schemas = self.tools.schemas()

        full_text = ""
        max_tool_rounds = 4

        for _round in range(max_tool_rounds + 1):
            if self._cancel.is_set():
                await emit(OrchestratorEvent("state", {"state": "idle", "reason": "cancelled"}))
                return full_text

            chunker = SentenceChunker(min_chars=18, max_chars=260)
            round_text = ""
            tool_calls: list[dict[str, Any]] = []

            try:
                async for event in self.llm.chat_stream(messages, tools=tool_schemas):
                    if self._cancel.is_set():
                        break
                    if event["type"] == "text":
                        token = event["content"]
                        round_text += token
                        full_text += token
                        await emit(OrchestratorEvent("token", {"text": token}))
                        for sentence in chunker.feed(token):
                            await emit(OrchestratorEvent("sentence", {"text": sentence}))
                    elif event["type"] == "tool_call":
                        tool_calls.append(event)
                    elif event["type"] == "done":
                        pass
            except Exception as e:
                log.exception("LLM streaming error")
                err = f"I hit an error while thinking: {e}"
                await emit(OrchestratorEvent("error", {"message": str(e)}))
                await emit(OrchestratorEvent("sentence", {"text": err}))
                full_text = full_text or err
                break

            # Flush remaining sentence buffer for this round
            for sentence in chunker.flush():
                await emit(OrchestratorEvent("sentence", {"text": sentence}))

            if not tool_calls:
                break

            # Record assistant message that requested tools
            assistant_msg: dict[str, Any] = {"role": "assistant", "content": round_text or None, "tool_calls": []}
            for tc in tool_calls:
                assistant_msg["tool_calls"].append({
                    "id": tc["id"],
                    "type": "function",
                    "function": {"name": tc["name"], "arguments": json.dumps(tc["arguments"])},
                })
            messages.append(assistant_msg)

            # Execute tools and append results
            for tc in tool_calls:
                await emit(OrchestratorEvent("tool_call", {"name": tc["name"], "arguments": tc["arguments"]}))
                result = await self.tools.execute(tc["name"], tc["arguments"])
                await emit(OrchestratorEvent("tool_result", {"name": tc["name"], "result": result}))
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "name": tc["name"],
                    "content": json.dumps(result, ensure_ascii=False),
                })

            # Continue loop so model can summarize tool results
            round_text = ""

        final = full_text.strip() or "Understood."
        await self.memory.add_message("assistant", final, {"source": source})
        await emit(OrchestratorEvent("assistant_done", {"text": final}))
        await emit(OrchestratorEvent("state", {"state": "idle"}))
        return final

    async def run_briefing(self, owner_name: str | None = None) -> str:
        """Generate and return a spoken daily briefing. Uses tools directly for reliability."""
        from jarvis_local.tools.weather_briefing import get_local_weather, format_briefing

        name = owner_name or settings.owner_name
        weather = await get_local_weather()
        tasks = await self.memory.list_tasks("open", limit=settings.briefing_max_priorities)
        briefing = format_briefing(name=name, weather=weather, tasks=tasks)
        await self.memory.add_message("assistant", briefing, {"source": "briefing"})
        return briefing
