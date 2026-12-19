import pytest

from config.settings import load_settings
from core.errors import ConfigurationError, JarvisError
from voice import speech_recognition as sr


def test_defaults(tmp_path):
    settings = load_settings(project_root=tmp_path)
    assert settings.stt_engine == "moonshine" and settings.voice_on_start is True


def test_env_overrides(tmp_path):
    (tmp_path / ".env").write_text("JARVIS_STT_ENGINE=whisper\nJARVIS_VOICE_ON_START=false\n")
    settings = load_settings(project_root=tmp_path)
    assert settings.stt_engine == "whisper" and settings.voice_on_start is False


def test_invalid_engine_is_rejected(tmp_path):
    (tmp_path / ".env").write_text("JARVIS_STT_ENGINE=fancy\n")
    with pytest.raises(ConfigurationError):
        load_settings(project_root=tmp_path)


def test_moonshine_is_used_when_it_loads(tmp_path, monkeypatch):
    monkeypatch.setattr(sr.MoonshineTranscriber, "load", lambda self: "engine")
    engine = sr.make_transcriber(load_settings(project_root=tmp_path), output=lambda line: None)
    assert isinstance(engine, sr.MoonshineTranscriber)


def test_whisper_is_the_fallback_when_moonshine_fails(tmp_path, monkeypatch):
    def broken(self):
        raise JarvisError("no model")

    monkeypatch.setattr(sr.MoonshineTranscriber, "load", broken)
    lines = []
    engine = sr.make_transcriber(load_settings(project_root=tmp_path), output=lines.append)
    assert type(engine) is sr.Transcriber and any("Falling back" in line for line in lines)