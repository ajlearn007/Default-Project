"""Voice Activity Detection using Silero VAD (ONNX runtime, no PyTorch)."""
from __future__ import annotations

import importlib.util
import logging
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Deque

import numpy as np

from jarvis_local.config import MODELS_DIR, settings

log = logging.getLogger(__name__)


@dataclass
class VADSegment:
    audio: np.ndarray  # float32 mono at sample_rate
    sample_rate: int


class SileroVAD:
    """Streaming VAD with pre-roll padding and end-of-speech detection.

    Uses the ONNX version of Silero VAD shipped with the `silero-vad` package,
    so it works on machines where PyTorch native DLLs are blocked.
    """

    def __init__(
        self,
        sample_rate: int | None = None,
        threshold: float | None = None,
        min_speech_ms: int | None = None,
        min_silence_ms: int | None = None,
        speech_pad_ms: int | None = None,
    ) -> None:
        self.sample_rate = sample_rate or settings.sample_rate
        self.threshold = threshold if threshold is not None else settings.vad_threshold
        self.min_speech_ms = min_speech_ms or settings.vad_min_speech_ms
        self.min_silence_ms = min_silence_ms or settings.vad_min_silence_ms
        self.speech_pad_ms = speech_pad_ms or settings.vad_speech_pad_ms

        if self.sample_rate not in (8000, 16000):
            raise ValueError("Silero VAD supports 8000 or 16000 Hz")

        self._session = None
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        # The ONNX Silero model expects the previous 64 samples (32 at 8 kHz)
        # prepended to each window. Without this context it reports ~0.03 for
        # real speech and never crosses the threshold.
        self._context = np.zeros(64 if self.sample_rate == 16000 else 32, dtype=np.float32)
        self._window_size = 512 if self.sample_rate == 16000 else 256
        self._pre_roll_chunks: Deque[np.ndarray] = deque(maxlen=max(1, int(self.speech_pad_ms / 32)))
        self._speech_chunks: list[np.ndarray] = []
        self._triggered = False
        self._speech_ms = 0
        self._silence_ms = 0
        # Set when VAD confirms speech onset; the WebSocket uses it for barge-in
        # so ordinary mic chunks (or JARVIS's own speaker bleed) don't cancel TTS.
        self.speech_detected = False

    @staticmethod
    def _find_onnx_model() -> Path:
        local = MODELS_DIR / "silero_vad_16k.onnx"
        if local.exists():
            return local
        spec = importlib.util.find_spec("silero_vad")
        if spec is None or spec.origin is None:
            raise RuntimeError("silero-vad is not installed. Run: pip install silero-vad")
        candidate = Path(spec.origin).parent / "data" / "silero_vad_16k_op15.onnx"
        if not candidate.exists():
            raise RuntimeError(f"Silero ONNX model not found at {candidate}")
        return candidate

    def load(self) -> None:
        if self._session is not None:
            return
        import onnxruntime as ort

        path = self._find_onnx_model()
        self._session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        log.info("Silero VAD (ONNX) loaded from %s", path)

    def reset(self) -> None:
        self._pre_roll_chunks.clear()
        self._speech_chunks.clear()
        self._triggered = False
        self._speech_ms = 0
        self._silence_ms = 0
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros(64 if self.sample_rate == 16000 else 32, dtype=np.float32)

    def _prob(self, chunk: np.ndarray) -> float:
        if self._session is None:
            self.load()
        assert self._session is not None
        if len(chunk) < self._window_size:
            chunk = np.pad(chunk, (0, self._window_size - len(chunk)))
        elif len(chunk) > self._window_size:
            chunk = chunk[: self._window_size]

        # Prepend the rolling context exactly like silero_vad.OnnxWrapper.
        context_size = self._context.size
        model_input = np.concatenate([self._context, chunk.astype(np.float32)]).reshape(1, -1)
        prob, state = self._session.run(
            None,
            {
                "input": model_input,
                "state": self._state,
                "sr": np.array(self.sample_rate, dtype=np.int64),
            },
        )
        self._state = state
        self._context = model_input[0, -context_size:].copy()
        return float(prob[0][0])

    def consume_speech_detected(self) -> bool:
        """Return and clear the speech-onset flag for barge-in handling."""
        detected = self.speech_detected
        self.speech_detected = False
        return detected

    def process_chunk(self, pcm16: bytes) -> VADSegment | None:
        """Feed a PCM16 mono chunk. Returns a complete speech segment when detected."""
        self.speech_detected = False
        audio = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
        if audio.size == 0:
            return None

        segments: list[VADSegment] = []
        offset = 0
        while offset < len(audio):
            window = audio[offset : offset + self._window_size]
            offset += self._window_size
            if len(window) < self._window_size:
                window = np.pad(window, (0, self._window_size - len(window)))
            result = self._process_window(window)
            if result is not None:
                segments.append(result)

        if not segments:
            return None
        if len(segments) == 1:
            return segments[0]
        merged = np.concatenate([s.audio for s in segments])
        return VADSegment(audio=merged, sample_rate=self.sample_rate)

    def _process_window(self, window: np.ndarray) -> VADSegment | None:
        prob = self._prob(window)
        is_speech = prob >= self.threshold
        window_ms = int(len(window) * 1000 / self.sample_rate)

        if not self._triggered:
            self._pre_roll_chunks.append(window.copy())
            if is_speech:
                self._speech_ms += window_ms
                if self._speech_ms >= self.min_speech_ms:
                    self._triggered = True
                    self.speech_detected = True
                    self._silence_ms = 0
                    self._speech_chunks = list(self._pre_roll_chunks)
                    self._pre_roll_chunks.clear()
            else:
                self._speech_ms = 0
            return None

        self._speech_chunks.append(window.copy())
        if is_speech:
            self.speech_detected = True
            self._silence_ms = 0
        else:
            self._silence_ms += window_ms
            if self._silence_ms >= self.min_silence_ms:
                segment = np.concatenate(self._speech_chunks) if self._speech_chunks else np.array([], dtype=np.float32)
                self.reset()
                return VADSegment(audio=segment, sample_rate=self.sample_rate) if segment.size else None
        return None

    def flush(self) -> VADSegment | None:
        """Force-return any buffered speech (e.g. on disconnect)."""
        if self._triggered and self._speech_chunks:
            segment = np.concatenate(self._speech_chunks)
            self.reset()
            return VADSegment(audio=segment, sample_rate=self.sample_rate)
        self.reset()
        return None
