"""Local text-to-speech using Kokoro-82M with pluggable backends.

Primary backend: kokoro-onnx (CPU/CUDA via ONNX Runtime), British voice `bf_emma`.
Fallback hook: Chatterbox / F5-TTS can be wired by implementing the same `synthesize` method.
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

import numpy as np

from jarvis_local.config import MODELS_DIR, settings

log = logging.getLogger(__name__)


class KokoroTTS:
    def __init__(self) -> None:
        self._pipeline: Any | None = None
        self.sample_rate = settings.tts_sample_rate

    def load(self) -> None:
        if self._pipeline is not None:
            return
        try:
            from kokoro_onnx import Kokoro
        except ImportError as e:
            raise RuntimeError(
                "kokoro-onnx is not installed. Run: pip install kokoro-onnx onnxruntime\n"
                "Then download models with: python scripts/download_models.py"
            ) from e

        model_path = MODELS_DIR / "kokoro-v1.0.onnx"
        voices_path = MODELS_DIR / "voices-v1.0.bin"
        if not model_path.exists() or not voices_path.exists():
            raise RuntimeError(
                f"Kokoro model files missing in {MODELS_DIR}. Run: python scripts/download_models.py"
            )

        log.info("Loading Kokoro TTS (voice=%s)", settings.tts_voice)
        self._pipeline = Kokoro(str(model_path), str(voices_path))
        log.info("Kokoro TTS ready")

    async def synthesize(self, text: str) -> np.ndarray:
        """Return float32 mono waveform at self.sample_rate."""
        if not text.strip():
            return np.array([], dtype=np.float32)
        if self._pipeline is None:
            await asyncio.to_thread(self.load)
        assert self._pipeline is not None

        def _run() -> np.ndarray:
            samples, sample_rate = self._pipeline.create(
                text,
                voice=settings.tts_voice,
                speed=settings.tts_speed,
                lang="en-gb",
            )
            self.sample_rate = sample_rate
            return np.asarray(samples, dtype=np.float32)

        return await asyncio.to_thread(_run)

    async def synthesize_pcm16(self, text: str) -> bytes:
        audio = await self.synthesize(text)
        if audio.size == 0:
            return b""
        pcm = np.clip(audio, -1.0, 1.0)
        pcm16 = (pcm * 32767.0).astype(np.int16)
        return pcm16.tobytes()


class ChatterboxTTSHook:
    """Example hook for Chatterbox / F5-TTS. Implement `synthesize` to swap backends."""

    def __init__(self) -> None:
        self.sample_rate = settings.tts_sample_rate

    async def synthesize(self, text: str) -> np.ndarray:
        raise NotImplementedError("Wire your Chatterbox/F5-TTS model here.")

    async def synthesize_pcm16(self, text: str) -> bytes:
        audio = await self.synthesize(text)
        return (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()
