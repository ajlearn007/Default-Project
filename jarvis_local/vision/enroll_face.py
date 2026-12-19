"""Webcam face enrollment: captures your face and saves a local encoding."""
from __future__ import annotations

import argparse
import pickle
from pathlib import Path

import cv2
import numpy as np

from jarvis_local.config import FACE_DIR, settings

ENCODING_PATH = FACE_DIR / f"{settings.owner_name.lower() or 'owner'}_encoding.pkl"


def enroll(samples: int = 5, camera_index: int | None = None) -> None:
    try:
        import face_recognition
    except ImportError as e:
        raise RuntimeError(
            "Face recognition is not installed. Install Visual Studio C++ Build Tools, "
            "then run: pip install face-recognition dlib"
        ) from e

    cam_index = camera_index if camera_index is not None else settings.face_camera_index
    cap = cv2.VideoCapture(cam_index)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open webcam at index {cam_index}")

    print(f"Face enrollment for {settings.owner_name}. Look at the camera and press SPACE to capture.")
    print(f"Capture {samples} images slowly turning your head slightly. Press Q to cancel.")

    encodings: list[np.ndarray] = []
    try:
        while len(encodings) < samples:
            ret, frame = cap.read()
            if not ret:
                continue
            cv2.putText(frame, f"Captured {len(encodings)}/{samples} - SPACE: capture  Q: quit", (20, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 200), 2)
            cv2.imshow("JARVIS Face Enrollment", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == 32:  # SPACE
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                faces = face_recognition.face_locations(rgb, model="hog")
                if len(faces) == 1:
                    enc = face_recognition.face_encodings(rgb, [faces[0]])[0]
                    encodings.append(enc)
                    print(f"  Captured sample {len(encodings)}/{samples}")
                else:
                    print(f"  Need exactly one face, found {len(faces)}. Try again.")
    finally:
        cap.release()
        cv2.destroyAllWindows()

    if not encodings:
        print("No samples captured. Nothing saved.")
        return

    mean_encoding = np.mean(encodings, axis=0)
    with ENCODING_PATH.open("wb") as f:
        pickle.dump({"owner": settings.owner_name, "encoding": mean_encoding, "samples": len(encodings)}, f)
    print(f"Saved face encoding to {ENCODING_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Enroll owner face for JARVIS")
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--camera", type=int, default=None)
    args = parser.parse_args()
    enroll(args.samples, args.camera)
