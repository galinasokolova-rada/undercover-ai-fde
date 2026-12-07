import json

import httpx
import httpx2
import pytest
from openai import DefaultHttpxClient
from openai.lib._pydantic import to_strict_json_schema

from community_contributions.galina_context_optimization.research import providers
from community_contributions.galina_context_optimization.research.contracts import (
    BaselineRequest,
    ClaimDecision,
)
from community_contributions.galina_context_optimization.research.results import (
    ProviderConfig,
)

REQUEST = BaselineRequest(
    messages=[
        {"role": "system", "content": "rules"},
        {"role": "user", "content": "claim"},
    ]
)
CONTENT = '{"rationale":"Evidence supplied.","decision":"refer","payout":0}'


def openrouter_with_mock(monkeypatch, handler, **settings):
    transport = httpx2.MockTransport(handler)
    monkeypatch.setattr(
        providers,
        "DefaultHttpxClient",
        lambda **kwargs: DefaultHttpxClient(transport=transport, **kwargs),
    )
    return providers.OpenRouterProvider(
        ProviderConfig(kind="openrouter", model="test/model", **settings),
        api_key="fixture",
    )


def ollama_with_mock(monkeypatch, handler, **settings):
    sdk = providers.OllamaHttpClient
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        providers,
        "OllamaHttpClient",
        lambda **kwargs: sdk(transport=transport, **kwargs),
    )
    return providers.OllamaProvider(
        ProviderConfig(kind="ollama", model="test", **settings)
    )


def cloud_completion(*, reason="stop", content=CONTENT, refusal=None, usage=None):
    return {
        "id": "synthetic-id",
        "object": "chat.completion",
        "created": 0,
        "model": "resolved/model",
        "provider": "fixture-provider",
        "choices": [
            {
                "index": 0,
                "finish_reason": reason,
                "message": {
                    "role": "assistant",
                    "content": content,
                    "refusal": refusal,
                },
            }
        ],
        "usage": usage,
    }


def test_ollama_schema_and_options(monkeypatch):
    def handle(request):
        assert str(request.url) == "http://127.0.0.1:11435/api/chat"
        assert json.loads(request.content) == {
            "model": "test",
            "messages": REQUEST.messages,
            "format": ClaimDecision.model_json_schema(),
            "stream": False,
            "tools": [],
            "think": False,
            "options": {"num_ctx": 1024, "num_predict": 128, "temperature": 0.1},
        }
        return httpx.Response(
            200,
            json={
                "model": "test:resolved",
                "done": True,
                "done_reason": "stop",
                "message": {"role": "assistant", "content": CONTENT},
                "prompt_eval_count": 14,
            },
        )

    provider = ollama_with_mock(
        monkeypatch,
        handle,
        endpoint="http://127.0.0.1:11435",
        context_size=1024,
        max_output_tokens=128,
        temperature=0.1,
        think=False,
    )
    reply = provider.complete(REQUEST)
    assert reply.content == CONTENT
    assert reply.telemetry.model == "test:resolved"
    assert reply.telemetry.usage.input_tokens == 14
    assert reply.telemetry.usage.output_tokens is None
    assert reply.telemetry.usage.cost_usd is None
    provider.close()


@pytest.mark.parametrize(
    ("prompt_tokens", "output_tokens", "failure"),
    [
        (100, 10, None),
        (448, 10, "context_budget"),
        (100, None, "context_budget"),
    ],
)
def test_ollama_strict_context_guards_actual_token_counts(
    monkeypatch,
    prompt_tokens,
    output_tokens,
    failure,
):
    def handle(request):
        body = json.loads(request.content)
        assert body["truncate"] is False
        assert body["shift"] is False
        assert body["format"] == ClaimDecision.model_json_schema()
        return httpx.Response(
            200,
            json={
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": prompt_tokens,
                "eval_count": output_tokens,
                "message": {"role": "assistant", "content": CONTENT},
            },
        )

    provider = ollama_with_mock(
        monkeypatch, handle, strict_context=True, context_size=512, max_output_tokens=64
    )
    reply = provider.complete(REQUEST)
    assert reply.telemetry.failure == failure
    assert (reply.content is not None) == (failure is None)
    provider.close()


def test_openrouter_strict_schema_routing_and_usage(monkeypatch):
    def handle(request):
        assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
        body = json.loads(request.content)
        assert body["messages"] == REQUEST.messages
        assert body["model"] == "test/model"
        assert body["reasoning_effort"] == "low"
        assert body["max_completion_tokens"] == 128
        assert body["provider"] == {
            "require_parameters": True,
            "allow_fallbacks": False,
            "only": ["test/endpoint"],
        }
        assert body["response_format"] == {
            "type": "json_schema",
            "json_schema": {
                "name": "ClaimDecision",
                "strict": True,
                "schema": to_strict_json_schema(ClaimDecision),
            },
        }
        return httpx2.Response(
            200,
            json=cloud_completion(
                usage={
                    "prompt_tokens": 30,
                    "completion_tokens": 10,
                    "total_tokens": 40,
                    "prompt_tokens_details": {"cached_tokens": 5},
                    "completion_tokens_details": {"reasoning_tokens": 2},
                    "cost": 0.0012,
                }
            ),
        )

    provider = openrouter_with_mock(
        monkeypatch,
        handle,
        provider_endpoint="test/endpoint",
        reasoning_effort="low",
        max_output_tokens=128,
    )
    reply = provider.complete(REQUEST)
    assert reply.telemetry.provider == "fixture-provider"
    assert reply.telemetry.model == "resolved/model"
    assert reply.telemetry.usage.model_dump() == {
        "input_tokens": 30,
        "output_tokens": 10,
        "cached_input_tokens": 5,
        "reasoning_tokens": 2,
        "cost_usd": 0.0012,
    }
    assert reply.content == CONTENT
    provider.close()


@pytest.mark.parametrize(
    ("reason", "content", "refusal", "failure"),
    [
        ("stop", None, "declined by provider", "refusal"),
        ("content_filter", None, None, "refusal"),
        ("length", "partial", None, "truncated"),
        ("stop", None, None, "invalid_response"),
        ("stop", CONTENT, None, None),
    ],
)
def test_openrouter_finish_status_and_missing_usage(
    monkeypatch, reason, content, refusal, failure
):
    def handle(_request):
        return httpx2.Response(
            200, json=cloud_completion(reason=reason, content=content, refusal=refusal)
        )

    provider = openrouter_with_mock(monkeypatch, handle)
    reply = provider.complete(REQUEST)
    assert reply.telemetry.failure == failure
    assert reply.telemetry.usage.input_tokens is None
    assert reply.telemetry.usage.cost_usd is None
    provider.close()


@pytest.mark.parametrize(
    ("status", "failure"),
    [
        (401, "provider_error"),
        (408, "timeout"),
        (429, "rate_limit"),
        (503, "unavailable"),
    ],
)
def test_openrouter_http_failure_never_retries_in_sdk(monkeypatch, status, failure):
    seen = []

    def handle(request):
        seen.append(request)
        return httpx2.Response(status, json={"error": {"message": "redacted fixture"}})

    provider = openrouter_with_mock(monkeypatch, handle)
    reply = provider.complete(REQUEST)
    assert len(seen) == 1
    assert reply.telemetry.failure == failure
    assert reply.telemetry.status_code == status
    provider.close()


@pytest.mark.parametrize("adapter", ["openrouter", "ollama"])
def test_timeout_makes_one_attempt(monkeypatch, adapter):
    seen = []

    def handle(request):
        seen.append(request)
        exc = httpx2.ReadTimeout if adapter == "openrouter" else httpx.ReadTimeout
        raise exc("scripted timeout", request=request)

    make = openrouter_with_mock if adapter == "openrouter" else ollama_with_mock
    provider = make(monkeypatch, handle)
    assert provider.complete(REQUEST).telemetry.failure == "timeout"
    assert len(seen) == 1
    provider.close()


def test_unusable_cloud_body_keeps_separate_failure(monkeypatch):
    provider = openrouter_with_mock(
        monkeypatch,
        lambda _request: httpx2.Response(200, json={"id": "missing choices"}),
    )
    assert provider.complete(REQUEST).telemetry.failure == "invalid_response"
    provider.close()


def test_partial_cloud_usage_preserves_reported_value(monkeypatch):
    provider = openrouter_with_mock(
        monkeypatch,
        lambda _request: httpx2.Response(
            200, json=cloud_completion(usage={"prompt_tokens": 30})
        ),
    )
    reply = provider.complete(REQUEST)
    assert reply.content == CONTENT
    assert reply.telemetry.usage.input_tokens == 30
    assert reply.telemetry.usage.output_tokens is None
    provider.close()


@pytest.mark.parametrize(
    ("body", "status", "failure"),
    [
        ([], 200, "invalid_response"),
        ({"error": "scripted unavailable"}, 503, "unavailable"),
        (
            {
                "done": True,
                "done_reason": "length",
                "message": {"role": "assistant", "content": "incomplete"},
            },
            200,
            "truncated",
        ),
    ],
)
def test_ollama_normalizes_unsuccessful_responses(monkeypatch, body, status, failure):
    provider = ollama_with_mock(
        monkeypatch, lambda _req: httpx.Response(status, json=body)
    )
    reply = provider.complete(REQUEST)
    assert reply.content is None
    assert reply.telemetry.failure == failure
    provider.close()


@pytest.mark.parametrize(
    ("kind", "settings"),
    [
        ("ollama", {"reasoning_effort": "low"}),
        ("openrouter", {"context_size": 1024}),
        ("openrouter", {"endpoint": "https://user:token@example.invalid"}),
    ],
)
def test_rejects_unsupported_or_sensitive_setting(kind, settings):
    with pytest.raises(ValueError, match="settings|effort|credentials"):
        ProviderConfig(kind=kind, model="fixture", **settings)
