from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from conftest import TEST_API_KEY, MockAPIServer

from search_api_client import DEMO_ANSWER
from search_api_client.cli import main

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CITATION_1 = {
    "url": "https://example.com/reference/france-overview",
    "title": "France: An Overview",
    "snippet": "A sample reference entry about France.",
}
CITATION_2 = {
    "url": "https://example.com/reference/paris-profile",
    "title": "Paris: Capital City Profile",
    "snippet": "A sample reference entry about Paris.",
}


def test_help_lists_commands_and_environment(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    output = capsys.readouterr().out
    for expected in (
        "usage: search-api-client",
        "--demo",
        "--json",
        "--stream",
        "--model",
        "--base-url",
        "--timeout",
        "SEARCH_API_KEY",
        "SEARCH_API_BASE_URL",
        "SEARCH_API_MODEL",
        "SEARCH_API_TIMEOUT",
        "search-api-client --demo",
    ):
        assert expected in output


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    assert "search-api-client 1.0.0" in capsys.readouterr().out


def test_demo_plain_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--demo"]) == 0
    output = capsys.readouterr().out
    assert output == (
        "Demo mode: no API request was made.\n"
        "\n"
        f"{DEMO_ANSWER}\n"
        "\n"
        "Citations:\n"
        "1. France: An Overview - https://example.com/reference/france-overview\n"
        "2. Paris: Capital City Profile - https://example.com/reference/paris-profile\n"
    )


def test_demo_json_default(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--demo", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {
        "answer": DEMO_ANSWER,
        "citations": [CITATION_1, CITATION_2],
        "model": "demo-model",
        "usage": None,
        "demo": True,
    }


def test_demo_json_with_unquoted_question(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--demo", "--json", "Why", "is", "the", "sky", "blue?"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["demo"] is True
    assert payload["answer"] == (
        'This is a simulated demo answer for: "Why is the sky blue?". '
        "It shows how the client displays a search answer with citations "
        "without calling a live API."
    )
    assert payload["citations"][0]["url"] == "https://example.com/demo/overview"


def test_demo_stream_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--demo", "--stream"]) == 0
    output = capsys.readouterr().out
    assert output.startswith("Demo mode: no API request was made.\n\n")
    assert DEMO_ANSWER in output
    assert "Citations:\n" in output
    assert (
        "1. France: An Overview - https://example.com/reference/france-overview"
        in output
    )


def test_live_plain_output_uses_joined_question(
    configure_env: Any,
    api_server: MockAPIServer,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_env()
    api_server.enqueue_json(
        {
            "model": "test-model",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "Paris is the capital of France.",
                    }
                }
            ],
            "search_results": [CITATION_1],
        }
    )

    assert main(["What", "is", "the", "capital", "of", "France?"]) == 0
    output = capsys.readouterr().out
    assert output == (
        "Paris is the capital of France.\n"
        "\n"
        "Citations:\n"
        "1. France: An Overview - https://example.com/reference/france-overview\n"
    )
    request = api_server.last_request
    assert request.path == "/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {TEST_API_KEY}"
    assert request.json()["messages"] == [
        {"role": "user", "content": "What is the capital of France?"}
    ]


def test_live_json_output(
    configure_env: Any,
    api_server: MockAPIServer,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_env()
    api_server.enqueue_json(
        {
            "model": "test-model",
            "choices": [
                {"message": {"role": "assistant", "content": "A live answer."}}
            ],
            "citations": ["https://example.com/ref/plain"],
            "usage": {"prompt_tokens": 3, "completion_tokens": 3, "total_tokens": 6},
        }
    )

    assert main(["--json", "A", "question"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {
        "answer": "A live answer.",
        "citations": [
            {
                "url": "https://example.com/ref/plain",
                "title": "",
                "snippet": "",
            }
        ],
        "model": "test-model",
        "usage": {"prompt_tokens": 3, "completion_tokens": 3, "total_tokens": 6},
        "demo": False,
    }


def test_live_stream_output(
    configure_env: Any,
    api_server: MockAPIServer,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_env()
    api_server.enqueue_sse(
        [
            {"choices": [{"delta": {"content": "Paris "}}]},
            {"choices": [{"delta": {"content": "is the capital of France."}}]},
            {
                "choices": [{"delta": {}, "finish_reason": "stop"}],
                "search_results": [
                    {
                        "url": "https://example.com/ref/1",
                        "title": "Ref 1",
                        "snippet": "Snippet 1",
                    }
                ],
            },
        ]
    )

    assert main(["--stream", "What", "is", "the", "capital", "of", "France?"]) == 0
    output = capsys.readouterr().out
    assert output == (
        "Paris is the capital of France.\n"
        "\n"
        "Citations:\n"
        "1. Ref 1 - https://example.com/ref/1\n"
    )
    request = api_server.last_request
    assert request.json()["stream"] is True
    assert request.headers["accept"] == "text/event-stream"


def test_cli_flags_override_environment(
    configure_env: Any,
    api_server: MockAPIServer,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_env(
        SEARCH_API_BASE_URL="https://unreachable.example.com/v1",
        SEARCH_API_MODEL="env-model",
        SEARCH_API_TIMEOUT="99",
    )
    api_server.enqueue_json(
        {
            "model": "flag-model",
            "choices": [{"message": {"role": "assistant", "content": "Overridden."}}],
        }
    )

    assert (
        main(
            [
                "--base-url",
                api_server.base_url,
                "--model",
                "flag-model",
                "--timeout",
                "4",
                "Question",
            ]
        )
        == 0
    )
    assert "Overridden." in capsys.readouterr().out
    assert api_server.last_request.json()["model"] == "flag-model"


def test_live_mode_without_environment_reports_clean_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["Hello"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("Error: ")
    assert "SEARCH_API_KEY" in captured.err
    assert "Traceback" not in captured.err


def test_live_mode_requires_question(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main([])
    assert excinfo.value.code == 2
    assert "a question is required unless --demo is used" in capsys.readouterr().err


def test_json_and_stream_are_mutually_exclusive(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--demo", "--json", "--stream"])
    assert excinfo.value.code == 2
    assert "not allowed with" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("abc", "must be a number of seconds"),
        ("0", "must be greater than 0"),
        ("inf", "must be greater than 0"),
    ],
)
def test_invalid_timeout_flag_is_rejected(
    capsys: pytest.CaptureFixture[str],
    value: str,
    message: str,
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--demo", "--timeout", value])
    assert excinfo.value.code == 2
    assert message in capsys.readouterr().err


def test_invalid_timeout_environment_reports_clean_error(
    configure_env: Any,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_env(SEARCH_API_TIMEOUT="0")
    assert main(["Question"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("Error: ")
    assert "timeout" in captured.err
    assert "Traceback" not in captured.err


def test_api_error_reports_clean_error_without_key(
    configure_env: Any,
    api_server: MockAPIServer,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_env()
    api_server.enqueue_json(
        {"error": {"message": "Model not found"}},
        status=404,
    )

    assert main(["Question"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("Error: ")
    assert "404" in captured.err
    assert "Model not found" in captured.err
    assert TEST_API_KEY not in captured.err
    assert "Traceback" not in captured.err


def test_module_entrypoint_runs_demo_without_environment() -> None:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("SEARCH_API_")
    }
    completed = subprocess.run(
        [sys.executable, "-m", "search_api_client", "--demo"],
        check=False,
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    assert "Paris is the capital of France." in completed.stdout
    assert "https://example.com/reference/france-overview" in completed.stdout
    assert completed.stderr == ""
