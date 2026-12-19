"""Why did recordings not stop? Run: python -m scripts.vad_debug
Uses the clips kept by: python -m scripts.stt_compare --keep"""
import numpy as np

from config.settings import load_settings
from scripts.stt_compare import load_wav
from voice.audio import FRAME_SAMPLES, rms
from voice.speech_recognition import END_SILENCE_FRAMES, MIN_SPEECH_RMS


def main() -> int:
    folder = load_settings().data_dir / "stt_test"
    paths = sorted(folder.glob("clip_*.wav"))
    if not paths:
        print("No clips found. Run: python -m scripts.stt_compare --keep")
        return 1
    for path in paths:
        audio = load_wav(path)
        frames = [audio[i:i + FRAME_SAMPLES] for i in range(0, len(audio) - FRAME_SAMPLES + 1, FRAME_SAMPLES)]
        levels = np.array([rms(f) for f in frames])
        threshold = max(MIN_SPEECH_RMS, 2.5 * levels[:4].min())
        loud = levels > threshold
        print(f"\n{path.name}: {len(audio) / 16000:.1f}s, stop threshold {threshold:.0f}, quietest start frame {levels[:4].min():.0f}")
        print("  level per 0.4 s:", " ".join(str(int(levels[i:i + 5].mean())) for i in range(0, len(levels), 5)))
        if not loud.any():
            print("  never above the threshold")
            continue
        run = longest = 0
        for flag in loud[int(loud.argmax()):]:
            run = 0 if flag else run + 1
            longest = max(longest, run)
        quiet = levels[~loud]
        print(f"  longest quiet stretch after speech began: {longest} frames (needs {END_SILENCE_FRAMES} to stop)")
        print(f"  typical background level: {np.median(quiet) if len(quiet) else 0:.0f}, loudest: {levels.max():.0f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())