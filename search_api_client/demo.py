from __future__ import annotations

from .client import Citation, SearchResponse

DEMO_MODEL = "demo-model"
DEMO_QUESTION = "What is the capital of France?"
DEMO_ANSWER = (
    "Paris is the capital of France. It sits on the Seine River in the "
    "north-central part of the country and is known for landmarks such as "
    "the Eiffel Tower and the Louvre."
)
DEMO_CITATIONS: tuple[Citation, ...] = (
    Citation(
        url="https://example.com/reference/france-overview",
        title="France: An Overview",
        snippet="A sample reference entry about France.",
    ),
    Citation(
        url="https://example.com/reference/paris-profile",
        title="Paris: Capital City Profile",
        snippet="A sample reference entry about Paris.",
    ),
)
_FALLBACK_CITATIONS: tuple[Citation, ...] = (
    Citation(
        url="https://example.com/demo/overview",
        title="Demo Overview",
        snippet="A sample citation for the offline demo.",
    ),
    Citation(
        url="https://example.com/demo/sources",
        title="Demo Sources",
        snippet="A second sample citation for the offline demo.",
    ),
)


def build_demo_response(question: str | None = None) -> SearchResponse:
    """Return a deterministic example response without any network access."""
    cleaned = " ".join((question or "").split())
    if not cleaned or cleaned.casefold() == DEMO_QUESTION.casefold():
        return SearchResponse(
            answer=DEMO_ANSWER,
            citations=DEMO_CITATIONS,
            model=DEMO_MODEL,
            usage=None,
            demo=True,
        )

    return SearchResponse(
        answer=(
            f'This is a simulated demo answer for: "{cleaned}". It shows how the '
            "client displays a search answer with citations without calling a "
            "live API."
        ),
        citations=_FALLBACK_CITATIONS,
        model=DEMO_MODEL,
        usage=None,
        demo=True,
    )
