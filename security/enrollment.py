"""Setup commands for identity: /identity, /pin set, /enroll voice|face, /verify, /lock."""
from __future__ import annotations

import getpass

import numpy as np

from core.errors import JarvisError

PHRASES = (
    "Hey Jarvis, what time is it?",
    "Open my project folder and show me the files.",
    "The quick brown fox jumps over the lazy dog.",
    "Please remember that I prefer short answers.",
    "Jarvis, search the web for the weather today.",
)


def enroll_voice(identity, output=print, wait=input) -> None:
    from voice.audio import FRAME_SAMPLES, MicStream

    samples = []
    need = 4 * 16000 // FRAME_SAMPLES  # about 4 seconds each
    with MicStream() as mic:
        for number, phrase in enumerate(PHRASES, 1):
            wait(f'\n{number}/{len(PHRASES)}  Press Enter, then read this aloud:\n   "{phrase}"')
            mic.flush()
            frames = []
            for frame in mic.frames():
                frames.append(frame)
                if len(frames) >= need:
                    break
            samples.append(np.concatenate(frames))
    info = identity.enroll_voice(samples)
    output(f"Voice enrolled from {info['samples']} samples (consistency {info['min_similarity']:.2f}). "
           "Only numbers are stored, no recordings.")


def enroll_face(identity, output=print, wait=input) -> None:
    wait("The camera light will turn on. Look straight at the camera in good light, then press Enter.")
    features = identity.face.capture_features(5)
    identity.enroll_face(features)
    output(f"Face enrolled from {len(features)} frames. Only numbers are stored, no photos.")


def handle_identity_command(identity, command: str, argument: str) -> str:
    if command == "/identity":
        return identity.status_text()
    if command == "/lock":
        identity.lock()
        return "Session locked."
    if command == "/verify":
        return "Identity verified." if identity.verify_pin_interactively() else "Verification failed."
    if command == "/pin" and argument == "set":
        old = getpass.getpass("Current PIN: ") if identity.pin.is_set() else None
        new = getpass.getpass("New PIN (6 to 12 digits): ")
        if new != getpass.getpass("Repeat the new PIN: "):
            raise JarvisError("The PINs did not match.")
        identity.pin.set_pin(new, old)
        return "PIN saved."
    if command == "/enroll" and argument == "voice":
        enroll_voice(identity)
        return "Voice enrollment finished."
    if command == "/enroll" and argument == "face":
        enroll_face(identity)
        return "Face enrollment finished."
    return "Usage: /identity, /pin set, /enroll voice, /enroll face, /verify, /lock"