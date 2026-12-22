# Evaluation Report

Results of evaluating the system against the versioned golden dataset. Only measured results
are reported, with the dataset version and Git commit that produced them. Since Phase 14 the
evaluation backend stores every run and each question's result (TECHNICAL_DECISIONS TD-085,
API_DOCUMENTATION "Evaluation endpoints").

## Golden dataset

| Version | Questions | Content hash | Source |
|---|---|---|---|
| `knowrix-docs-golden` v1 (2026-12-22) | 100: 45 paraphrased and 25 keyword questions (answerable), 30 unanswerable | `243422e8…56d2` | the three files in `backend/evaluation/datasets/`, merged; tags `set:<name>` say which |

Every answerable question has its evidence as exact quotes from the project's documentation at
commit `f0aabfe` (23 files). The questions were written by Claude (Phases 8, 9 and 13); the
evidence was found by searching for the answer's key terms, so a passage that answers in other
words may be missing (KNOWN_ISSUES KI-067). A run refuses to start unless every quote is found
exactly once in the documents it measures.

## Metrics

Each metric is the mean over the questions it applies to; the number of those questions is
stored with it.

| Group | Metric | Definition | Needs a model |
|---|---|---|---|
| Retrieval | Recall@K | share of the evidence passages covered by the top K | no |
| Retrieval | Precision@K | share of the top K that cover evidence | no |
| Retrieval | MRR | 1 / rank of the first result covering evidence | no |
| Retrieval | NDCG@K | discounted gain of newly covered passages, against the best order | no |
| Context | context precision | mean precision@k at the ranks of the context chunks that hold evidence (Ragas) | no |
| Context | context recall | share of the evidence passages in the context (from marked evidence, not a reference answer) | no |
| Citations | citation validity | share of the model's citations that match their source exactly | no |
| Citations | citation correctness | share of the shown citations that quote marked evidence (lower bound) | no |
| Citations | citation coverage | share of the answer's text that carries a valid citation | no |
| Abstention | abstention accuracy | answerable and answered, or unanswerable and withheld | no |
| Judge | faithfulness | supported claims / claims (Ragas) | judge |
| Judge | answer relevance | mean cosine similarity between the question and questions generated from the answer (Ragas; the embedding model's scale) | judge |
| Judge | citation support | citations whose quote supports their statement / citations | judge |
| Performance | p50 / p95 latency | per question, from the run | no |

"Covers" means at least half of the evidence passage lies inside the chunk (TD-076). Two runs
are compared question by question with a paired bootstrap; a difference counts as a change
only when its 95% interval excludes 0.

## Results

### Retrieval (EXP-K-1, 2026-12-22, `knowrix-docs-golden` v1, 70 answerable questions)

| Retriever | Recall@5 | Recall@10 | Precision@5 | MRR | NDCG@10 | p50 / p95 ms |
|---|---|---|---|---|---|---|
| dense (`bge-small-en-v1.5`) | 0.605 | 0.800 | 0.174 | 0.571 | 0.585 | 23 / 30 |
| sparse (BM25) | 0.686 | 0.779 | 0.197 | 0.586 | 0.607 | 21 / 30 |
| hybrid (RRF 60) | 0.721 | 0.888 | 0.209 | 0.629 | 0.657 | 32 / 40 |
| hybrid + reranking (int8 MiniLM-L-6, production) | **0.786** | **0.888** | **0.229** | **0.667** | **0.689** | 481 / 647 |

Clear changes: reranking improves the top 3 (recall@3 +0.10); its MRR gain (+0.04) is within
the noise of 70 questions. Hybrid finds more evidence in the top 10 than either retriever.

### Answers (EXP-K-1, stand-in answering model)

| Metric | Value | Questions |
|---|---|---|
| Abstention accuracy | 0.91 (26 of 30 unanswerable withheld, 5 of 70 answerable withheld) | 100 |
| Context recall | 0.843 | 70 |
| Context precision | 0.652 | 70 |
| Citation validity, correctness, coverage | not meaningful: the stand-in cites the first sentence of the first chunk | — |
| Faithfulness, answer relevance, citation support | not measured: the judge needs the API key (KI-066) | — |

Abstention switched off: accuracy 0.70 (every question answered); the difference, +0.21, is
clear (+0.11 to +0.31).

## Reproducing

With the server running (`KNOWRIX_LLM_PROVIDER=fake` for a run without cost) and the corpus
exported from `f0aabfe`, from `backend/`:

```powershell
uv run python -m experiments.evaluation_benchmark <folder>/docs evaluation/datasets/knowrix_docs_v1.json evaluation/datasets/knowrix_keywords_v1.json evaluation/datasets/knowrix_unanswerable_v1.json --save results.json
```

## Not measured yet

Real answers, their citations and the judged metrics (with the API key, KI-057 and KI-066);
documents other than Knowrix's own, and questions written by someone else (KI-062, KI-070).
