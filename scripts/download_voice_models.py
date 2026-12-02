"""One-time download of the voice models. Run: python -m scripts.download_voice_models"""
import os
import urllib.request

from config.settings import load_settings

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"


def fetch(url, target):
    print(f"Downloading {target.name} ...")
    part = target.with_name(target.name + ".part")
    urllib.request.urlretrieve(url, part)
    os.replace(part, target)


def main() -> int:
    settings = load_settings()
    folder = settings.project_root / "models" / "kokoro"
    folder.mkdir(parents=True, exist_ok=True)

    voices = folder / "voices-v1.0.bin"
    if not voices.exists():
        fetch(BASE + "voices-v1.0.bin", voices)
    if not any((folder / n).exists() for n in ("kokoro-v1.0.int8.onnx", "kokoro-v1.0.onnx")):
        try:
            fetch(BASE + "kokoro-v1.0.int8.onnx", folder / "kokoro-v1.0.int8.onnx")
        except Exception as exc:
            print(f"The small model failed ({exc}). Trying the full model (310 MB) ...")
            fetch(BASE + "kokoro-v1.0.onnx", folder / "kokoro-v1.0.onnx")

    print("Wake-word models ...")
    import openwakeword

    openwakeword.utils.download_models()

    print(f"Speech recognition model ({settings.stt_model}) ...")
    from faster_whisper import WhisperModel

    WhisperModel(settings.stt_model, device="cpu", compute_type="int8")
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())