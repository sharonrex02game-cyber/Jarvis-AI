"""Speech recognition: records one utterance from the mic and transcribes it locally."""
from __future__ import annotations

import gc
import itertools
import time
from collections import deque

import numpy as np

from core.errors import JarvisError
from voice.audio import rms

MIN_SPEECH_RMS = 200.0
END_SILENCE_FRAMES = 11   # about 0.9 seconds of silence ends the utterance
MAX_FRAMES = 190          # about 15 seconds maximum
MIN_SPEECH_FRAMES = 5
PRE_ROLL = 3
HALLUCINATIONS = {"you", "thank you", "thanks for watching", "bye"}


def transcribe(self, audio) -> str:
        model = self.load()
        started = time.perf_counter()
        samples = audio.astype(np.float32) / 32768.0
        peak = float(np.abs(samples).max())
        if peak > 1e-4:
            samples = samples / peak * 0.9  # quiet microphones: normalise the volume
        segments, _ = model.transcribe(
            samples, language="en", beam_size=1, condition_on_previous_text=False,
            vad_filter=True, initial_prompt="Hey Jarvis. Jarvis is a personal assistant.",
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        self.last_seconds = time.perf_counter() - started
        cleaned = text.lower().strip(" .!?,")
        if cleaned in HALLUCINATIONS or cleaned.startswith("jarvis is a personal assistant"):
            return ""
        return text