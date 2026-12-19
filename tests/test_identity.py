import numpy as np
import pytest

from core.errors import JarvisError
from core.tool_registry import Tool
from security.authentication import Identity
from security.permissions import PermissionManager
from security.pin import PinStore
from tests.test_voice import FakeMic, FakeSTT, FakeTTS, FakeWake, FakeAgent
from voice.conversation import CONFIRMATIONS, VoiceLoop

class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class FakeVoice:
    def embed(self, audio):
        return audio[:3].astype(np.float32)


class FakeFace:
    threshold = 0.363
    score = 0.9

    def capture_features(self, count=5):
        return np.array([[1.0, 0.0], [1.0, 0.1]], dtype=np.float32)

    def best_score(self, enrolled, seconds=4.0):
        return self.score


def clip(a, b, c, length=16000):
    x = np.zeros(length, dtype=np.int16)
    x[:3] = [a, b, c]
    return x


def make_identity(tmp_path, clock=None, pin="123456", enroll_voice=True, enroll_face=False):
    clock = clock or Clock()
    store = PinStore(tmp_path / "pin.json", clock=clock)
    identity = Identity(tmp_path, store, voice=FakeVoice(), face=FakeFace(), clock=clock)
    if pin:
        store.set_pin(pin)
    if enroll_voice:
        identity.enroll_voice([clip(100, 0, 0), clip(90, 10, 0)])
    if enroll_face:
        identity.enroll_face(identity.face.capture_features())
    return identity


def test_pin_is_hashed_and_verified(tmp_path):
    store = PinStore(tmp_path / "pin.json")
    store.set_pin("123456")
    assert "123456" not in (tmp_path / "pin.json").read_text()
    assert store.verify("123456") is True and store.verify("654321") is False


def test_pin_rules_and_change_needs_the_old_pin(tmp_path):
    store = PinStore(tmp_path / "pin.json")
    for bad in ("123", "abcdef", "1" * 13):
        with pytest.raises(JarvisError):
            store.set_pin(bad)
    store.set_pin("123456")
    with pytest.raises(JarvisError):
        store.set_pin("999999", "000000")
    store.set_pin("999999", "123456")
    assert store.verify("999999")


def test_pin_lockout_and_reset(tmp_path):
    clock = Clock()
    store = PinStore(tmp_path / "pin.json", clock=clock)
    store.set_pin("123456")
    assert store.verify("1") is False and store.verify("2") is False and store.verify("3") is False
    with pytest.raises(JarvisError, match="Try again"):
        store.verify("123456")
    clock.now += 31
    assert store.verify("123456") is True
    assert store.locked_seconds() == 0


def test_voice_enrollment_and_verification(tmp_path):
    identity = make_identity(tmp_path)
    assert identity.voice_enrolled()
    ok, score = identity.verify_voice(clip(95, 5, 0))
    assert ok and score > 0.9 and identity.session_active()
    identity.lock()
    assert identity.verify_voice(clip(0, 100, 0))[0] is False
    assert identity.verify_voice(clip(95, 5, 0, length=8000))[0] is False
    assert identity.verify_voice(None)[0] is False
    assert not identity.session_active()


def test_face_enrollment_and_verification(tmp_path):
    identity = make_identity(tmp_path, enroll_face=True)
    assert identity.face_enrolled() and identity.verify_face()[0] is True
    identity.lock()
    identity.face.score = 0.1
    assert identity.verify_face()[0] is False and not identity.session_active()
    identity.face.score = 0.9


def test_session_gate_and_expiry(tmp_path):
    clock = Clock()
    identity = make_identity(tmp_path, clock=clock)
    assert identity.gate(2) == ""  # the console is trusted by default
    identity.console_trusted = False
    assert identity.gate(1) == "identity not verified"
    identity.mark_verified("voice")
    assert identity.gate(2) == ""
    clock.now += 16 * 60
    assert identity.gate(1) == "identity not verified"


def test_level3_needs_a_recent_pin(tmp_path):
    identity = make_identity(tmp_path)
    identity.console_trusted = False
    identity.mark_verified("voice")
    identity.pin_prompt = lambda: "000000"
    assert "PIN required" in identity.gate(3)
    identity.pin_prompt = lambda: "123456"
    assert identity.gate(3) == "" and identity.gate(3) == ""  # second call needs no new PIN


def test_permission_manager_uses_identity(tmp_path):
    identity = make_identity(tmp_path)
    identity.console_trusted = False
    tool = Tool("t", "d", {"type": "object", "properties": {}}, lambda: None)
    manager = PermissionManager(lambda prompt: True, identity)
    assert manager.check(tool, {}) == (False, "identity not verified")
    identity.mark_verified("pin")
    assert manager.check(tool, {}) == (True, "auto")


class FakeAuth:
    """Stands in for Identity inside the voice loop (face first, then PIN)."""

    def __init__(self, face_set=True, face_ok=False, pin_set=True, pin_ok=False):
        self.face_set, self.face_ok, self.pin_set, self.pin_ok = face_set, face_ok, pin_set, pin_ok
        self.active = False
        self.camera_opened = 0

    def session_active(self):
        return self.active

    def face_enrolled(self):
        return self.face_set

    def pin_is_set(self):
        return self.pin_set

    def verify_face(self):
        self.camera_opened += 1
        self.active = self.active or self.face_ok
        return self.face_ok, 0.9 if self.face_ok else 0.1

    def verify_pin_interactively(self):
        self.active = self.active or self.pin_ok
        return self.pin_ok


class BeepTTS(FakeTTS):
    def __init__(self):
        super().__init__()
        self.beeps = 0

    def beep(self):
        self.beeps += 1


def run_loop(identity, utterances, tts=None):
    agent, stt, tts = FakeAgent(), FakeSTT(utterances), tts or FakeTTS()
    loop = VoiceLoop(agent, FakeMic(), FakeWake(), stt, tts, identity=identity, output=lambda line: None)
    loop.run(max_wakes=1)
    return agent, tts


def test_loop_verifies_by_face_without_asking():
    identity = FakeAuth(face_ok=True)
    agent, tts = run_loop(identity, ["open notepad", "that's all"])
    assert identity.camera_opened == 1 and agent.calls == ["open notepad"]
    assert "Please wait while I verify you." in tts.spoken and "Okay, verified." in tts.spoken
    assert "Would you like to verify through the camera?" not in tts.spoken


def test_loop_falls_back_to_the_pin_when_the_face_fails():
    agent, tts = run_loop(FakeAuth(face_ok=False, pin_ok=True), ["open notepad", "that's all"])
    assert "I couldn't verify your face. Please write your PIN." in tts.spoken
    assert "Okay, verified." in tts.spoken and agent.calls == ["open notepad"]


def test_loop_refuses_when_the_face_and_the_pin_both_fail():
    agent, tts = run_loop(FakeAuth(), ["open notepad"])
    assert agent.calls == []
    assert tts.spoken[-1] == "I can't continue without verifying your identity, sir."


def test_loop_asks_for_the_pin_when_no_face_is_enrolled():
    identity = FakeAuth(face_set=False, pin_ok=True)
    agent, tts = run_loop(identity, ["open notepad", "that's all"])
    assert identity.camera_opened == 0 and "Please write your PIN." in tts.spoken
    assert agent.calls == ["open notepad"]


def test_locked_loop_chimes_and_never_says_yes_sir():
    tts = BeepTTS()
    run_loop(FakeAuth(face_ok=True), ["open notepad", "that's all"], tts)
    assert tts.beeps == 1
    assert not any(line in CONFIRMATIONS for line in tts.spoken)
    assert tts.spoken.index("Please wait while I verify you.") < tts.spoken.index("Okay, verified.")