"""Offline speech-recognition comparison: Whisper (what Jarvis uses now) against Moonshine.

Run from the project root:
    python -m scripts.stt_compare
Options:
    --reuse                use the clips saved by an earlier run (with --keep) instead of recording
    --keep                 keep the recorded clips afterwards (they are your voice, so they are deleted by default)
    --whisper-model NAME   Whisper model to test (default: your JARVIS_STT_MODEL, normally small.en)
    --arch NAME            Moonshine model variant to test (default: the library's English default)

Every engine hears exactly the same recordings. After the first Moonshine download, everything runs offline.
"""
import argparse
import re
import shutil
import time
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000
PROMPTS = (
    "Open Notepad and type hello world.",
    "What time is it, and how much memory am I using?",
    "Create a Python file called hello in my Python Projects folder.",
    "Search the web for JavaScript tutorials and tell me the top results.",
    "Remember that my name is Sharon and I prefer short answers.",
    "Hey Jarvis, please close the Notepad window.",
)


# ---------- scoring ----------
def words(text: str) -> list:
    return re.sub(r"[^a-z0-9' ]", " ", text.lower()).split()


def edit_distance(a: list, b: list) -> int:
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def errors(reference: str, heard: str) -> int:
    return edit_distance(words(reference), words(heard))


# ---------- audio files ----------
def save_wav(path: Path, audio: np.ndarray) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(audio.astype(np.int16).tobytes())


def load_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as handle:
        return np.frombuffer(handle.readframes(handle.getnframes()), dtype=np.int16)


def record_clips(folder: Path) -> list:
    from voice.audio import MicStream
    from voice.speech_recognition import Transcriber

    recorder = Transcriber("small.en")  # only its recording logic is used; no model is loaded
    folder.mkdir(parents=True, exist_ok=True)
    clips = []
    with MicStream() as mic:
        for number, prompt in enumerate(PROMPTS, 1):
            input(f'\n{number}/{len(PROMPTS)}  Press Enter, then read this aloud:\n   "{prompt}"')
            audio = recorder._record(mic, 8.0)
            if audio is None:
                print("   Nothing heard, skipping this one.")
                continue
            save_wav(folder / f"clip_{number}.wav", audio)
            clips.append((prompt, audio))
            print(f"   recorded {len(audio) / SAMPLE_RATE:.1f} seconds")
    return clips


def saved_clips(folder: Path) -> list:
    clips = []
    for number, prompt in enumerate(PROMPTS, 1):
        path = folder / f"clip_{number}.wav"
        if path.is_file():
            clips.append((prompt, load_wav(path)))
    return clips


# ---------- engines ----------
class WhisperEngine:
    def __init__(self, model_name: str) -> None:
        self.label = f"Whisper {model_name} (Jarvis now)"
        self._model_name = model_name
        self._transcriber = None

    def load(self) -> None:
        from voice.speech_recognition import Transcriber

        self._transcriber = Transcriber(self._model_name)
        self._transcriber.load()

    def transcribe(self, audio: np.ndarray) -> str:
        return self._transcriber.transcribe(audio)

    def close(self) -> None:
        self._transcriber = None


class MoonshineEngine:
    def __init__(self, arch_name: str | None) -> None:
        self.label = "Moonshine" + (f" {arch_name}" if arch_name else "")
        self._arch_name = arch_name
        self._transcriber = None

    def load(self) -> None:
        from moonshine_voice import Transcriber, get_model_for_language

        kwargs = {}
        if self._arch_name:
            import moonshine_voice

            try:
                kwargs["wanted_model_arch"] = moonshine_voice.ModelArch[self._arch_name]
            except KeyError:
                names = [member.name for member in moonshine_voice.ModelArch]
                raise RuntimeError(f"Unknown --arch '{self._arch_name}'. Available: {', '.join(names)}") from None
        model_path, model_arch = get_model_for_language("en", **kwargs)
        self.label = f"Moonshine {getattr(model_arch, 'name', model_arch)}"
        self._transcriber = Transcriber(model_path=model_path, model_arch=model_arch)

    def transcribe(self, audio: np.ndarray) -> str:
        from moonshine_voice import TranscriptEventListener

        done, state = [], {"pending": ""}

        class Collect(TranscriptEventListener):
            def on_line_text_changed(self, event):
                state["pending"] = event.line.text

            def on_line_completed(self, event):
                done.append(event.line.text)
                state["pending"] = ""

        stream = self._transcriber.create_stream(update_interval=0.5)
        stream.start()
        stream.add_listener(Collect())
        samples = (audio.astype(np.float32) / 32768.0).tolist()
        for start in range(0, len(samples), 1600):  # 0.1 second chunks, fed as fast as possible
            stream.add_audio(samples[start:start + 1600], SAMPLE_RATE)
        stream.stop()
        stream.close()
        if state["pending"]:
            done.append(state["pending"])
        return " ".join(part.strip() for part in done)

    def close(self) -> None:
        self._transcriber = None


# ---------- run ----------
def evaluate(engine, clips: list) -> dict:
    import gc

    import psutil

    process = psutil.Process()
    before = process.memory_info().rss
    started = time.perf_counter()
    engine.load()
    load_seconds = time.perf_counter() - started
    try:
        engine.transcribe(np.zeros(SAMPLE_RATE, dtype=np.int16))  # warm-up, not timed
    except Exception:
        pass
    ram_mb = (process.memory_info().rss - before) / 1e6

    rows, wrong, total_words, spent, heard_seconds = [], 0, 0, 0.0, 0.0
    for reference, audio in clips:
        started = time.perf_counter()
        heard = engine.transcribe(audio)
        took = time.perf_counter() - started
        mistakes = errors(reference, heard)
        wrong += mistakes
        total_words += len(words(reference))
        spent += took
        heard_seconds += len(audio) / SAMPLE_RATE
        rows.append((reference, heard, mistakes, took))
    engine.close()
    gc.collect()
    return {"label": engine.label, "load": load_seconds, "ram": ram_mb, "rows": rows,
            "wer": 100.0 * wrong / max(1, total_words), "avg": spent / max(1, len(clips)),
            "rtf": spent / max(0.001, heard_seconds)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare Whisper and Moonshine on your own voice.")
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--whisper-model", default="")
    parser.add_argument("--arch", default="")
    args = parser.parse_args()

    from config.settings import load_settings

    settings = load_settings()
    folder = settings.data_dir / "stt_test"
    clips = saved_clips(folder) if args.reuse else record_clips(folder)
    if not clips:
        print("No recordings to test.")
        return 1
    print(f"\n{len(clips)} clips, {sum(len(a) for _, a in clips) / SAMPLE_RATE:.0f} seconds of audio in total.")

    engines = [WhisperEngine(args.whisper_model or settings.stt_model), MoonshineEngine(args.arch or None)]
    results = []
    for engine in engines:
        print(f"\nTesting {engine.label} ...")
        try:
            results.append(evaluate(engine, clips))
        except Exception as exc:
            print(f"   SKIPPED: {type(exc).__name__}: {str(exc)[:300]}")

    print("\n" + "=" * 78)
    print(f"{'engine':<40}{'load':>7}{'RAM':>9}{'s/clip':>8}{'speed':>8}{'errors':>9}")
    for r in results:
        print(f"{r['label']:<40}{r['load']:>6.1f}s{r['ram']:>7.0f}MB{r['avg']:>7.1f}s{r['rtf']:>7.2f}x{r['wer']:>8.1f}%")
    print("speed = processing time / audio length (below 1.00x is faster than real time; lower is better)")
    print("errors = word error rate on your recordings (lower is better)")

    for index, (reference, _) in enumerate(clips):
        print(f"\nSaid:  {reference}")
        for r in results:
            _, heard, mistakes, took = r["rows"][index]
            print(f"  {r['label'][:24]:<24} [{mistakes} wrong, {took:.1f}s] {heard}")

    if args.keep:
        print(f"\nClips kept in {folder}. Delete them when you are done: Remove-Item -Recurse \"{folder}\"")
    else:
        shutil.rmtree(folder, ignore_errors=True)
        print("\nYour recordings were deleted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())