from __future__ import annotations

from typing import Any

import pytest
import requests
from conftest import TEST_API_KEY, TEST_BASE_URL, MockAPIServer

from search_api_client import (
    Citation,
    SearchAPIAuthenticationError,
    SearchAPIClient,
    SearchAPIConfigurationError,
    SearchAPIConnectionError,
    SearchAPIResponseError,
    SearchAPITimeoutError,
)

COMPLETION = {
    "id": "chatcmpl-test",
    "object": "chat.completion",
    "model": "test-model",
    "choices": [
        {
            "index": 0,
            "message": {
                "role": "assistant",
                "content": "Paris is the capital of France.",
            },
            "finish_reason": "stop",
        }
    ],
}


def test_missing_api_key_raises_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SEARCH_API_BASE_URL", TEST_BASE_URL)
    with pytest.raises(SearchAPIConfigurationError, match="SEARCH_API_KEY"):
        SearchAPIClient()


def test_missing_base_url_raises_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SEARCH_API_KEY", TEST_API_KEY)
    with pytest.raises(SearchAPIConfigurationError, match="SEARCH_API_BASE_URL"):
        SearchAPIClient()


def test_blank_api_key_is_rejected(make_client: Any) -> None:
    with pytest.raises(SearchAPIConfigurationError, match="SEARCH_API_KEY"):
        make_client(api_key="   ")


@pytest.mark.parametrize(
    "base_url",
    [
        "ftp://api.example.com/v1",
        "api.example.com/v1",
        "https://api.example.com/v1/chat/completions",
        "https://api.example.com/v1/chat/completions/",
        "https://alex@api.example.com/v1",
        "https://api.example.com/v1?key=value",
        "https://api.example.com/v1#fragment",
        "https://api.example.com/v 1",
    ],
)
def test_invalid_base_url_is_rejected(make_client: Any, base_url: str) -> None:
    with pytest.raises(SearchAPIConfigurationError, match="SEARCH_API_BASE_URL"):
        make_client(base_url=base_url)


def test_base_url_trailing_slash_is_normalized(make_client: Any) -> None:
    with make_client(base_url=TEST_BASE_URL + "/") as client:
        assert client.base_url == TEST_BASE_URL
        assert client.endpoint == TEST_BASE_URL + "/chat/completions"


def test_defaults_and_environment_are_used(
    configure_env: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_env(
        SEARCH_API_KEY="env-key",
        SEARCH_API_BASE_URL="https://env.example.com/v1",
        SEARCH_API_MODEL="env-model",
        SEARCH_API_TIMEOUT="12",
    )
    with SearchAPIClient() as client:
        assert client.model == "env-model"
        assert client.timeout == 12.0
        assert client.endpoint == "https://env.example.com/v1/chat/completions"

    configure_env(SEARCH_API_MODEL="", SEARCH_API_TIMEOUT="")
    with SearchAPIClient() as client:
        assert client.model == "search-model"
        assert client.timeout == 30.0

    explicit = SearchAPIClient(
        api_key="explicit-key",
        base_url="https://flag.example.com/v1/",
        model="flag-model",
        timeout="2.5",
    )
    try:
        assert explicit.base_url == "https://flag.example.com/v1"
        assert explicit.model == "flag-model"
        assert explicit.timeout == 2.5
    finally:
        explicit.close()


@pytest.mark.parametrize("timeout", [0, -1, "abc", "nan", "inf", True])
def test_invalid_timeout_is_rejected(make_client: Any, timeout: Any) -> None:
    with pytest.raises(SearchAPIConfigurationError, match="timeout"):
        make_client(timeout=timeout)


def test_invalid_timeout_from_environment_is_rejected(
    configure_env: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_env(SEARCH_API_TIMEOUT="never")
    with pytest.raises(SearchAPIConfigurationError, match="timeout"):
        SearchAPIClient()


def test_ask_sends_expected_request_and_parses_response(
    make_client: Any,
    api_server: MockAPIServer,
) -> None:
    api_server.enqueue_json(
        {
            **COMPLETION,
            "model": "test-model-2026",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": "  Paris is the capital of France.  ",
                    },
                    "finish_reason": "stop",
                }
            ],
            "citations": [
                "https://example.com/reference/a",
                "https://example.com/reference/b",
            ],
            "search_results": [
                {
                    "title": "Result A",
                    "url": "https://example.com/reference/a",
                    "snippet": "Snippet A",
                    "date": "2026-01-01",
                },
                {
                    "title": "Result B",
                    "url": "https://example.com/reference/b",
                    "text": "Snippet B",
                },
            ],
            "usage": {
                "prompt_tokens": 12,
                "completion_tokens": 8,
                "total_tokens": 20,
                "ignored_text": "not a number",
                "ignored_bool": True,
            },
        }
    )

    with make_client() as client:
        response = client.ask("What is the capital of France?")

    request = api_server.last_request
    assert request.method == "POST"
    assert request.path == "/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {TEST_API_KEY}"
    assert request.headers["content-type"] == "application/json"
    assert request.headers["accept"] == "application/json"
    assert request.headers["user-agent"].startswith("search-api-python-client/")
    assert "cookie" not in request.headers
    assert request.json() == {
        "model": "test-model",
        "messages": [{"role": "user", "content": "What is the capital of France?"}],
    }

    assert response.answer == "Paris is the capital of France."
    assert response.model == "test-model-2026"
    assert response.citations == (
        Citation("https://example.com/reference/a", "Result A", "Snippet A"),
        Citation("https://example.com/reference/b", "Result B", "Snippet B"),
    )
    assert response.usage == {
        "prompt_tokens": 12,
        "completion_tokens": 8,
        "total_tokens": 20,
    }
    assert response.demo is False


def test_citations_merge_search_results_plain_urls_and_annotations(
    make_client: Any,
    api_server: MockAPIServer,
) -> None:
    api_server.enqueue_json(
        {
            "model": "test-model",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "Answer.",
                        "annotations": [
                            {
                                "type": "url_citation",
                                "url_citation": {
                                    "url": "https://example.com/ref/d",
                                    "title": "Duplicate annotation",
                                },
                            },
                            {
                                "type": "url_citation",
                                "url_citation": {
                                    "url": "https://example.com/ref/e",
                                    "title": "Annotated source",
                                },
                            },
                        ],
                    }
                }
            ],
            "search_results": [
                {
                    "url": "https://example.com/ref/a",
                    "title": "Result A",
                    "snippet": "Snippet A",
                }
            ],
            "citations": [
                "https://example.com/ref/a",
                "https://example.com/ref/c",
                {
                    "url": "https://example.com/ref/d",
                    "title": "Citation D",
                    "snippet": "Snippet D",
                },
            ],
        }
    )

    with make_client() as client:
        response = client.ask("Question")

    assert [citation.url for citation in response.citations] == [
        "https://example.com/ref/a",
        "https://example.com/ref/c",
        "https://example.com/ref/d",
        "https://example.com/ref/e",
    ]
    assert response.citations[0] == Citation(
        "https://example.com/ref/a", "Result A", "Snippet A"
    )
    assert response.citations[1] == Citation("https://example.com/ref/c")
    assert response.citations[2] == Citation(
        "https://example.com/ref/d", "Citation D", "Snippet D"
    )
    assert response.citations[3] == Citation(
        "https://example.com/ref/e", "Annotated source"
    )
    assert response.usage is None


def test_literal_backslash_sequences_are_not_mangled(
    make_client: Any,
    api_server: MockAPIServer,
) -> None:
    literal_answer = r"Use \n for a newline. The sequence \u2011 stays literal."
    api_server.enqueue_json(
        {
            "model": "test-model",
            "choices": [{"message": {"role": "assistant", "content": literal_answer}}],
        }
    )
    with make_client() as client:
        response = client.ask("Show escape sequences")
    assert response.answer == literal_answer


def test_content_parts_are_joined(make_client: Any, api_server: MockAPIServer) -> None:
    api_server.enqueue_json(
        {
            "model": "test-model",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": [
                            {"type": "text", "text": "Part one. "},
                            {"type": "text", "text": "Part two."},
                        ],
                    }
                }
            ],
        }
    )
    with make_client() as client:
        response = client.ask("Question")
    assert response.answer == "Part one. Part two."
    assert response.citations == ()


def test_chat_sends_all_messages(make_client: Any, api_server: MockAPIServer) -> None:
    api_server.enqueue_json(
        {
            "choices": [{"message": {"role": "assistant", "content": "Hello, Alex."}}],
        }
    )
    messages = [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "Say hello to Alex."},
    ]
    with make_client() as client:
        response = client.chat(messages)

    assert api_server.last_request.json() == {
        "model": "test-model",
        "messages": messages,
    }
    assert response.answer == "Hello, Alex."
    assert response.model == "test-model"
    assert response.usage is None


@pytest.mark.parametrize("question", ["", "   ", None, 42])
def test_ask_rejects_invalid_questions(make_client: Any, question: Any) -> None:
    with make_client() as client, pytest.raises(ValueError, match="question"):
        client.ask(question)


@pytest.mark.parametrize(
    "messages",
    [
        [],
        "hello",
        ["not a mapping"],
        [{"role": "", "content": "hello"}],
        [{"role": "user"}],
        [{"role": "user", "content": "   "}],
        [{"role": "user", "content": 123}],
    ],
)
def test_chat_rejects_invalid_messages(
    make_client: Any,
    api_server: MockAPIServer,
    messages: Any,
) -> None:
    with make_client() as client, pytest.raises(ValueError):
        client.chat(messages)
    assert api_server.requests == []


def test_on_chunk_requires_stream(make_client: Any, api_server: MockAPIServer) -> None:
    with make_client() as client, pytest.raises(ValueError, match="stream=True"):
        client.ask("Question", on_chunk=lambda chunk: None)
    assert api_server.requests == []


def test_streaming_ask_yields_chunks_and_collects_citations(
    make_client: Any,
    api_server: MockAPIServer,
) -> None:
    api_server.enqueue_sse(
        [
            {"choices": [{"delta": {"role": "assistant"}}]},
            "not-json",
            {"choices": [{"delta": {"content": "Paris "}}]},
            {"choices": [{"delta": {"content": "is the capital."}}]},
            {
                "model": "test-model-2026",
                "choices": [{"delta": {}, "finish_reason": "stop"}],
                "citations": ["https://example.com/ref/1"],
                "search_results": [
                    {
                        "url": "https://example.com/ref/1",
                        "title": "Ref 1",
                        "snippet": "Snippet 1",
                    }
                ],
                "usage": {
                    "prompt_tokens": 4,
                    "completion_tokens": 5,
                    "total_tokens": 9,
                },
            },
        ]
    )

    chunks: list[str] = []
    with make_client() as client:
        response = client.ask(
            "What is the capital of France?",
            stream=True,
            on_chunk=chunks.append,
        )

    request = api_server.last_request
    assert request.headers["accept"] == "text/event-stream"
    assert request.json() == {
        "model": "test-model",
        "messages": [{"role": "user", "content": "What is the capital of France?"}],
        "stream": True,
    }
    assert chunks == ["Paris ", "is the capital."]
    assert response.answer == "Paris is the capital."
    assert response.model == "test-model-2026"
    assert response.citations == (
        Citation("https://example.com/ref/1", "Ref 1", "Snippet 1"),
    )
    assert response.usage == {
        "prompt_tokens": 4,
        "completion_tokens": 5,
        "total_tokens": 9,
    }
    assert response.demo is False


def test_streaming_collects_annotations(
    make_client: Any, api_server: MockAPIServer
) -> None:
    api_server.enqueue_sse(
        [
            {
                "choices": [
                    {
                        "delta": {
                            "content": "Annotated answer.",
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "url_citation": {
                                        "url": "https://example.com/annotated",
                                        "title": "Annotated source",
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        ]
    )
    with make_client() as client:
        response = client.ask("Question", stream=True)
    assert response.answer == "Annotated answer."
    assert response.citations == (
        Citation("https://example.com/annotated", "Annotated source"),
    )


def test_streaming_without_answer_raises(
    make_client: Any,
    api_server: MockAPIServer,
) -> None:
    api_server.enqueue_sse([{"choices": [{"delta": {"role": "assistant"}}]}])
    with (
        make_client() as client,
        pytest.raises(SearchAPIResponseError, match="without an answer"),
    ):
        client.ask("Question", stream=True)


def test_streaming_error_event_raises(
    make_client: Any, api_server: MockAPIServer
) -> None:
    api_server.enqueue_sse(
        [
            {"error": {"message": "Model unavailable"}},
            {"choices": [{"delta": {"content": "should not be shown"}}]},
        ]
    )
    with (
        make_client() as client,
        pytest.raises(SearchAPIResponseError, match="Model unavailable"),
    ):
        client.ask("Question", stream=True)


def test_authentication_error_does_not_leak_key(
    make_client: Any,
    api_server: MockAPIServer,
) -> None:
    api_server.enqueue_json(
        {"error": {"message": "Invalid API key"}},
        status=401,
    )
    with (
        make_client() as client,
        pytest.raises(SearchAPIAuthenticationError) as excinfo,
    ):
        client.ask("Question")
    assert excinfo.value.status_code == 401
    assert "SEARCH_API_KEY" in str(excinfo.value)
    assert TEST_API_KEY not in str(excinfo.value)


def test_rate_limit_error_includes_provider_detail(
    make_client: Any,
    api_server: MockAPIServer,
) -> None:
    api_server.enqueue_json(
        {"error": {"message": "Too many requests, slow down."}},
        status=429,
    )
    with make_client() as client, pytest.raises(SearchAPIResponseError) as excinfo:
        client.ask("Question")
    assert excinfo.value.status_code == 429
    assert "429" in str(excinfo.value)
    assert "Too many requests" in str(excinfo.value)
    assert TEST_API_KEY not in str(excinfo.value)


def test_server_error_with_plain_text_body(
    make_client: Any, api_server: MockAPIServer
) -> None:
    api_server.enqueue_text("upstream failure", status=500)
    with make_client() as client, pytest.raises(SearchAPIResponseError) as excinfo:
        client.ask("Question")
    assert excinfo.value.status_code == 500
    assert "upstream failure" in str(excinfo.value)


def test_invalid_json_raises(make_client: Any, api_server: MockAPIServer) -> None:
    api_server.enqueue_text("<html>not json</html>", content_type="text/html")
    with (
        make_client() as client,
        pytest.raises(SearchAPIResponseError, match="invalid JSON"),
    ):
        client.ask("Question")


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"choices": []},
        {"choices": ["not a mapping"]},
        {"choices": [{"message": "not a mapping"}]},
        {"choices": [{"message": {"role": "assistant", "content": "   "}}]},
    ],
)
def test_unexpected_response_shapes_raise(
    make_client: Any,
    api_server: MockAPIServer,
    payload: Any,
) -> None:
    api_server.enqueue_json(payload)
    with make_client() as client, pytest.raises(SearchAPIResponseError):
        client.ask("Question")


def test_timeout_raises_timeout_error(
    make_client: Any, api_server: MockAPIServer
) -> None:
    api_server.enqueue_json(COMPLETION, delay=0.4)
    with (
        make_client(timeout=0.05) as client,
        pytest.raises(SearchAPITimeoutError, match="0.05 seconds"),
    ):
        client.ask("Slow question")


def test_connection_error_is_mapped(make_client: Any) -> None:
    class FailingSession:
        def post(self, *args: Any, **kwargs: Any) -> Any:
            raise requests.ConnectionError("connection refused")

        def close(self) -> None:
            return None

    with (
        make_client(session=FailingSession()) as client,
        pytest.raises(SearchAPIConnectionError, match="Could not connect"),
    ):
        client.ask("Question")
