"""Identity: enrolled voice and face (numbers only), the PIN, and the verification session."""
from __future__ import annotations

import getpass
import time
from pathlib import Path

import numpy as np

from core.errors import JarvisError

MIN_VOICE_SAMPLES = 16000  # at least one second of speech


def _cos(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom else 0.0


class Identity:
    def __init__(self, folder, pin, voice=None, face=None, voice_threshold=0.5,
                 session_minutes=15.0, clock=time.time, audit=None) -> None:
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.pin, self.voice, self.face = pin, voice, face
        self.voice_threshold = voice_threshold
        self.session_seconds = session_minutes * 60
        self._clock, self._audit = clock, audit
        self.console_trusted = True
        self.status = None
        self.pin_prompt = lambda: getpass.getpass("PIN: ")
        self._method, self._verified_at, self._pin_at = "", 0.0, -1e12

    # ---- status and session ----
    def voice_enrolled(self) -> bool:
        return (self.folder / "voice.npy").is_file()

    def face_enrolled(self) -> bool:
        return (self.folder / "face.npy").is_file()

    def pin_is_set(self) -> bool:
        return self.pin.is_set()

    def session_active(self) -> bool:
        return bool(self._method) and self._clock() - self._verified_at < self.session_seconds

    def mark_verified(self, method: str) -> None:
        self._method, self._verified_at = method, self._clock()
        if method == "pin":
            self._pin_at = self._clock()
        if self.status is not None:
            self.status.update(session=method, session_expires=time.time() + self.session_seconds)

    def lock(self) -> None:
        self._method = ""
        if self.status is not None:
            self.status.update(session="", session_expires=0)

    def has_recent_pin(self, seconds: float = 300) -> bool:
        return self._clock() - self._pin_at < seconds

    def status_text(self) -> str:
        return (
            f"PIN: {'set' if self.pin_is_set() else 'not set'}\n"
            f"Voice: {'enrolled' if self.voice_enrolled() else 'not enrolled'}\n"
            f"Face: {'enrolled' if self.face_enrolled() else 'not enrolled'}\n"
            f"Session: {'verified (' + self._method + ')' if self.session_active() else 'locked'}"
        )

    def gate(self, level: int) -> str:
        """'' if the action may go ahead, otherwise the reason it may not."""
        if self.console_trusted:
            return ""
        if not self.session_active():
            return "identity not verified"
        if level >= 3 and not self.has_recent_pin() and not self.verify_pin_interactively():
            return "PIN required for high-impact actions"
        return ""

    def _log(self, method: str, ok: bool) -> None:
        if self._audit is not None:
            self._audit.record(event="verify", method=method, ok=ok)

    # ---- voice ----
    def enroll_voice(self, samples: list) -> dict:
        embeddings = [np.asarray(self.voice.embed(s), dtype=np.float32) for s in samples]
        mean = np.mean([e / np.linalg.norm(e) for e in embeddings], axis=0)
        np.save(self.folder / "voice.npy", mean)
        return {"samples": len(samples), "min_similarity": min(_cos(e, mean) for e in embeddings)}

    def verify_voice(self, audio) -> tuple[bool, float]:
        if not self.voice_enrolled() or self.voice is None or audio is None or len(audio) < MIN_VOICE_SAMPLES:
            return False, 0.0
        score = _cos(self.voice.embed(audio), np.load(self.folder / "voice.npy"))
        ok = score >= self.voice_threshold
        if ok:
            self.mark_verified("voice")
        self._log("voice", ok)
        return ok, score

    # ---- face ----
    def enroll_face(self, features) -> None:
        np.save(self.folder / "face.npy", np.asarray(features, dtype=np.float32))

    def verify_face(self) -> tuple[bool, float]:
        if not self.face_enrolled() or self.face is None:
            return False, 0.0
        score = float(self.face.best_score(np.load(self.folder / "face.npy")))
        ok = score >= self.face.threshold
        if ok:
            self.mark_verified("face")
        self._log("face", ok)
        return ok, score

    # ---- PIN ----
    def verify_pin(self, pin: str) -> bool:
        ok = self.pin.verify(pin)
        if ok:
            self.mark_verified("pin")
        self._log("pin", ok)
        return ok

    def verify_pin_interactively(self) -> bool:
        try:
            return self.verify_pin(self.pin_prompt())
        except JarvisError as exc:
            print(exc.message)
            return False