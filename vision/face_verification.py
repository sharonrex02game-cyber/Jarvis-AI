"""Face matching with OpenCV YuNet (detector) and SFace (recogniser). Local; no photos stored."""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from core.errors import JarvisError
from vision.camera import stream_frames

DETECTOR = "face_detection_yunet_2023mar.onnx"
RECOGNIZER = "face_recognition_sface_2021dec.onnx"


class FaceVerifier:
    threshold = 0.363  # OpenCV's recommended cosine threshold for SFace

    def __init__(self, models_dir) -> None:
        self.dir = Path(models_dir)
        self._detector = None
        self._recognizer = None

    def _load(self):
        if self._detector is None:
            detector, recognizer = self.dir / DETECTOR, self.dir / RECOGNIZER
            if not (detector.is_file() and recognizer.is_file()):
                raise JarvisError("The face models are missing. Run: python -m scripts.download_identity_models")
            import cv2

            self._detector = cv2.FaceDetectorYN.create(str(detector), "", (320, 320), 0.8, 0.3, 5000)
            self._recognizer = cv2.FaceRecognizerSF.create(str(recognizer), "")
        return self._detector, self._recognizer

    def features(self, frame):
        detector, recognizer = self._load()
        height, width = frame.shape[:2]
        detector.setInputSize((width, height))
        _, faces = detector.detect(frame)
        if faces is None or len(faces) == 0:
            return None
        face = max(faces, key=lambda f: f[2] * f[3])  # the biggest face
        return recognizer.feature(recognizer.alignCrop(frame, face)).reshape(-1).astype(np.float32)

    def capture_features(self, count: int = 5, seconds: float = 10.0):
        rows, last = [], 0.0
        for frame in stream_frames(seconds):
            if time.monotonic() - last < 0.5:
                continue
            found = self.features(frame)
            if found is not None:
                rows.append(found)
                last = time.monotonic()
            if len(rows) >= count:
                break
        if len(rows) < 3:
            raise JarvisError("I could not see your face clearly. Check the lighting and try again.")
        return np.stack(rows)

    def best_score(self, enrolled, seconds: float = 4.0) -> float:
        """Needs two frames to agree. Stops early once two frames match."""
        import cv2

        _, recognizer = self._load()
        scores = []
        for frame in stream_frames(seconds):
            found = self.features(frame)
            if found is None:
                continue
            probe = found.reshape(1, -1)
            scores.append(max(
                recognizer.match(probe, e.reshape(1, -1).astype(np.float32), cv2.FaceRecognizerSF_FR_COSINE)
                for e in enrolled
            ))
            if sum(1 for s in scores if s >= self.threshold) >= 2:
                break
        scores.sort(reverse=True)
        return float(scores[1]) if len(scores) >= 2 else 0.0