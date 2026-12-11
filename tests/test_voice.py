from types import SimpleNamespace

from core.errors import JarvisError
from voice.conversation import CONFIRMATIONS, VoiceLoop
from voice.phrases import is_end_phrase, parse_yes_no, speakable


class FakeMic:
    def __init__(self, frames=3):
        self.n = frames

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def frames(self):
        yield from range(self.n)

    def poll(self):
        return None

    def flush(self):
        pass


class FakeWake:
    threshold = 0.5

    def __init__(self, hears=True):
        self.hears = hears

    def heard(self, frame, threshold=None):
        hit, self.hears = self.hears, False
        return hit

    def reset(self):
        pass


class FakeSTT:
    last_seconds = 0.0

    def __init__(self, utterances):
        self.utterances = list(utterances)
        self.timeouts = []
        self.unloaded = False

    def listen_and_transcribe(self, mic, timeout=6.0):
        self.timeouts.append(timeout)
        return self.utterances.pop(0) if self.utterances else ""

    def unload(self):
        self.unloaded = True


class FakeTTS:
    def __init__(self, interrupt_on=""):
        self.spoken = []
        self.interrupt_on = interrupt_on
        self.unloaded = False

    def speak(self, text, interrupted=None):
        self.spoken.append(text)
        return bool(self.interrupt_on) and self.interrupt_on in text

    def unload(self):
        self.unloaded = True


class FakeAgent:
    def __init__(self, reply="Notepad is open.", error=None):
        self.reply, self.error, self.calls = reply, error, []

    def run(self, text):
        self.calls.append(text)
        if self.error:
            raise self.error
        return SimpleNamespace(text=self.reply, trace=["[tool] x -> ok"], status="done", model="m", seconds=0.1)


def make(utterances, agent=None, tts=None, wake=None, **kwargs):
    agent = agent or FakeAgent()
    stt, tts = FakeSTT(utterances), tts or FakeTTS()
    loop = VoiceLoop(agent, FakeMic(), wake or FakeWake(), stt, tts, output=lambda line: None, **kwargs)
    return loop, agent, stt, tts


def test_speakable_cleans_and_truncates():
    assert speakable("**Done.** See https://x.com/a for `code`.") == "Done. See a link for code."
    long = speakable("Hello there. " * 100)
    assert len(long) <= 450 and long.endswith(".")


def test_yes_no_parsing():
    assert parse_yes_no("Yes, please go ahead")
    assert not parse_yes_no("no way")
    assert not parse_yes_no("hmm maybe")
    assert not parse_yes_no("I don't think so")


def test_end_phrases():
    assert is_end_phrase("That's all, Jarvis.")
    assert is_end_phrase("Never mind")
    assert not is_end_phrase("Open Notepad")


def test_full_conversation_turn():
    loop, agent, _, tts = make(["open notepad", "that's all"])
    loop.run(max_wakes=1)
    assert tts.spoken[0] in CONFIRMATIONS
    assert agent.calls == ["open notepad"]
    assert tts.spoken[1:] == ["Notepad is open.", "Very good, sir."]


def test_silence_after_the_wake_word():
    loop, agent, _, tts = make([])
    loop.run(max_wakes=1)
    assert agent.calls == [] and tts.spoken[-1] == "I didn't catch that, sir."


def test_voice_confirmation_needs_a_clear_yes():
    for answer, expected in (("yes please go ahead", True), ("no way", False), ("", False)):
        loop, _, _, _ = make([answer])
        assert loop.confirm("SENSITIVE action requested: delete_file(path='a.txt')") is expected


def test_agent_errors_are_spoken_and_the_loop_survives():
    loop, _, _, tts = make(["do something", "that's all"], agent=FakeAgent(error=JarvisError("boom")))
    loop.run(max_wakes=1)
    assert "Sorry, sir. boom" in tts.spoken and tts.spoken[-1] == "Very good, sir."

def test_interruption_goes_straight_back_to_listening():
    agent = FakeAgent()
    replies = iter(["Notepad is open.", "It is noon."])
    agent.run = lambda text: SimpleNamespace(text=next(replies), trace=[], status="done", model="m", seconds=0.1)
    loop, _, stt, _ = make(
        ["open notepad", "what time is it", "that's all"],
        agent=agent, tts=FakeTTS(interrupt_on="Notepad"), first_timeout=6.0, followup_seconds=3.0,
    )
    loop.run(max_wakes=1)
    assert stt.timeouts == [6.0, 6.0, 3.0]


def test_models_unload_after_idle():
    loop, _, stt, tts = make([], wake=FakeWake(hears=False), idle_unload=0.0)
    loop.run()
    assert stt.unloaded and tts.unloaded