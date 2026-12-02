"""File tools restricted to authorised folders (path traversal blocked)."""
from __future__ import annotations

import fnmatch
import shutil
from pathlib import Path

from core.errors import JarvisError
from core.tool_registry import Tool, ToolRegistry

MAX_READ_CHARS = 20000
MAX_RESULTS = 100


class Workspace:
    """The authorised folders. The first one is the default for relative paths."""

    def __init__(self, root, extra_roots=()) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.roots = [self.root]
        for extra in extra_roots:
            path = Path(extra).expanduser().resolve()
            if path.is_dir() and path not in self.roots:
                self.roots.append(path)

    def resolve(self, text: str) -> Path:
        if not text or not text.strip():
            raise JarvisError("A path is required.")
        raw = Path(text.strip().strip('"'))
        candidate = (raw if raw.is_absolute() else self.root / raw).resolve()
        for root in self.roots:
            if candidate == root or root in candidate.parents:
                return candidate
        raise JarvisError("That path is outside the authorised folders. Use list_allowed_folders to see them.")


def register_file_tools(registry: ToolRegistry, ws: Workspace) -> None:
    def target(path: str) -> Path:
        resolved = ws.resolve(path)
        if resolved in ws.roots:
            raise JarvisError("That is an authorised folder itself, not a file or subfolder.")
        return resolved

    def existing(path: str) -> Path:
        resolved = target(path)
        if not resolved.exists():
            raise JarvisError("Not found.")
        return resolved

    def existing_file(path: str) -> Path:
        resolved = existing(path)
        if not resolved.is_file():
            raise JarvisError("That is not a file.")
        return resolved

    def list_allowed_folders() -> dict:
        return {"folders": [str(r) for r in ws.roots], "default_for_relative_paths": str(ws.root)}

    def list_files(path: str = ".") -> dict:
        folder = ws.resolve(path)
        if not folder.is_dir():
            raise JarvisError("Folder not found.")
        names = sorted(p.name + ("/" if p.is_dir() else "") for p in folder.iterdir())
        return {"path": str(folder), "items": names[:MAX_RESULTS]}

    def search_files(pattern: str, path: str = ".") -> dict:
        folder = ws.resolve(path)
        if not folder.is_dir():
            raise JarvisError("Folder not found.")
        hits = []
        for item in folder.rglob("*"):
            if fnmatch.fnmatch(item.name.lower(), pattern.lower()):
                hits.append(str(item))
                if len(hits) >= MAX_RESULTS:
                    break
        return {"matches": hits}

    def read_file(path: str) -> dict:
        text = existing_file(path).read_text(encoding="utf-8", errors="replace")
        return {"path": path, "content": text[:MAX_READ_CHARS], "truncated": len(text) > MAX_READ_CHARS}

    def write_file(path: str, content: str) -> dict:
        file = target(path)
        if file.exists():
            raise JarvisError("File already exists. overwrite_file replaces it, with user confirmation.")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")
        return {"created": str(file), "bytes": len(content.encode("utf-8"))}

    def append_file(path: str, content: str) -> dict:
        file = existing_file(path)
        with file.open("a", encoding="utf-8") as handle:
            handle.write(content)
        return {"appended_to": str(file)}

    def overwrite_file(path: str, content: str) -> dict:
        file = existing_file(path)
        file.write_text(content, encoding="utf-8")
        return {"overwritten": str(file)}

    def replace_in_file(path: str, old_text: str, new_text: str) -> dict:
        file = existing_file(path)
        text = file.read_text(encoding="utf-8")
        count = text.count(old_text)
        if not old_text or count == 0:
            raise JarvisError("The text to replace was not found.")
        file.write_text(text.replace(old_text, new_text), encoding="utf-8")
        return {"edited": str(file), "replacements": count}

    def create_folder(path: str) -> dict:
        folder = target(path)
        folder.mkdir(parents=True, exist_ok=True)
        return {"folder": str(folder)}

    def rename_file(path: str, new_name: str) -> dict:
        source = existing(path)
        if not new_name.strip() or Path(new_name).name != new_name:
            raise JarvisError("new_name must be a plain name without folders.")
        destination = source.with_name(new_name)
        if destination.exists():
            raise JarvisError("A file with that name already exists.")
        source.rename(destination)
        return {"renamed_to": str(destination)}

    def move_path(source: str, destination: str) -> dict:
        src = existing(source)
        dst = target(destination)
        if dst.exists():
            raise JarvisError("The destination already exists.")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return {"moved_to": str(dst)}

    def delete_file(path: str) -> dict:
        existing_file(path).unlink()
        return {"deleted": path}

    S = {"type": "string"}

    def add(name, description, props, required, fn, level=1):
        schema = {"type": "object", "properties": props}
        if required:
            schema["required"] = required
        registry.register(Tool(name, description, schema, fn, permission_level=level))

    add("list_allowed_folders", "List the folders Jarvis may use. Relative paths use the first one.", {}, [], list_allowed_folders)
    add("list_files", "List a folder's contents.", {"path": S}, [], list_files)
    add("search_files", "Find files by name pattern such as *.py.", {"pattern": S, "path": S}, ["pattern"], search_files)
    add("read_file", "Read a text file.", {"path": S}, ["path"], read_file)
    add("write_file", "Create a NEW text file (fails if it exists).", {"path": S, "content": S}, ["path", "content"], write_file)
    add("append_file", "Append text to an existing file.", {"path": S, "content": S}, ["path", "content"], append_file)
    add("overwrite_file", "Replace an existing file's whole content. Needs confirmation.", {"path": S, "content": S}, ["path", "content"], overwrite_file, 2)
    add("replace_in_file", "Replace text inside a file. Needs confirmation.", {"path": S, "old_text": S, "new_text": S}, ["path", "old_text", "new_text"], replace_in_file, 2)
    add("create_folder", "Create a folder.", {"path": S}, ["path"], create_folder)
    add("rename_file", "Rename a file or folder in place.", {"path": S, "new_name": S}, ["path", "new_name"], rename_file)
    add("move_path", "Move a file or folder. Needs confirmation.", {"source": S, "destination": S}, ["source", "destination"], move_path, 2)
    add("delete_file", "Delete one file. Needs confirmation.", {"path": S}, ["path"], delete_file, 2)