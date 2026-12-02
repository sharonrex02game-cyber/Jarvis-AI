"""Mouse tools. Slam the mouse into the top-left screen corner to abort (pyautogui fail-safe)."""
from __future__ import annotations

from core.errors import JarvisError
from core.tool_registry import Tool, ToolRegistry


def _pg():
    import pyautogui

    pyautogui.PAUSE = 0.1
    return pyautogui


def _check(pg, x: int, y: int) -> None:
    width, height = pg.size()
    if not (0 <= x < width and 0 <= y < height):
        raise JarvisError(f"Coordinates are outside the screen ({width}x{height}).")


def get_screen_info() -> dict:
    pg = _pg()
    width, height = pg.size()
    x, y = pg.position()
    return {"width": width, "height": height, "mouse_x": x, "mouse_y": y}


def mouse_move(x: int, y: int) -> dict:
    pg = _pg()
    _check(pg, x, y)
    pg.moveTo(x, y, duration=0.2)
    return {"moved_to": [x, y]}


def mouse_click(x: int, y: int, button: str = "left", clicks: int = 1) -> dict:
    pg = _pg()
    _check(pg, x, y)
    if button not in ("left", "right", "middle"):
        raise JarvisError("button must be left, right or middle.")
    if clicks not in (1, 2):
        raise JarvisError("clicks must be 1 or 2.")
    pg.click(x, y, clicks=clicks, button=button)
    return {"clicked": [x, y], "button": button, "clicks": clicks}


def mouse_scroll(amount: int) -> dict:
    if abs(amount) > 50:
        raise JarvisError("Scroll amount must be between -50 and 50.")
    _pg().scroll(amount)
    return {"scrolled": amount}


def register_mouse_tools(registry: ToolRegistry) -> None:
    integer = {"type": "integer"}
    registry.register(Tool("get_screen_info", "Get the screen size and the mouse position.",
                           {"type": "object", "properties": {}}, get_screen_info))
    registry.register(Tool("mouse_move", "Move the mouse pointer to screen coordinates.",
                           {"type": "object", "properties": {"x": integer, "y": integer},
                            "required": ["x", "y"]}, mouse_move))
    registry.register(Tool(
        "mouse_click", "Click at screen coordinates. Needs user confirmation.",
        {"type": "object",
         "properties": {"x": integer, "y": integer,
                        "button": {"type": "string", "enum": ["left", "right", "middle"]},
                        "clicks": integer},
         "required": ["x", "y"]},
        mouse_click, permission_level=2))
    registry.register(Tool("mouse_scroll", "Scroll the mouse wheel (positive up, negative down).",
                           {"type": "object", "properties": {"amount": integer}, "required": ["amount"]},
                           mouse_scroll))