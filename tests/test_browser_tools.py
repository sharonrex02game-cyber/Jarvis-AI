import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from config.settings import load_settings
from core.errors import JarvisError
from tools import build_registry
from tools.browser import BrowserSession, check_url


def test_url_checks():
    assert check_url("example.com") == "https://example.com"
    assert check_url("http://example.com/a?b=1") == "http://example.com/a?b=1"
    for bad in ("javascript:alert(1)", "file:///C:/secret.txt", "ftp://example.com",
                "http://localhost:8000", "localhost:8000", "http://127.0.0.1",
                "http://10.0.0.5", "http://192.168.1.1", "http://169.254.169.254", ""):
        with pytest.raises(JarvisError):
            check_url(bad)


def test_registry_has_browser_tools_with_correct_levels(tmp_path):
    registry = build_registry(load_settings(project_root=tmp_path))
    for name in ("click_element", "fill_field"):
        assert registry.get(name).permission_level == 2
    for name in ("open_url", "web_search", "read_page", "get_links", "close_browser"):
        assert registry.get(name).permission_level == 1


def test_all_browser_jobs_run_on_one_dedicated_thread(tmp_path):
    session = BrowserSession(tmp_path / "profile")
    first = session.run(threading.get_ident)
    second = session.run(threading.get_ident)
    with ThreadPoolExecutor(max_workers=1) as pool:
        third = pool.submit(session.run, threading.get_ident).result()
    assert first == second == third != threading.get_ident()
    session.close()
    session.close()  # safe twice


def test_errors_and_timeouts_become_jarvis_errors(tmp_path):
    session = BrowserSession(tmp_path / "profile")

    def boom():
        raise ValueError("boom")

    with pytest.raises(JarvisError, match="boom"):
        session.run(boom)
    with pytest.raises(JarvisError, match="did not respond"):
        session.run(lambda: time.sleep(1), timeout=0.2)
    session.close()


def test_session_is_reusable_after_close(tmp_path):
    session = BrowserSession(tmp_path / "profile")
    assert session.run(lambda: 1) == 1
    session.close()
    assert session.run(lambda: 2) == 2
    session.close()