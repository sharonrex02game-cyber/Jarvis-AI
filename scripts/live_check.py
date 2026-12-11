"""Live check of everything built so far.
Run: python -m scripts.live_check            (add --skip-ui to skip Chrome/Notepad, --no-api to skip the API call)"""
import argparse
import json
import tempfile
import time
from pathlib import Path

from config.models import Cooldowns, ModelSelector
from config.settings import load_settings
from core.execution_engine import ExecutionEngine
from providers.base_provider import Message, ToolCall
from security.audit_log import AuditLog
from security.permissions import PermissionManager
from tools import build_registry

RESULTS = []


def check(name, fn):
    print(f"- {name} ... ", end="", flush=True)
    try:
        detail = fn() or ""
        status = "SKIP" if detail.startswith("skip:") else "PASS"
        print(f"{status} {detail}")
    except Exception as exc:
        status = "FAIL"
        print(f"FAIL {type(exc).__name__}: {str(exc)[:220]}")
    RESULTS.append((name, status))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-ui", action="store_true")
    parser.add_argument("--no-api", action="store_true")
    args = parser.parse_args()

    s = load_settings()
    registry = build_registry(s)
    engine = ExecutionEngine(registry, PermissionManager(lambda prompt: True), AuditLog(s.data_dir / "audit.log"))
    models = s.project_root / "models"

    def run(name, **arguments):
        result = engine.execute(ToolCall.from_raw("live", name, json.dumps(arguments)))
        if not result.ok:
            raise AssertionError(f"{name}: {result.error}")
        return result.output

    def settings_check():
        assert s.has_api_key, "OPENROUTER_API_KEY is empty"
        return f"model {s.openrouter_model or '(default)'}"

    def tools_check():
        expected = {"open_application", "type_text", "write_file", "read_file", "open_url", "read_screen_text", "get_current_time"}
        missing = expected - {t.name for t in registry.specs()}
        assert not missing, f"missing tools: {missing}"
        return f"{len(registry.specs())} tools"

    def files_check():
        ws = s.data_dir / "workspace"
        (ws / "live_check.txt").unlink(missing_ok=True)
        run("write_file", path="live_check.txt", content="hello")
        assert run("read_file", path="live_check.txt")["content"] == "hello"
        run("delete_file", path="live_check.txt")
        assert not (ws / "live_check.txt").exists()

    def windows_check():
        assert run("list_windows")["windows"], "no windows found"

    def memory_check():
        from memory.database import Database
        from memory.memory_manager import MemoryManager

        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "m.db")
            memory = MemoryManager(db)
            note = memory.add("project", "live check note about python")
            assert memory.search("python note")
            memory.forget(note["id"])
            db.close()

    def identity_check():
        from security.pin import PinStore

        folder = s.data_dir / "identity"
        missing = []
        if not PinStore(folder / "pin.json").is_set():
            missing.append("PIN")
        for name in ("voice.npy", "face.npy"):
            if not (folder / name).is_file():
                missing.append(name)
        for name in ("wespeaker_en_voxceleb_resnet34.onnx", "face_detection_yunet_2023mar.onnx",
                     "face_recognition_sface_2021dec.onnx"):
            if not (models / "identity" / name).is_file():
                missing.append(name)
        assert not missing, "missing: " + ", ".join(missing)

    def ocr_check():
        from vision.ocr import run_ocr
        from vision.screenshot import capture_screen

        text = run_ocr(capture_screen())["text"]
        assert len(text) > 20, "OCR read almost nothing"
        return f"{len(text)} characters read from the screen"

    def mic_check():
        from voice.audio import MicStream, rms

        print("(speak now) ", end="", flush=True)
        peaks = []
        with MicStream() as mic:
            for frame in mic.frames():
                peaks.append(rms(frame))
                if len(peaks) >= 20:
                    break
        return f"loudest level {int(max(peaks))} (above 300 while speaking is good)"

    def wake_check():
        from voice.wake_word import WakeWordDetector

        WakeWordDetector(s.wake_threshold).load()

    def stt_check():
        import numpy as np

        from voice.speech_recognition import Transcriber

        started = time.perf_counter()
        stt = Transcriber(s.stt_model)
        stt.transcribe(np.zeros(16000, dtype=np.int16))
        return f"{s.stt_model} loaded and ran in {time.perf_counter() - started:.1f}s"

    def tts_check():
        from voice.speech_synthesis import Speaker

        Speaker(models / "kokoro", s.tts_voice).speak("Live check. All systems nominal, sir.")

    def speaker_model_check():
        from voice.speaker_verification import SpeakerEmbedder

        SpeakerEmbedder(models / "identity")._load()

    def face_model_check():
        from vision.face_verification import FaceVerifier

        FaceVerifier(models / "identity")._load()

    def camera_check():
        from vision.camera import capture_frames

        frame = capture_frames(1)[0]
        return f"image {frame.shape[1]}x{frame.shape[0]} (the camera light was on briefly)"

    def browser_check():
        try:
            out = run("open_url", url="example.com")
            page = run("read_page")
            assert "documentation examples" in page["untrusted_page_text"], (
                f"title={out['title']!r} url={page['url']!r} text={page['untrusted_page_text'][:80]!r}"
            )
            return out["title"]
        finally:
            engine.execute(ToolCall.from_raw("live", "close_browser", "{}"))

    def notepad_check():
        run("open_application", application_name="notepad")
        run("type_text", text="Jarvis live check 123")
        text = run("read_screen_text", window="Notepad")["text"]
        assert "live check" in text.lower(), f"OCR saw: {text[:80]!r}"
        run("close_window", title="Notepad")
        return "typed and read back (if Notepad asks to save, choose Don't Save)"

    def api_check():
        from providers.openrouter import OpenRouterProvider
        from providers.retry import RetryingProvider

        selector = ModelSelector(s.openrouter_model, s.openrouter_fallback_models or None,
                                 Cooldowns(s.data_dir / "model_cooldowns.json"))
        chain = selector.chain()
        if not chain:
            return "skip: every model is cooling down (use /retry in Jarvis after waiting or adding credit)"
        provider = RetryingProvider(OpenRouterProvider(s.openrouter_api_key, ""), max_attempts=1)
        try:
            started = time.perf_counter()
            reply = provider.complete([Message.user("Reply with the single word OK.")], None, model=chain[0])
        finally:
            provider.close()
        return f"{chain[0]} answered in {time.perf_counter() - started:.1f}s: {reply.content[:30]!r}"

    print("LIVE CHECK. Do not touch the keyboard or mouse during the UI checks.\n")
    check("Settings and API key", settings_check)
    check("Tool registry", tools_check)
    check("File tools (create, read, delete)", files_check)
    check("Window listing", windows_check)
    check("Memory (temporary database)", memory_check)
    check("Identity files and models", identity_check)
    check("Screen capture and OCR", ocr_check)
    check("Microphone", mic_check)
    check("Wake-word model", wake_check)
    check("Speech recognition model", stt_check)
    check("Voice (you should hear it)", tts_check)
    check("Speaker-verification model", speaker_model_check)
    check("Face models", face_model_check)
    check("Camera", camera_check)
    if args.skip_ui:
        print("- Browser and Notepad checks ... SKIP (--skip-ui)")
    else:
        check("Browser (Chrome opens example.com)", browser_check)
        check("Notepad: open, type, read back with OCR", notepad_check)
    if args.no_api:
        print("- OpenRouter API ... SKIP (--no-api)")
    else:
        check("OpenRouter API (one tiny request)", api_check)

    failed = [name for name, status in RESULTS if status == "FAIL"]
    print(f"\n{sum(1 for _, st in RESULTS if st == 'PASS')} passed, {len(failed)} failed, "
          f"{sum(1 for _, st in RESULTS if st == 'SKIP')} skipped.")
    if failed:
        print("FAILED:", "; ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())