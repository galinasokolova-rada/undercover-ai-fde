"""One completion attempt per adapter call."""

from collections.abc import Iterable
from dataclasses import dataclass
from http import HTTPStatus
from math import isfinite
from time import perf_counter
from typing import Protocol, cast

import httpx
from httpx import Client as OllamaHttpClient
from ollama import ChatResponse
from openai import (
    APIConnectionError,
    APIResponseValidationError,
    APIStatusError,
    APITimeoutError,
    DefaultHttpxClient,
    OpenAI,
    omit,
)
from openai.lib._pydantic import to_strict_json_schema
from openai.types.chat import ChatCompletion, ChatCompletionMessageParam

from .contracts import BaselineRequest
from .results import AttemptTelemetry, Failure, ProviderConfig, Usage

_HTTP_STATUS_LIMIT = 600


@dataclass(frozen=True, slots=True)
class ProviderReply:
    content: str | None
    telemetry: AttemptTelemetry


class Provider(Protocol):
    @property
    def config(self) -> ProviderConfig: ...

    def complete(self, request: BaselineRequest) -> ProviderReply: ...


class FakeProvider:
    """Replay scripted replies or interruptions without an SDK client."""

    def __init__(
        self, config: ProviderConfig, replies: Iterable[ProviderReply | BaseException]
    ):
        if config.kind != "fake":
            raise ValueError("FakeProvider requires fake settings")
        self.config = config
        self.requests: list[BaselineRequest] = []
        self._replies = iter(replies)

    def complete(self, request: BaselineRequest) -> ProviderReply:
        self.requests.append(request)
        reply = next(self._replies)
        if isinstance(reply, BaseException):
            raise reply
        return reply


def _http_failure(status: int) -> Failure:
    if status == HTTPStatus.REQUEST_TIMEOUT:
        return "timeout"
    if status == HTTPStatus.TOO_MANY_REQUESTS:
        return "rate_limit"
    if HTTPStatus.INTERNAL_SERVER_ERROR <= status < _HTTP_STATUS_LIMIT:
        return "unavailable"
    return "provider_error"


def _failed(
    started: float, failure: Failure, status: int | None = None
) -> ProviderReply:
    return ProviderReply(
        None,
        AttemptTelemetry(
            latency_seconds=perf_counter() - started,
            failure=failure,
            status_code=status,
        ),
    )


def _tokens(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _cost(value: object) -> float | None:
    if (
        isinstance(value, (float, int))
        and not isinstance(value, bool)
        and isfinite(value)
        and value >= 0
    ):
        return float(value)
    return None


def _finish_failure(reason: str | None, content: str | None) -> Failure | None:
    if reason in {"content_filter", "refusal"}:
        return "refusal"
    if reason == "length":
        return "truncated"
    if reason in {"tool_calls", "function_call"} or not isinstance(content, str):
        return "invalid_response"
    return None


def _context_failure(settings: ProviderConfig, usage: Usage) -> Failure | None:
    if not settings.strict_context:
        return None
    if usage.input_tokens is None or usage.output_tokens is None:
        return "context_budget"
    context = settings.context_size or 0
    budget = settings.max_output_tokens or 0
    if usage.input_tokens + budget >= context or usage.output_tokens > budget:
        return "context_budget"
    return None


def _ollama_reply(
    started: float, response: ChatResponse, settings: ProviderConfig
) -> ProviderReply:
    content = response.message.content
    failure = _finish_failure(response.done_reason, content)
    if failure is None and (
        response.done is not True
        or settings.strict_context
        and response.done_reason != "stop"
    ):
        failure = "invalid_response"
    usage = Usage(
        input_tokens=_tokens(response.prompt_eval_count),
        output_tokens=_tokens(response.eval_count),
    )
    failure = failure or _context_failure(settings, usage)
    return ProviderReply(
        content if failure is None else None,
        AttemptTelemetry(
            latency_seconds=perf_counter() - started,
            model=response.model,
            provider="ollama",
            finish_reason=response.done_reason,
            failure=failure,
            usage=usage,
        ),
    )


class OllamaProvider:
    def __init__(self, config: ProviderConfig):
        if config.kind != "ollama":
            raise ValueError("OllamaProvider requires Ollama settings")
        self.config = config
        self._client = OllamaHttpClient(
            base_url=config.endpoint or "http://127.0.0.1:11434",
            timeout=config.timeout_seconds,
            follow_redirects=False,
            trust_env=False,
        )

    def close(self) -> None:
        self._client.close()

    def complete(self, request: BaselineRequest) -> ProviderReply:
        settings = self.config
        options = {
            key: value
            for key, value in {
                "num_ctx": settings.context_size,
                "num_predict": settings.max_output_tokens,
                "temperature": settings.temperature,
            }.items()
            if value is not None
        }
        payload: dict[str, object] = {
            "model": settings.model,
            "messages": request.messages,
            "format": request.response_format.model_json_schema(),
            "stream": False,
            "tools": [],
        }
        if options:
            payload["options"] = options
        if settings.think is not None:
            payload["think"] = settings.think
        if settings.strict_context:
            payload.update(truncate=False, shift=False)
        started = perf_counter()
        try:
            response = self._client.post("/api/chat", json=payload)
            response.raise_for_status()
            return _ollama_reply(
                started, ChatResponse.model_validate_json(response.content), settings
            )
        except httpx.TimeoutException:
            return _failed(started, "timeout")
        except httpx.TransportError:
            return _failed(started, "connection")
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            return _failed(started, _http_failure(status), status)
        except ValueError:
            return _failed(started, "invalid_response")


def _cloud_usage(response: ChatCompletion) -> Usage:
    usage = getattr(response, "usage", None)
    if usage is None:
        return Usage()
    prompt = getattr(usage, "prompt_tokens_details", None)
    completion = getattr(usage, "completion_tokens_details", None)
    extras = getattr(usage, "model_extra", None) or {}
    return Usage(
        input_tokens=_tokens(getattr(usage, "prompt_tokens", None)),
        output_tokens=_tokens(getattr(usage, "completion_tokens", None)),
        cached_input_tokens=_tokens(getattr(prompt, "cached_tokens", None)),
        reasoning_tokens=_tokens(getattr(completion, "reasoning_tokens", None)),
        cost_usd=_cost(extras.get("cost")),
    )


def _cloud_reply(started: float, response: ChatCompletion) -> ProviderReply:
    if not isinstance(response, ChatCompletion) or not getattr(
        response, "choices", None
    ):
        return _failed(started, "invalid_response")
    choice = response.choices[0]
    message = getattr(choice, "message", None)
    content = getattr(message, "content", None)
    finish_reason = getattr(choice, "finish_reason", None)
    failure = (
        "refusal"
        if getattr(message, "refusal", None)
        else _finish_failure(finish_reason, content)
    )
    provider = (response.model_extra or {}).get("provider")
    return ProviderReply(
        content if failure is None else None,
        AttemptTelemetry(
            latency_seconds=perf_counter() - started,
            model=getattr(response, "model", None),
            provider=provider if isinstance(provider, str) else None,
            finish_reason=finish_reason,
            failure=failure,
            usage=_cloud_usage(response),
        ),
    )


class OpenRouterProvider:
    def __init__(self, config: ProviderConfig, *, api_key: str):
        if config.kind != "openrouter":
            raise ValueError("OpenRouterProvider requires OpenRouter settings")
        self.config = config
        self._client = OpenAI(
            base_url=config.endpoint or "https://openrouter.ai/api/v1",
            api_key=api_key,
            timeout=config.timeout_seconds,
            max_retries=0,
            http_client=DefaultHttpxClient(follow_redirects=False, trust_env=False),
        )

    def close(self) -> None:
        self._client.close()

    def complete(self, request: BaselineRequest) -> ProviderReply:
        settings = self.config
        routing: dict[str, bool | list[str]] = {
            "require_parameters": True,
            "allow_fallbacks": False,
        }
        if settings.provider_endpoint:
            routing["only"] = [settings.provider_endpoint]
        started = perf_counter()
        try:
            response = self._client.chat.completions.create(
                model=settings.model,
                messages=cast(list[ChatCompletionMessageParam], request.messages),
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": request.response_format.__name__,
                        "strict": True,
                        "schema": to_strict_json_schema(request.response_format),
                    },
                },
                max_completion_tokens=settings.max_output_tokens or omit,
                reasoning_effort=settings.reasoning_effort or omit,
                temperature=settings.temperature
                if settings.temperature is not None
                else omit,
                stream=False,
                extra_body={"provider": routing},
            )
            return _cloud_reply(started, response)
        except APITimeoutError:
            return _failed(started, "timeout")
        except APIConnectionError:
            return _failed(started, "connection")
        except APIStatusError as error:
            return _failed(started, _http_failure(error.status_code), error.status_code)
        except (APIResponseValidationError, ValueError):
            return _failed(started, "invalid_response")
