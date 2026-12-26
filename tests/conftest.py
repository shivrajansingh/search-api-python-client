from __future__ import annotations

import json
import queue
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from search_api_client import SearchAPIClient

TEST_API_KEY = "test-key-not-real"
TEST_BASE_URL = "https://api.example.com/v1"


@dataclass(frozen=True)
class RecordedRequest:
    method: str
    path: str
    headers: dict[str, str]
    body: bytes

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))


@dataclass(frozen=True)
class ScriptedResponse:
    status: int = 200
    body: bytes = b""
    content_type: str = "application/json"
    delay: float = 0.0


class _MockHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    mock: MockAPIServer


class MockAPIServer:
    def __init__(self) -> None:
        self.requests: list[RecordedRequest] = []
        self._responses: queue.Queue[ScriptedResponse] = queue.Queue()
        self._httpd = _MockHTTPServer(("127.0.0.1", 0), _Handler)
        self._httpd.mock = self
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.01},
            daemon=True,
        )
        self._thread.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._httpd.server_port}/v1"

    @property
    def last_request(self) -> RecordedRequest:
        assert self.requests, "The mock server did not receive a request."
        return self.requests[-1]

    def enqueue(self, response: ScriptedResponse) -> None:
        self._responses.put(response)

    def enqueue_json(
        self, payload: Any, *, status: int = 200, delay: float = 0.0
    ) -> None:
        self.enqueue(
            ScriptedResponse(
                status=status,
                body=json.dumps(payload).encode("utf-8"),
                content_type="application/json",
                delay=delay,
            )
        )

    def enqueue_text(
        self,
        body: str,
        *,
        status: int = 200,
        content_type: str = "text/plain",
    ) -> None:
        self.enqueue(
            ScriptedResponse(
                status=status,
                body=body.encode("utf-8"),
                content_type=content_type,
            )
        )

    def enqueue_sse(
        self,
        events: list[Any],
        *,
        status: int = 200,
        include_done: bool = True,
    ) -> None:
        chunks: list[str] = []
        for event in events:
            data = event if isinstance(event, str) else json.dumps(event)
            chunks.append(f"data: {data}\n\n")
        if include_done:
            chunks.append("data: [DONE]\n\n")
        self.enqueue(
            ScriptedResponse(
                status=status,
                body="".join(chunks).encode("utf-8"),
                content_type="text/event-stream",
            )
        )

    def next_response(self) -> ScriptedResponse:
        try:
            return self._responses.get_nowait()
        except queue.Empty:
            return ScriptedResponse(
                status=500,
                body=b'{"error":{"message":"No scripted response was queued."}}',
            )

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=2)


class _Handler(BaseHTTPRequestHandler):
    server: _MockHTTPServer

    def do_POST(self) -> None:
        mock = self.server.mock
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length) if length > 0 else b""
        headers = {key.lower(): value for key, value in self.headers.items()}
        mock.requests.append(RecordedRequest(self.command, self.path, headers, body))

        response = mock.next_response()
        if response.delay > 0:
            time.sleep(response.delay)

        try:
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            self.end_headers()
            if response.body:
                self.wfile.write(response.body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture(autouse=True)
def _clean_search_api_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "SEARCH_API_KEY",
        "SEARCH_API_BASE_URL",
        "SEARCH_API_MODEL",
        "SEARCH_API_TIMEOUT",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def api_server(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    server = MockAPIServer()
    try:
        yield server
    finally:
        server.close()


@pytest.fixture
def configure_env(monkeypatch: pytest.MonkeyPatch, api_server: MockAPIServer) -> Any:
    def _configure(**overrides: str) -> None:
        values = {
            "SEARCH_API_KEY": TEST_API_KEY,
            "SEARCH_API_BASE_URL": api_server.base_url,
            "SEARCH_API_MODEL": "test-model",
            "SEARCH_API_TIMEOUT": "5",
        }
        values.update(overrides)
        for name, value in values.items():
            monkeypatch.setenv(name, value)

    return _configure


@pytest.fixture
def make_client(configure_env: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    def _make(**overrides: Any) -> SearchAPIClient:
        configure_env()
        return SearchAPIClient(**overrides)

    return _make
