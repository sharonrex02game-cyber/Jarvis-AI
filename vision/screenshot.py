
"""Screen capture. Runs only when a tool is called; keeps just the last few saved images."""
from __future__ import annotations
import itertools
import base64
import ctypes
import io
import time
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageGrab

from core.errors import JarvisError

try:
    ctypes.windll.user32.SetProcessDPIAware()  # real pixels, so coordinates match the mouse tools
except Exception:
    pass

KEEP_LAST = 5
_counter = itertools.count()

def capture_screen() -> Image.Image:
    try:
        return ImageGrab.grab()
    except Exception as exc:
        raise JarvisError(f"Could not capture the screen: {exc}") from None


def capture_foreground() -> tuple[Image.Image, tuple[int, int]]:
    """Capture the active window. Returns (image, (left, top) screen offset."""
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    hwnd = user32.GetForegroundWindow()
    rect = wintypes.RECT()
    if not hwnd or not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise JarvisError("There is no active window to capture.")
    left, top = max(rect.left, 0), max(rect.top, 0)
    if rect.right - left < 10 or rect.bottom - top < 10:
        raise JarvisError("The window is too small or minimised.")
    try:
        return ImageGrab.grab(bbox=(left, top, rect.right, rect.bottom)), (left, top)
    except Exception as exc:
        raise JarvisError(f"Could not capture the window: {exc}") from None


def save_screenshot(img: Image.Image, folder) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    path = folder / f"screen_{time.time_ns()}_{next(_counter):06d}.png"
    img.save(path)

    screenshots = sorted(
        folder.glob("screen_*.png"),
        key=lambda file: file.stat().st_mtime_ns,
        reverse=True,
    )

    for old in screenshots[KEEP_LAST:]:
        old.unlink(missing_ok=True)

    return path


def to_data_url(img: Image.Image, max_side: int = 1600, quality: int = 80) -> str:
    small = img.convert("RGB")
    small.thumbnail((max_side, max_side))
    buffer = io.BytesIO()
    small.save(buffer, "JPEG", quality=quality)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")