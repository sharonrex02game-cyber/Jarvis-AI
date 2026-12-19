"""Local dashboard server: read-only, 127.0.0.1 only. Run: python -m ui.server"""
from __future__ import annotations

import argparse
import importlib.util
import json
import socket
import sqlite3
import subprocess
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil

from config.settings import load_settings

PORT = 8765
UI_DIR = Path(__file__).resolve().parent
HTML = ("index.html", "text/html; charset=utf-8")
STATIC = {
    "/": HTML, "/index.html": HTML,
    "/dashboard.css": ("dashboard.css", "text/css; charset=utf-8"),
    "/dashboard.js": ("dashboard.js", "application/javascript; charset=utf-8"),
    "/orb.js": ("orb.js", "application/javascript; charset=utf-8"),
}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
       "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def host_allowed(header: str, port: int) -> bool:
    return (header or "") in (f"127.0.0.1:{port}", f"localhost:{port}")


def read_agent_status(path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        pid = int(data.get("pid") or 0)
        started = float(data.get("started") or 0)
    except (OSError, ValueError, TypeError):
        return {"online": False}
    online = False
    if pid and psutil.pid_exists(pid):
        try:
            online = abs(psutil.Process(pid).create_time() - started) < 2  # guards against reused PIDs
        except psutil.Error:
            online = False
    data["online"] = online
    if online:
        data["uptime_s"] = int(time.time() - started)
    return data


def read_history(path, limit: int = 12) -> list:
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()[-200:]
    except OSError:
        return []
    rows = []
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        rows.append({
            "time": str(entry.get("time", ""))[-8:],
            "tool": str(entry.get("tool") or f"verify {entry.get('method', '')}")[:40],
            "ok": bool(entry.get("ok")),
            "decision": str(entry.get("decision", ""))[:30],
            "error": str(entry.get("error", ""))[:120],
        })
        if len(rows) >= limit:
            break
    return rows


def read_cooldowns(path) -> list:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        now = time.time()
        return [{"name": str(k), "seconds": int(float(v) - now)} for k, v in data.items() if float(v) > now]
    except (OSError, ValueError, AttributeError):
        return []


def memory_count(db: Path):
    if not db.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=1)
        try:
            return conn.execute("SELECT COUNT(*) FROM memories WHERE category != 'task_history'").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def system_info(gpu: str) -> dict:
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(Path.home().anchor or "/")
    battery = psutil.sensors_battery()
    return {
        "cpu": psutil.cpu_percent(interval=None), "ram": mem.percent,
        "ram_used_gb": round(mem.used / 1e9, 1), "ram_total_gb": round(mem.total / 1e9, 1),
        "disk": disk.percent,
        "battery": None if battery is None else {"percent": round(battery.percent), "plugged": bool(battery.power_plugged)},
        "gpu": gpu,
    }


def module_status(settings, agent: dict) -> list:
    models, identity = settings.project_root / "models", settings.data_dir / "identity"
    kokoro = models / "kokoro"
    voice_ok = (kokoro / "voices-v1.0.bin").is_file() and any(
        (kokoro / n).is_file() for n in ("kokoro-v1.0.int8.onnx", "kokoro-v1.0.onnx"))
    pin, voice, face = ((identity / n).is_file() for n in ("pin.json", "voice.npy", "face.npy"))
    notes = memory_count(settings.data_dir / "memory.db")
    return [
        {"name": "AI brain", "ok": settings.has_api_key, "detail": "API key set" if settings.has_api_key else "no API key"},
        {"name": "Voice", "ok": voice_ok, "detail": "voice mode on" if agent.get("voice") else "voice mode off"},
        {"name": "Screen and OCR", "ok": importlib.util.find_spec("winocr") is not None, "detail": "local OCR"},
        {"name": "Browser", "ok": importlib.util.find_spec("playwright") is not None, "detail": "Playwright"},
        {"name": "Camera", "ok": True, "detail": "in use" if agent.get("camera") else "idle"},
        {"name": "Identity", "ok": pin, "detail": f"PIN {'yes' if pin else 'no'}, voice {'yes' if voice else 'no'}, face {'yes' if face else 'no'}"},
        {"name": "Memory", "ok": notes is not None, "detail": "no database yet" if notes is None else f"{notes} notes"},
    ]


def build_state(settings, gpu: str = "") -> dict:
    agent = read_agent_status(settings.data_dir / "status.json")
    return {
        "system": system_info(gpu),
        "agent": agent,
        "modules": module_status(settings, agent),
        "ai": {"api_key": settings.has_api_key, "vision_model": settings.openrouter_vision_model,
               "cooldowns": read_cooldowns(settings.data_dir / "model_cooldowns.json")},
        "history": read_history(settings.data_dir / "audit.log"),
    }


def detect_gpu() -> str:
    try:
        done = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_VideoController | Select-Object -First 1 -ExpandProperty Name)"],
            capture_output=True, text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        return done.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


class Handler(BaseHTTPRequestHandler):
    settings = None
    gpu = ""

    def log_message(self, *args) -> None:
        pass

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass

    def do_GET(self) -> None:
        if not host_allowed(self.headers.get("Host", ""), self.server.server_port):
            self._send(403, b"forbidden", "text/plain")
            return
        path = self.path.split("?", 1)[0]
        if path == "/api/state":
            self._send(200, json.dumps(build_state(self.settings, self.gpu)).encode("utf-8"), "application/json")
        elif path in STATIC:
            name, content_type = STATIC[path]
            self._send(200, (UI_DIR / name).read_bytes(), content_type)
        else:
            self._send(404, b"not found", "text/plain")


def _port_open(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
        return True
    except OSError:
        return False


def launch_dashboard(settings, argument: str = "", port: int = PORT) -> str:
    """Start (or stop) the dashboard as a separate process and open it in the browser."""
    pid_file = settings.data_dir / "dashboard.pid"
    if argument == "stop":
        try:
            proc = psutil.Process(int(pid_file.read_text()))
            if "ui.server" not in " ".join(proc.cmdline()):
                return "The dashboard is not running."
            proc.terminate()
            pid_file.unlink(missing_ok=True)
            return "Dashboard stopped."
        except (OSError, ValueError, psutil.Error):
            return "The dashboard is not running."
    if not _port_open(port):
        subprocess.Popen(
            [sys.executable, "-m", "ui.server", "--no-open", "--port", str(port)],
            cwd=str(settings.project_root), creationflags=subprocess.CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(25):
            if _port_open(port):
                break
            time.sleep(0.2)
        else:
            return "The dashboard did not start. Try: python -m ui.server"
    url = f"http://127.0.0.1:{port}/"
    webbrowser.open(url)
    return f"Dashboard open at {url}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Jarvis dashboard (local, read-only)")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args(argv)

    settings = load_settings()
    psutil.cpu_percent(interval=None)  # the first reading is meaningless; prime it
    Handler.settings, Handler.gpu = settings, detect_gpu()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    pid_file = settings.data_dir / "dashboard.pid"
    pid_file.write_text(str(psutil.Process().pid))
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Jarvis dashboard at {url}  (Ctrl+C to stop)")
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        pid_file.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())