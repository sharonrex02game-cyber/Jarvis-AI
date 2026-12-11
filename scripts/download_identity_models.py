"""One-time download of the identity models. Run: python -m scripts.download_identity_models"""
import os
import urllib.request

from config.settings import load_settings

ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models/"
FILES = {
    "face_detection_yunet_2023mar.onnx": ZOO + "face_detection_yunet/face_detection_yunet_2023mar.onnx",
    "face_recognition_sface_2021dec.onnx": ZOO + "face_recognition_sface/face_recognition_sface_2021dec.onnx",
}


def main() -> int:
    folder = load_settings().project_root / "models" / "identity"
    folder.mkdir(parents=True, exist_ok=True)

    speaker = folder / "wespeaker_en_voxceleb_resnet34.onnx"
    if not speaker.exists():
        print("Downloading the speaker model ...")
        from huggingface_hub import hf_hub_download

        hf_hub_download("csukuangfj/speaker-embedding-models", speaker.name, local_dir=str(folder))

    for name, url in FILES.items():
        target = folder / name
        if target.exists():
            continue
        print(f"Downloading {name} ...")
        part = target.with_name(name + ".part")
        urllib.request.urlretrieve(url, part)
        if part.stat().st_size < 100_000 or part.read_bytes()[:20] == b"version https://git-":  # a Git LFS pointer, not the model
            part.unlink()
            raise SystemExit(f"{name} did not download correctly. Paste this message to Claude.")
        os.replace(part, target)
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())