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


class Transcriber:
    def __init__(self, model_name: str = "small.en") -> None:
        self.model_name = model_name
        self.last_seconds = 0.0
        self.last_audio = None
        self._model = None

    def load(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel

                self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8", cpu_threads=4)
            except Exception as exc:
                raise JarvisError(f"Could not load the speech recognition model: {exc}") from None
        return self._model

    def unload(self) -> None:
        self._model = None
        gc.collect()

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

    def listen_and_transcribe(self, mic, first_timeout: float = 6.0) -> str:
        audio = self._record(mic, first_timeout)
        self.last_audio = audio
        return self.transcribe(audio) if audio is not None else ""

    def _record(self, mic, first_timeout: float):
        mic.flush()
        frames = iter(mic.frames())
        lead = list(itertools.islice(frames, 4))
        if not lead:
            return None
        threshold = max(MIN_SPEECH_RMS, 2.5 * min(rms(f) for f in lead))
        started = time.monotonic()
        pre: deque = deque(maxlen=PRE_ROLL)
        speech: list = []
        silent = 0
        for frame in itertools.chain(lead, frames):
            loud = rms(frame) > threshold
            if not speech:
                if loud:
                    speech.extend(pre)
                    speech.append(frame)
                    silent = 0
                else:
                    pre.append(frame)
                    if time.monotonic() - started > first_timeout:
                        return None
                continue
            speech.append(frame)
            silent = 0 if loud else silent + 1
            if silent >= END_SILENCE_FRAMES or len(speech) >= MAX_FRAMES:
                break
        return np.concatenate(speech) if len(speech) >= MIN_SPEECH_FRAMES else None