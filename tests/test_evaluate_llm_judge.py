"""Tests for offline LLM judge agreement evaluation."""

from src.evaluate_llm_judge import calculate_agreement


def test_calculates_agreement():
    human = [
        {"id": str(i), "human_grounded": "true"}
        for i in range(1, 16)
    ]
    judge = [
        {"id": i, "grounded": i != 9}
        for i in range(1, 16)
    ]

    report = calculate_agreement(human, judge)

    assert report["total_examples"] == 15
    assert report["agreements"] == 14
    assert report["agreement"] == 14 / 15
    assert report["disagreement_ids"] == [9]
    assert report["confusion_matrix"]["false_negative"] == 1


def test_reports_single_class_limitation():
    human = [{"id": "1", "human_grounded": "true"}]
    judge = [{"id": 1, "grounded": True}]

    report = calculate_agreement(human, judge)

    assert report["cohens_kappa"] is None
    assert report["validation_limitation"] is not None


def test_calculates_kappa_for_two_classes():
    human = [
        {"id": "1", "human_grounded": "true"},
        {"id": "2", "human_grounded": "false"},
        {"id": "3", "human_grounded": "true"},
        {"id": "4", "human_grounded": "false"},
    ]
    judge = [
        {"id": 1, "grounded": True},
        {"id": 2, "grounded": False},
        {"id": 3, "grounded": False},
        {"id": 4, "grounded": False},
    ]

    report = calculate_agreement(human, judge)

    assert report["agreements"] == 3
    assert report["cohens_kappa"] == 0.5


def test_rejects_mismatched_ids():
    human = [{"id": "1", "human_grounded": "true"}]
    judge = [{"id": 2, "grounded": True}]

    try:
        calculate_agreement(human, judge)
    except ValueError as exc:
        assert "matching IDs" in str(exc)
    else:
        raise AssertionError("Expected ValueError for mismatched IDs.")
