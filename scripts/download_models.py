"""Download all local models (no API keys)."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

# Allow running this file directly: python scripts/download_models.py
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jarvis_local.config import MODELS_DIR


def pip_install(pkg: str) -> None:
    subprocess.check_call([sys.executable, "-m", "pip", "install", pkg])


def download_ollama(model: str) -> None:
    print(f"[models] Pulling Ollama model: {model}")
    subprocess.check_call(["ollama", "pull", model])


def download_whisper(size: str) -> None:
    print(f"[models] Pre-caching Faster-Whisper model: {size}")
    try:
        from faster_whisper import WhisperModel
    except Exception as e:
        print(f"[models] WARNING: Faster-Whisper unavailable on this machine ({e}).")
        print("[models] Voice-to-text will be disabled. Text chat and speech output still work.")
        print("[models] Fix: install Python from python.org (not Microsoft Store) or disable Smart App Control.")
        return
    try:
        WhisperModel(size, device="cpu", compute_type="int8")
        print("[models] Whisper cached in ~/.cache/huggingface")
    except Exception as e:
        print(f"[models] WARNING: Whisper model pre-cache failed: {e}")


def download_onnx_stt() -> None:
    """Pre-cache the pure-ONNX Whisper Tiny model used for voice input."""
    print("[models] Pre-caching ONNX Whisper Tiny (voice input)")
    try:
        import onnx_asr
    except ImportError:
        print("[models] onnx-asr not installed; run: pip install -r requirements.txt")
        return
    try:
        onnx_asr.load_model(
            "onnx-community/whisper-tiny",
            path=str(MODELS_DIR / "whisper-tiny-onnx"),
            quantization="int8",
            providers=["CPUExecutionProvider"],
        )
        print("[models] ONNX Whisper cached in models/whisper-tiny-onnx")
    except Exception as e:
        print(f"[models] WARNING: ONNX Whisper pre-cache failed: {e}")


def download_kokoro() -> None:
    """Download official kokoro-onnx model + voice files from GitHub releases."""
    from urllib.request import Request, urlopen

    base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
    files = {"kokoro-v1.0.onnx": "kokoro-v1.0.onnx", "voices-v1.0.bin": "voices-v1.0.bin"}
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    for filename, remote in files.items():
        dest = MODELS_DIR / filename
        if dest.exists() and dest.stat().st_size > 1000:
            print(f"[models] Already present: {dest}")
            continue
        print(f"[models] Downloading {filename} (~300 MB)...")
        req = Request(f"{base}/{remote}", headers={"User-Agent": "JARVIS-Local/1.0"})
        with urlopen(req, timeout=600) as response, dest.open("wb") as out:
            total = int(response.headers.get("Content-Length", 0))
            done = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r[models] {done / 1e6:.0f} / {total / 1e6:.0f} MB", end="", flush=True)
        print(f"\n[models] Saved {dest}")


def download_silero() -> None:
    """Verify the bundled ONNX Silero VAD model (no torch needed)."""
    import importlib.util

    print("[models] Checking bundled Silero VAD ONNX model")
    spec = importlib.util.find_spec("silero_vad")
    if spec is None or spec.origin is None:
        print("[models] silero-vad not installed; run: pip install -r requirements.txt")
        return
    model = Path(spec.origin).parent / "data" / "silero_vad_16k_op15.onnx"
    if model.exists():
        print(f"[models] Silero VAD ready: {model}")
    else:
        print(f"[models] WARNING: Silero ONNX model missing at {model}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download local models for JARVIS")
    parser.add_argument("--ollama-model", default="qwen2.5:7b-instruct")
    parser.add_argument("--whisper-size", default="small.en")
    parser.add_argument("--skip-kokoro", action="store_true")
    args = parser.parse_args()

    try:
        download_ollama(args.ollama_model)
    except FileNotFoundError:
        print("[models] Ollama not installed. Install from https://ollama.com then rerun.")
    download_silero()
    download_whisper(args.whisper_size)
    download_onnx_stt()
    if not args.skip_kokoro:
        try:
            download_kokoro()
        except Exception as e:
            print(f"[models] Kokoro download failed: {e}. Install huggingface_hub and retry.")
    print("[models] Done.")


if __name__ == "__main__":
    main()
