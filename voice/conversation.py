
"""The voice loop: wait for the wake word, listen, ask the agent, speak the answer."""
from __future__ import annotations

import random
import time

from core.errors import JarvisError, ProviderError
from voice.phrases import is_end_phrase, parse_yes_no, speakable

CONFIRMATIONS = ("Yes, sir?", "At your service, sir.", "How may I assist you?")


class VoiceLoop:
    def __init__(self, agent, mic, wake, stt, tts, *, output=print,
                 first_timeout: float = 6.0, followup_seconds: float = 6.0, idle_unload: float = 300.0) -> None:
        self.agent, self.mic, self.wake, self.stt, self.tts = agent, mic, wake, stt, tts
        self.output = output
        self.first_timeout = first_timeout
        self.followup_seconds = followup_seconds
        self.idle_unload = idle_unload
        self._last_activity = time.monotonic()

    def run(self, max_wakes: int | None = None) -> None:
        wakes = 0
        with self.mic:
            while max_wakes is None or wakes < max_wakes:
                if not self._wait_for_wake():
                    return
                wakes += 1
                self._conversation()

    def confirm(self, prompt: str) -> bool:
        """Ask permission by voice. Anything other than a clear yes is a no."""
        self.output(prompt)
        detail = prompt.split(": ", 1)[-1].replace("_", " ")[:150]
        self._say(f"Sir, I need your permission. {detail}. Shall I proceed?")
        text = self.stt.listen_and_transcribe(self.mic, 8.0)
        if not text:
            self._say("I didn't hear an answer, so I won't proceed.")
            return False
        self.output(f"you> {text}")
        return parse_yes_no(text)

    def _wait_for_wake(self) -> bool:
        for frame in self.mic.frames():
            if self.wake.heard(frame):
                self._last_activity = time.monotonic()
                return True
            self._maybe_unload()
        return False

    def _maybe_unload(self) -> None:
        if time.monotonic() - self._last_activity >= self.idle_unload:
            self.stt.unload()
            self.tts.unload()
            self._last_activity = time.monotonic()

    def _conversation(self) -> None:
        self._say(random.choice(CONFIRMATIONS))
        timeout, first = self.first_timeout, True

        while True:
            text = self.stt.listen_and_transcribe(self.mic, timeout)

            if not text:
                if first:
                    self._say("I didn't catch that, sir.")
                return

            self.output(f"you> {text}")

            if is_end_phrase(text):
                self._say("Very good, sir.")
                return

            interrupted = self._say(self._ask(text))

            timeout = (
                self.first_timeout if interrupted and first
                else self.followup_seconds
            )

            first = False
            self._last_activity = time.monotonic()

    def _ask(self, text: str) -> str:
        try:
            result = self.agent.run(text)
        except ProviderError as exc:
            self.output(f"! {exc.message}")
            return "I can't reach my AI model right now, sir."
        except JarvisError as exc:
            self.output(f"! {exc.message}")
            return f"Sorry, sir. {exc.message.splitlines()[0][:140]}"

        for line in result.trace:
            self.output(line)

        self.output(f"[transcribe {getattr(self.stt, 'last_seconds', 0.0):.1f}s | agent {result.seconds:.1f}s | {result.model}]")

        note = "I've switched to a backup model, sir. " if getattr(result, "skipped", ()) else ""
        if result.status == "stopped":
            return "Stopped, sir."
        if result.status == "max_steps":
            return "I couldn't finish that within my step limit, sir."
        return note + (speakable(result.text) or "Done, sir.")
    
        if result.status == "max_steps":
            return "I couldn't finish that within my step limit, sir."

        return speakable(result.text) or "Done, sir."

    def _say(self, text: str) -> bool:
        self.output(f"jarvis> {text}")
        interrupted = self.tts.speak(text, interrupted=self._interrupt_check)
        self.mic.flush()
        self.wake.reset()
        return bool(interrupted)

    def _interrupt_check(self) -> bool:
        frame = self.mic.poll()
        return frame is not None and self.wake.heard(frame, threshold=min(0.95, self.wake.threshold + 0.25))


def run_voice(app, agent, restore_confirm, output=print) -> None:
    from voice.audio import MicStream
    from voice.speech_recognition import Transcriber
    from voice.speech_synthesis import Speaker
    from voice.wake_word import WakeWordDetector

    settings = app.settings
    wake = WakeWordDetector(settings.wake_threshold)
    stt = Transcriber(settings.stt_model)
    tts = Speaker(settings.project_root / "models" / "kokoro", settings.tts_voice)
    loop = VoiceLoop(agent, MicStream(), wake, stt, tts, output=output)

    agent.engine.permissions.set_confirm(loop.confirm)

    try:
        output("Loading the wake-word model...")
        wake.load()
        output('Voice mode is on. Say "Hey Jarvis". Press Ctrl+C to stop.')
        loop.run()
    except KeyboardInterrupt:
        pass
    finally:
        tts.stop()
        agent.engine.permissions.set_confirm(restore_confirm)