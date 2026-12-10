"""Memory tools: the AI can save, look up and (with confirmation) delete notes."""
from __future__ import annotations

from core.errors import JarvisError
from core.tool_registry import Tool, ToolRegistry
from memory.memory_manager import USER_CATEGORIES, MemoryManager


def register_memory_tools(registry: ToolRegistry, memory: MemoryManager) -> None:
    def remember(category: str, text: str) -> dict:
        return memory.add(category, text)

    def recall(query: str = "", limit: int = 5) -> dict:
        rows = memory.search(query, max(1, min(int(limit), 20))) if query.strip() else memory.list(limit=10)
        return {"memories": [{"id": r["id"], "category": r["category"], "text": r["text"]} for r in rows]}

    def forget_memory(memory_id: int) -> dict:
        if not memory.forget(int(memory_id)):
            raise JarvisError("No memory with that id.")
        return {"forgotten": memory_id}

    S = {"type": "string"}
    registry.register(Tool(
        "remember", "Save a lasting fact or preference about the user. Never passwords, PINs or card numbers.",
        {"type": "object",
         "properties": {"category": {"type": "string", "enum": list(USER_CATEGORIES)}, "text": S},
         "required": ["category", "text"]},
        remember))
    registry.register(Tool(
        "recall", "Look up saved notes by keywords (or list recent ones if no query is given).",
        {"type": "object", "properties": {"query": S, "limit": {"type": "integer"}}}, recall))
    registry.register(Tool(
        "forget_memory", "Delete one saved note by its id. Needs confirmation.",
        {"type": "object", "properties": {"memory_id": {"type": "integer"}}, "required": ["memory_id"]},
        forget_memory, permission_level=2))