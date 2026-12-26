# Search API Python Client

A small, dependency-light Python client and command-line tool for asking questions through an OpenAI-compatible search API and receiving an answer with its citations. It includes an offline demo, so you can try the CLI and inspect the output format without an API key or network access.

> Independent project. Not affiliated with or endorsed by any API provider. See [API compatibility and attribution](#api-compatibility-and-attribution).

## Features

- **Environment-driven configuration:** API key, base URL, model, and timeout are read from `SEARCH_API_*` variables and can be overridden with CLI flags.
- **Search-style citations:** collects sources from top-level `search_results`, top-level `citations`, and `message.annotations` (URL citation annotations).
- **Streaming support (optional):** consumes server-sent events (SSE) via `--stream` or `stream=True`, while still returning the full answer, citations, and usage.
- **Clear error handling:** dedicated exceptions for configuration errors, timeouts, connection failures, authentication failures, and bad API responses. API keys are never included in error messages.
- **CLI output options:** readable plain text, structured JSON, or streamed text.
- **Offline demo:** `--demo` returns a built-in example answer and citations with no network call.
- **Lean package:** one runtime dependency (`requests`) and a small, typed Python package.
- **Offline test suite:** mocked HTTP server and demo tests; no live API calls or credentials needed.

## Project structure

```text
search-api-python-client/
|-- search_api_client/
|   |-- __init__.py       # public exports
|   |-- __main__.py       # python -m search_api_client entry point
|   |-- cli.py            # argparse CLI
|   |-- client.py         # configuration, HTTP client, response models, errors
|   |-- demo.py           # offline demo response
|   |-- py.typed          # PEP 561 typing marker
|   `-- version.py        # package version
|-- tests/
|   |-- conftest.py       # local scripted HTTP server and fixtures
|   |-- test_cli.py       # CLI, output formats, exit codes
|   |-- test_client.py    # request/response, streaming, errors, timeouts
|   `-- test_demo.py      # offline demo behavior
|-- .env.example          # placeholder configuration template
|-- .gitignore
|-- LICENSE
|-- pyproject.toml        # packaging and console script metadata
|-- README.md
|-- requirements.txt      # pinned runtime dependency
`-- requirements-dev.txt  # pinned test and lint dependencies
```

## Prerequisites

- Python 3.10 or newer (developed and tested with Python 3.12)
- `pip`
- Network access only for installing dependencies and making live API requests; the demo and tests run offline

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

macOS / Linux:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

You can run the client without installing the package:

```powershell
python -m search_api_client --help
```

To install the package and the `search-api-client` console command in editable mode:

```powershell
python -m pip install -e .
search-api-client --help
```

The examples below use `python -m search_api_client`; `search-api-client ...` is equivalent after an editable install.

## Quick start: offline demo

No API key, environment variables, or network access are required.

```powershell
python -m search_api_client --demo
```

Example output:

```text
Demo mode: no API request was made.

Paris is the capital of France. It sits on the Seine River in the north-central part of the country and is known for landmarks such as the Eiffel Tower and the Louvre.

Citations:
1. France: An Overview - https://example.com/reference/france-overview
2. Paris: Capital City Profile - https://example.com/reference/paris-profile
```

Other demo forms:

```powershell
# Ask a custom demo question; the answer is question-aware and clearly simulated.
python -m search_api_client --demo "Why is the sky blue?"

# Stream the demo answer word by word, then print citations.
python -m search_api_client --demo --stream

# Print the demo response as JSON.
python -m search_api_client --demo --json
```

Demo JSON has the same shape as a live response:

```json
{
  "answer": "Paris is the capital of France. It sits on the Seine River in the north-central part of the country and is known for landmarks such as the Eiffel Tower and the Louvre.",
  "citations": [
    {
      "url": "https://example.com/reference/france-overview",
      "title": "France: An Overview",
      "snippet": "A sample reference entry about France."
    },
    {
      "url": "https://example.com/reference/paris-profile",
      "title": "Paris: Capital City Profile",
      "snippet": "A sample reference entry about Paris."
    }
  ],
  "model": "demo-model",
  "usage": null,
  "demo": true
}
```

## Configuration

Live requests need an API key and an API base URL. The CLI reads only process environment variables; it does **not** load a `.env` file automatically. `.env.example` is provided as a template for your shell, IDE, container, or environment manager.

| Variable | Required | Default | Description | Placeholder example |
| --- | --- | --- | --- | --- |
| `SEARCH_API_KEY` | Live requests | none | API key sent only in the `Authorization: Bearer ...` header. Never commit a real key. | `your-api-key` |
| `SEARCH_API_BASE_URL` | Live requests | none | API root; the client appends `/chat/completions`. Include a version prefix if your provider expects one. Do not include the full completions path. | `https://api.example.com/v1` |
| `SEARCH_API_MODEL` | No | `search-model` | Model identifier accepted by your provider. | `search-model` |
| `SEARCH_API_TIMEOUT` | No | `30` | Request timeout in seconds; must be a positive, finite number. | `30` |

Windows PowerShell:

```powershell
$env:SEARCH_API_KEY = "your-api-key"
$env:SEARCH_API_BASE_URL = "https://api.example.com/v1"
$env:SEARCH_API_MODEL = "search-model"
$env:SEARCH_API_TIMEOUT = "30"
```

macOS / Linux:

```bash
export SEARCH_API_KEY="your-api-key"
export SEARCH_API_BASE_URL="https://api.example.com/v1"
export SEARCH_API_MODEL="search-model"
export SEARCH_API_TIMEOUT="30"
```

Never commit real credentials. `.gitignore` excludes `.env` and `.env.*` while keeping `.env.example`.

## CLI usage

```text
search-api-client [-h] [--demo] [--json | --stream] [--model MODEL]
                  [--base-url URL] [--timeout SECONDS] [--version]
                  [QUESTION ...]
```

| Option | Description |
| --- | --- |
| `QUESTION ...` | Question to ask. Quoted or unquoted words are joined with spaces. Required for live requests; defaults to the sample France question with `--demo`. |
| `--demo` | Return the built-in example answer and citations without network access or credentials. |
| `--json` | Print the full response as JSON (`answer`, `citations`, `model`, `usage`, `demo`). Cannot be combined with `--stream`. |
| `--stream` | Stream answer text as it arrives, then print citations. Cannot be combined with `--json`. |
| `--model MODEL` | Override `SEARCH_API_MODEL`. |
| `--base-url URL` | Override `SEARCH_API_BASE_URL`. Must be the API root; `/chat/completions` is appended. |
| `--timeout SECONDS` | Override `SEARCH_API_TIMEOUT`. Must be greater than 0. |
| `--version` | Print the version and exit. |
| `-h`, `--help` | Show help, environment variables, and examples. |

Run `--help` for the full built-in reference:

```powershell
python -m search_api_client --help
```

Live request examples:

```powershell
# Plain-text answer followed by a numbered citations section.
python -m search_api_client "What is the capital of France?"

# JSON response for scripts and pipelines.
python -m search_api_client --json "What is the capital of France?"

# Streamed answer text (SSE), followed by citations.
python -m search_api_client --stream "What is the capital of France?"

# Override environment settings for one call.
python -m search_api_client --model search-model --timeout 20 "What is the capital of France?"
```

Exit codes:

| Code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | Configuration, network, timeout, authentication, or API error (printed to stderr as `Error: ...`) |
| `2` | Invalid command-line usage (handled by `argparse`) |
| `130` | Interrupted with Ctrl+C |

Plain live output is the answer text, then a blank line and a `Citations:` list when sources are returned. If a provider returns no citations, the citations section is omitted. With `--stream`, text is written as deltas arrive and a newline plus the citations section follows once the stream completes.

## Python library usage

### Basic request

```python
from search_api_client import SearchAPIClient, SearchAPIError

try:
    with SearchAPIClient() as client:
        response = client.ask("What is the capital of France?")
except SearchAPIError as exc:
    raise SystemExit(f"Search request failed: {exc}")

print(response.answer)
for citation in response.citations:
    label = citation.title or citation.url
    print(f"- {label}: {citation.url}")
```

`SearchAPIClient()` reads `SEARCH_API_KEY`, `SEARCH_API_BASE_URL`, `SEARCH_API_MODEL`, and `SEARCH_API_TIMEOUT` from the environment. You can override any of them explicitly:

```python
with SearchAPIClient(
    base_url="https://api.example.com/v1",
    model="search-model",
    timeout=20,
) as client:
    response = client.ask("What is the capital of France?")
```

The key still comes from `SEARCH_API_KEY` in this example. Avoid hardcoding real credentials in source files.

### Multi-message chat

```python
response = client.chat(
    [
        {"role": "system", "content": "Answer in two short sentences."},
        {"role": "user", "content": "What is the capital of France?"},
    ]
)
```

Every message must have a non-empty string `role` and a non-empty string `content`. The client sends the messages as provided; it does not rewrite or merge them.

### Streaming

```python
chunks: list[str] = []
with SearchAPIClient() as client:
    response = client.ask(
        "What is the capital of France?",
        stream=True,
        on_chunk=chunks.append,
    )

print("".join(chunks) == response.answer)
for citation in response.citations:
    print(citation.url)
```

`on_chunk` is optional and receives text deltas as they arrive. The returned `SearchResponse` always contains the complete answer, citations, and any usage block reported by the API. Passing `on_chunk` without `stream=True` raises `ValueError`.

### Response model

`SearchResponse` is a frozen dataclass with these fields:

| Field | Type | Notes |
| --- | --- | --- |
| `answer` | `str` | Assistant answer text. |
| `citations` | `tuple[Citation, ...]` | Ordered, de-duplicated by URL. Each `Citation` has `url`, `title`, and `snippet` strings; unavailable fields are empty strings. |
| `model` | `str` | Model name reported by the API, or the configured/default model if the response omits it. Demo responses use `demo-model`. |
| `usage` | `dict[str, int] | None` | Integer usage fields reported by the API (for example token counts), or `None` when the API does not return them. No token counts are invented locally. |
| `demo` | `bool` | `True` only for `--demo` / `build_demo_response()` output. |

`response.to_dict()` returns the JSON-ready dictionary used by `--json`.

### Errors

All package-specific exceptions inherit from `SearchAPIError`:

| Exception | When it is raised |
| --- | --- |
| `SearchAPIConfigurationError` | Missing or blank API key or base URL, or an invalid base URL or timeout. |
| `SearchAPITimeoutError` | Connecting, reading, or streaming exceeds the configured timeout. |
| `SearchAPIConnectionError` | The API host cannot be reached or the connection drops. |
| `SearchAPIAuthenticationError` | HTTP 401 or 403. Check `SEARCH_API_KEY` and its permissions. |
| `SearchAPIResponseError` | Any other HTTP error, invalid JSON, a stream error event, or a response that does not contain a usable answer. Exposes `status_code` when an HTTP status is available. |

`ValueError` is raised for invalid local inputs such as an empty question, empty messages, or `on_chunk` used without streaming. Invalid JSON body while streaming is skipped as a malformed SSE event; if no answer text arrives, the call fails with `SearchAPIResponseError`.

## API compatibility and attribution

This client targets the widely used OpenAI-compatible Chat Completions convention and Perplexity-style search response fields. It does not use a provider SDK or any private/undocumented endpoint, and it performs no browser automation.

- **Request:** `POST {SEARCH_API_BASE_URL}/chat/completions` with `Authorization: Bearer <SEARCH_API_KEY>`, `Content-Type: application/json`, and a JSON body containing `model` and `messages`. `"stream": true` is added only for streaming requests. No cookies, browser headers, or extra provider-specific fields are sent.
- **Response:** reads assistant text from `choices[0].message.content` (or `choices[0].delta.content` in SSE chunks). Content may be a string or a list of text parts. Provider `usage` integer fields are passed through; if absent, `usage` is `null`.
- **Citations:** collects sources from top-level `search_results` objects (`url`, `title`, `snippet` or `text`), top-level `citations` (URL strings or objects with `url`), and `message.annotations` entries using `url_citation` (`url`, `title`). Rich `search_results` are added first, then plain citation URLs, then annotations; duplicate URLs are skipped.
- **Streaming:** reads standard SSE lines beginning with `data:`. A `data: [DONE]` event ends the stream, and a normal end-of-stream also finishes cleanly. Other lines, comments, and non-JSON events are ignored. `citations`, `search_results`, `usage`, and URL citation annotations found in stream chunks are collected for the final response.

Attribution: the Chat Completions request/response shape is publicly documented by OpenAI, and the top-level `citations` / `search_results` search fields follow conventions publicly documented by Perplexity AI for its search API. OpenAI and Perplexity are trademarks of their respective owners. This project is independent and is not affiliated with, sponsored by, or endorsed by OpenAI, Perplexity AI, or any other API provider. No third-party source code is bundled.

Because providers vary, confirm that your provider exposes `POST {base_url}/chat/completions` and returns one of the answer/citation shapes above. Set `SEARCH_API_BASE_URL` to the API root exactly as your provider documents it, including any version prefix such as `/v1`; do not include `/chat/completions`.

## Limitations

- Synchronous only; no async client, retry policy, rate-limit backoff, or circuit breaker.
- Text answers and citations only; no tool calling, structured outputs, image generation, file uploads, or conversation state. Each call is independent unless you pass prior messages to `chat()`.
- Citation extraction covers the common fields listed above; provider-specific or proprietary fields are not interpreted. Citations may be empty if a provider does not return them in a supported format.
- Streaming requires SSE lines in the expected Chat Completions delta format. Non-streaming responses must be JSON.
- `usage` is `null` when the provider omits it; the client does not estimate token counts.
- The client trusts the configured base URL. Only send your API key to endpoints you control or trust; HTTPS is recommended for non-local hosts.
- The demo is deterministic sample data and does not call any model or search service.
- Provider terms, pricing, data handling, and rate limits apply to live requests and are your responsibility.

## Tests

Install the pinned test dependencies and run the suite:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check .
python -m ruff format --check .
```

The tests are offline:

- `tests/test_client.py` uses a local scripted HTTP server to verify request paths, headers, payloads, citation extraction, streaming, malformed responses, HTTP errors, rate limits, and timeouts.
- `tests/test_cli.py` verifies help/version output, demo output, JSON and streaming modes, environment/flag precedence, exit codes, and clean error messages.
- `tests/test_demo.py` verifies the deterministic demo responses and serialization.

No test requires `SEARCH_API_KEY`, network access, or a live API. Test credentials are obvious placeholders and are sent only to a loopback mock server.

## License

Released under the MIT License. See [LICENSE](LICENSE). Copyright (c) 2026 Search API Python Client contributors.
