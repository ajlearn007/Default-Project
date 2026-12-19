"""Sandboxed system operations: telemetry, workspace files, shell, and web search."""
from __future__ import annotations

import asyncio
import html
import logging
import re
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import httpx
import psutil

from jarvis_local.config import WORKSPACE_DIR, settings

log = logging.getLogger(__name__)


def _safe_workspace_path(rel: str) -> Path:
    """Resolve a relative path and ensure it stays inside WORKSPACE_DIR."""
    candidate = (WORKSPACE_DIR / rel).resolve()
    root = WORKSPACE_DIR.resolve()
    if candidate != root and root not in candidate.parents:
        raise PermissionError("Path escapes the sandboxed workspace.")
    return candidate


async def get_telemetry() -> dict[str, Any]:
    def _collect() -> dict[str, Any]:
        cpu = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage(str(WORKSPACE_DIR))
        data: dict[str, Any] = {
            "cpu_percent": round(cpu, 1),
            "memory": {"total_gb": round(mem.total / 1e9, 2), "used_percent": round(mem.percent, 1)},
            "disk": {"total_gb": round(disk.total / 1e9, 2), "used_percent": round(disk.percent, 1)},
        }
        try:
            battery = psutil.sensors_battery()
            if battery:
                data["battery"] = {"percent": round(battery.percent, 1), "plugged": bool(battery.power_plugged)}
                if battery.secsleft not in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN):
                    data["battery"]["seconds_left"] = int(battery.secsleft)
        except Exception:
            pass
        return data

    return await asyncio.to_thread(_collect)


async def list_directory(path: str = ".") -> dict[str, Any]:
    target = _safe_workspace_path(path)
    if not target.exists() or not target.is_dir():
        return {"error": "Directory not found."}
    entries = []
    for child in sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
        try:
            rel = child.relative_to(WORKSPACE_DIR.resolve()).as_posix()
        except ValueError:
            rel = child.name
        entries.append({"name": rel, "type": "dir" if child.is_dir() else "file", "size": child.stat().st_size if child.is_file() else None})
    return {"path": path, "entries": entries[:200]}


async def read_file(path: str, max_chars: int = 20000) -> dict[str, Any]:
    target = _safe_workspace_path(path)
    if not target.is_file():
        return {"error": "File not found."}
    try:
        text = await asyncio.to_thread(target.read_text, encoding="utf-8")
    except UnicodeDecodeError:
        return {"error": "File is not UTF-8 text."}
    return {"path": path, "content": text[:max_chars], "truncated": len(text) > max_chars}


async def write_file(path: str, content: str) -> dict[str, Any]:
    target = _safe_workspace_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(target.write_text, content, encoding="utf-8")
    return {"path": path, "bytes_written": len(content.encode("utf-8"))}


async def run_shell(command: str, confirm: bool = False, timeout: float = 30.0) -> dict[str, Any]:
    """Run a shell command inside the workspace. Requires confirm=True explicitly."""
    if settings.shell_confirmation_required and not confirm:
        return {
            "requires_confirmation": True,
            "message": f"Shell execution requires confirmation. Ask the user to confirm this command: {command}",
            "command": command,
        }
    proc = await asyncio.create_subprocess_shell(
        command,
        cwd=str(WORKSPACE_DIR),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return {"ok": False, "error": f"Command timed out after {timeout}s"}
    return {
        "returncode": proc.returncode,
        "stdout": stdout.decode("utf-8", errors="replace")[:20000],
        "stderr": stderr.decode("utf-8", errors="replace")[:5000],
    }


async def web_search(query: str, max_results: int = 5) -> dict[str, Any]:
    """DuckDuckGo HTML scrape — no API key required."""
    url = f"https://html.duckduckgo.com/html/?q={quote(query)}"
    headers = {"User-Agent": "Mozilla/5.0 (compatible; JARVIS-Local/1.0)"}
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers=headers) as client:
            resp = await client.get(url)
            resp.raise_for_status()
    except Exception as e:
        return {"error": f"Search request failed: {e}"}

    results = []
    for match in re.finditer(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', resp.text, re.S):
        href = html.unescape(match.group(1))
        title = re.sub(r"<[^>]+>", "", match.group(2))
        title = html.unescape(title).strip()
        if "uddg=" in href:
            from urllib.parse import parse_qs
            href = parse_qs(urlparse(href).query).get("uddg", [href])[0]
        results.append({"title": title, "url": href})
        if len(results) >= max_results:
            break
    return {"query": query, "results": results}


async def open_url(url: str) -> dict[str, Any]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return {"ok": False, "error": "Only http/https URLs are allowed."}
    await asyncio.to_thread(webbrowser.open, url)
    return {"opened": url}
