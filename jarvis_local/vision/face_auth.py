"""Face recognition from webcam using OpenCV + face_recognition."""
from __future__ import annotations

import asyncio
import logging
import pickle
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from jarvis_local.config import FACE_DIR, settings

log = logging.getLogger(__name__)


def _require_face_recognition():
    """Lazy import so the server can start without optional face-auth deps."""
    try:
        import face_recognition
    except ImportError as e:
        raise RuntimeError(
            "Face recognition is not installed. Install Visual Studio C++ Build Tools, "
            "then run: pip install face-recognition dlib"
        ) from e
    return face_recognition


def _encoding_paths() -> list[Path]:
    return sorted(FACE_DIR.glob("*_encoding.pkl"))


class FaceAuth:
    def __init__(self, tolerance: float | None = None) -> None:
        self.tolerance = tolerance if tolerance is not None else settings.face_recognition_tolerance
        self._known: list[tuple[str, np.ndarray]] = []
        self.load_encodings()

    def load_encodings(self) -> None:
        self._known.clear()
        for path in _encoding_paths():
            try:
                with path.open("rb") as f:
                    data = pickle.load(f)
                name = data.get("owner", path.stem.replace("_encoding", ""))
                enc = np.asarray(data["encoding"], dtype=np.float64)
                self._known.append((name, enc))
                log.info("Loaded face encoding for %s", name)
            except Exception as e:
                log.warning("Could not load %s: %s", path, e)

    @property
    def enrolled(self) -> bool:
        return len(self._known) > 0

    def identify_frame(self, frame_bgr: np.ndarray) -> tuple[str | None, float | None]:
        face_recognition = _require_face_recognition()
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        locations = face_recognition.face_locations(rgb, model="hog")
        if not locations or not self._known:
            return None, None
        encodings = face_recognition.face_encodings(rgb, locations)
        best_name: str | None = None
        best_distance = 1.0
        for enc in encodings:
            for name, known in self._known:
                distance = float(face_recognition.face_distance([known], enc)[0])
                if distance < best_distance:
                    best_distance = distance
                    best_name = name
        if best_name and best_distance <= self.tolerance:
            return best_name, best_distance
        return None, best_distance

    async def check_webcam(self, seconds: float = 4.0, camera_index: int | None = None) -> dict[str, Any]:
        """Sample webcam for a few seconds; return whether owner was recognized."""
        idx = camera_index if camera_index is not None else settings.face_camera_index
        cap = cv2.VideoCapture(idx)
        if not cap.isOpened():
            return {"recognized": False, "reason": "Webcam unavailable"}

        def _run() -> dict[str, Any]:
            try:
                deadline = time.monotonic() + seconds
                recognized = False
                distance = None
                while time.monotonic() < deadline:
                    ret, frame = cap.read()
                    if not ret:
                        break
                    name, dist = self.identify_frame(frame)
                    distance = dist
                    if name:
                        recognized = True
                        break
                return {"recognized": recognized, "name": settings.owner_name if recognized else None, "distance": distance}
            finally:
                cap.release()
                cv2.destroyAllWindows()

        return await asyncio.to_thread(_run)
