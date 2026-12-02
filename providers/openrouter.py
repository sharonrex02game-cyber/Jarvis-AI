"""OpenRouter provider (OpenAI-compatible chat/completions API).

The API key is sent only in the Authorization header and is masked in any
error message. Failures are raised as structured ProviderError subclasses.
"""
from __future__ import annotations

import json
from typing import Any

import httpx

from core.errors import (
    ConfigurationError,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimitError,
)
from core.logger import get_logger
from providers.base_provider import (
    BaseProvider,
    Message,
    ProviderResponse,
    ToolCall,
    ToolSpec,
    Usage,
)

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
log = get_logger("openrouter")


def _message_to_dict(message: Message) -> dict[str, Any]:
    if message.role == "tool":
        return {
            "role": "tool",
            "tool_call_id": message.tool_call_id,
            "content": message.content,
        }
    data: dict[str, Any] = {"role": message.role}
    if message.tool_calls:
        data["content"] = message.content or None
        data["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": call.raw_arguments or json.dumps(call.arguments),
                },
            }
            for call in message.tool_calls
        ]
    elif message.images:
        data["content"] = [{"type": "text", "text": message.content}] + [
            {"type": "image_url", "image_url": {"url": url}} for url in message.images
        ]
    elif message.images:
        data["content"] = [{"type": "text", "text": message.content}] + [
            {"type": "image_url", "image_url": {"url": url}} for url in message.images
        ]
    else:
        data["content"] = message.content
    return data


def _tool_to_dict(tool: ToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


class OpenRouterProvider(BaseProvider):
    name = "openrouter"

    def __init__(
        self,
        api_key: str,
        default_model: str = "",
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ConfigurationError(
                "OPENROUTER_API_KEY is not set. Add it to your .env file."
            )
        self._api_key = api_key
        self._default_model = default_model
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )

    def close(self) -> None:
        self._client.close()

    def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        *,
        model: str | None = None,
    ) -> ProviderResponse:
        chosen = model or self._default_model
        if not chosen:
            raise ConfigurationError(
                "No model configured. Set OPENROUTER_MODEL in your .env file."
            )
        body: dict[str, Any] = {
            "model": chosen,
            "messages": [_message_to_dict(m) for m in messages],
        }
        if tools:
            body["tools"] = [_tool_to_dict(t) for t in tools]
            body["tool_choice"] = "auto"

        try:
            response = self._client.post("chat/completions", json=body)
        except httpx.TimeoutException as exc:
            raise ProviderConnectionError(
                "The request to OpenRouter timed out.",
                details={"retryable": True, "reason": type(exc).__name__},
            ) from None
        except httpx.HTTPError as exc:
            raise ProviderConnectionError(
                "Could not reach OpenRouter. Check your internet connection.",
                details={"retryable": True, "reason": type(exc).__name__},
            ) from None

        if response.status_code != 200:
            self._raise_for_status(response)
        return self._parse(response, chosen)

    def _redact(self, text: str) -> str:
        return text.replace(self._api_key, "***") if self._api_key else text

    def _error_text(self, response: httpx.Response) -> str:
        try:
            data = response.json()
        except ValueError:
            return ""
        error = data.get("error") if isinstance(data, dict) else None
        if isinstance(error, dict):
            text = str(error.get("message") or "")
        elif isinstance(error, str):
            text = error
        else:
            text = ""
        return self._redact(text)[:300]

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        detail = self._error_text(response)
        suffix = f": {detail}" if detail else ""
        details: dict[str, Any] = {"status": status}

        if status in (401, 403):
            details["retryable"] = False
            raise ProviderAuthError(
                f"OpenRouter rejected the API key (HTTP {status}){suffix}", details=details
            )
        if status == 429:
            details["retryable"] = "per-day" not in detail.lower()
            try:
                details["retry_after"] = float(response.headers["retry-after"])
            except (KeyError, ValueError):
                pass
            raise ProviderRateLimitError(
                f"OpenRouter is rate limiting requests (HTTP 429){suffix}", details=details
            )
        if status == 402:
            details["retryable"] = False
            raise ProviderError(
                f"OpenRouter reports insufficient credits (HTTP 402){suffix}", details=details
            )
        details["retryable"] = status >= 500
        raise ProviderError(f"OpenRouter request failed (HTTP {status}){suffix}", details=details)

    def _parse(self, response: httpx.Response, requested_model: str) -> ProviderResponse:
        try:
            data = response.json()
        except ValueError:
            raise ProviderError(
                "OpenRouter returned a response that is not valid JSON.",
                details={"retryable": True},
            ) from None
        if not isinstance(data, dict):
            raise ProviderError("OpenRouter returned an unexpected response.")
        if data.get("error"):
            text = self._error_text(response) or "unknown error"
            raise ProviderError(
                f"OpenRouter returned an error: {text}", details={"retryable": True}
            )
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError(
                "OpenRouter returned no choices.", details={"retryable": True}
            )

        choice = choices[0]
        message = choice.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str):
            content = ""

        calls = []
        for index, raw in enumerate(message.get("tool_calls") or []):
            function = raw.get("function") or {}
            calls.append(
                ToolCall.from_raw(
                    raw.get("id") or f"call_{index}",
                    function.get("name") or "",
                    function.get("arguments"),
                )
            )

        usage = data.get("usage") or {}
        return ProviderResponse(
            content=content,
            tool_calls=tuple(calls),
            finish_reason=choice.get("finish_reason"),
            model=str(data.get("model") or requested_model),
            usage=Usage(
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
            ),
        )