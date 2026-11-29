import pytest

from config.settings import load_settings
from core.logger import get_logger, setup_logging, shutdown_logging


@pytest.fixture
def settings(tmp_path):
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=secret123\n")
    s = load_settings(project_root=tmp_path)
    yield s
    shutdown_logging()


def read_log(settings):
    return (settings.logs_dir / "jarvis.log").read_text(encoding="utf-8")


def test_log_file_is_written(settings):
    setup_logging(settings)
    get_logger("test").info("hello jarvis")
    shutdown_logging()
    assert "hello jarvis" in read_log(settings)


def test_api_key_is_redacted(settings):
    setup_logging(settings)
    get_logger("test").info("key is secret123 here")
    shutdown_logging()
    text = read_log(settings)
    assert "secret123" not in text
    assert "***" in text


def test_repeated_setup_does_not_duplicate_handlers(settings):
    logger = setup_logging(settings)
    setup_logging(settings)
    setup_logging(settings)
    assert len(logger.handlers) == 2