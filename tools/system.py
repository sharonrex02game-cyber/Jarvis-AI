"""Read-only system tools (permission level 1)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from core.errors import JarvisError
from core.tool_registry import Tool, ToolRegistry


def get_current_time() -> dict:
    now = datetime.now().astimezone()
    return {"iso": now.isoformat(timespec="seconds"), "weekday": now.strftime("%A")}


def get_system_info(kind: str) -> dict:
    import psutil

    if kind == "cpu":
        return {
            "cpu_percent": psutil.cpu_percent(interval=0.5),
            "cores": psutil.cpu_count(logical=False),
            "threads": psutil.cpu_count(),
        }
    if kind == "ram":
        mem = psutil.virtual_memory()
        return {"used_gb": round(mem.used / 1e9, 1), "total_gb": round(mem.total / 1e9, 1), "percent": mem.percent}
    if kind == "disk":
        disk = psutil.disk_usage(Path.home().anchor or "/")
        return {"used_gb": round(disk.used / 1e9), "total_gb": round(disk.total / 1e9), "percent": disk.percent}
    if kind == "battery":
        battery = psutil.sensors_battery()
        if battery is None:
            return {"battery": "not available"}
        return {"percent": round(battery.percent), "plugged_in": battery.power_plugged}
    if kind == "network":
        up = [name for name, stats in psutil.net_if_stats().items() if stats.isup]
        return {"interfaces_up": len(up)}
    raise JarvisError(f"Unknown kind '{kind}'.")


def register_system_tools(registry: ToolRegistry) -> None:
    registry.register(Tool(
        "get_current_time", "Get the current date and time.",
        {"type": "object", "properties": {}}, get_current_time,
    ))
    registry.register(Tool(
        "get_system_info", "Get CPU, RAM, disk, battery or network information.",
        {
            "type": "object",
            "properties": {"kind": {"type": "string", "enum": ["cpu", "ram", "disk", "battery", "network"]}},
            "required": ["kind"],
        },
        get_system_info, timeout=10.0,
    ))