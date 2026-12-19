"""Local tool registry with safe, sandboxed tool implementations."""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Awaitable, Callable

from jarvis_local.config import WORKSPACE_DIR, settings
from jarvis_local.core.memory import MemoryStore
from jarvis_local.tools.system_ops import (
    get_telemetry,
    list_directory,
    read_file,
    run_shell,
    web_search,
    write_file,
)

log = logging.getLogger(__name__)

ToolFn = Callable[..., Awaitable[dict[str, Any]]]


class ToolRegistry:
    def __init__(self, memory: MemoryStore) -> None:
        self.memory = memory
        self._tools: dict[str, dict[str, Any]] = {}
        self._register_defaults()

    def _register(
        self,
        name: str,
        description: str,
        parameters: dict[str, Any],
        fn: ToolFn,
    ) -> None:
        self._tools[name] = {
            "description": description,
            "parameters": parameters,
            "fn": fn,
        }

    def _register_defaults(self) -> None:
        self._register(
            "get_telemetry",
            "Get current CPU, RAM, and battery telemetry.",
            {"type": "object", "properties": {}, "additionalProperties": False},
            lambda **_: get_telemetry(),
        )
        self._register(
            "list_workspace",
            "List files in the sandboxed workspace directory.",
            {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Relative path within workspace", "default": "."}},
                "additionalProperties": False,
            },
            lambda path=".": list_directory(path),
        )
        self._register(
            "read_workspace_file",
            "Read a text file from the sandboxed workspace.",
            {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Relative path within workspace"}},
                "required": ["path"],
                "additionalProperties": False,
            },
            lambda path: read_file(path),
        )
        self._register(
            "write_workspace_file",
            "Write text to a file in the sandboxed workspace.",
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
                "additionalProperties": False,
            },
            lambda path, content: write_file(path, content),
        )
        self._register(
            "add_priority_task",
            "Add a new priority task to the local task list.",
            {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "priority": {"type": "integer", "description": "1=high, 5=low", "minimum": 1, "maximum": 5, "default": 3},
                    "due_date": {"type": "string", "description": "Optional ISO date YYYY-MM-DD"},
                },
                "required": ["title"],
                "additionalProperties": False,
            },
            self._add_task,
        )
        self._register(
            "list_priority_tasks",
            "List open priority tasks ordered by priority.",
            {
                "type": "object",
                "properties": {"limit": {"type": "integer", "default": 10}},
                "additionalProperties": False,
            },
            self._list_tasks,
        )
        self._register(
            "complete_priority_task",
            "Mark a priority task as done by its ID.",
            {
                "type": "object",
                "properties": {"task_id": {"type": "integer"}},
                "required": ["task_id"],
                "additionalProperties": False,
            },
            self._complete_task,
        )
        self._register(
            "web_search",
            "Search the web via DuckDuckGo HTML (no API key) and return top results.",
            {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
                "additionalProperties": False,
            },
            lambda query: web_search(query, settings.web_search_results),
        )
        self._register(
            "open_url",
            "Open a URL in the default browser. Only http/https are allowed.",
            {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
                "additionalProperties": False,
            },
            self._open_url,
        )
        self._register(
            "run_shell",
            "Execute a shell command inside the workspace. Requires explicit confirmation.",
            {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "confirm": {"type": "boolean", "description": "Must be true to actually execute", "default": False},
                },
                "required": ["command", "confirm"],
                "additionalProperties": False,
            },
            lambda command, confirm=False: run_shell(command, confirm=confirm),
        )

    def schemas(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": spec["description"],
                    "parameters": spec["parameters"],
                },
            }
            for name, spec in self._tools.items()
        ]

    async def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        spec = self._tools.get(name)
        if not spec:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        try:
            result = spec["fn"](**arguments)
            if asyncio.iscoroutine(result):
                result = await result
            return {"ok": True, "result": result}
        except TypeError as e:
            return {"ok": False, "error": f"Bad arguments for {name}: {e}"}
        except Exception as e:
            log.exception("Tool %s failed", name)
            return {"ok": False, "error": str(e)}

    # ---- memory-backed tools ----
    async def _add_task(self, title: str, priority: int = 3, due_date: str | None = None) -> dict[str, Any]:
        return await self.memory.add_task(title, priority, due_date)

    async def _list_tasks(self, limit: int = 10) -> dict[str, Any]:
        tasks = await self.memory.list_tasks("open", limit)
        return {"tasks": tasks}

    async def _complete_task(self, task_id: int) -> dict[str, Any]:
        ok = await self.memory.complete_task(task_id)
        return {"completed": ok, "task_id": task_id}

    @staticmethod
    async def _open_url(url: str) -> dict[str, Any]:
        from urllib.parse import urlparse

        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return {"ok": False, "error": "Only http/https URLs are allowed."}
        import webbrowser

        await asyncio.to_thread(webbrowser.open, url)
        return {"opened": url}
