"""File tools restricted to one authorised workspace folder (path traversal blocked)."""
from __future__ import annotations

from pathlib import Path

from core.errors import JarvisError
from core.tool_registry import Tool, ToolRegistry

MAX_READ_CHARS = 20000


class Workspace:
    def __init__(self, root) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative: str) -> Path:
        if not relative or not relative.strip():
            raise JarvisError("A path is required.")
        candidate = (self.root / relative).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise JarvisError("That path is outside the allowed workspace folder.")
        return candidate


def register_file_tools(registry: ToolRegistry, ws: Workspace) -> None:
    def write_file(path: str, content: str, overwrite: bool = False) -> dict:
        target = ws.resolve(path)
        if target == ws.root:
            raise JarvisError("Give a file name, not the workspace folder.")
        if target.exists() and not overwrite:
            raise JarvisError("File already exists. Use overwrite=true only if the user wants it replaced.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {"path": str(target.relative_to(ws.root)), "bytes": len(content.encode("utf-8"))}

    def read_file(path: str) -> dict:
        target = ws.resolve(path)
        if not target.is_file():
            raise JarvisError("File not found.")
        text = target.read_text(encoding="utf-8", errors="replace")
        return {"path": path, "content": text[:MAX_READ_CHARS], "truncated": len(text) > MAX_READ_CHARS}

    def list_files(path: str = ".") -> dict:
        target = ws.resolve(path)
        if not target.is_dir():
            raise JarvisError("Folder not found.")
        names = sorted(p.name + ("/" if p.is_dir() else "") for p in target.iterdir())
        return {"path": path, "items": names[:200]}

    def delete_file(path: str) -> dict:
        target = ws.resolve(path)
        if not target.is_file():
            raise JarvisError("File not found. Only single files can be deleted.")
        target.unlink()
        return {"deleted": path}

    str_arg = {"type": "string"}
    registry.register(Tool(
        "write_file", "Create a text file in the workspace folder. Paths are relative to the workspace.",
        {"type": "object",
         "properties": {"path": str_arg, "content": str_arg, "overwrite": {"type": "boolean"}},
         "required": ["path", "content"]},
        write_file))
    registry.register(Tool(
        "read_file", "Read a text file from the workspace folder.",
        {"type": "object", "properties": {"path": str_arg}, "required": ["path"]}, read_file))
    registry.register(Tool(
        "list_files", "List the files in a workspace folder (default: the workspace root).",
        {"type": "object", "properties": {"path": str_arg}}, list_files))
    registry.register(Tool(
        "delete_file", "Delete one file from the workspace folder. Needs user confirmation.",
        {"type": "object", "properties": {"path": str_arg}, "required": ["path"]},
        delete_file, permission_level=2))