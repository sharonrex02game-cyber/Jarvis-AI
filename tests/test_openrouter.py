import json

import httpx
import pytest

from core.errors import (
    ConfigurationError,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimitError,
)
from providers.base_provider import Message, ToolCall, ToolSpec
from providers.openrouter import OpenRouterProvider

KEY = "secret123"

TEXT_BODY = {
    "model": "test/model",
    "choices": [
        {"finish_reason": "stop", "message": {"role": "assistant", "content": "Hello!"}}
    ],
    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
}

TOOL_BODY = {
    "model": "test/model",
    "choices": [
        {
            "finish_reason": "tool_calls",
            "message": {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "open_application",
                            "arguments": '{"application_name": "Notepad"}',
                        },
                    }
                ],
            },
        }
    ],
}

SPEC = ToolSpec(
    "open_application",
    "Open an application",
    {
        "type": "object",
        "properties": {"application_name": {"type": "string"}},
        "required": ["application_name"],
    },
)


def make(handler, model="test/model"):
    return OpenRouterProvider(KEY, model, transport=httpx.MockTransport(handler))


def reply(body, status=200, headers=None):
    return httpx.Response(status, json=body, headers=headers)


def test_request_format():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return reply(TEXT_BODY)

    call = ToolCall.from_raw("c1", "open_application", '{"application_name": "Notepad"}')
    messages = [
        Message.system("sys"),
        Message.user("open notepad"),
        Message.assistant("", (call,)),
        Message.tool_result("c1", "opened"),
    ]
    make(handler).complete(messages, [SPEC])

    body = seen["body"]
    assert seen["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert seen["auth"] == f"Bearer {KEY}"
    assert body["model"] == "test/model"
    assert body["tool_choice"] == "auto"
    assert body["tools"][0] == {
        "type": "function",
        "function": {
            "name": "open_application",
            "description": "Open an application",
            "parameters": SPEC.parameters,
        },
    }
    assert body["messages"][2]["content"] is None
    assert body["messages"][2]["tool_calls"][0]["function"]["arguments"] == (
        '{"application_name": "Notepad"}'
    )
    assert body["messages"][3] == {"role": "tool", "tool_call_id": "c1", "content": "opened"}


def test_no_tools_means_no_tools_key_and_model_override():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return reply(TEXT_BODY)

    make(handler).complete([Message.user("hi")], model="other/model")
    assert "tools" not in seen["body"]
    assert "tool_choice" not in seen["body"]
    assert seen["body"]["model"] == "other/model"


def test_parses_text_reply_and_usage():
    result = make(lambda r: reply(TEXT_BODY)).complete([Message.user("hi")])
    assert result.content == "Hello!"
    assert result.has_tool_calls is False
    assert result.finish_reason == "stop"
    assert result.usage.prompt_tokens == 5
    assert result.usage.completion_tokens == 2


def test_parses_tool_call():
    result = make(lambda r: reply(TOOL_BODY)).complete([Message.user("open notepad")], [SPEC])
    assert result.has_tool_calls is True
    call = result.tool_calls[0]
    assert call.id == "call_1"
    assert call.name == "open_application"
    assert call.arguments == {"application_name": "Notepad"}
    assert call.parse_error is None


def test_malformed_tool_arguments_are_recorded_not_raised():
    body = json.loads(json.dumps(TOOL_BODY))
    body["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = '{"application_name": '
    result = make(lambda r: reply(body)).complete([Message.user("x")], [SPEC])
    assert result.tool_calls[0].parse_error is not None


@pytest.mark.parametrize(
    "status, error_type",
    [
        (401, ProviderAuthError),
        (403, ProviderAuthError),
        (429, ProviderRateLimitError),
        (402, ProviderError),
        (500, ProviderError),
    ],
)
def test_http_errors_map_to_structured_errors(status, error_type):
    body = {"error": {"message": f"problem with key {KEY}"}}
    with pytest.raises(error_type) as info:
        make(lambda r: reply(body, status)).complete([Message.user("hi")])
    assert KEY not in str(info.value)
    assert KEY not in str(info.value.to_dict())
    assert info.value.details["status"] == status


def test_retryable_flags_and_retry_after():
    with pytest.raises(ProviderRateLimitError) as info:
        make(lambda r: reply({}, 429, {"Retry-After": "7"})).complete([Message.user("hi")])
    assert info.value.details["retryable"] is True
    assert info.value.details["retry_after"] == 7.0

    with pytest.raises(ProviderAuthError) as info:
        make(lambda r: reply({}, 401)).complete([Message.user("hi")])
    assert info.value.details["retryable"] is False


def test_error_inside_a_200_response_is_reported():
    body = {"error": {"message": "Provider returned error"}}
    with pytest.raises(ProviderError):
        make(lambda r: reply(body)).complete([Message.user("hi")])


def test_empty_choices_and_invalid_json():
    with pytest.raises(ProviderError):
        make(lambda r: reply({"choices": []})).complete([Message.user("hi")])
    with pytest.raises(ProviderError):
        make(lambda r: httpx.Response(200, content=b"not json")).complete([Message.user("hi")])


def test_network_failures_become_connection_errors():
    def refuse(request):
        raise httpx.ConnectError("boom")

    def too_slow(request):
        raise httpx.ReadTimeout("slow")

    for handler in (refuse, too_slow):
        with pytest.raises(ProviderConnectionError) as info:
            make(handler).complete([Message.user("hi")])
        assert info.value.details["retryable"] is True


def test_missing_key_and_missing_model():
    with pytest.raises(ConfigurationError):
        OpenRouterProvider("", "some/model")

    calls = []

    def handler(request):
        calls.append(request)
        return reply(TEXT_BODY)

    with pytest.raises(ConfigurationError):
        make(handler, model="").complete([Message.user("hi")])
    assert calls == []