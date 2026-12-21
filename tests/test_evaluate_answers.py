from src.ask import DONT_KNOW
from src.evaluate_answers import evaluate_groundedness


def test_valid_citation_passes():
    result = evaluate_groundedness(
        "There is an outage in this area [areas:62].",
        [{"source": "areas:62", "content": "Outage information"}],
    )

    assert result["passed"] is True


def test_missing_citation_fails():
    result = evaluate_groundedness(
        "There is an outage in this area.",
        [{"source": "areas:62", "content": "Outage information"}],
    )

    assert result["passed"] is False


def test_unretrieved_citation_fails():
    result = evaluate_groundedness(
        "There is an outage [areas:99].",
        [{"source": "areas:62", "content": "Outage information"}],
    )

    assert result["passed"] is False


def test_valid_dont_know_passes():
    result = evaluate_groundedness(DONT_KNOW, [])

    assert result["passed"] is True


def test_dont_know_with_citations_fails():
    result = evaluate_groundedness(
        DONT_KNOW,
        [{"source": "areas:62", "content": "Outage information"}],
    )

    assert result["passed"] is False


def test_empty_answer_fails():
    result = evaluate_groundedness("", [])

    assert result["passed"] is False


def test_refusal_evaluation_passes_when_no_documents_are_retrieved():
    from src.evaluate_answers import evaluate_refusal

    result = evaluate_refusal(DONT_KNOW, [])

    assert result["passed"] is True


def test_refusal_evaluation_passes_when_distance_exceeds_threshold():
    from src.evaluate_answers import evaluate_refusal

    documents = [("doc1", "content", "areas:62", 0.75)]

    result = evaluate_refusal(DONT_KNOW, documents)

    assert result["passed"] is True


def test_refusal_evaluation_fails_when_answer_is_given_without_documents():
    from src.evaluate_answers import evaluate_refusal

    result = evaluate_refusal("There is an outage.", [])

    assert result["passed"] is False


def test_refusal_evaluation_passes_when_relevant_documents_exist():
    from src.evaluate_answers import evaluate_refusal

    documents = [("doc1", "content", "areas:62", 0.20)]

    result = evaluate_refusal(
        "There is an outage [areas:62].",
        documents,
    )

    assert result["passed"] is True
