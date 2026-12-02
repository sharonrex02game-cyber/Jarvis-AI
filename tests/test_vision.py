import base64
import io
from types import SimpleNamespace

import pytest
from PIL import Image

from config.settings import load_settings
from core.errors import JarvisError
from providers.base_provider import Message
from providers.openrouter import _message_to_dict
from tools import build_registry
from vision.ocr import find_text, parse_ocr_result
from vision.screenshot import save_screenshot, to_data_url

OCR = {
    "text": "File Edit\nSave",
    "lines": [
        {"text": "File Edit", "words": [
            {"text": "File", "bounding_rect": {"x": 10, "y": 20, "width": 30, "height": 10}},
            {"text": "Edit", "bounding_rect": {"x": 50, "y": 20, "width": 30, "height": 10}}]},
        {"text": "Save", "words": [
            {"text": "Save", "bounding_rect": {"x": 100, "y": 200, "width": 40, "height": 20}}]},
    ],
}


def fake_capture(offset=(0, 0)):
    return lambda window="", delay_seconds=0: (Image.new("RGB", (100, 50), "white"), offset)


def test_data_url_is_jpeg_and_downscaled():
    url = to_data_url(Image.new("RGB", (3000, 2000), "blue"))
    assert url.startswith("data:image/jpeg;base64,")
    image = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
    assert max(image.size) <= 1600


def test_only_the_last_screenshots_are_kept(tmp_path):
    for _ in range(7):
        save_screenshot(Image.new("RGB", (10, 10)), tmp_path)
    assert len(list(tmp_path.glob("*.png"))) == 5


def test_ocr_parsing_and_find_text():
    parsed = parse_ocr_result(OCR)
    assert parsed["lines"][0] == {"text": "File Edit", "x": 10, "y": 20, "w": 70, "h": 10}
    assert find_text(parsed["lines"], "SAVE") == [{"text": "Save", "x": 120, "y": 210}]
    assert parse_ocr_result(OCR, scale=0.5)["lines"][0]["x"] == 20
    as_object = SimpleNamespace(text="Hi", lines=[SimpleNamespace(text="Hi", words=[
        SimpleNamespace(text="Hi", bounding_rect=SimpleNamespace(x=1, y=2, width=3, height=4))])])
    assert parse_ocr_result(as_object)["lines"][0]["w"] == 3


def test_image_messages_are_sent_as_content_parts():
    message = Message.user("What is this?", images=("data:image/jpeg;base64,AAA",))
    content = _message_to_dict(message)["content"]
    assert content[0] == {"type": "text", "text": "What is this?"}
    assert content[1]["image_url"]["url"] == "data:image/jpeg;base64,AAA"


def test_screen_tools_have_the_right_permission_levels(tmp_path):
    registry = build_registry(load_settings(project_root=tmp_path))
    assert registry.get("take_screenshot").permission_level == 1
    for name in ("read_screen_text", "find_on_screen", "describe_screen"):
        assert registry.get(name).permission_level == 2


def test_find_on_screen_adds_the_window_offset(tmp_path, monkeypatch):
    registry = build_registry(load_settings(project_root=tmp_path))
    monkeypatch.setattr("tools.screen._capture", fake_capture((100, 50)))
    monkeypatch.setattr("tools.screen.run_ocr", lambda img: {
        "text": "Save", "lines": [{"text": "Save", "x": 10, "y": 20, "w": 40, "h": 20}]})
    result = registry.get("find_on_screen").function("save")
    assert result["matches"] == [{"text": "Save", "x": 130, "y": 80}]


def test_describe_screen_uses_the_vision_function(tmp_path, monkeypatch):
    seen = {}

    def vision(data_url, question):
        seen["url"], seen["question"] = data_url, question
        return "It is a test."

    settings = load_settings(project_root=tmp_path)
    monkeypatch.setattr("tools.screen._capture", fake_capture())
    result = build_registry(settings, vision).get("describe_screen").function("What error?")
    assert result["answer"] == "It is a test."
    assert seen["url"].startswith("data:image/jpeg;base64,") and seen["question"] == "What error?"
    with pytest.raises(JarvisError):
        build_registry(settings).get("describe_screen").function("What error?")