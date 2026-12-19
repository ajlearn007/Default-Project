"""Startup entrypoint: optional face-auth greeting + web server."""
from __future__ import annotations

import argparse
import asyncio
import uvicorn

from jarvis_local.config import settings


def _face_auth_available() -> bool:
    """Face auth is optional; check before importing heavy dependencies."""
    import importlib.util

    return importlib.util.find_spec("face_recognition") is not None and importlib.util.find_spec("cv2") is not None


async def greet_if_owner() -> None:
    if not _face_auth_available():
        print("[JARVIS] Face recognition not installed. Skipping greeting. Install with: pip install face-recognition dlib")
        return

    from jarvis_local.vision.face_auth import FaceAuth

    auth = FaceAuth()
    if not auth.enrolled:
        print("[JARVIS] No face enrolled yet. Run: python -m jarvis_local.vision.enroll_face")
        return
    try:
        result = await auth.check_webcam(seconds=4)
    except Exception as e:
        print(f"[JARVIS] Face check failed: {e}")
        return
    if result.get("recognized"):
        print(f"[JARVIS] Owner recognized. Triggering daily briefing.")
        from jarvis_local.server import speak_text, state
        briefing = await state.orchestrator.run_briefing(result.get("name"))
        await speak_text(briefing)
    else:
        print("[JARVIS] Owner not recognized. Skipping auto-briefing.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch JARVIS Local")
    parser.add_argument("--no-face", action="store_true", help="Skip face recognition greeting on startup")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    args = parser.parse_args()

    if not args.no_face:
        try:
            asyncio.run(greet_if_owner())
        except Exception as e:
            print(f"[JARVIS] Startup greeting skipped: {e}")

    uvicorn.run("jarvis_local.server:app", host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
