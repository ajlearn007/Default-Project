"""SQLite-backed memory: conversation history and priority tasks."""
from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jarvis_local.config import DB_PATH, settings


_SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    meta TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    priority INTEGER NOT NULL DEFAULT 3,
    due_date TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, priority DESC);
"""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryStore:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = str(db_path)
        self._lock = asyncio.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    # ---- Messages ----
    async def add_message(self, role: str, content: str, meta: dict[str, Any] | None = None) -> int:
        async with self._lock:
            return await asyncio.to_thread(self._add_message_sync, role, content, meta)

    def _add_message_sync(self, role: str, content: str, meta: dict[str, Any] | None) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO messages (role, content, meta, created_at) VALUES (?, ?, ?, ?)",
                (role, content, json.dumps(meta) if meta else None, _utcnow()),
            )
            return int(cur.lastrowid)

    async def get_recent_messages(self, limit: int | None = None) -> list[dict[str, Any]]:
        limit = limit or settings.max_history_messages
        async with self._lock:
            return await asyncio.to_thread(self._get_recent_messages_sync, limit)

    def _get_recent_messages_sync(self, limit: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT role, content, meta, created_at FROM messages ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        rows = list(reversed(rows))
        out: list[dict[str, Any]] = []
        for r in rows:
            item: dict[str, Any] = {"role": r["role"], "content": r["content"]}
            if r["meta"]:
                try:
                    item["meta"] = json.loads(r["meta"])
                except json.JSONDecodeError:
                    pass
            item["created_at"] = r["created_at"]
            out.append(item)
        return out

    async def clear_messages(self) -> None:
        async with self._lock:
            await asyncio.to_thread(self._clear_messages_sync)

    def _clear_messages_sync(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM messages")

    # ---- Tasks / priorities ----
    async def add_task(self, title: str, priority: int = 3, due_date: str | None = None) -> dict[str, Any]:
        async with self._lock:
            return await asyncio.to_thread(self._add_task_sync, title, priority, due_date)

    def _add_task_sync(self, title: str, priority: int, due_date: str | None) -> dict[str, Any]:
        now = _utcnow()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO tasks (title, status, priority, due_date, created_at, updated_at) VALUES (?, 'open', ?, ?, ?, ?)",
                (title, priority, due_date, now, now),
            )
            task_id = int(cur.lastrowid)
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row)

    async def list_tasks(self, status: str = "open", limit: int = 10) -> list[dict[str, Any]]:
        async with self._lock:
            return await asyncio.to_thread(self._list_tasks_sync, status, limit)

    def _list_tasks_sync(self, status: str, limit: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status == "all":
                rows = conn.execute(
                    "SELECT * FROM tasks ORDER BY status ASC, priority DESC, id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM tasks WHERE status = ? ORDER BY priority DESC, id DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
        return [dict(r) for r in rows]

    async def complete_task(self, task_id: int) -> bool:
        async with self._lock:
            return await asyncio.to_thread(self._complete_task_sync, task_id)

    def _complete_task_sync(self, task_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE tasks SET status='done', updated_at=? WHERE id=? AND status!='done'",
                (_utcnow(), task_id),
            )
            return cur.rowcount > 0

    async def delete_task(self, task_id: int) -> bool:
        async with self._lock:
            return await asyncio.to_thread(self._delete_task_sync, task_id)

    def _delete_task_sync(self, task_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
            return cur.rowcount > 0
