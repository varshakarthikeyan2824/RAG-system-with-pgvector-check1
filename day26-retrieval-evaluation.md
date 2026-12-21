# Day 26 retrieval evaluation: Water Utility RAG system

## 1. Objective

Expanded the retrieval golden set from 10 to 40 questions. Each question has an expected source chunk.

Measured Recall@1, Recall@3, Recall@5 and Mean Reciprocal Rank (MRR). Analysed baseline retrieval failures, fixed the main identified cause and evaluated again.

## 2. Golden set

- Total questions: 40
- Unique questions: 40
- Expected source fields: 40
- Unique expected sources: 40
- Outage report questions: 20
- Area questions: 20

The evaluator checks that there are exactly 40 questions and that every question has both a question and an expected source.

## 3. Baseline evaluation

| Metric | Before fix |
|---|---:|
| Recall@1 | 24/40 = 60.00% |
| Recall@3 | 26/40 = 65.00% |
| Recall@5 | 30/40 = 75.00% |
| MRR | 0.6446 |

All 20 outage report questions retrieved their expected source at rank 1. The retrieval failures were concentrated in the area questions.

## 4. Failure analysis

There were 16 actual rank-1 failures, not 20. The analysis uses the best-supported primary cause from the baseline results.

| Primary category | Count | Finding |
|---|---:|---|
| Chunking / missing area identifier | 10 | Expected area sources were not found in the top 5. The embedded area content did not include the area ID. |
| Ranking | 6 | Expected sources were present, but ranked between positions 2 and 5. |
| Missing document | 0 confirmed | Expected area documents existed in the database. |
| Phrasing | 0 independently confirmed | No separate phrasing issue was established by the available evidence. |
| Permission filter | 0 identified | No evidence that role or tenant filtering caused these failures. |
| **Total** | **16** | |

These are primary classifications based on the available retrieval results. They do not prove that each failure had only one contributing cause.

## 5. Root cause and fix

The area document content used for embeddings included the area label, amount, related outage and outage status, but did not include the area ID.

This made it harder for retrieval to identify questions referring to a specific area ID.

Updated `populate_documents.sql` to include the area ID in the embedded content:

`Area ID: <id>. Affected area: <label>...`

Updated only the existing area documents in the database and set their embeddings to NULL for regeneration. Regenerated all 80 area document embeddings.

Verification:
- Area documents: 80
- Documents missing embeddings: 0
- Documents containing area IDs: 80

The full document population script was not rerun; this avoided its TRUNCATE operation.

## 6. Evaluation after the fix

| Metric | Before fix | After fix |
|---|---:|---:|
| Recall@1 | 60.00% | 97.50% |
| Recall@3 | 65.00% | 100.00% |
| Recall@5 | 75.00% | 100.00% |
| MRR | 0.6446 | 0.9875 |

After the fix, 39 of 40 expected sources were ranked first. The remaining source was ranked second. All 40 expected sources appeared in the top 3 results.

## 7. Conclusion and limitations

Adding the area ID to the embedded content significantly improved retrieval.

The evaluator now achieves 100% Recall@3 and Recall@5 on this 40-question golden set. This is a result on the current test set, not a guarantee of production retrieval accuracy.

The six baseline ranking failures were also recovered into the top 3 after the content change. No separate ranking algorithm change was made.

Future work:
- Add more questions covering different query styles and operational scenarios.
- Re-evaluate after changes to documents, embeddings or retrieval settings.
- Review ranking quality on a larger test set.
