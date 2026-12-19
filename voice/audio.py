"""Microphone input: 16 kHz mono int16 frames of 80 ms (what the wake-word model expects)."""
from __future__ import annotations

import queue

import numpy as np

from core.errors import JarvisError

SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280


def rms(frame) -> float:
    return float(np.sqrt(np.mean(np.square(frame.astype(np.float32)))))


class MicStream:
    def __init__(self, device=None) -> None:
        self._device = device
        self._queue: queue.Queue = queue.Queue(maxsize=250)
        self._stream = None

    def __enter__(self) -> "MicStream":
        try:
            import sounddevice as sd

            self._stream = sd.InputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                blocksize=FRAME_SAMPLES, device=self._device, callback=self._on_audio,
            )
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise JarvisError(f"Could not open the microphone: {exc}") from None
        return self

    def __exit__(self, *exc) -> bool:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        return False

    def _on_audio(self, indata, frames, time_info, status) -> None:
        try:
            self._queue.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    def frames(self):
        """Yield audio frames until the stream is closed. Raises if the mic delivers nothing for 3 seconds."""
        idle = 0.0
        while self._stream is not None:
            try:
                yield self._queue.get(timeout=0.5)
                idle = 0.0
            except queue.Empty:
                idle += 0.5
                if idle >= 3.0:
                    raise JarvisError("The microphone stopped delivering audio.")

    def poll(self):
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return None

    def flush(self) -> None:
        while self.poll() is not None:
            pass