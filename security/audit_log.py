"""Append-only audit log of tool decisions (one JSON object per line)."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


class AuditLog:
    def __init__(self, path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, **event) -> None:
        event["time"] = datetime.now().isoformat(timespec="seconds")
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, default=str) + "\n")