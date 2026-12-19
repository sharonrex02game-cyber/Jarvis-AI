"""The voice loop: wait for the wake word, listen, ask the agent, speak the answer."""
from __future__ import annotations

import random
import time

from core.errors import JarvisError, ProviderError
from voice.phrases import is_end_phrase, parse_yes_no, speakable

CONFIRMATIONS = ("Yes, sir?", "At your service, sir.", "How may I assist you?")


class VoiceLoop:
    def __init__(self, agent, mic, wake, stt, tts, *, identity=None, status=None, output=print,
                 first_timeout: float = 6.0, followup_seconds: float = 6.0, idle_unload: float = 300.0) -> None:
        self.agent, self.mic, self.wake, self.stt, self.tts = agent, mic, wake, stt, tts
        self.identity = identity
        self.status = status
        self.output = output
        self.first_timeout = first_timeout
        self.followup_seconds = followup_seconds
        self.idle_unload = idle_unload
        self._last_activity = time.monotonic()

    def _set(self, **fields) -> None:
        if self.status is not None:
            try:
                self.status.update(**fields)
            except Exception:
                pass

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
        self.output("[listening for yes or no...]")
        text = self.stt.listen_and_transcribe(self.mic, 8.0)
        if not text:
            self._say("I didn't hear an answer, so I won't proceed.")
            return False
        self.output(f"you> {text}")
        return parse_yes_no(text)

    def _wait_for_wake(self) -> bool:
        self._set(state="listening")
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

    def _cue(self) -> None:
        """Show that Jarvis is listening with a short chime (no 'Yes, sir?')."""
        beep = getattr(self.tts, "beep", None)
        if callable(beep):
            self.output("jarvis> (listening)")
            beep()
            self.mic.flush()
            self.wake.reset()
        else:
            self._say(random.choice(CONFIRMATIONS))

    def _conversation(self) -> None:
        self._cue()
        timeout, first = self.first_timeout, True
        while True:
            self.output("[listening...]")
            text = self.stt.listen_and_transcribe(self.mic, timeout)
            if not text:
                frames = getattr(self.stt, "last_frames", None)
                if frames is not None:
                    levels = getattr(self.stt, "last_levels", [])
                    blocks = " ".join(str(int(sum(levels[i:i + 5]) / len(levels[i:i + 5])))
                                      for i in range(0, len(levels), 5))
                    kept = "yes" if getattr(self.stt, "last_audio", None) is not None else "no"
                    self.output(f"[no speech: {frames} frames, loudest {int(getattr(self.stt, 'last_loudest', 0))}, "
                                f"start threshold {int(getattr(self.stt, 'last_floor', 0))}, audio kept: {kept}]")
                    self.output(f"[levels per 0.4 s: {blocks}]")
                if first:
                    self._say("I didn't catch that, sir.")
                return
                if first:
                    self._say("I didn't catch that, sir.")
                return
            self.output(f"you> {text}   [transcribed in {getattr(self.stt, 'last_seconds', 0.0):.1f}s]")
            self._set(state="thinking")
            if is_end_phrase(text):
                self._say("Very good, sir.")
                return
            if self.identity is not None and not self.identity.session_active():
                if not self._authenticate():
                    return
            interrupted = self._say(self._ask(text))
            timeout = self.first_timeout if interrupted else self.followup_seconds
            first = False
            self._last_activity = time.monotonic()

    def _verified(self) -> bool:
        self._say("Okay, verified.")
        return True

    def _authenticate(self) -> bool:
        """Camera opens by itself, then the PIN. Fails closed."""
        ident = self.identity
        pin_ready = ident.pin_is_set()
        self._say("Please wait while I verify you.")
        if ident.face_enrolled():
            started = time.perf_counter()
            try:
                ok, score = ident.verify_face()
            except Exception as exc:
                self.output(f"! Face check failed: {type(exc).__name__}: {exc}")
                ok, score = False, 0.0
            self.output(f"[face match {score:.2f} in {time.perf_counter() - started:.1f}s]")
            if ok:
                return self._verified()
            self._say("I couldn't verify your face." + (" Please write your PIN." if pin_ready else ""))
        elif pin_ready:
            self._say("Please write your PIN.")
        if pin_ready:
            if ident.verify_pin_interactively():
                return self._verified()
            self._say("That PIN was not accepted.")
        elif not ident.face_enrolled():
            self._say("No identity is set up yet, sir. Please run the setup commands.")
        self._say("I can't continue without verifying your identity, sir.")
        return False

    def _ask(self, text: str) -> str:
        self.output("[thinking...]")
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

        self.output(f"[agent {result.seconds:.1f}s | {result.model}]")

        note = "I've switched to a backup model, sir. " if getattr(result, "skipped", ()) else ""
        if result.status == "stopped":
            return "Stopped, sir."
        if result.status == "max_steps":
            return "I couldn't finish that within my step limit, sir."
        return note + (speakable(result.text) or "Done, sir.")

    def _say(self, text: str) -> bool:
        self.output(f"jarvis> {text}")
        self._set(state="speaking")
        interrupted = self.tts.speak(text, interrupted=self._interrupt_check)
        self._set(state="listening")
        self.mic.flush()
        self.wake.reset()
        return bool(interrupted)

    def _interrupt_check(self) -> bool:
        frame = self.mic.poll()
        return frame is not None and self.wake.heard(frame, threshold=min(0.95, self.wake.threshold + 0.25))


def run_voice(app, agent, restore_confirm, output=print, identity=None, status=None) -> None:
    from voice.audio import MicStream
    from voice.speech_recognition import make_transcriber
    from voice.speech_synthesis import Speaker
    from voice.wake_word import WakeWordDetector

    settings = app.settings
    wake = WakeWordDetector(settings.wake_threshold)
    output("Loading speech recognition...")
    stt = make_transcriber(settings, output)
    tts = Speaker(settings.project_root / "models" / "kokoro", settings.tts_voice)
    loop = VoiceLoop(agent, MicStream(), wake, stt, tts, identity=identity, status=status, output=output)
    agent.engine.permissions.set_confirm(loop.confirm)
    if identity is not None:
        identity.console_trusted = False  # voice mode: every speaker must be verified
    if status is not None:
        status.update(voice=True)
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
        if identity is not None:
            identity.console_trusted = True
        if status is not None:
            status.update(voice=False, state="idle")