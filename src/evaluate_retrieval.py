import json

from src.retrieval import search_documents

TENANT = "water_company_A"
ROLE = "engineer"
K_VALUES = [1, 3, 5]


def main():
    with open("golden_set.json", encoding="utf-8") as file:
        questions = json.load(file)
    if len(questions) != 40:
        raise ValueError(f"Expected 40 questions, found {len(questions)}")

    if any(
        not item.get("question") or not item.get("expected_source")
        for item in questions
    ):
        raise ValueError("Every question must have an expected source")

    hits = {k: 0 for k in K_VALUES}
    reciprocal_rank_sum = 0.0

    for item in questions:
        question = item["question"]
        expected = item["expected_source"]

        results = search_documents(
            question=question,
            tenant_id=TENANT,
            user_role=ROLE,
            limit=max(K_VALUES),
        )

        retrieved_sources = [result[2] for result in results]

        rank = (
            retrieved_sources.index(expected) + 1
            if expected in retrieved_sources
            else 0
        )

        if rank:
            reciprocal_rank_sum += 1 / rank

        for k in K_VALUES:
            if rank and rank <= k:
                hits[k] += 1

        print(f"\nQuestion: {question}")
        print(f"Expected source: {expected}")
        print(f"Retrieved rank: {rank if rank else 'Not found'}")
        print(f"Top retrieved sources: {retrieved_sources}")

    total = len(questions)

    print("\n========== FINAL EVALUATION RESULTS ==========")

    for k in K_VALUES:
        recall = hits[k] / total
        print(f"Recall@{k}: {hits[k]}/{total} = {recall:.2%}")

    mrr = reciprocal_rank_sum / total
    print(f"MRR: {reciprocal_rank_sum:.4f}/{total} = {mrr:.4f}")


if __name__ == "__main__":
    main()
