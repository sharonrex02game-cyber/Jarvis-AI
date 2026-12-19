"""Speech recognition: records one utterance from the mic and transcribes it locally."""
from __future__ import annotations

import gc
import itertools
import statistics
import time
from collections import deque

import numpy as np

from core.errors import JarvisError
from voice.audio import rms

MIN_SPEECH_RMS = 250.0   # quietest level that can count as speech
MAX_FLOOR_RMS = 1000.0   # the start-of-speech threshold can never be higher than this
END_SILENCE_FRAMES = 10  # about 0.8 seconds of quiet ends the utterance
END_FRACTION = 0.40      # "quiet" means below this fraction of how loudly you speak
REAL_FRAME_RMS = 500.0   # a frame this loud counts as real speech, not a noise blip
REAL_FRAMES = 6          # speech needs at least this many such frames (about 0.5 seconds)
MAX_FRAMES = 190         # about 15 seconds maximum
MIN_SPEECH_FRAMES = 5
PRE_ROLL = 5
TAIL_FRAMES = 4          # quiet frames kept after the last word
HALLUCINATIONS = {"you", "thank you", "thanks for watching", "bye"}


class EndpointDetector:
    """Decides when speech starts and ends. Fed one loudness value (RMS) per 80 ms frame."""

    def __init__(self, noise_levels) -> None:
        self.floor = min(MAX_FLOOR_RMS, max(MIN_SPEECH_RMS, 2.5 * statistics.median(noise_levels)))
        self.recent: deque = deque(maxlen=3)  # smoothing: one noisy frame cannot decide anything
        self.speaking = False
        self.loud: list = []
        self.silent_run = 0
        self.frames = 0
        self.voiced = 0
        self._start_run = 0

    def feed(self, level: float) -> str:
        """Returns waiting, started, speaking, abandoned (it was only noise) or done."""
        self.recent.append(level)
        smooth = sum(self.recent) / len(self.recent)
        if not self.speaking:
            self._start_run = self._start_run + 1 if level > self.floor else 0
            if self._start_run >= 2:
                self.speaking = True
                self.loud = [level]
                self.silent_run = 0
                self.frames = 0
                self.voiced = 1 if level > REAL_FRAME_RMS else 0
                return "started"
            return "waiting"
        self.frames += 1
        if level > self.floor:
            self.loud.append(level)
        if level > REAL_FRAME_RMS:
            self.voiced += 1
        end_level = max(self.floor, END_FRACTION * float(np.percentile(self.loud, 80)))
        self.silent_run = self.silent_run + 1 if smooth < end_level else 0
        if self.silent_run >= END_SILENCE_FRAMES:
            if self.voiced >= REAL_FRAMES:
                return "done"
            self.speaking = False  # only a noise burst: forget it and keep waiting
            self._start_run = 0
            self.loud = []
            return "abandoned"
        if self.frames >= MAX_FRAMES:
            return "done"
        return "speaking"


class Transcriber:
    def __init__(self, model_name: str = "small.en") -> None:
        self.model_name = model_name
        self.last_seconds = 0.0
        self.last_audio = None
        self.last_frames = 0
        self.last_loudest = 0.0
        self.last_floor = 0.0
        self.last_levels: list = []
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
        self.last_frames, self.last_loudest, self.last_floor = 0, 0.0, 0.0
        self.last_levels = []
        mic.flush()
        frames = iter(mic.frames())
        lead = list(itertools.islice(frames, 4))
        if not lead:
            return None
        detector = EndpointDetector([rms(f) for f in lead])
        self.last_floor = detector.floor
        started = time.monotonic()
        pre: deque = deque(maxlen=PRE_ROLL)
        speech: list = []
        finished = False
        for index, frame in enumerate(itertools.chain(lead, frames)):
            level = rms(frame)
            self.last_frames = index + 1
            self.last_loudest = max(self.last_loudest, level)
            self.last_levels.append(int(level))
            state = detector.feed(level)
            if state in ("waiting", "abandoned"):
                if state == "abandoned":
                    speech.clear()
                pre.append(frame)
                if time.monotonic() - started > first_timeout:
                    return None
                continue
            if state == "started":
                speech.extend(pre)
                pre.clear()
            speech.append(frame)
            if state == "done":
                finished = True
                break
        if finished and detector.silent_run > TAIL_FRAMES:  # trim the quiet tail
            speech = speech[: len(speech) - (detector.silent_run - TAIL_FRAMES)]
        return np.concatenate(speech) if len(speech) >= MIN_SPEECH_FRAMES else None


class MoonshineTranscriber(Transcriber):
    """Moonshine speech recognition (English, streaming model). Uses the same recording logic as Whisper."""

    def __init__(self) -> None:
        super().__init__("moonshine")
        self._engine = None

    def load(self):
        if self._engine is None:
            try:
                from moonshine_voice import Transcriber as MoonshineEngine
                from moonshine_voice import get_model_for_language

                model_path, model_arch = get_model_for_language("en")
                self._engine = MoonshineEngine(model_path=model_path, model_arch=model_arch)
            except Exception as exc:
                raise JarvisError(f"Could not load Moonshine: {exc}") from None
        return self._engine

    def unload(self) -> None:
        self._engine = None
        gc.collect()

    def transcribe(self, audio) -> str:
        from moonshine_voice import TranscriptEventListener

        engine = self.load()
        started = time.perf_counter()
        done, state = [], {"pending": ""}

        class Collect(TranscriptEventListener):
            def on_line_text_changed(self, event):
                state["pending"] = event.line.text

            def on_line_completed(self, event):
                done.append(event.line.text)
                state["pending"] = ""

        stream = engine.create_stream(update_interval=0.5)
        stream.start()
        stream.add_listener(Collect())
        samples = (audio.astype(np.float32) / 32768.0).tolist()
        for start in range(0, len(samples), 1600):  # 0.1 second chunks, fed as fast as possible
            stream.add_audio(samples[start:start + 1600], 16000)
        stream.stop()
        stream.close()
        if state["pending"]:
            done.append(state["pending"])
        text = " ".join(part.strip() for part in done).strip()
        self.last_seconds = time.perf_counter() - started
        return "" if text.lower().strip(" .!?,") in HALLUCINATIONS else text


def make_transcriber(settings, output=print):
    """The speech recogniser chosen in .env (JARVIS_STT_ENGINE). Whisper is the fallback."""
    if settings.stt_engine == "moonshine":
        engine = MoonshineTranscriber()
        try:
            engine.load()
            return engine
        except JarvisError as exc:
            output(f"! {exc.message} Falling back to Whisper.")
    return Transcriber(settings.stt_model)