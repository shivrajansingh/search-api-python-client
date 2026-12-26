"""Search API Python Client: a small client and CLI for search APIs with citations."""

from .client import (
    DEFAULT_MODEL,
    DEFAULT_TIMEOUT_SECONDS,
    ENV_API_KEY,
    ENV_BASE_URL,
    ENV_MODEL,
    ENV_TIMEOUT,
    Citation,
    SearchAPIAuthenticationError,
    SearchAPIClient,
    SearchAPIConfigurationError,
    SearchAPIConnectionError,
    SearchAPIError,
    SearchAPIResponseError,
    SearchAPITimeoutError,
    SearchResponse,
)
from .demo import DEMO_ANSWER, DEMO_QUESTION, build_demo_response
from .version import __version__

__all__ = [
    "DEFAULT_MODEL",
    "DEFAULT_TIMEOUT_SECONDS",
    "DEMO_ANSWER",
    "DEMO_QUESTION",
    "ENV_API_KEY",
    "ENV_BASE_URL",
    "ENV_MODEL",
    "ENV_TIMEOUT",
    "Citation",
    "SearchAPIAuthenticationError",
    "SearchAPIClient",
    "SearchAPIConfigurationError",
    "SearchAPIConnectionError",
    "SearchAPIError",
    "SearchAPIResponseError",
    "SearchAPITimeoutError",
    "SearchResponse",
    "__version__",
    "build_demo_response",
]
