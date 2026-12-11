"""Status file that the dashboard reads. Written by Jarvis, never read back by it."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import psutil


class StatusWriter:
    def __init__(self, path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._data = {
            "pid": os.getpid(), "started": psutil.Process().create_time(),
            "state": "idle", "task": "", "tool": "", "model": "", "voice": False,
            "camera": False, "session": "", "session_expires": 0, "pending": "",
        }
        self._write()

    def update(self, **fields) -> None:
        with self._lock:
            self._data.update(fields)
            self._write()

    def close(self) -> None:
        with self._lock:
            self._path.unlink(missing_ok=True)

    def _write(self) -> None:
        self._data["updated"] = time.time()
        temp = self._path.with_name(self._path.name + ".tmp")
        try:
            temp.write_text(json.dumps(self._data), encoding="utf-8")
            os.replace(temp, self._path)
        except OSError:
            pass  # the dashboard must never break Jarvis