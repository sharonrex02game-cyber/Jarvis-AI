"""Voice hardware and performance check. Run: python -m scripts.voice_check"""
import time

import numpy as np
import psutil

from config.settings import load_settings
from voice.audio import FRAME_SAMPLES, MicStream
from voice.speech_recognition import Transcriber
from voice.speech_synthesis import Speaker
from voice.wake_word import WakeWordDetector


def mb() -> float:
    return psutil.Process().memory_info().rss / 1e6


def main() -> int:
    import sounddevice as sd

    settings = load_settings()
    print("Microphone:", sd.query_devices(kind="input")["name"])
    print("Speakers:  ", sd.query_devices(kind="output")["name"])
    print(f"RAM before loading: {mb():.0f} MB")

    wake = WakeWordDetector(settings.wake_threshold)
    stt = Transcriber(settings.stt_model)
    tts = Speaker(settings.project_root / "models" / "kokoro", settings.tts_voice)
    for name, part in (("wake word", wake), ("speech recognition", stt), ("voice", tts)):
        started = time.perf_counter()
        part.load()
        print(f"Loaded {name} in {time.perf_counter() - started:.1f}s, RAM now {mb():.0f} MB")

    print("\n1) Say 'Hey Jarvis' a few times in the next 8 seconds ...")
    process = psutil.Process()
    process.cpu_percent(None)
    best, hits, end = 0.0, 0, time.monotonic() + 8
    with MicStream() as mic:
        for frame in mic.frames():
            if wake.heard(frame):
                hits += 1
            best = max(best, wake.last_score)
            if time.monotonic() > end:
                break
    cpu = process.cpu_percent(None) / psutil.cpu_count()
    print(f"   detections: {hits}, best score: {best:.2f}, wake-word CPU: {cpu:.1f}% of this PC")

    print("\n2) Say a sentence now (4 seconds) ...")
    audio = []
    with MicStream() as mic:
        time.sleep(0.3)
        mic.flush()
        for frame in mic.frames():
            audio.append(frame)
            if len(audio) >= 4 * 16000 // FRAME_SAMPLES:
                break
    samples = np.concatenate(audio)
    print(f"   peak level: {int(np.abs(samples).max())} (should be well above 1000 when you speak)")
    text = stt.transcribe(samples)
    print(f"   heard: {text!r} (transcribed in {stt.last_seconds:.1f}s)")

    print("\n3) Speaking ...")
    started = time.perf_counter()
    tts.speak(f"I heard: {text}" if text else "I did not hear anything, sir.")
    print(f"   speech took {time.perf_counter() - started:.1f}s, RAM now {mb():.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())