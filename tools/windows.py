"""Window management for Windows 11, using ctypes (no extra dependencies)."""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

import psutil

from core.errors import JarvisError
from core.tool_registry import Tool, ToolRegistry

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

_EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def window_title(hwnd) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def _process_name(hwnd) -> str:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name()
    except Exception:
        return ""


def _cloaked(hwnd) -> bool:
    value = wintypes.DWORD()
    dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(value), ctypes.sizeof(value))
    return bool(value.value)


def visible_windows() -> list[dict]:
    found: list[dict] = []

    def callback(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd) and not _cloaked(hwnd):
            title = window_title(hwnd)
            if title:
                found.append({"hwnd": hwnd, "title": title, "process": _process_name(hwnd)})
        return True

    proc = _EnumProc(callback)
    user32.EnumWindows(proc, 0)
    return found


def find_window(process_hint: str = "", title_hint: str = "") -> dict | None:
    for window in visible_windows():
        if (process_hint and process_hint in window["process"].lower()) or (
            title_hint and title_hint in window["title"].lower()
        ):
            return window
    return None


def foreground_title() -> str:
    return window_title(user32.GetForegroundWindow())


def focus(hwnd) -> bool:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # restore
    user32.keybd_event(0x12, 0, 0, 0)  # a tap of Alt lets us take the foreground
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.2)
    return user32.GetForegroundWindow() == hwnd


def _match(query: str) -> dict:
    needle = (query or "").lower().strip()
    if not needle:
        raise JarvisError("A window title is required.")
    for window in visible_windows():
        if needle in window["title"].lower() or needle in window["process"].lower():
            return window
    raise JarvisError(f"No open window matches '{query}'.")


def list_windows() -> dict:
    return {"windows": [{"title": w["title"], "process": w["process"]} for w in visible_windows()[:40]]}


def focus_window(title: str) -> dict:
    window = _match(title)
    if not focus(window["hwnd"]):
        raise JarvisError("Windows would not bring that window to the front.")
    return {"focused": window["title"]}


def close_window(title: str) -> dict:
    window = _match(title)
    user32.PostMessageW(window["hwnd"], 0x0010, 0, 0)  # WM_CLOSE: a polite close request
    return {"close_requested": window["title"], "note": "The application may ask to save first."}


def register_window_tools(registry: ToolRegistry) -> None:
    str_arg = {"type": "string", "description": "Part of the window title or program name."}
    registry.register(Tool("list_windows", "List open windows and the programs that own them.",
                           {"type": "object", "properties": {}}, list_windows))
    registry.register(Tool("focus_window", "Bring an open window to the front.",
                           {"type": "object", "properties": {"title": str_arg}, "required": ["title"]},
                           focus_window))
    registry.register(Tool("close_window", "Ask an open window to close. Needs user confirmation.",
                           {"type": "object", "properties": {"title": str_arg}, "required": ["title"]},
                           close_window, permission_level=2))