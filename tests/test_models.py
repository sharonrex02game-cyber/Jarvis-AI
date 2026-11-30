import pytest

from config.models import (
    CANDIDATES,
    DEFAULT_FALLBACKS,
    DEFAULT_PRIMARY,
    ModelSelector,
    is_valid_slug,
)
from config.settings import load_settings
from core.errors import ConfigurationError


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("OPENROUTER_API_KEY", "OPENROUTER_MODEL", "OPENROUTER_FALLBACK_MODELS"):
        monkeypatch.delenv(name, raising=False)


def test_defaults():
    selector = ModelSelector()
    assert selector.primary == DEFAULT_PRIMARY
    assert selector.fallbacks == DEFAULT_FALLBACKS


def test_custom_models_and_dedupe():
    selector = ModelSelector("a/one", ("b/two", "a/one", "b/two"))
    assert selector.primary == "a/one"
    assert selector.fallbacks == ("b/two",)
    assert selector.chain() == ("a/one", "b/two")


def test_switch_keeps_old_primary_as_fallback():
    selector = ModelSelector("a/one", ("b/two",))
    selector.switch("c/three")
    assert selector.primary == "c/three"
    assert selector.chain() == ("c/three", "b/two", "a/one")


def test_invalid_slugs_are_rejected():
    for bad in ("", "bad", "has space/x"):
        with pytest.raises(ConfigurationError):
            ModelSelector("a/one", ()).switch(bad)
    with pytest.raises(ConfigurationError):
        ModelSelector("notaslug")


def test_candidates_are_valid():
    assert all(is_valid_slug(c.slug) for c in CANDIDATES)


def test_settings_parse_fallback_models(tmp_path):
    (tmp_path / ".env").write_text("OPENROUTER_FALLBACK_MODELS=a/one, b/two\n")
    settings = load_settings(project_root=tmp_path)
    assert settings.openrouter_fallback_models == ("a/one", "b/two")


def test_settings_default_fallbacks_are_empty(tmp_path):
    assert load_settings(project_root=tmp_path).openrouter_fallback_models == ()