"""Evaluate recorded LLM judge decisions against human labels."""

import argparse
import csv
import json
from pathlib import Path


HUMAN_FILE = Path("data/answer_evaluation_labels.csv")
JUDGE_FILE = Path("data/llm_judge_recorded_responses.jsonl")
REPORT_FILE = Path("data/llm_judge_agreement_report.json")

MIN_EXAMPLES = 15
MIN_AGREEMENT = 0.90


def calculate_agreement(human_rows, judge_rows):
    human = {int(row["id"]): row["human_grounded"] == "true"
             for row in human_rows}
    judge = {int(row["id"]): row["grounded"] for row in judge_rows}

    if set(human) != set(judge):
        raise ValueError("Human labels and judge responses must have matching IDs.")

    total = len(human)
    if total == 0:
        raise ValueError("No evaluation examples found.")

    tp = sum(human[i] and judge[i] for i in human)
    tn = sum(not human[i] and not judge[i] for i in human)
    fp = sum(not human[i] and judge[i] for i in human)
    fn = sum(human[i] and not judge[i] for i in human)

    agreements = tp + tn
    observed = agreements / total

    human_true = sum(human.values()) / total
    judge_true = sum(judge.values()) / total
    expected = (
        human_true * judge_true
        + (1 - human_true) * (1 - judge_true)
    )

    kappa = (
        (observed - expected) / (1 - expected)
        if expected != 1
        else None
    )

    disagreements = [
        i for i in human if human[i] != judge[i]
    ]

    return {
        "total_examples": total,
        "agreements": agreements,
        "agreement": observed,
        "confusion_matrix": {
            "true_positive": tp,
            "true_negative": tn,
            "false_positive": fp,
            "false_negative": fn,
        },
        "cohens_kappa": kappa,
        "human_label_distribution": {
            "grounded": sum(human.values()),
            "not_grounded": total - sum(human.values()),
        },
        "judge_label_distribution": {
            "grounded": sum(judge.values()),
            "not_grounded": total - sum(judge.values()),
        },
        "disagreement_ids": disagreements,
        "validation_limitation": (
            "All human labels belong to one class. "
            "The dataset cannot validate detection of unsupported answers."
            if len(set(human.values())) < 2
            else None
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    with HUMAN_FILE.open(newline="", encoding="utf-8") as file:
        human_rows = list(csv.DictReader(file))

    with JUDGE_FILE.open(encoding="utf-8") as file:
        judge_rows = [json.loads(line) for line in file if line.strip()]

    report = calculate_agreement(human_rows, judge_rows)
    report["thresholds"] = {
        "minimum_examples": MIN_EXAMPLES,
        "minimum_agreement": MIN_AGREEMENT,
    }
    report["passed"] = (
        report["total_examples"] >= MIN_EXAMPLES
        and report["agreement"] >= MIN_AGREEMENT
    )

    REPORT_FILE.write_text(
        json.dumps(report, indent=2) + "\n",
        encoding="utf-8",
    )

    print(json.dumps(report, indent=2))

    if args.check and not report["passed"]:
        raise SystemExit("LLM judge agreement evaluation failed.")


if __name__ == "__main__":
    main()
