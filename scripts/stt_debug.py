"""Speech recognition debug. Run: python -m scripts.stt_debug   (optional: python -m scripts.stt_debug base.en)"""
import sys
import time

import numpy as np

from config.settings import load_settings
from voice.audio import FRAME_SAMPLES, MicStream, rms
from voice.speech_recognition import Transcriber

SECONDS = 5


def record():
    frames = []
    with MicStream() as mic:
        time.sleep(0.3)
        mic.flush()
        print(f"\nGO - speak a full sentence now ({SECONDS} seconds) ...")
        for frame in mic.frames():
            frames.append(frame)
            if len(frames) >= SECONDS * 16000 // FRAME_SAMPLES:
                break
    return np.concatenate(frames)


def show(model, x, label, **options):
    started = time.perf_counter()
    segments, _ = model.transcribe(x, language="en", beam_size=1, condition_on_previous_text=False, **options)
    parts = list(segments)
    took = time.perf_counter() - started
    print(f"  {label}: {' '.join(s.text.strip() for s in parts)!r}  ({took:.1f}s)")
    for s in parts:
        print(f"      no_speech={s.no_speech_prob:.2f}  avg_logprob={s.avg_logprob:.2f}")


def main() -> int:
    import sounddevice as sd

    settings = load_settings()
    name = sys.argv[1] if len(sys.argv) > 1 else settings.stt_model
    print(f"Loading {name} ...")
    model = Transcriber(name).load()

    audio = record()
    per_second = [int(rms(audio[i:i + 16000])) for i in range(0, len(audio), 16000)]
    print("Loudness per second (speech is usually 800 or more):", per_second)

    print("Playing back what the microphone heard ...")
    sd.play(audio, 16000)
    sd.wait()

    x = audio.astype(np.float32) / 32768.0
    loud = x / max(float(np.abs(x).max()), 1e-6) * 0.9
    print("\nTranscriptions:")
    show(model, x, "as recorded         ")
    show(model, loud, "volume boosted      ")
    show(model, loud, "filters switched off", no_speech_threshold=None, log_prob_threshold=None)
    show(model, loud, "with VAD filter     ", vad_filter=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())