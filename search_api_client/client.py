from __future__ import annotations

import json
import math
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlsplit

import requests

from .version import __version__

ENV_API_KEY = "SEARCH_API_KEY"
ENV_BASE_URL = "SEARCH_API_BASE_URL"
ENV_MODEL = "SEARCH_API_MODEL"
ENV_TIMEOUT = "SEARCH_API_TIMEOUT"

DEFAULT_MODEL = "search-model"
DEFAULT_TIMEOUT_SECONDS = 30.0
_ERROR_DETAIL_LIMIT = 300

ChunkCallback = Callable[[str], None]


class SearchAPIError(Exception):
    """Base exception for all errors raised by this package."""


class SearchAPIConfigurationError(SearchAPIError):
    """Raised when required configuration is missing or invalid."""


class SearchAPITimeoutError(SearchAPIError):
    """Raised when a request exceeds the configured timeout."""


class SearchAPIConnectionError(SearchAPIError):
    """Raised when the API cannot be reached or the connection drops."""


class SearchAPIResponseError(SearchAPIError):
    """Raised when the API returns an error or an unexpected response."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class SearchAPIAuthenticationError(SearchAPIResponseError):
    """Raised when the API rejects the configured credentials."""


@dataclass(frozen=True)
class Citation:
    url: str
    title: str = ""
    snippet: str = ""


@dataclass(frozen=True)
class SearchResponse:
    answer: str
    citations: tuple[Citation, ...] = ()
    model: str = ""
    usage: dict[str, int] | None = None
    demo: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "citations": [asdict(citation) for citation in self.citations],
            "model": self.model,
            "usage": self.usage,
            "demo": self.demo,
        }


def _string(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _truncate(text: str, limit: int = _ERROR_DETAIL_LIMIT) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3].rstrip() + "..."


def _resolve_required(value: str | None, env_name: str, hint: str) -> str:
    raw = value if value is not None else os.environ.get(env_name)
    cleaned = _string(raw)
    if not cleaned:
        raise SearchAPIConfigurationError(f"{env_name} is not set. {hint}")
    return cleaned


def _resolve_model(model: str | None) -> str:
    raw = model if model is not None else os.environ.get(ENV_MODEL)
    return _string(raw) or DEFAULT_MODEL


def _normalize_base_url(value: str) -> str:
    candidate = value.strip().rstrip("/")
    if any(character.isspace() for character in candidate):
        raise SearchAPIConfigurationError(
            f"{ENV_BASE_URL} must not contain whitespace. Example: https://api.example.com/v1"
        )

    parts = urlsplit(candidate)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise SearchAPIConfigurationError(
            f"{ENV_BASE_URL} must be an http:// or https:// URL. Example: https://api.example.com/v1"
        )
    if parts.username is not None or parts.password is not None:
        raise SearchAPIConfigurationError(
            f"{ENV_BASE_URL} must not include credentials in the URL."
        )
    if parts.query or parts.fragment:
        raise SearchAPIConfigurationError(
            f"{ENV_BASE_URL} must not include a query string or fragment."
        )
    if parts.path.rstrip("/").lower().endswith("/chat/completions"):
        raise SearchAPIConfigurationError(
            f"{ENV_BASE_URL} must be the API root, not the full chat completions URL. "
            "The client appends /chat/completions automatically."
        )
    return candidate


def _normalize_timeout(value: float | str | None) -> float:
    raw: object = value if value is not None else os.environ.get(ENV_TIMEOUT)
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return DEFAULT_TIMEOUT_SECONDS
    if isinstance(raw, bool):
        raise SearchAPIConfigurationError(
            "timeout must be a positive number of seconds."
        )
    try:
        timeout = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise SearchAPIConfigurationError(
            "timeout must be a positive number of seconds."
        ) from exc
    if not math.isfinite(timeout) or timeout <= 0:
        raise SearchAPIConfigurationError(
            "timeout must be a positive number of seconds."
        )
    return timeout


def _normalize_messages(messages: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    if (
        isinstance(messages, (str, bytes))
        or not isinstance(messages, Sequence)
        or not messages
    ):
        raise ValueError(
            "messages must be a non-empty sequence of role/content mappings."
        )

    normalized: list[dict[str, str]] = []
    for index, message in enumerate(messages):
        if not isinstance(message, Mapping):
            raise ValueError(
                f"messages[{index}] must be a mapping with 'role' and 'content'."
            )
        role = _string(message.get("role"))
        content = message.get("content")
        if not role:
            raise ValueError(
                f"messages[{index}] must include a non-empty string 'role'."
            )
        if not isinstance(content, str) or not content.strip():
            raise ValueError(
                f"messages[{index}] must include a non-empty string 'content'."
            )
        normalized.append({"role": role, "content": content})
    return normalized


def _content_to_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, Mapping) and isinstance(part.get("text"), str):
                parts.append(part["text"])
        return "".join(parts)
    return ""


def _extract_usage(payload: Mapping[str, Any]) -> dict[str, int] | None:
    usage = payload.get("usage")
    if not isinstance(usage, Mapping):
        return None
    cleaned = {
        key: value
        for key, value in usage.items()
        if isinstance(key, str)
        and isinstance(value, int)
        and not isinstance(value, bool)
    }
    return cleaned or None


def _extract_citations(
    payload: Mapping[str, Any],
    message: Mapping[str, Any] | None = None,
) -> tuple[Citation, ...]:
    citations: list[Citation] = []
    seen_urls: set[str] = set()

    def add(url: str, title: str = "", snippet: str = "") -> None:
        cleaned_url = url.strip()
        if not cleaned_url or cleaned_url in seen_urls:
            return
        seen_urls.add(cleaned_url)
        citations.append(
            Citation(url=cleaned_url, title=title.strip(), snippet=snippet.strip())
        )

    search_results = payload.get("search_results")
    if isinstance(search_results, list):
        for item in search_results:
            if isinstance(item, Mapping):
                add(
                    _string(item.get("url")),
                    _string(item.get("title")),
                    _string(item.get("snippet") or item.get("text")),
                )

    raw_citations = payload.get("citations")
    if isinstance(raw_citations, list):
        for item in raw_citations:
            if isinstance(item, str):
                add(item)
            elif isinstance(item, Mapping):
                add(
                    _string(item.get("url")),
                    _string(item.get("title")),
                    _string(item.get("snippet") or item.get("text")),
                )

    if message is not None:
        annotations = message.get("annotations")
        if isinstance(annotations, list):
            for annotation in annotations:
                if not isinstance(annotation, Mapping):
                    continue
                url_citation = annotation.get("url_citation")
                if isinstance(url_citation, Mapping):
                    add(
                        _string(url_citation.get("url")),
                        _string(url_citation.get("title")),
                    )

    return tuple(citations)


def _error_message_from_payload(payload: object) -> str:
    if isinstance(payload, Mapping):
        error = payload.get("error")
        if isinstance(error, Mapping):
            for key in ("message", "detail", "type", "code"):
                detail = error.get(key)
                if isinstance(detail, str) and detail.strip():
                    return _truncate(detail)
        elif isinstance(error, str) and error.strip():
            return _truncate(error)
        for key in ("message", "detail"):
            detail = payload.get(key)
            if isinstance(detail, str) and detail.strip():
                return _truncate(detail)
    return ""


def _extract_error_detail(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return _truncate(response.text)
    return _error_message_from_payload(payload)


class SearchAPIClient:
    """Small synchronous client for OpenAI-compatible search chat completions."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float | str | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.api_key = _resolve_required(
            api_key,
            ENV_API_KEY,
            "Set it in the environment or pass api_key. Use --demo to run without credentials.",
        )
        self.base_url = _normalize_base_url(
            _resolve_required(
                base_url,
                ENV_BASE_URL,
                "Set it to your API root, for example https://api.example.com/v1.",
            )
        )
        self.model = _resolve_model(model)
        self.timeout = _normalize_timeout(timeout)
        self._session = session if session is not None else requests.Session()

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> SearchAPIClient:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def _headers(self, *, stream: bool) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if stream else "application/json",
            "User-Agent": f"search-api-python-client/{__version__}",
        }

    def _timeout_message(self) -> str:
        return f"Request timed out after {self.timeout:g} seconds."

    def _post(self, payload: Mapping[str, Any], *, stream: bool) -> requests.Response:
        try:
            response = self._session.post(
                self.endpoint,
                headers=self._headers(stream=stream),
                json=payload,
                timeout=self.timeout,
                stream=stream,
            )
        except requests.Timeout as exc:
            raise SearchAPITimeoutError(self._timeout_message()) from exc
        except requests.ConnectionError as exc:
            raise SearchAPIConnectionError(
                "Could not connect to the search API. Check SEARCH_API_BASE_URL and your network connection."
            ) from exc
        except requests.RequestException as exc:
            raise SearchAPIError(
                f"Request to the search API failed: {type(exc).__name__}"
            ) from exc

        if not response.ok:
            try:
                self._raise_for_status(response)
            finally:
                response.close()
        return response

    def _raise_for_status(self, response: requests.Response) -> None:
        status = response.status_code
        if status in {401, 403}:
            raise SearchAPIAuthenticationError(
                f"Authentication failed (HTTP {status}). Check SEARCH_API_KEY and its permissions.",
                status_code=status,
            )

        detail = _extract_error_detail(response)
        if status == 429:
            message = "Rate limited by the search API (HTTP 429)."
            if detail:
                message = f"Rate limited by the search API (HTTP 429): {detail}"
            raise SearchAPIResponseError(message, status_code=status)

        message = f"Search API returned HTTP {status}."
        if detail:
            message = f"Search API returned HTTP {status}: {detail}"
        raise SearchAPIResponseError(message, status_code=status)

    def ask(
        self,
        question: str,
        *,
        stream: bool = False,
        on_chunk: ChunkCallback | None = None,
    ) -> SearchResponse:
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string.")
        return self.chat(
            [{"role": "user", "content": question.strip()}],
            stream=stream,
            on_chunk=on_chunk,
        )

    def chat(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        stream: bool = False,
        on_chunk: ChunkCallback | None = None,
    ) -> SearchResponse:
        normalized = _normalize_messages(messages)
        if on_chunk is not None:
            if not stream:
                raise ValueError("on_chunk requires stream=True.")
            if not callable(on_chunk):
                raise TypeError("on_chunk must be callable.")

        payload: dict[str, Any] = {"model": self.model, "messages": normalized}
        if stream:
            payload["stream"] = True
            return self._stream_chat(payload, on_chunk)
        return self._complete_chat(payload)

    def _complete_chat(self, payload: Mapping[str, Any]) -> SearchResponse:
        response = self._post(payload, stream=False)
        try:
            try:
                data = response.json()
            except ValueError as exc:
                raise SearchAPIResponseError(
                    "Search API returned invalid JSON."
                ) from exc
        finally:
            response.close()

        if not isinstance(data, Mapping):
            raise SearchAPIResponseError(
                "Search API returned an unexpected response shape."
            )

        choices = data.get("choices")
        if (
            not isinstance(choices, list)
            or not choices
            or not isinstance(choices[0], Mapping)
        ):
            raise SearchAPIResponseError(
                "Search API response did not include any choices."
            )

        message = choices[0].get("message")
        if not isinstance(message, Mapping):
            raise SearchAPIResponseError(
                "Search API response did not include an assistant message."
            )

        answer = _content_to_text(message.get("content"))
        if not answer.strip():
            raise SearchAPIResponseError(
                "Search API response did not include an answer."
            )

        return SearchResponse(
            answer=answer.strip(),
            citations=_extract_citations(data, message),
            model=_string(data.get("model")) or self.model,
            usage=_extract_usage(data),
            demo=False,
        )

    def _stream_chat(
        self,
        payload: Mapping[str, Any],
        on_chunk: ChunkCallback | None,
    ) -> SearchResponse:
        response = self._post(payload, stream=True)
        parts: list[str] = []
        citation_payloads: dict[str, list[Any]] = {
            "citations": [],
            "search_results": [],
        }
        annotations: list[Any] = []
        usage: dict[str, int] | None = None
        response_model = self.model

        try:
            try:
                for raw_line in response.iter_lines(decode_unicode=False):
                    if not raw_line:
                        continue
                    if isinstance(raw_line, bytes):
                        line = raw_line.decode("utf-8", errors="replace").strip()
                    else:
                        line = raw_line.strip()
                    if not line.startswith("data:"):
                        continue

                    data_text = line[5:].strip()
                    if not data_text:
                        continue
                    if data_text == "[DONE]":
                        break

                    try:
                        data = json.loads(data_text)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(data, Mapping):
                        continue

                    if data.get("error"):
                        detail = (
                            _error_message_from_payload(data)
                            or "The search API reported a stream error."
                        )
                        raise SearchAPIResponseError(
                            f"Search API stream error: {detail}"
                        )

                    for key in ("citations", "search_results"):
                        value = data.get(key)
                        if isinstance(value, list):
                            citation_payloads[key].extend(value)

                    chunk_usage = _extract_usage(data)
                    if chunk_usage is not None:
                        usage = chunk_usage

                    chunk_model = _string(data.get("model"))
                    if chunk_model:
                        response_model = chunk_model

                    choices = data.get("choices")
                    if (
                        not isinstance(choices, list)
                        or not choices
                        or not isinstance(choices[0], Mapping)
                    ):
                        continue
                    choice = choices[0]

                    delta = choice.get("delta")
                    text = ""
                    if isinstance(delta, Mapping):
                        text = _content_to_text(delta.get("content"))
                        if isinstance(delta.get("annotations"), list):
                            annotations.extend(delta["annotations"])
                    if not text:
                        message = choice.get("message")
                        if isinstance(message, Mapping):
                            text = _content_to_text(message.get("content"))
                            if isinstance(message.get("annotations"), list):
                                annotations.extend(message["annotations"])

                    if text:
                        parts.append(text)
                        if on_chunk is not None:
                            on_chunk(text)
            except requests.Timeout as exc:
                raise SearchAPITimeoutError(self._timeout_message()) from exc
            except (
                requests.ConnectionError,
                requests.exceptions.ChunkedEncodingError,
            ) as exc:
                raise SearchAPIConnectionError(
                    "Connection to the search API was interrupted before the stream finished."
                ) from exc
            except requests.RequestException as exc:
                raise SearchAPIError(
                    f"Streaming request failed: {type(exc).__name__}"
                ) from exc
        finally:
            response.close()

        answer = "".join(parts)
        if not answer.strip():
            raise SearchAPIResponseError("Search API stream ended without an answer.")

        message_context = {"annotations": annotations} if annotations else None
        return SearchResponse(
            answer=answer.strip(),
            citations=_extract_citations(citation_payloads, message_context),
            model=response_model,
            usage=usage,
            demo=False,
        )
