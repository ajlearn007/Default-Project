"""Sentence chunker: buffers streaming tokens and emits complete sentences for low-latency TTS."""
from __future__ import annotations

import re
from typing import AsyncIterator


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|(?<=[.!?])$")
# Also break on colons/newlines for list-like responses, but only if chunk is long enough
_SOFT_BREAK = re.compile(r"(?<=[:;\n])\s+")


class SentenceChunker:
    """Accumulates text and yields speakable sentence chunks."""

    def __init__(self, min_chars: int = 20, max_chars: int = 240) -> None:
        self.min_chars = min_chars
        self.max_chars = max_chars
        self._buffer = ""

    def feed(self, text: str) -> list[str]:
        self._buffer += text
        return self._drain(force=False)

    def flush(self) -> list[str]:
        return self._drain(force=True)

    def _drain(self, force: bool) -> list[str]:
        out: list[str] = []
        while True:
            chunk = self._try_extract(force=force and not out)
            if chunk is None:
                # On force, emit whatever remains
                if force and self._buffer.strip():
                    out.append(self._buffer.strip())
                    self._buffer = ""
                break
            out.append(chunk)
            if not self._buffer:
                break
            # After first forced extraction, keep forcing remainder
            if force:
                continue
        # If forcing and buffer still has remnants
        if force and self._buffer.strip():
            out.append(self._buffer.strip())
            self._buffer = ""
        return out

    def _try_extract(self, force: bool) -> str | None:
        buf = self._buffer
        if not buf:
            return None

        # Prefer hard sentence boundaries
        match = None
        for m in _SENTENCE_END.finditer(buf):
            end = m.end()
            candidate = buf[:end].strip()
            if len(candidate) >= self.min_chars:
                match = end
                break
        if match is not None:
            chunk = buf[:match].strip()
            self._buffer = buf[match:].lstrip()
            return chunk

        # Soft break for long buffers
        if len(buf) >= self.max_chars:
            # try soft break near the limit
            window = buf[: self.max_chars]
            soft = list(_SOFT_BREAK.finditer(window))
            if soft:
                cut = soft[-1].end()
                chunk = buf[:cut].strip()
                self._buffer = buf[cut:].lstrip()
                return chunk
            # hard cut at last space
            space = window.rfind(" ")
            cut = space if space > self.min_chars else self.max_chars
            chunk = buf[:cut].strip()
            self._buffer = buf[cut:].lstrip()
            return chunk

        # Force flush small remainder
        if force and buf.strip():
            chunk = buf.strip()
            self._buffer = ""
            return chunk

        return None


async def stream_sentences(token_stream: AsyncIterator[str], min_chars: int = 20) -> AsyncIterator[str]:
    """Convenience wrapper: yield sentences from an async token stream."""
    chunker = SentenceChunker(min_chars=min_chars)
    async for token in token_stream:
        for sentence in chunker.feed(token):
            yield sentence
    for sentence in chunker.flush():
        yield sentence
