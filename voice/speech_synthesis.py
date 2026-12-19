"""Speech synthesis: Kokoro (British English), sentence by sentence, interruptible."""
from __future__ import annotations

import numpy as np
import gc
import time
from pathlib import Path

from core.errors import JarvisError
from voice.phrases import split_sentences

MODEL_FILES = ("kokoro-v1.0.int8.onnx", "kokoro-v1.0.onnx")
VOICES_FILE = "voices-v1.0.bin"


class Speaker:
    def __init__(self, models_dir, voice: str = "bm_george", speed: float = 1.0) -> None:
        self.models_dir = Path(models_dir)
        self.voice = voice
        self.speed = speed
        self.sample_rate = 24000
        self._tts = None

    def load(self):
        if self._tts is not None:
            return self._tts
        model = next((self.models_dir / n for n in MODEL_FILES if (self.models_dir / n).is_file()), None)
        voices = self.models_dir / VOICES_FILE
        if model is None or not voices.is_file():
            raise JarvisError("Voice files are missing. Run: python -m scripts.download_voice_models")
        try:
            from kokoro_onnx import Kokoro

            self._tts = Kokoro(str(model), str(voices))
        except Exception as exc:
            raise JarvisError(f"Could not load the voice model: {exc}") from None
        return self._tts

    def unload(self) -> None:
        self._tts = None
        gc.collect()

    def stop(self) -> None:
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass

    def _synth(self, sentence: str):
        samples, rate = self.load().create(sentence, voice=self.voice, speed=self.speed, lang="en-gb")
        self.sample_rate = rate
        return samples

    @staticmethod
    def _wait_until(end: float, interrupted) -> bool:
        while time.monotonic() < end:
            if interrupted and interrupted():
                return True
            time.sleep(0.03)
        return False

    def speak(self, text: str, interrupted=None) -> bool:
        """Speak the text. Returns True if the user interrupted."""
        import sounddevice as sd

        end = 0.0
        for sentence in split_sentences(text):
            samples = self._synth(sentence)  # generated while the previous sentence is still playing
            if self._wait_until(end, interrupted):
                self.stop()
                return True
            sd.play(samples, self.sample_rate)
            end = time.monotonic() + len(samples) / self.sample_rate
        if self._wait_until(end, interrupted):
            self.stop()
            return True
        time.sleep(0.3)  # let the sound die away so the microphone does not hear its own voice
        return False

    def beep(self) -> None:
        """Two short rising tones that mean 'I am listening'."""
        try:
            import sounddevice as sd

            rate = 24000
            parts = []
            for freq in (660, 990):
                t = np.linspace(0, 0.11, int(rate * 0.11), endpoint=False)
                parts.append(0.55 * np.sin(2 * np.pi * freq * t) * np.hanning(len(t)))
            tone = np.concatenate(parts).astype(np.float32)
            sd.play(tone, rate)
            sd.wait()
            time.sleep(0.3)
        except Exception as exc:
            print(f"[beep failed: {exc}]")