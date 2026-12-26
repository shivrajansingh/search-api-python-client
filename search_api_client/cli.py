from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections.abc import Sequence
from typing import TextIO

from .client import (
    ChunkCallback,
    Citation,
    SearchAPIClient,
    SearchAPIError,
    SearchResponse,
)
from .demo import DEMO_QUESTION, build_demo_response
from .version import __version__

_EPILOG = """\
Environment:
  SEARCH_API_KEY       API key sent as a Bearer token (required for live requests)
  SEARCH_API_BASE_URL  API root, for example https://api.example.com/v1 (required for live requests)
  SEARCH_API_MODEL     Model identifier (default: search-model)
  SEARCH_API_TIMEOUT   Request timeout in seconds (default: 30)

The CLI reads process environment variables. It does not load a .env file automatically.

Examples:
  search-api-client --demo
  search-api-client --demo "What is the capital of France?"
  search-api-client --demo --json "Why is the sky blue?"
  search-api-client --stream "How do search APIs return citations?"
  search-api-client --json --model search-model "What is the capital of France?"
"""


def _positive_timeout(raw: str) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a number of seconds") from exc
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="search-api-client",
        description=(
            "Ask a question through an OpenAI-compatible search API with citations, "
            "or run the offline demo."
        ),
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "question",
        nargs="*",
        metavar="QUESTION",
        help=(
            "Question to ask. Quote it as one argument or leave it unquoted; "
            "the words are joined with spaces. Defaults to a sample question in --demo mode."
        ),
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Return a built-in example answer and citations without network access or an API key.",
    )
    output_group = parser.add_mutually_exclusive_group()
    output_group.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Print the full response as JSON, including citations and usage.",
    )
    output_group.add_argument(
        "--stream",
        action="store_true",
        help="Stream answer text as it arrives (SSE), then print citations.",
    )
    parser.add_argument(
        "--model",
        metavar="MODEL",
        help="Model identifier; overrides SEARCH_API_MODEL.",
    )
    parser.add_argument(
        "--base-url",
        metavar="URL",
        help="API root; overrides SEARCH_API_BASE_URL. The client appends /chat/completions.",
    )
    parser.add_argument(
        "--timeout",
        metavar="SECONDS",
        type=_positive_timeout,
        help="Request timeout in seconds; overrides SEARCH_API_TIMEOUT.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _configure_output(stream: TextIO) -> None:
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, TypeError, ValueError):
            pass


def _format_citations(citations: Sequence[Citation]) -> str:
    lines = ["Citations:"]
    for index, citation in enumerate(citations, start=1):
        if citation.title:
            lines.append(f"{index}. {citation.title} - {citation.url}")
        else:
            lines.append(f"{index}. {citation.url}")
    return "\n".join(lines)


def _print_plain_response(response: SearchResponse) -> None:
    if response.demo:
        print("Demo mode: no API request was made.")
        print()
    print(response.answer)
    if response.citations:
        print()
        print(_format_citations(response.citations))


def _demo_chunks(text: str) -> list[str]:
    return re.findall(r"\S+\s*", text)


def _make_stdout_writer() -> ChunkCallback:
    def write_chunk(chunk: str) -> None:
        sys.stdout.write(chunk)
        sys.stdout.flush()

    return write_chunk


def _print_stream_tail(response: SearchResponse) -> None:
    print()
    if response.citations:
        print()
        print(_format_citations(response.citations))


def _run_demo(args: argparse.Namespace, question: str) -> int:
    response = build_demo_response(question)

    if args.as_json:
        print(json.dumps(response.to_dict(), indent=2))
        return 0

    if args.stream:
        print("Demo mode: no API request was made.")
        print()
        for chunk in _demo_chunks(response.answer):
            sys.stdout.write(chunk)
            sys.stdout.flush()
        _print_stream_tail(response)
        return 0

    _print_plain_response(response)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    _configure_output(sys.stdout)
    _configure_output(sys.stderr)

    parser = build_parser()
    args = parser.parse_args(argv)
    question = " ".join(args.question).strip()

    if args.demo:
        return _run_demo(args, question or DEMO_QUESTION)

    if not question:
        parser.error("a question is required unless --demo is used")

    on_chunk = _make_stdout_writer() if args.stream else None
    try:
        with SearchAPIClient(
            base_url=args.base_url,
            model=args.model,
            timeout=args.timeout,
        ) as client:
            response = client.ask(question, stream=args.stream, on_chunk=on_chunk)
    except SearchAPIError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130

    if args.as_json:
        print(json.dumps(response.to_dict(), indent=2))
        return 0

    if args.stream:
        _print_stream_tail(response)
        return 0

    _print_plain_response(response)
    return 0
