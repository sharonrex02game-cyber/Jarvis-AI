"""Camera access. Opens only while a tool runs, releases immediately, never records."""
from __future__ import annotations

import time

from core.errors import JarvisError


def open_camera(index: int = 0):
    import cv2

    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        raise JarvisError("No camera is available, or another app is using it.")
    return cap


def stream_frames(seconds: float, warmup: float = 1.0, index: int = 0):
    """Yield frames for the given time (after a short warm-up for exposure)."""
    cap = open_camera(index)
    try:
        start = time.monotonic()
        while time.monotonic() - start < warmup + seconds:
            ok, frame = cap.read()
            if ok and time.monotonic() - start >= warmup:
                yield frame
    finally:
        cap.release()


def capture_frames(count: int, interval: float = 0.4, warmup: float = 1.0, index: int = 0) -> list:
    frames, last = [], 0.0
    for frame in stream_frames(count * interval + 1.5, warmup, index):
        if time.monotonic() - last >= interval:
            frames.append(frame.copy())
            last = time.monotonic()
        if len(frames) >= count:
            break
    if not frames:
        raise JarvisError("The camera did not return an image.")
    return frames