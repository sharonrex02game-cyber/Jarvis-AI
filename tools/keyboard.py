"""Keyboard tools. Typing uses Windows SendInput, so any text works."""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

from core.errors import JarvisError
from core.tool_registry import Tool, ToolRegistry
from tools.windows import foreground_title

MAX_TYPE_CHARS = 2000
SHELL_HINTS = ("powershell", "command prompt", "cmd.exe", "windows terminal", "git bash", "wsl")
KEY_ALIASES = {"control": "ctrl", "return": "enter", "escape": "esc", "del": "delete",
               "windows": "win", "super": "win", "meta": "win"}
BLOCKED_KEYS = {"win", "winleft", "winright", "command"}
BLOCKED_COMBOS = {frozenset({"alt", "f4"}), frozenset({"ctrl", "alt", "delete"})}


class _KeyInput(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MouseInput(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _InputUnion(ctypes.Union):
    _fields_ = [("ki", _KeyInput), ("mi", _MouseInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]


def _send(vk: int = 0, scan: int = 0, flags: int = 0) -> None:
    item = _Input(type=1, u=_InputUnion(ki=_KeyInput(vk, scan, flags, 0, 0)))
    if ctypes.windll.user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(_Input)) != 1:
        raise JarvisError("Windows did not accept the keyboard input.")


def _tap(vk: int) -> None:
    _send(vk)
    _send(vk, 0, 2)


def _type(text: str, delay: float = 0.01) -> None:
    for ch in text.replace("\r\n", "\n"):
        if ch == "\n":
            _tap(0x0D)
        elif ch == "\t":
            _tap(0x09)
        else:
            data = ch.encode("utf-16-le")
            for i in range(0, len(data), 2):
                unit = int.from_bytes(data[i:i + 2], "little")
                _send(0, unit, 4)       # unicode key down
                _send(0, unit, 4 | 2)   # unicode key up
        time.sleep(delay)


def normalize_keys(keys: list[str]) -> list[str]:
    if not keys:
        raise JarvisError("No keys given.")
    out = [KEY_ALIASES.get(k.strip().lower(), k.strip().lower()) for k in keys]
    if any(k in BLOCKED_KEYS for k in out):
        raise JarvisError("Windows-key shortcuts are blocked for safety.")
    if frozenset(out) in BLOCKED_COMBOS:
        raise JarvisError("That shortcut is blocked for safety. Use close_window to close an application.")
    import pyautogui

    for key in out:
        if key not in pyautogui.KEYBOARD_KEYS:
            raise JarvisError(f"Unknown key '{key}'.")
    return out


def _target_window() -> str:
    title = foreground_title()
    if any(hint in title.lower() for hint in SHELL_HINTS):
        raise JarvisError(f"Refusing to send keys to a terminal window ('{title}').")
    return title


def type_text(text: str) -> dict:
    if len(text) > MAX_TYPE_CHARS:
        raise JarvisError(f"Text is too long (limit {MAX_TYPE_CHARS} characters).")
    title = _target_window()
    _type(text)
    return {"typed_characters": len(text), "window": title}


def press_keys(keys: list) -> dict:
    names = normalize_keys([str(k) for k in keys])
    title = _target_window()
    import pyautogui

    pyautogui.hotkey(*names)
    return {"pressed": "+".join(names), "window": title}


def register_keyboard_tools(registry: ToolRegistry) -> None:
    registry.register(Tool(
        "type_text", "Type text into the window that currently has focus.",
        {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
        type_text, timeout=60.0))
    registry.register(Tool(
        "press_keys", "Press a key or shortcut such as ['ctrl','s'] or ['enter'].",
        {"type": "object",
         "properties": {"keys": {"type": "array", "items": {"type": "string"}}},
         "required": ["keys"]},
        press_keys))