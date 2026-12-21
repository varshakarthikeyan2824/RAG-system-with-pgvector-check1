"""Run the LLM judge and record its responses for offline evaluation."""

import csv
import json
import sys
from pathlib import Path

from src.llm_judge import judge_groundedness


INPUT_FILE = Path("data/answer_evaluation_labels.csv")
OUTPUT_FILE = Path("data/llm_judge_recorded_responses.jsonl")


def main():
    with INPUT_FILE.open(newline="", encoding="utf-8") as file:
        examples = list(csv.DictReader(file))

    if len(examples) != 15:
        raise ValueError(f"Expected 15 examples, found {len(examples)}.")

    if any(row["human_grounded"] not in {"true", "false"} for row in examples):
        raise ValueError("Every example must have a human groundedness label.")

    with OUTPUT_FILE.open("w", encoding="utf-8") as output:
        for row in examples:
            print(
                f"Running LLM judge for example {row['id']}/15...",
                file=sys.stderr,
            )

            result = judge_groundedness(
                question=row["question"],
                answer=row["answer"],
                context=row["context"],
            )

            recorded = {
                "id": int(row["id"]),
                "grounded": result["grounded"],
                "reason": result["reason"],
            }

            output.write(json.dumps(recorded) + "\n")
            output.flush()

    print(f"Recorded {len(examples)} judge responses in {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
