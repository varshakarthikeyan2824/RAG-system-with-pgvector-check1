"""Deterministic answer groundedness evaluation."""

import re

from src.ask import DONT_KNOW

CITATION_PATTERN = re.compile(r"(?:\[|【)([A-Za-z0-9_-]+:\d+)(?:\]|】)")


def evaluate_groundedness(answer, citations):
    """Check whether answer citations match the retrieved sources."""

    if not isinstance(answer, str) or not answer.strip():
        return {"passed": False, "reason": "Answer is empty."}

    if not isinstance(citations, list):
        return {"passed": False, "reason": "Citations must be a list."}

    if answer.strip() == DONT_KNOW:
        if citations:
            return {
                "passed": False,
                "reason": "DONT_KNOW answer must not contain citations.",
            }
        return {"passed": True, "reason": "Valid refusal."}

    source_ids = {
        citation.get("source")
        for citation in citations
        if isinstance(citation, dict) and isinstance(citation.get("source"), str)
    }

    answer_citations = set(CITATION_PATTERN.findall(answer))

    if not answer_citations:
        return {"passed": False, "reason": "Answer has no citations."}

    if not source_ids:
        return {"passed": False, "reason": "No valid retrieved sources."}

    unsupported = answer_citations - source_ids

    if unsupported:
        return {
            "passed": False,
            "reason": (
                f"Answer cites sources that were not retrieved: {sorted(unsupported)}"
            ),
        }

    return {"passed": True, "reason": "All answer citations match retrieved sources."}


def evaluate_refusal(answer, documents, max_distance=0.40):
    """Check whether the answer follows the retrieval-based refusal rule."""

    should_refuse = not documents or documents[0][3] > max_distance
    did_refuse = answer.strip() == DONT_KNOW

    passed = should_refuse == did_refuse

    return {
        "passed": passed,
        "should_refuse": should_refuse,
        "did_refuse": did_refuse,
    }
