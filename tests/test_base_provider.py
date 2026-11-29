import pytest

from core.errors import ProviderError
from providers.base_provider import (
    BaseProvider,
    Message,
    ProviderResponse,
    ToolCall,
    ToolSpec,
)


def test_toolcall_valid_json():
    call = ToolCall.from_raw("c1", "type_text", '{"text": "Hello World"}')
    assert call.arguments == {"text": "Hello World"}
    assert call.parse_error is None


def test_toolcall_invalid_json_is_recorded_not_raised():
    call = ToolCall.from_raw("c1", "type_text", '{"text": ')
    assert call.arguments == {}
    assert "not valid JSON" in call.parse_error


def test_toolcall_non_object_arguments():
    call = ToolCall.from_raw("c1", "type_text", '["a", "b"]')
    assert call.parse_error == "Arguments must be a JSON object."


def test_toolcall_empty_arguments():
    call = ToolCall.from_raw("c1", "get_time", "")
    assert call.arguments == {}
    assert call.parse_error is None


def test_message_rejects_unknown_role():
    with pytest.raises(ValueError):
        Message("wizard", "hello")


def test_tool_message_requires_id():
    with pytest.raises(ValueError):
        Message("tool", "result")


def test_message_helpers():
    assert Message.system("s").role == "system"
    assert Message.user("u").role == "user"
    assert Message.assistant("a").role == "assistant"
    result = Message.tool_result("c1", "done")
    assert result.role == "tool" and result.tool_call_id == "c1"


def test_response_as_message_keeps_tool_calls():
    call = ToolCall.from_raw("c1", "open_application", '{"application_name": "Notepad"}')
    response = ProviderResponse(tool_calls=(call,), finish_reason="tool_calls")
    assert response.has_tool_calls is True
    message = response.as_message()
    assert message.role == "assistant"
    assert message.tool_calls == (call,)


def test_base_provider_cannot_be_instantiated():
    with pytest.raises(TypeError):
        BaseProvider()


def test_a_fake_provider_satisfies_the_interface():
    class Fake(BaseProvider):
        name = "fake"

        def complete(self, messages, tools=None, *, model=None):
            return ProviderResponse(content="hi", model=model or "fake-model")

    spec = ToolSpec("get_time", "Get the time", {"type": "object", "properties": {}})
    reply = Fake().complete([Message.user("hello")], [spec], model="m1")
    assert reply.content == "hi"
    assert reply.model == "m1"


def test_provider_error_is_structured():
    error = ProviderError("boom", details={"status": 500})
    assert error.to_dict() == {
        "error": "provider_error",
        "message": "boom",
        "details": {"status": 500},
    }