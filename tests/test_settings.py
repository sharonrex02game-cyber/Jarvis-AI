import pytest

from config.settings import load_settings
from core.errors import ConfigurationError


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("JARVIS_LOG_LEVEL", "OPENROUTER_MODEL", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_missing_env_file_uses_defaults(tmp_path):
    s = load_settings(project_root=tmp_path)
    assert s.env_file_found is False
    assert s.log_level == "INFO"
    assert s.has_api_key is False
    assert (tmp_path / "logs").is_dir()
    assert (tmp_path / "data").is_dir()


def test_values_are_read_from_env_file(tmp_path):
    (tmp_path / ".env").write_text(
        "OPENROUTER_API_KEY=secret123\nOPENROUTER_MODEL=test/model\nJARVIS_LOG_LEVEL=debug\n"
    )
    s = load_settings(project_root=tmp_path)
    assert s.env_file_found is True
    assert s.has_api_key is True
    assert s.openrouter_model == "test/model"
    assert s.log_level == "DEBUG"


def test_invalid_log_level_raises(tmp_path):
    (tmp_path / ".env").write_text("JARVIS_LOG_LEVEL=loud\n")
    with pytest.raises(ConfigurationError):
        load_settings(project_root=tmp_path)


def test_api_key_is_hidden_in_repr(tmp_path):
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=secret123\n")
    s = load_settings(project_root=tmp_path)
    assert "secret123" not in repr(s)