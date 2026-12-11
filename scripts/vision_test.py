"""Vision model test. Run: python -m scripts.vision_test   (or: python -m scripts.vision_test model1 model2)"""
import sys
import time

from PIL import Image, ImageDraw

from config.settings import load_settings
from core.errors import JarvisError
from providers.base_provider import Message
from providers.openrouter import OpenRouterProvider
from vision.screenshot import to_data_url


def picture(width, height):
    image = Image.new("RGB", (width, height), (200, 30, 30))
    ImageDraw.Draw(image).text((10, 10), "HELLO", fill=(255, 255, 255))
    return image


def main() -> int:
    s = load_settings()
    models = sys.argv[1:] or list(dict.fromkeys(
        [s.openrouter_vision_model, "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"]))
    provider = OpenRouterProvider(s.openrouter_api_key, "")
    try:
        for model in models:
            print(f"\n{model}")
            for label, image in (("tiny 64x64", picture(64, 64)), ("large 1280x720", picture(1280, 720))):
                url = to_data_url(image)
                started = time.perf_counter()
                try:
                    reply = provider.complete(
                        [Message.user("What colour is the background of this image? Answer in one word.", images=(url,))],
                        None, model=model)
                    print(f"  {label} ({len(url) // 1024} KB): OK in {time.perf_counter() - started:.1f}s -> {reply.content[:60]!r}")
                except JarvisError as exc:
                    print(f"  {label} ({len(url) // 1024} KB): FAIL {exc.message[:300]}")
                time.sleep(3)
    finally:
        provider.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())