"""Sample tool definitions used to test tool calling in Phase 2.

These tools execute nothing. Real tools are registered in Phase 3 and later.
"""
from __future__ import annotations

from providers.base_provider import ToolSpec

SAMPLE_TOOLS: list[ToolSpec] = [
    ToolSpec(
        "open_application",
        "Open (launch) an application on the computer by name, such as Notepad, Chrome or VS Code.",
        {
            "type": "object",
            "properties": {
                "application_name": {
                    "type": "string",
                    "description": "The name of the application to open.",
                }
            },
            "required": ["application_name"],
        },
    ),
    ToolSpec(
        "type_text",
        "Type text with the keyboard into the window that currently has focus.",
        {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The exact text to type."}
            },
            "required": ["text"],
        },
    ),
    ToolSpec(
        "press_keys",
        "Press a key or a keyboard shortcut, for example ['ctrl', 's'].",
        {
            "type": "object",
            "properties": {
                "keys": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Keys pressed together, in order.",
                }
            },
            "required": ["keys"],
        },
    ),
    ToolSpec(
        "web_search",
        "Search the internet for a query.",
        {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "The search query."}},
            "required": ["query"],
        },
    ),
    ToolSpec(
        "open_url",
        "Open a web page address in the browser.",
        {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "The address to open."}},
            "required": ["url"],
        },
    ),
    ToolSpec(
        "create_file",
        "Create a file in a folder, optionally with content.",
        {
            "type": "object",
            "properties": {
                "folder": {"type": "string", "description": "The folder to create the file in."},
                "filename": {"type": "string", "description": "The file name, including extension."},
                "content": {"type": "string", "description": "Optional text to put in the file."},
            },
            "required": ["folder", "filename"],
        },
    ),
    ToolSpec(
        "delete_files",
        "Delete files or a folder. This is destructive and needs user confirmation.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File or folder to delete."},
                "recursive": {
                    "type": "boolean",
                    "description": "Delete everything inside a folder too.",
                },
            },
            "required": ["path"],
        },
    ),
    ToolSpec(
        "get_system_info",
        "Get information about the computer's current state.",
        {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["cpu", "ram", "disk", "battery", "network"],
                    "description": "Which information to get.",
                }
            },
            "required": ["kind"],
        },
    ),
]