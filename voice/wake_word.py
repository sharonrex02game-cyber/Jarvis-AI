"""Wake-word detection with openWakeWord ("Hey Jarvis"). Light enough to run all the time."""
from __future__ import annotations

import time

from core.errors import JarvisError


class WakeWordDetector:
    def __init__(self, threshold: float = 0.5, cooldown: float = 1.5) -> None:
        self.threshold = threshold
        self.cooldown = cooldown
        self.last_score = 0.0
        self._model = None
        self._quiet_until = 0.0

    def load(self):
        if self._model is not None:
            return self._model
        import openwakeword
        from openwakeword.model import Model

        for attempt in (1, 2):
            for names in (["hey_jarvis"], None):
                try:
                    kwargs = {"inference_framework": "onnx"}
                    if names:
                        kwargs["wakeword_models"] = names
                    self._model = Model(**kwargs)
                    return self._model
                except Exception:
                    continue
            if attempt == 1:
                try:
                    openwakeword.utils.download_models()
                except Exception as exc:
                    raise JarvisError(f"Could not download the wake-word models: {exc}") from None
        raise JarvisError("Could not load the wake-word model. Run: python -m scripts.download_voice_models")

    def heard(self, frame, threshold: float | None = None) -> bool:
        scores = self.load().predict(frame)
        self.last_score = max((v for k, v in scores.items() if "jarvis" in k.lower()), default=0.0)
        now = time.monotonic()
        if self.last_score >= (threshold or self.threshold) and now >= self._quiet_until:
            self._quiet_until = now + self.cooldown
            return True
        return False

    def reset(self) -> None:
        try:
            if self._model is not None:
                self._model.reset()
        except Exception:
            pass