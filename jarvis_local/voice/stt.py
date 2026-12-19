"""Local speech-to-text with a pure-ONNX Whisper backend."""
from __future__ import annotations

import asyncio
import logging
import subprocess
from typing import Any

import numpy as np

from jarvis_local.config import MODELS_DIR, settings

log = logging.getLogger(__name__)


def _cuda_available() -> bool:
    try:
        out = subprocess.check_output(["nvidia-smi"], stderr=subprocess.DEVNULL, timeout=3)
        return b"CUDA Version" in out or b"NVIDIA" in out
    except Exception:
        return False


class FasterWhisperSTT:
    """Transcribes float32 mono audio.

    Primary backend: onnx-asr Whisper Tiny INT8 (pure ONNX Runtime, no
    PyTorch/CTranslate2 native DLLs). Falls back to Faster-Whisper if it is
    installed and working.
    """

    def __init__(self) -> None:
        self._model: Any | None = None
        self.backend = "none"
        self.device = "cpu"
        self.compute_type = "int8"

    def load(self) -> None:
        if self._model is not None:
            return

        # Optional faster-whisper path (higher accuracy on capable machines).
        try:
            from faster_whisper import WhisperModel

            if settings.stt_device == "auto":
                self.device = "cuda" if _cuda_available() else "cpu"
            else:
                self.device = settings.stt_device
            if settings.stt_compute_type == "auto":
                self.compute_type = "float16" if self.device == "cuda" else "int8"
            else:
                self.compute_type = settings.stt_compute_type

            log.info("Loading Faster-Whisper %s on %s (%s)", settings.stt_model_size, self.device, self.compute_type)
            self._model = WhisperModel(
                settings.stt_model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
            self.backend = "faster-whisper"
            log.info("Faster-Whisper ready")
            return
        except ImportError:
            pass
        except Exception as e:
            log.warning("Faster-Whisper unavailable (%s); using ONNX Whisper instead", e)

        # Default: onnx-asr Whisper Tiny INT8, fully local via ONNX Runtime.
        try:
            import onnx_asr
        except ImportError as e:
            raise RuntimeError(
                "Speech-to-text is not installed. Run: pip install onnx-asr"
            ) from e

        model_dir = MODELS_DIR / "whisper-tiny-onnx"
        log.info("Loading ONNX Whisper Tiny INT8 from %s", model_dir)
        self._model = onnx_asr.load_model(
            "onnx-community/whisper-tiny",
            path=str(model_dir),
            quantization="int8",
            providers=["CPUExecutionProvider"],
        )
        self.device = "cpu"
        self.compute_type = "int8"
        self.backend = "onnx-asr"
        log.info("ONNX Whisper ready")

    async def transcribe(self, audio: np.ndarray, sample_rate: int | None = None) -> str:
        """Transcribe float32 mono audio. Resamples to 16 kHz if needed."""
        if self._model is None:
            await asyncio.to_thread(self.load)

        sr = sample_rate or settings.sample_rate
        audio = np.asarray(audio, dtype=np.float32)
        if sr != 16000:
            audio = self._resample(audio, sr, 16000)

        def _run() -> str:
            assert self._model is not None
            if self.backend == "onnx-asr":
                # Whisper ONNX accepts at most 30 s per call.
                chunks = [audio[i:i + 16000 * 25] for i in range(0, len(audio), 16000 * 25)]
                return " ".join(
                    str(self._model.recognize(chunk, sample_rate=16000, language="en")).strip()
                    for chunk in chunks
                    if chunk.size
                ).strip()

            segments, _info = self._model.transcribe(
                audio,
                language="en",
                beam_size=5,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 250},
            )
            return " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()

        return await asyncio.to_thread(_run)

    @staticmethod
    def _resample(audio: np.ndarray, src: int, dst: int) -> np.ndarray:
        """Linear resampling with NumPy only (no PyTorch native DLLs)."""
        if src == dst or audio.size == 0:
            return audio
        new_len = max(1, int(audio.shape[0] * dst / src))
        positions = np.linspace(0, audio.shape[0] - 1, new_len, dtype=np.float32)
        indices = np.floor(positions).astype(np.int64)
        next_indices = np.minimum(indices + 1, audio.shape[0] - 1)
        weights = positions - indices
        return (audio[indices] * (1 - weights) + audio[next_indices] * weights).astype(np.float32)
