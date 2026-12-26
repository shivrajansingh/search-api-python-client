from __future__ import annotations

from search_api_client import (
    DEMO_ANSWER,
    DEMO_QUESTION,
    Citation,
    build_demo_response,
)


def test_default_demo_response() -> None:
    response = build_demo_response()
    assert response.answer == DEMO_ANSWER
    assert response.demo is True
    assert response.model == "demo-model"
    assert response.usage is None
    assert len(response.citations) == 2
    assert all(
        citation.url.startswith("https://example.com/")
        for citation in response.citations
    )
    assert response.citations[0] == Citation(
        url="https://example.com/reference/france-overview",
        title="France: An Overview",
        snippet="A sample reference entry about France.",
    )
    assert response.citations[1] == Citation(
        url="https://example.com/reference/paris-profile",
        title="Paris: Capital City Profile",
        snippet="A sample reference entry about Paris.",
    )


def test_demo_uses_default_for_blank_question_or_default_phrase() -> None:
    assert build_demo_response("   ").answer == DEMO_ANSWER
    assert build_demo_response(f"  {DEMO_QUESTION.lower()}  ").answer == DEMO_ANSWER


def test_demo_falls_back_to_question_aware_answer() -> None:
    response = build_demo_response("  Why\n is the sky blue?  ")
    assert response.demo is True
    assert response.answer == (
        'This is a simulated demo answer for: "Why is the sky blue?". '
        "It shows how the client displays a search answer with citations "
        "without calling a live API."
    )
    assert [citation.url for citation in response.citations] == [
        "https://example.com/demo/overview",
        "https://example.com/demo/sources",
    ]
    assert all(citation.title for citation in response.citations)


def test_demo_response_serialization() -> None:
    payload = build_demo_response().to_dict()
    assert list(payload) == ["answer", "citations", "model", "usage", "demo"]
    assert payload == {
        "answer": DEMO_ANSWER,
        "citations": [
            {
                "url": "https://example.com/reference/france-overview",
                "title": "France: An Overview",
                "snippet": "A sample reference entry about France.",
            },
            {
                "url": "https://example.com/reference/paris-profile",
                "title": "Paris: Capital City Profile",
                "snippet": "A sample reference entry about Paris.",
            },
        ],
        "model": "demo-model",
        "usage": None,
        "demo": True,
    }
