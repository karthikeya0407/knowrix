# Experiment Log

Every major component must be justified by a measured experiment. **No result is recorded unless
it was actually run.** Each entry records the dataset version, configuration, metrics, latency,
token usage, cost, observations and conclusion, so it can be reproduced.

## Entry template

```markdown
## EXP-<letter>-<number>: <title>

- **Date:**
- **Phase:**
- **Git commit:**
- **Dataset version:**
- **Question:** what are we trying to find out?
- **Configurations compared:**
- **Metrics:** (table)
- **Latency:** p50 / p95
- **Token usage and cost:**
- **Observations:**
- **Conclusion:**
```

## Planned experiments

| ID | Comparison | Status |
|---|---|---|
| A | Dense vs sparse retrieval | Run: keyword-search design (EXP-A-1), dense against sparse end to end (EXP-A-2) |
| B | Dense-only vs hybrid retrieval | Run: dense, sparse and hybrid end to end (EXP-B-1) |
| C | Hybrid vs hybrid + reranking | Run: six cross-encoders and two int8 files (EXP-C-1) |
| D | Chunking strategies | Run: chunk shape (EXP-D-1), search quality (EXP-D-2) |
| E | Embedding models | Run: speed, size, limits (EXP-E-1); search quality and query prefixes (EXP-E-2) |
| F | Top-K values | Partly: recall and context size at K = 1, 3, 5, 10 for dense search (EXP-E-2, EXP-D-2); the final K with token budgets and answers in Phases 12–13 |
| G | RRF parameters | Run: RRF k, candidates, weights and min-max weighting (EXP-G-1) |
| H | Reranking candidate sizes | Run: 10, 20, 30, 40 candidates (EXP-H-1, with EXP-C-1) |
| I | Context token budgets | Waiting for the API key (KI-057): planned on both question sets, measured by cited evidence, status, tokens, cost and latency |
| J | Abstention enabled vs disabled | Run: evidence cut-offs, held-out check, conflict check (EXP-J-1); with real answers once the key exists |
| K | The evaluation backend against Experiments A to J (added in Phase 14) | Run: reproduction and significance (EXP-K-1) |
| L | Latency, throughput and cost before and after caching (added in Phase 16) | Run: load test (EXP-L-1) |

## Results

## EXP-D-1: Chunking strategies, sizes and metadata-awareness (chunk shape)

- **Date:** 2026-12-08 (run by Claude on the tested drafts; the code is identical to the
  committed code). Repeated by the user on 2026-12-20 on the committed code.
- **Phase:** Backend Phase 6
- **Git commit:** code `655810c` (`backend/experiments/chunking_comparison.py`); corpus from
  commit `91fafcd`
- **Dataset version:** the project's own documentation at `91fafcd`: the 21 Markdown files
  of `docs/`, read with the real ingestion pipeline. 777 blocks, 110 tables, 309 sections,
  73,631 tokens (`approximate-v1`). Markdown only: PDFs, Word files and HTML were not part
  of this run.
- **Question:** how do the four strategies, three sizes and metadata-awareness change the
  shape of the chunks? Do the rules hold (no chunk over the size, no text lost, tables and
  sections kept together)? This part does **not** measure search quality.
- **Configurations compared:** fixed, recursive, sentence, semantic × 256, 512, 1024 tokens ×
  metadata-aware on/off (24 runs). Overlap = size / 8 in every run (32, 64, 128 tokens).
  Semantic used the stand-in `HashingEmbedder` (TD-065).
- **How to reproduce** (from `backend`, any folder for the export):

  ```powershell
  git -C D:\dev\knowrix archive --format=zip -o "$env:TEMP\docs-91fafcd.zip" 91fafcd docs
  Expand-Archive "$env:TEMP\docs-91fafcd.zip" "$env:TEMP\corpus-d1"
  uv run python -m experiments.chunking_comparison "$env:TEMP\corpus-d1\docs"
  ```

- **Metrics** (every chunk of the corpus counted together):
  - *Chunks / Mean / Median / p95:* number of chunks and their size in tokens.
  - *Over limit:* chunks bigger than the size (must be 0).
  - *Small:* share of chunks under a quarter of the size.
  - *Sentence ends:* share of chunks ending where a sentence, table row or block ends.
  - *Tables split:* tables that fit in one chunk but were cut anyway.
  - *Mixed sections:* chunks with text from more than one section.
  - *Overlap:* how many more tokens the chunks hold than the document (repeated text).
  - *Coverage:* share of the document's visible characters found in some chunk (must be 100%).
  - *ms:* time to chunk the whole corpus, median of 5 runs.

| Strategy | Size | Metadata-aware | Chunks | Mean | Median | p95 | Over limit | Small | Sentence ends | Tables split | Mixed sections | Overlap | Coverage | ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fixed | 256 | no | 337 | 248.5 | 256 | 256 | 0 | 1.2% | 9.8% | 31 | 228 | 13.7% | 100% | 237.3 |
| fixed | 256 | yes | 462 | 170.1 | 171.5 | 256 | 0 | 12.6% | 69.9% | 0 | 0 | 6.7% | 100% | 209.7 |
| fixed | 512 | no | 170 | 489.2 | 512.0 | 512 | 0 | 0.6% | 14.1% | 25 | 145 | 13.0% | 100% | 288.3 |
| fixed | 512 | yes | 336 | 225.1 | 175.0 | 512 | 0 | 28.3% | 90.8% | 0 | 0 | 2.7% | 100% | 190.7 |
| fixed | 1024 | no | 90 | 916.3 | 1024.0 | 1024 | 0 | 2.2% | 32.2% | 11 | 84 | 12.0% | 100% | 311.2 |
| fixed | 1024 | yes | 311 | 240.0 | 171 | 664 | 0 | 67.8% | 97.4% | 0 | 0 | 1.4% | 100% | 177.4 |
| recursive | 256 | no | 360 | 214.9 | 233.0 | 255 | 0 | 2.2% | 96.4% | 28 | 147 | 5.1% | 100% | 170.1 |
| recursive | 256 | yes | 458 | 163.3 | 173.0 | 253 | 0 | 12.7% | 97.4% | 0 | 0 | 1.6% | 100% | 195.4 |
| recursive | 512 | no | 178 | 439.4 | 476.0 | 510 | 0 | 0.0% | 97.8% | 28 | 131 | 6.2% | 100% | 165.3 |
| recursive | 512 | yes | 337 | 222.0 | 176 | 495 | 0 | 28.2% | 98.8% | 0 | 0 | 1.6% | 100% | 158.1 |
| recursive | 1024 | no | 90 | 881.9 | 979.0 | 1022 | 0 | 1.1% | 97.8% | 10 | 85 | 7.8% | 100% | 153.5 |
| recursive | 1024 | yes | 311 | 239.7 | 171 | 664 | 0 | 67.8% | 99.7% | 0 | 0 | 1.2% | 100% | 149.5 |
| sentence | 256 | no | 342 | 228.6 | 240.0 | 255 | 0 | 0.9% | 96.5% | 30 | 209 | 6.2% | 100% | 183.5 |
| sentence | 256 | yes | 459 | 163.5 | 175 | 253 | 0 | 12.4% | 97.4% | 0 | 0 | 1.9% | 100% | 188.0 |
| sentence | 512 | no | 173 | 462.4 | 491 | 510 | 0 | 0.6% | 97.7% | 26 | 150 | 8.6% | 100% | 177.2 |
| sentence | 512 | yes | 337 | 222.3 | 176 | 498 | 0 | 28.2% | 98.8% | 0 | 0 | 1.8% | 100% | 177.6 |
| sentence | 1024 | no | 90 | 900.3 | 1004.0 | 1023 | 0 | 3.3% | 97.8% | 11 | 84 | 10.0% | 100% | 183.1 |
| sentence | 1024 | yes | 311 | 239.7 | 171 | 664 | 0 | 67.8% | 99.7% | 0 | 0 | 1.2% | 100% | 174.7 |
| semantic | 256 | no | 447 | 169.3 | 180 | 253 | 0 | 3.6% | 97.3% | 34 | 176 | 2.8% | 100% | 470.8 |
| semantic | 256 | yes | 489 | 152.5 | 152 | 251 | 0 | 11.9% | 97.5% | 0 | 0 | 1.3% | 100% | 402.6 |
| semantic | 512 | no | 260 | 291.2 | 269.0 | 503 | 0 | 2.7% | 98.5% | 43 | 165 | 2.8% | 100% | 453.6 |
| semantic | 512 | yes | 347 | 215.0 | 175 | 485 | 0 | 27.4% | 98.8% | 0 | 0 | 1.3% | 100% | 372.8 |
| semantic | 1024 | no | 142 | 525.9 | 457.5 | 1007 | 0 | 2.8% | 98.6% | 28 | 119 | 1.4% | 100% | 469.6 |
| semantic | 1024 | yes | 312 | 237.1 | 172.5 | 656 | 0 | 67.3% | 99.7% | 0 | 0 | 0.5% | 100% | 340.2 |

- **Latency:** see the *ms* column: 0.15–0.31 s for fixed, recursive and sentence, 0.34–0.47 s
  for semantic, for the whole 73,631-token corpus (AMD Ryzen 7 7445HS, Windows 11, Python
  3.12.10, one process). Single timings vary by up to about 2× between runs (the user's run
  had recursive 1024 at 239 ms against 120 ms at 512), so only differences of that size are
  meaningful.
- **Token usage and cost:** none; no model was called.
- **Repeat runs:** two further runs on 2026-12-08 gave identical counts and shares. The
  user's run on 2026-12-20 used the working `docs` folder, which had grown to 785 blocks,
  310 sections and 74,996 tokens; every pattern below held (over limit 0 and coverage 100% in
  all 24 rows; 0 tables split and 0 mixed sections in every metadata-aware row).
- **Observations:**
  - **The rules hold:** no chunk is over the size and no text is lost, in all 24 runs.
  - **Metadata-awareness keeps structure:** 0 tables split and 0 chunks mixing sections in
    every metadata-aware run; without it, 10–43 tables are cut apart and 84–228 chunks mix
    sections.
  - **Its cost is small chunks:** these documents have many short sections, so 12–13% of
    chunks are small at 256 tokens, 27–28% at 512 and 67–68% at 1024. At 1024 the median
    chunk (171–173 tokens) is no bigger than at 512 (175–176): most sections are simply
    shorter than 512 tokens, so a bigger size changes little.
  - **Fixed-size cuts sentences:** without metadata-awareness only 10–32% of fixed chunks end
    at a sentence; recursive, sentence and semantic end 96–99.7% of chunks there.
  - **Recursive and sentence are almost the same** on this corpus, because most paragraphs
    are shorter than a chunk.
  - **Semantic makes more, smaller chunks** without metadata-awareness (260 at 512 against
    178 for recursive) and is about 2.5× slower. Its breaks come from the stand-in embedder,
    so they show vocabulary changes, not meaning (KNOWN_ISSUES KI-035).
  - **Real overlap is far below the configured 12.5%** for unit-based strategies (0.5–10%;
    1.2–1.6% for recursive with metadata-awareness), because overlap repeats only whole
    sentences that fit (KNOWN_ISSUES KI-033).
- **Conclusion:** keep **recursive, 512 tokens, 64 overlap, metadata-aware** as the default
  (the user's decision, TD-066): it keeps sentences, tables and sections intact and never
  breaks a rule. Whether its many small chunks and small real overlap help or hurt **search**
  is not known yet: that is part 2, with retrieval metrics (Recall@K, MRR, NDCG@K) on a
  question set (Phases 8 and 14), the real token counter and a real embedding model for
  semantic chunking (Phase 7).

## EXP-E-1: Embedding models on this machine (speed, size, input limits)

- **Date:** 2026-12-20 (run by Claude)
- **Phase:** Backend Phase 7
- **Git commit:** code `c5b29ba` (`backend/experiments/embedding_comparison.py`); corpus from
  commit `e35f084`
- **Dataset version:** the project's own documentation at `e35f084`: the 22 Markdown files of
  `docs/`, read with the real ingestion pipeline and chunked with the default settings
  (recursive, 512 tokens, 64 overlap, metadata-aware, `approximate-v1`): **399 chunks, 95,944
  approximate tokens**.
- **Question:** which embedding models can run here (TD-070), how fast, how big, and do their
  input limits fit the chunks? And how far is the approximate token counter from the models'
  own tokenizers (KNOWN_ISSUES KI-034)?
- **Configurations compared:** four models from fastembed's list, all ONNX on the CPU, batch
  32, ONNX Runtime's default threads: `BAAI/bge-small-en-v1.5` (quantized),
  `sentence-transformers/all-MiniLM-L6-v2`, `snowflake/snowflake-arctic-embed-s`,
  `BAAI/bge-base-en-v1.5` (quantized). Downloaded once from Hugging Face (488 MB in total in
  `backend/.models`).
- **Metrics:**
  - *Load s:* loading the downloaded model. *Embed s:* embedding all 399 chunks, best of 3.
  - *Real tokens:* chunk length in the model's own tokenizer, without cutting at the limit.
  - *Real / approx:* total real tokens divided by total approximate tokens.
  - *Over limit:* chunks longer than the model reads; it sees only their beginning.
  - *Bytes/vector:* pgvector storage, 4 bytes per dimension plus an 8-byte header.

| Model | Dims | Limit | Load s | Embed s | Chunks/s | Real tokens mean | p95 | Real / approx | Over limit | Bytes/vector |
|---|---|---|---|---|---|---|---|---|---|---|
| BAAI/bge-small-en-v1.5 | 384 | 512 | 0.22 | 20.6 | 19.4 | 229.9 | 474 | 0.956 | 2 | 1544 |
| sentence-transformers/all-MiniLM-L6-v2 | 384 | 256 | 0.12 | 6.7 | 59.5 | 229.9 | 474 | 0.956 | 146 | 1544 |
| snowflake/snowflake-arctic-embed-s | 384 | 512 | 0.23 | 18.87 | 21.1 | 229.9 | 474 | 0.956 | 2 | 1544 |
| BAAI/bge-base-en-v1.5 | 768 | 512 | 0.48 | 62.26 | 6.4 | 229.9 | 474 | 0.956 | 2 | 3080 |

- **Latency:** see *Embed s*: about 52 ms per chunk for bge-small (AMD Ryzen 7 7445HS, 6 cores
  / 12 threads, Windows 11, Python 3.12.10, onnxruntime 1.32.0). Repeat runs of bge-small on
  the same 399 chunks gave 13.8–14.7 chunks/s later the same day, so single numbers vary by
  about 30%.
- **Follow-up measurements (bge-small, same chunks):**
  - *Threads:* 6 threads (one per core) against the default, alternating, two rounds:
    14.2 and 14.1 against 14.7 and 13.8 chunks/s, so no difference; the default stays
    (`KNOWRIX_EMBEDDING_THREADS` unset). A first, shorter test had suggested 6 threads were
    38% faster; the longer one did not confirm it.
  - *Sorting chunks by length before batching* (less padding): 20.1 s against 21.4 s at batch
    8, 20.7 s against 21.0 s at batch 32, a gain of under 5%; not adopted.
  - *Batching changes nothing:* vectors from batch 32 and from one text at a time were
    identical (largest difference 0.0).
- **Token usage and cost:** none; everything runs locally. Downloads: 488 MB once.
- **Observations:**
  - **All four tokenizers count the same** on this English text (they share the BERT
    vocabulary): 229.9 tokens per chunk on average, 4.4% fewer than the approximate counter.
    The approximate counter errs on the safe side, so 512-token chunks fit 512-token models.
  - **all-MiniLM-L6-v2 is 3× faster but reads only 256 tokens:** 146 of 399 chunks (37%)
    would be cut off. With this model the chunks would have to be about half as big.
  - **bge-small and snowflake-arctic-embed-s are alike** in size, speed and limit.
  - **bge-base is 3× slower** than bge-small and needs twice the storage per vector.
  - Loading a downloaded model takes under half a second; the first download takes seconds
    (67 MB for bge-small).
- **Conclusion:** keep **BAAI/bge-small-en-v1.5** as the default (TD-072): it reads whole
  default chunks (2 of 399 exceed the limit), embeds the whole 96,000-token corpus in 20–29 s,
  and is small to store. Keep the approximate token counter for chunking
  (KI-034). **Search quality is not measured here**: Experiment E part 2 (Phase 8) compares
  bge-small, snowflake-arctic-embed-s and bge-base on a question set with Recall@K, MRR and
  NDCG@K before the default is final.

## EXP-E-2: Embedding models and query prefixes (search quality)

- **Date:** 2026-12-20 (run by Claude)
- **Phase:** Backend Phase 8
- **Git commit:** code `bc8e5ce` (`backend/experiments/retrieval_evaluation.py`, suite
  `models`); corpus `f0aabfe`
- **Dataset version:** `knowrix-docs-retrieval` version 1
  (`backend/evaluation/datasets/knowrix_docs_v1.json`): 45 paraphrased questions with 73
  evidence passages (exact quotes) in the 23 Markdown files of `docs/` at commit `f0aabfe`
  (export: `git archive --format=zip -o docs.zip f0aabfe docs`). Written by Claude
  (KNOWN_ISSUES KI-046).
- **Method:** `backend/experiments/retrieval_evaluation.py memory`: each file is read with
  the real ingestion pipeline, chunked, every chunk embedded, and each question's 10 nearest
  chunks found by **exact** cosine similarity (numpy), so the index plays no part. A result is
  relevant when it covers at least half of an evidence passage (TD-076). Metrics are
  averaged over the 45 questions: Recall@K (share of a question's passages in the top K),
  Precision@5, MRR, NDCG@10. *Tokens in top 5:* approximate tokens in the five best chunks,
  summed over questions and divided by 45 (the context an answer would get). *Prepare s:*
  chunking and embedding the whole corpus. *Query ms p50:* embedding one question plus the
  exact search.
- **Question:** which model finds the evidence best on this corpus, and does the query
  instruction recommended by some models help (`KNOWRIX_EMBEDDING_QUERY_PREFIX`)?
- **Configurations compared:** chunking fixed at the default (recursive, 512 tokens, 64
  overlap, metadata-aware): 451 chunks, 251 approximate tokens on average. Models from
  EXP-E-1; "+ prefix" puts `Represent this sentence for searching relevant passages: `
  before each question (chunks never get a prefix).

| Configuration | recall@1 | recall@3 | recall@5 | recall@10 | precision@5 | MRR | NDCG@10 | Tokens in top 5 | Prepare s | Query ms p50 |
|---|---|---|---|---|---|---|---|---|---|---|
| **bge-small** (default) | 0.370 | 0.496 | 0.633 | **0.804** | 0.191 | 0.622 | 0.614 | 1474 | 33.0 | 8.0 |
| bge-small + prefix | 0.356 | 0.518 | 0.644 | 0.767 | 0.196 | 0.622 | 0.600 | 1432 | 33.0 | 9.5 |
| snowflake-arctic-embed-s | 0.078 | 0.144 | 0.207 | 0.363 | 0.058 | 0.197 | 0.215 | 846 | 29.0 | 8.3 |
| snowflake-arctic-embed-s + prefix | **0.426** | 0.552 | 0.656 | 0.781 | 0.196 | **0.678** | 0.645 | 1330 | 29.0 | 9.2 |
| bge-base | 0.385 | **0.570** | 0.678 | 0.800 | 0.213 | 0.668 | 0.643 | 1472 | 93.1 | 24.1 |
| bge-base + prefix | 0.404 | 0.559 | **0.744** | **0.819** | **0.227** | 0.674 | **0.654** | 1446 | 93.1 | 27.9 |
| all-MiniLM-L6-v2 | 0.326 | 0.563 | 0.622 | 0.689 | 0.191 | 0.586 | 0.563 | 1353 | 10.1 | 4.0 |

- **End-to-end check of the search service** (`retrieval_evaluation.py service`, the same 45
  questions through `POST /api/v1/search` on the live server with the default settings,
  bge-small, HNSW, `top_k` 10): **identical metrics** to the bge-small row (recall@10 0.804,
  MRR 0.622, NDCG@10 0.614), so the index, filters and API lose nothing against exact search
  on this corpus. 23 documents uploaded and processed in 39.8 s. Latency over 135 searches
  (3 rounds): server total p50 23.65 ms, p95 32.92 ms (question embedding 8.74 / 14.42,
  database search 14.72 / 18.72); client round trip 50.2 / 62.9 ms (includes the login check
  and a new HTTP connection per request).
- **Latency:** see the table; laptop as in EXP-E-1.
- **Token usage and cost:** none; local models already downloaded in EXP-E-1.
- **Observations:**
  - **bge-small without a prefix is as good as anything at 10 results** (0.804) and 3× faster
    than bge-base. The prefix changes it little and in both directions (+2 points at K = 3
    and 5, −4 at K = 10, same MRR): within the noise of 45 questions (KI-046).
  - **snowflake-arctic-embed-s is unusable without its prefix** (recall@10 0.363) and among
    the best with it (best recall@1 and MRR). The prefix is part of the model, not a tuning
    knob: switching to this model without setting `KNOWRIX_EMBEDDING_QUERY_PREFIX` would
    quietly break search (TD-077).
  - **bge-base + prefix is best at K = 5 and 10** (+11 points recall@5 over bge-small) but
    costs 3× the embedding time for every upload, 3× per question, and twice the storage.
  - **all-MiniLM-L6-v2 is clearly worst** (0.689): it reads only 256 of the up to 512 tokens
    of a chunk (EXP-E-1).
  - Recall@10 is 0.80 at best: one passage in five is not in the top 10 by meaning alone,
    typically exact terms (setting names, error codes) that dense search blurs. This is the
    case for sparse search (Phase 9) and hybrid search (Phase 10).
- **Conclusion:** keep **bge-small with no query prefix** (TD-072, TD-077). Revisit bge-base
  + prefix after reranking (Phase 11), when it is clear whether the reranker already closes
  the gap at K = 5.

## EXP-D-2: Chunking strategies (search quality)

- **Date:** 2026-12-20 (run by Claude)
- **Phase:** Backend Phase 8
- **Git commit:** code `bc8e5ce` (`backend/experiments/retrieval_evaluation.py`, suite
  `chunking`); corpus `f0aabfe`
- **Dataset version:** `knowrix-docs-retrieval` version 1
  (`backend/evaluation/datasets/knowrix_docs_v1.json`): 45 paraphrased questions with 73
  evidence passages (exact quotes) in the 23 Markdown files of `docs/` at commit `f0aabfe`
  (export: `git archive --format=zip -o docs.zip f0aabfe docs`). Written by Claude
  (KNOWN_ISSUES KI-046).
- **Method:** `backend/experiments/retrieval_evaluation.py memory`: each file is read with
  the real ingestion pipeline, chunked, every chunk embedded, and each question's 10 nearest
  chunks found by **exact** cosine similarity (numpy), so the index plays no part. A result is
  relevant when it covers at least half of an evidence passage (TD-076). Metrics are
  averaged over the 45 questions: Recall@K (share of a question's passages in the top K),
  Precision@5, MRR, NDCG@10. *Tokens in top 5:* approximate tokens in the five best chunks,
  summed over questions and divided by 45 (the context an answer would get). *Prepare s:*
  chunking and embedding the whole corpus. *Query ms p50:* embedding one question plus the
  exact search.
- **Question:** which chunking finds the evidence best, now measured by search results
  rather than chunk shape (EXP-D-1)?
- **Configurations compared:** bge-small, no prefix. Strategy, size / overlap in tokens;
  "not aware" ignores headings and block boundaries (TD-066).

| Configuration | Chunks | Mean tokens | recall@1 | recall@3 | recall@5 | recall@10 | precision@5 | MRR | NDCG@10 | Tokens in top 5 | Prepare s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| recursive 256/32 | 664 | 170 | 0.270 | **0.500** | 0.596 | 0.752 | 0.173 | 0.543 | 0.549 | 914 | 29.9 |
| **recursive 512/64** (default) | 451 | 251 | **0.370** | 0.496 | 0.633 | **0.804** | 0.191 | 0.622 | **0.614** | 1474 | 32.1 |
| recursive 1024/128 | 394 | 285 | **0.370** | 0.489 | **0.678** | 0.781 | **0.200** | **0.635** | 0.610 | 1822 | 28.7 |
| recursive 512/64, not aware | 273 | 433 | 0.270 | 0.478 | 0.593 | 0.689 | 0.187 | 0.517 | 0.524 | 2212 | 36.4 |
| sentence 512/64 | 451 | 252 | **0.370** | **0.507** | 0.633 | 0.748 | 0.187 | 0.609 | 0.596 | 1476 | 31.2 |
| fixed 512/64 | 450 | 256 | 0.304 | 0.478 | 0.630 | 0.722 | 0.182 | 0.557 | 0.553 | 1542 | 32.0 |
| fixed 512/64, not aware | 255 | 493 | 0.256 | 0.404 | 0.504 | 0.656 | 0.160 | 0.487 | 0.486 | 2540 | 36.9 |
| semantic 512/64 | 473 | 238 | 0.348 | **0.507** | 0.600 | 0.737 | 0.182 | 0.602 | 0.583 | 1421 | 142.4 |

- **Latency:** question embedding plus exact search 7.3–8.0 ms p50 for every configuration.
- **Token usage and cost:** none.
- **Observations:**
  - **Following the document's structure matters most:** ignoring headings and blocks costs
    11.5 points of recall@10 (recursive 0.804 → 0.689; fixed 0.722 → 0.656) and gives larger,
    mixed chunks (50% more tokens in the top 5), which an answer would pay for.
  - **512 tokens is the best size here.** 256 finds less at K = 1 (−10 points); 1024 is
    equal or slightly better at K = 5 but sends 24% more tokens to the model for the same
    evidence, and its chunks may exceed bge-small's 512-token input.
  - **Recursive beats sentence and fixed at K = 10** (0.804 against 0.748 and 0.722); at
    K ≤ 5 recursive and sentence are equal.
  - **Semantic chunking is worse and 4.4× slower** (142 s: it embeds every sentence to find
    topic changes); on these well-structured documents headings already mark the topics.
- **Conclusion:** keep the default (**recursive, 512 / 64, metadata-aware**, TD-066); it now
  rests on search quality, not only chunk shape. Revisit on PDFs and other files without
  headings once such a question set exists (the evaluation backend can compare chunkings,
  because relevance is located in the text; KNOWN_ISSUES KI-046).

## EXP-A-1: Keyword-search designs in PostgreSQL

- **Date:** 2026-12-20 (run by Claude)
- **Phase:** Backend Phase 9
- **Git commit:** code `15be0cf` (`backend/experiments/sparse_variants.py`); corpus `f0aabfe`
- **Dataset versions:** `knowrix-docs-retrieval` v1 (45 paraphrased questions, 73 evidence
  passages; EXP-E-2) and the new **`knowrix-docs-keywords` v1**
  (`backend/evaluation/datasets/knowrix_keywords_v1.json`): 25 keyword-style questions, 35
  evidence passages, each question containing the exact term it asks about: setting and
  function names (`KNOWRIX_EMBEDDING_THREADS`, `recover_interrupted_jobs`), decision and issue
  IDs (`TD-048`, `KI-026`), codes (`os error 4551`, SQLSTATE `23505`, migration
  `72fe9ed984fc`), acronyms (`HS256`, `HNSW`, `RFC 9106`) and rare words (`PyMuPDF`). Same
  corpus (`docs/` at `f0aabfe`), same author (Claude), same evidence rules (TD-076); every
  quote is checked against the pinned corpus by a test.
- **Question:** which full-text design to build: text configuration, AND or OR matching,
  and PostgreSQL's ranking functions or BM25?
- **Method:** the corpus chunked with the defaults (451 chunks) and loaded into a temporary
  table in `knowrix_scratch` with one `tsvector` column per configuration and GIN indexes;
  each question ranked by every variant (top 10), scored as in EXP-E-2. "english +
  identifiers" adds the whole identifiers (`TD-075` → `td075`); BM25 is computed in SQL
  (TD-079). Nothing is kept after the run.

**Paraphrased questions (45):**

| Variant | recall@1 | recall@3 | recall@5 | recall@10 | precision@5 | MRR | NDCG@10 | No result | Query ms p50 |
|---|---|---|---|---|---|---|---|---|---|
| english, AND, ts_rank_cd | 0.033 | 0.033 | 0.033 | 0.033 | 0.013 | 0.067 | 0.041 | 39 | 1.0 |
| english, OR, ts_rank | 0.185 | 0.415 | 0.500 | 0.715 | 0.156 | 0.411 | 0.473 | 0 | 2.7 |
| english, OR, ts_rank_cd | 0.089 | 0.289 | 0.400 | 0.530 | 0.129 | 0.294 | 0.324 | 0 | 4.1 |
| english, OR, ts_rank_cd, length-normalised | 0.133 | 0.311 | 0.467 | 0.607 | 0.142 | 0.344 | 0.383 | 0 | 3.8 |
| english, OR, BM25 | **0.230** | 0.448 | 0.567 | 0.667 | 0.164 | 0.449 | 0.479 | 0 | 11.5 |
| simple, OR, BM25 | 0.211 | 0.430 | **0.593** | **0.722** | **0.182** | **0.480** | **0.503** | 0 | 20.4 |
| **english + identifiers, OR, BM25** (chosen) | 0.207 | 0.448 | 0.567 | 0.667 | 0.164 | 0.442 | 0.473 | 0 | 11.8 |
| simple + identifiers, OR, BM25 | 0.211 | 0.430 | **0.593** | **0.722** | **0.182** | 0.477 | 0.500 | 0 | 20.9 |
| english + identifiers, OR, BM25 k1 0.9 b 0.4 | 0.185 | 0.404 | 0.556 | 0.659 | 0.164 | 0.421 | 0.458 | 0 | 11.9 |
| english + identifiers, OR, BM25 k1 1.5 b 0.9 | 0.218 | **0.489** | 0.556 | 0.689 | 0.160 | 0.457 | 0.491 | 0 | 12.4 |

**Keyword questions (25):**

| Variant | recall@1 | recall@3 | recall@5 | recall@10 | precision@5 | MRR | NDCG@10 | No result | Query ms p50 |
|---|---|---|---|---|---|---|---|---|---|
| english, AND, ts_rank_cd | 0.327 | 0.587 | 0.627 | 0.627 | 0.160 | 0.537 | 0.503 | 4 | 1.1 |
| english, OR, ts_rank | 0.367 | 0.720 | 0.880 | 0.980 | 0.248 | 0.674 | 0.715 | 0 | 2.3 |
| english, OR, ts_rank_cd | 0.313 | 0.440 | 0.600 | 0.747 | 0.168 | 0.497 | 0.525 | 0 | 2.9 |
| english, OR, ts_rank_cd, length-normalised | 0.333 | 0.560 | 0.653 | 0.760 | 0.184 | 0.523 | 0.555 | 0 | 2.9 |
| english, OR, BM25 | 0.527 | 0.760 | 0.880 | 0.980 | 0.248 | 0.754 | 0.781 | 0 | 7.1 |
| simple, OR, BM25 | 0.387 | 0.640 | 0.880 | 0.980 | 0.248 | 0.659 | 0.700 | 0 | 10.5 |
| **english + identifiers, OR, BM25** (chosen) | **0.627** | **0.880** | 0.900 | 0.980 | 0.256 | **0.846** | **0.847** | 0 | 8.5 |
| simple + identifiers, OR, BM25 | 0.507 | 0.840 | 0.980 | 0.980 | 0.272 | 0.759 | 0.782 | 0 | 10.4 |
| english + identifiers, OR, BM25 k1 0.9 b 0.4 | 0.547 | **0.880** | **1.000** | **1.000** | **0.280** | 0.798 | 0.821 | 0 | 6.7 |
| english + identifiers, OR, BM25 k1 1.5 b 0.9 | 0.587 | 0.840 | 0.900 | 0.980 | 0.256 | 0.816 | 0.824 | 0 | 7.9 |

- **Latency:** inside PostgreSQL plus one round trip, 451 chunks. A first BM25 draft took
  150–1500 ms because PostgreSQL inlined the word-statistics step into every row; marking
  the steps `MATERIALIZED` brought it to 7–12 ms. Scaling: PERFORMANCE_REPORT, Phase 9.
- **Token usage and cost:** none.
- **Observations:**
  - **AND matching is unusable for questions:** no chunk contains every word of a natural
    question, so 39 of 45 found nothing.
  - **Word rarity matters:** BM25 beats `ts_rank_cd` by 0.15–0.35 MRR. `ts_rank` (counts
    words, no rarity) reaches similar recall@10 but ranks the answer lower.
  - **Whole identifiers fix exact terms:** keyword MRR 0.754 → 0.846 and recall@1 0.53 →
    0.63; on paraphrased questions they change nothing beyond noise.
  - **Stemming helps keywords, not paraphrases, here:** `simple` is 5 points better at recall@10
    on paraphrased questions, 9 points worse on keyword MRR. Within noise on 45 questions.
  - **BM25 parameters move results both ways** (k1 0.9 / b 0.4 is better at keyword recall@5,
    worse at MRR and on paraphrases); not tuned on these 70 questions.
- **Conclusion:** build **english + identifiers, OR matching, BM25 (k1 1.2, b 0.75)**, with
  quoted phrases as a must-match filter (TD-079).

## EXP-A-2: Dense against sparse retrieval, end to end

- **Date:** 2026-12-20 (run by Claude)
- **Phase:** Backend Phase 9
- **Git commit:** code `15be0cf` (`retrieval_evaluation.py service --retriever dense sparse`);
  corpus `f0aabfe`
- **Dataset versions:** as EXP-A-1.
- **Question:** where does each retriever win, through the real API (indexes, scope, filters)?
- **Configurations compared:** `POST /api/v1/search` on the live server, `top_k` 10, default
  settings: dense (bge-small, HNSW) and sparse (TD-079); 23 documents uploaded once
  (processed in 39.8 s), each question asked 3 times for latency.

| Retriever | Questions | recall@1 | recall@3 | recall@5 | recall@10 | precision@5 | MRR | NDCG@10 | Server p50 / p95 ms | Client p50 / p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| dense | paraphrased (45) | **0.370** | **0.496** | **0.633** | **0.804** | **0.191** | **0.622** | **0.614** | 18.30 / 23.55 | 44.4 / 56.5 |
| sparse | paraphrased (45) | 0.207 | 0.448 | 0.567 | 0.667 | 0.164 | 0.442 | 0.473 | 16.09 / 20.76 | 44.9 / 56.1 |
| dense | keywords (25) | 0.320 | 0.460 | 0.553 | 0.793 | 0.144 | 0.479 | 0.533 | 17.96 / 20.17 | 42.6 / 55.2 |
| sparse | keywords (25) | **0.627** | **0.880** | **0.900** | **0.980** | **0.256** | **0.846** | **0.847** | 13.73 / 18.90 | 41.2 / 60.2 |

- **Latency:** server time per search (question analysis or embedding, plus the database);
  the client adds HTTP and the login check.
- **Token usage and cost:** none.
- **Observations:**
  - The API reproduces EXP-A-1 and EXP-E-2 exactly (same chunks, same rankings).
  - **Each wins where the other is weak:** dense is better on paraphrased questions (MRR
    0.62 against 0.44); sparse is far better on exact terms (MRR 0.85 against 0.48,
    recall@1 0.63 against 0.32). Dense still finds 79% of keyword evidence somewhere in the
    top 10, but rarely first.
  - Both take under 20 ms at this size; sparse grows with the corpus (KI-048).
- **Conclusion:** neither retriever is enough alone, which is the case for hybrid retrieval
  with Reciprocal Rank Fusion (Phase 10, Experiment B), measured on both question sets.

## EXP-G-1: Fusion parameters (RRF k, candidates, weights, normalised scores)

- **Date:** 2026-12-20 (run by Claude)
- **Phase:** Backend Phase 10
- **Git commit:** code `56c016d` (`backend/experiments/fusion_variants.py`); corpus `f0aabfe`
- **Dataset versions:** `knowrix-docs-retrieval` v1 (45 paraphrased) and
  `knowrix-docs-keywords` v1 (25 keyword questions), as in EXP-A-1.
- **Question:** how should dense and sparse results be fused?
- **Method:** the corpus uploaded to the live server once; every question asked through
  `POST /search` with `dense` and with `sparse`, top 50 each (the production rankings); then
  fused offline with `app.retrieval.fusion` (the code the service uses) in each
  configuration, top 10 scored as in EXP-E-2. "N each" = the first N of each list.

| Variant | Paraphrased (45): recall@10 / MRR / NDCG@10 | Keywords (25) | All (70) |
|---|---|---|---|
| dense only | 0.804 / **0.622** / 0.614 | 0.793 / 0.479 / 0.533 | 0.800 / 0.571 / 0.585 |
| sparse only | 0.667 / 0.442 / 0.473 | 0.980 / **0.846** / **0.847** | 0.779 / 0.586 / 0.607 |
| RRF k 10, 10 each | 0.763 / 0.563 / 0.576 | 0.980 / 0.698 / 0.731 | 0.841 / 0.611 / 0.631 |
| RRF k 10, 20 each | 0.826 / 0.585 / 0.608 | 1.000 / 0.692 / 0.736 | 0.888 / 0.623 / 0.653 |
| RRF k 10, 50 each | **0.874** / 0.580 / 0.620 | 1.000 / 0.692 / 0.741 | **0.919** / 0.620 / 0.663 |
| RRF k 30, 10 each | 0.763 / 0.574 / 0.584 | 0.980 / 0.698 / 0.731 | 0.841 / 0.619 / 0.637 |
| RRF k 30, 20 each | 0.826 / 0.594 / 0.614 | 1.000 / 0.690 / 0.735 | 0.888 / 0.629 / 0.657 |
| RRF k 30, 50 each | 0.852 / 0.591 / 0.623 | 0.947 / 0.686 / 0.721 | 0.886 / 0.625 / 0.658 |
| RRF k 60, 10 each | 0.763 / 0.574 / 0.584 | 0.980 / 0.698 / 0.731 | 0.841 / 0.619 / 0.637 |
| **RRF k 60, 20 each** (chosen) | 0.826 / 0.594 / 0.614 | **1.000** / 0.690 / 0.735 | 0.888 / 0.629 / 0.657 |
| RRF k 60, 50 each | 0.859 / 0.591 / 0.626 | 0.947 / 0.686 / 0.721 | 0.890 / 0.625 / 0.660 |
| RRF k 100, 10 each | 0.763 / 0.574 / 0.584 | 0.980 / 0.698 / 0.731 | 0.841 / 0.619 / 0.637 |
| RRF k 100, 20 each | 0.826 / 0.594 / 0.614 | 1.000 / 0.690 / 0.735 | 0.888 / 0.629 / 0.657 |
| RRF k 100, 50 each | 0.870 / 0.591 / 0.630 | 0.947 / 0.686 / 0.719 | 0.898 / 0.625 / 0.662 |
| RRF k 60, 50 each, weights 2 : 1 | 0.848 / 0.584 / 0.616 | 0.947 / 0.643 / 0.692 | 0.883 / 0.605 / 0.643 |
| RRF k 60, 50 each, weights 1 : 2 | 0.830 / 0.559 / 0.596 | 0.947 / 0.729 / 0.759 | 0.871 / 0.620 / 0.654 |
| RRF k 60, 50 each, weights 1.5 : 1 | 0.848 / 0.586 / 0.617 | 0.947 / 0.675 / 0.709 | 0.883 / 0.617 / 0.650 |
| min-max weighted 0.5 : 0.5, 20 each | 0.807 / 0.572 / 0.600 | 1.000 / 0.738 / 0.767 | 0.876 / 0.631 / 0.660 |
| min-max weighted 0.7 : 0.3, 20 each | 0.811 / 0.684 / 0.665 | 0.980 / 0.648 / 0.688 | 0.871 / 0.671 / 0.673 |
| min-max weighted 0.3 : 0.7, 20 each | 0.804 / 0.518 / 0.556 | 1.000 / 0.748 / 0.786 | 0.874 / 0.600 / 0.638 |
| min-max weighted 0.5 : 0.5, 50 each | 0.863 / 0.582 / 0.622 | 1.000 / 0.735 / 0.773 | 0.912 / 0.637 / 0.676 |
| min-max weighted 0.7 : 0.3, 50 each | 0.870 / **0.693** / **0.687** | 0.927 / 0.652 / 0.680 | 0.890 / **0.678** / **0.685** |
| min-max weighted 0.3 : 0.7, 50 each | 0.811 / 0.521 / 0.561 | 1.000 / 0.770 / 0.806 | 0.879 / 0.610 / 0.648 |

- **Latency:** fusion itself takes 0.1–0.5 ms (EXP-B-1); offline here.
- **Token usage and cost:** none.
- **Observations:**
  - **Every fusion finds more evidence than either retriever alone** (all-question recall@10
    0.84–0.92 against 0.78–0.80).
  - **k barely matters with two lists:** k from 10 to 100 gave identical top 10s at 10 and
    20 candidates; only at 50 candidates do the deeper ranks shift.
  - **More candidates help paraphrases and hurt keywords:** deep dense ranks (11–50) collect
    RRF points from both lists and push out sparse's exact hits (keyword recall 1.000 →
    0.947 from 20 to 50 each).
  - **Weights trade one question type for the other:** favouring dense raises paraphrased
    MRR and lowers keywords, and the reverse; no weighting wins both.
  - **No fusion keeps each set's best first place** (MRR below the suited retriever, KI-051).
- **Conclusion:** **RRF, k 60, 20 candidates each, weights 1 : 1**: the standard method,
  perfect keyword recall, all-question results within noise of the best variant, and no
  dependence on score scales. Min-max weighting stays available per request (TD-081).

## EXP-B-1: Dense only, sparse only and hybrid, end to end

- **Date:** 2026-12-20 (run by Claude)
- **Phase:** Backend Phase 10
- **Git commit:** code `56c016d` (`retrieval_evaluation.py service --retriever hybrid
  dense sparse`); corpus `f0aabfe`
- **Dataset versions:** as EXP-G-1.
- **Question:** does hybrid search through the real API do what the offline fusion
  predicted, and what does it cost?
- **Configurations compared:** `POST /search` (dense, sparse) and `POST /search/hybrid`
  (defaults: RRF 60, 20 each) on the live server, `top_k` 10; 23 documents uploaded once,
  each question asked 3 times for latency.

| Retriever | Questions | recall@1 | recall@3 | recall@5 | recall@10 | precision@5 | MRR | NDCG@10 | Server p50 / p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| dense | paraphrased (45) | **0.370** | 0.496 | 0.633 | 0.804 | 0.191 | **0.622** | 0.614 | 20.23 / 23.39 |
| sparse | paraphrased (45) | 0.207 | 0.448 | 0.567 | 0.667 | 0.164 | 0.442 | 0.473 | 18.32 / 21.18 |
| **hybrid** | paraphrased (45) | 0.319 | **0.544** | **0.652** | **0.826** | **0.200** | 0.594 | 0.614 | 32.81 / 45.02 |
| dense | keywords (25) | 0.320 | 0.460 | 0.553 | 0.793 | 0.144 | 0.479 | 0.533 | 19.78 / 24.46 |
| sparse | keywords (25) | **0.627** | **0.880** | **0.900** | 0.980 | **0.256** | **0.846** | **0.847** | 16.28 / 19.56 |
| **hybrid** | keywords (25) | 0.407 | 0.653 | 0.847 | **1.000** | 0.224 | 0.690 | 0.735 | 31.50 / 42.73 |

- **Latency (server log, 210 hybrid searches):** dense 29.84 ms and sparse 28.30 ms inside
  hybrid, run concurrently; the retrieval step 31.88 ms; fusion 0.39 ms; total 32.30 ms
  p50. Alone, in the same run: dense 20.18 ms (embedding 9.50, search 10.61), sparse
  17.59 ms (analysis 1.88, search 15.68). An earlier run the same evening measured hybrid at
  26.56 ms p50 (dense 17.66, sparse 14.04 alone); timings vary by about 20% between runs.
- **Token usage and cost:** none.
- **Observations:**
  - The API reproduces EXP-G-1's chosen variant exactly in this run (an earlier run differed
    by one rank on one question: KI-053).
  - **Hybrid is never the worst and never misses keyword evidence** (recall@10 1.000), and
    finds more paraphrased evidence than dense; but its first place is weaker than the
    suited retriever's (KI-051).
  - Running both concurrently saves 5–6 ms against running them one after the other, but
    each slows down when they share the machine (KI-052).
- **Conclusion:** hybrid retrieval is the best candidate generator for answers: the most
  evidence in the top 10 for both kinds of question. Putting the best chunk first is the job
  of reranking (Phase 11, Experiment C).

## EXP-C-1 and EXP-H-1: Cross-encoder reranking of hybrid candidates

- **Date:** 2026-12-20 to 2026-12-21 (run by Claude)
- **Phase:** Backend Phase 11
- **Git commit:** code `03d4f04` (`backend/experiments/rerank_variants.py`); corpus `f0aabfe`
- **Dataset versions:** `knowrix-docs-retrieval` v1 (45) and `knowrix-docs-keywords` v1 (25).
- **Question:** does reranking put the evidence higher than hybrid search (C), which model,
  and how many candidates to rerank (H)?
- **Method:** each question's dense and sparse top 50 from the live API (saved in Phase 10,
  EXP-G-1), fused as the service does (RRF 60, 20 each: 20–39 candidates per question); each
  candidate's text taken from the extracted document text (exactly the stored chunk). Every
  candidate scored once per model with fastembed's `TextCrossEncoder` (input cut at 512
  tokens); "rerank N" sorts the first N fused candidates by score, the rest keep the fused
  order; top 10 scored as in EXP-E-2. Latency: N candidates reranked per question, on every
  third question (24), on the development laptop (all threads). Models downloaded once from
  Hugging Face (about 2.4 GB). The run of `BAAI/bge-reranker-v2-m3-int8` (0.57 GB) was
  stopped unfinished after bge-reranker-base showed several seconds per question: no result
  for it.

Cells: recall@1 / recall@10 / MRR / NDCG@10.

| Variant | Paraphrased (45) | Keywords (25) | All (70) | Rerank ms p50 / p95 |
|---|---|---|---|---|
| hybrid, no reranking | 0.319 / 0.826 / 0.594 / 0.614 | 0.407 / 1.000 / 0.690 / 0.735 | 0.350 / 0.888 / 0.629 / 0.657 | — |
| ms-marco-MiniLM-L-6-v2, rerank 10 | 0.359 / 0.826 / 0.637 / 0.647 | 0.467 / 1.000 / 0.713 / 0.764 | 0.398 / 0.888 / 0.664 / 0.689 | 640 / 727 |
| ms-marco-MiniLM-L-6-v2, rerank 20 | 0.382 / 0.856 / 0.658 / 0.674 | 0.467 / 0.980 / 0.705 / 0.750 | 0.412 / 0.900 / 0.675 / 0.701 | 1129 / 1343 |
| ms-marco-MiniLM-L-6-v2, rerank 30 | 0.359 / 0.867 / 0.646 / 0.669 | 0.447 / 0.980 / 0.684 / 0.738 | 0.391 / 0.907 / 0.660 / 0.694 | — |
| ms-marco-MiniLM-L-6-v2, rerank 40 | 0.359 / 0.856 / 0.640 / 0.662 | 0.447 / 0.980 / 0.684 / 0.738 | 0.391 / 0.900 / 0.656 / 0.689 | — |
| **MiniLM-L-6-v2 int8, rerank 10** (chosen) | 0.359 / 0.826 / 0.650 / 0.656 | 0.467 / 1.000 / 0.717 / 0.767 | 0.398 / 0.888 / 0.674 / 0.696 | **378 / 448** |
| MiniLM-L-6-v2 int8, rerank 20 | 0.359 / 0.856 / 0.659 / 0.674 | 0.467 / 0.980 / 0.709 / 0.752 | 0.398 / 0.900 / 0.677 / 0.702 | 673 / 838 |
| MiniLM-L-6-v2 int8, rerank 30 | 0.337 / 0.859 / 0.644 / 0.667 | 0.447 / 0.980 / 0.688 / 0.740 | 0.376 / 0.902 / 0.660 / 0.693 | — |
| MiniLM-L-6-v2 int8, rerank 40 | 0.337 / 0.859 / 0.640 / 0.664 | 0.447 / 0.980 / 0.688 / 0.740 | 0.376 / 0.902 / 0.657 / 0.691 | — |
| ms-marco-MiniLM-L-12-v2, rerank 10 | **0.370** / 0.826 / 0.654 / 0.660 | 0.547 / 1.000 / 0.766 / 0.806 | **0.433** / 0.888 / 0.695 / 0.712 | 1241 / 1450 |
| ms-marco-MiniLM-L-12-v2, rerank 20 | **0.370** / 0.867 / **0.668** / 0.686 | 0.547 / 1.000 / 0.752 / 0.791 | **0.433** / 0.914 / **0.698** / **0.724** | 2223 / 2655 |
| ms-marco-MiniLM-L-12-v2, rerank 30 | **0.370** / **0.878** / 0.667 / **0.689** | 0.527 / 1.000 / 0.732 / 0.779 | 0.426 / **0.921** / 0.691 / 0.721 | — |
| ms-marco-MiniLM-L-12-v2, rerank 40 | **0.370** / 0.867 / 0.667 / 0.685 | 0.527 / 1.000 / 0.732 / 0.779 | 0.426 / 0.914 / 0.691 / 0.718 | — |
| MiniLM-L-12-v2 int8, rerank 10 | 0.359 / 0.826 / 0.642 / 0.654 | 0.547 / 1.000 / 0.752 / 0.796 | 0.426 / 0.888 / 0.681 / 0.705 | 760 / 897 |
| MiniLM-L-12-v2 int8, rerank 20 | 0.359 / 0.874 / 0.653 / 0.681 | 0.547 / 1.000 / 0.742 / 0.784 | 0.426 / 0.919 / 0.685 / 0.718 | 1307 / 1661 |
| MiniLM-L-12-v2 int8, rerank 30 | 0.359 / 0.859 / 0.652 / 0.674 | 0.527 / 1.000 / 0.722 / 0.773 | 0.419 / 0.909 / 0.677 / 0.710 | — |
| MiniLM-L-12-v2 int8, rerank 40 | 0.359 / 0.859 / 0.652 / 0.674 | 0.527 / 1.000 / 0.722 / 0.773 | 0.419 / 0.909 / 0.677 / 0.710 | — |
| jina-reranker-v1-tiny-en, rerank 10 | 0.337 / 0.826 / 0.603 / 0.617 | **0.567** / 1.000 / **0.813** / **0.835** | 0.419 / 0.888 / 0.678 / 0.695 | 550 / 690 |
| jina-reranker-v1-tiny-en, rerank 20 | 0.315 / 0.841 / 0.596 / 0.617 | **0.567** / 0.980 / 0.812 / 0.826 | 0.405 / 0.890 / 0.673 / 0.692 | 960 / 1146 |
| jina-reranker-v1-tiny-en, rerank 30 / 40 | 0.315 / 0.841 / 0.588 / 0.610 | 0.567 / 0.980 / 0.812 / 0.825 | 0.405 / 0.890 / 0.668 / 0.687 | — |
| jina-reranker-v1-turbo-en, rerank 10 | **0.382** / 0.826 / 0.637 / 0.643 | 0.447 / 1.000 / 0.729 / 0.778 | 0.405 / 0.888 / 0.670 / 0.692 | 810 / 981 |
| jina-reranker-v1-turbo-en, rerank 20 | 0.359 / 0.870 / 0.625 / 0.652 | 0.447 / 1.000 / 0.719 / 0.769 | 0.391 / 0.917 / 0.659 / 0.694 | 1417 / 1686 |
| jina-reranker-v1-turbo-en, rerank 30 / 40 | 0.359 / 0.826 / 0.618 / 0.634 | 0.407 / 1.000 / 0.699 / 0.753 | 0.376 / 0.888 / 0.647 / 0.677 | — |
| bge-reranker-base, rerank 10 | 0.267 / 0.826 / 0.593 / 0.598 | 0.507 / 1.000 / 0.774 / 0.796 | 0.352 / 0.888 / 0.658 / 0.668 | 3951 / 4616 |
| bge-reranker-base, rerank 20 | 0.322 / 0.863 / 0.636 / 0.635 | 0.467 / 0.960 / 0.729 / 0.748 | 0.374 / 0.898 / 0.669 / 0.676 | 7006 / 8230 |
| bge-reranker-base, rerank 30 | 0.311 / 0.856 / 0.622 / 0.624 | 0.467 / 0.960 / 0.727 / 0.746 | 0.367 / 0.893 / 0.660 / 0.668 | — |
| bge-reranker-base, rerank 40 | 0.311 / 0.844 / 0.621 / 0.618 | 0.467 / 0.960 / 0.726 / 0.745 | 0.367 / 0.886 / 0.658 / 0.663 | — |

- **End to end** (`retrieval_evaluation.py service --retriever retrieve hybrid`, live server,
  defaults: int8 L-6, 10 candidates; 3 rounds):

| Retriever | Questions | recall@1 | recall@3 | recall@5 | recall@10 | precision@5 | MRR | NDCG@10 | Server p50 / p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| hybrid | paraphrased (45) | 0.319 | 0.544 | 0.652 | 0.826 | 0.200 | 0.594 | 0.614 | 31.45 / 35.72 |
| **retrieve** (reranked) | paraphrased (45) | **0.337** | **0.615** | **0.711** | 0.826 | **0.213** | **0.629** | **0.641** | 389.22 / 460.97 |
| hybrid | keywords (25) | 0.407 | 0.653 | 0.847 | 1.000 | 0.224 | 0.690 | 0.735 | 34.21 / 60.92 |
| **retrieve** (reranked) | keywords (25) | **0.487** | **0.800** | **0.920** | 1.000 | **0.256** | **0.736** | **0.776** | 367.94 / 452.12 |

- **Token usage and cost:** none; all models local.
- **Observations:**
  - **Every MiniLM reranker beats hybrid search on both sets** (all-question MRR +0.03 to
    +0.07); the end-to-end run confirms it (MRR +0.035 / +0.046, recall@5 +0.06 / +0.07).
  - **Deeper is not better:** 20 candidates gain at most 0.01 MRR over 10; 30–40 lose again
    (more chances to promote a wrong chunk). Reranking 10 keeps the top-10 set, so recall@10
    is unchanged; it reorders.
  - **int8 files cost almost nothing:** L-6 int8 equals or beats L-6 at 40–60% of the time;
    L-12 int8 loses about 0.01–0.015 MRR at 60% of the time.
  - **Bigger is not better here:** bge-reranker-base is below MiniLM at 6–10× the time; jina
    tiny is the best on keywords but below hybrid on paraphrased questions.
  - The live MRR differs from the offline one by up to 0.02 because the live hybrid
    candidates came from a new upload (HNSW variation, KI-053).
- **Conclusion:** **MiniLM-L-6 int8, 10 candidates** (TD-082): most of the gain for ~0.37 s.
  MiniLM-L-12 is the upgrade when ~1.2 s is acceptable or the hardware is faster (KI-054).

## EXP-J-1: When to withhold an answer, and spotting conflicts

- **Date:** 2026-12-21 to 2026-12-22 (run by Claude)
- **Phase:** Backend Phase 13
- **Git commit:** code `e90a2cf` (`backend/experiments/abstention_thresholds.py`); corpus `f0aabfe`
- **Dataset versions:** `knowrix-docs-retrieval` v1 (45) and `knowrix-docs-keywords` v1 (25),
  answerable; `knowrix-docs-unanswerable` v1 (30, new: 15 off-topic, 15 in the project's own
  vocabulary).
- **Question:** which measurable signal separates questions the documents answer from those
  they do not, and what does abstaining cost?
- **Method:** every question through `POST /search/retrieve` (hybrid, int8 MiniLM-L-6 over 10
  candidates, top 8) and the production context selection (3,000 tokens). Three groups:
  answerable with the evidence in the context (67), answerable but missed by retrieval (3), and
  unanswerable (30). Withholding is a mistake only in the first group. The language model is
  not needed. The final rule was then checked through `POST /chat` with the stand-in model.

**Best reranker score per group**

| Group | min | 10th pct | median | 90th pct | max |
|---|---|---|---|---|---|
| answerable, found | −6.54 | −0.60 | 3.01 | 5.76 | 8.51 |
| answerable, missed | −3.51 | −3.51 | −2.53 | −2.38 | −2.38 |
| unanswerable | −11.27 | −11.05 | −9.02 | −1.34 | 2.22 |

**Share withheld, by rule**

| Rule | answerable, found (mistakes) | answerable, missed | unanswerable |
|---|---|---|---|
| no abstention | 0% | 0% | 0% |
| score < −6 | 1% | 0% | 63% |
| score < −4 | 4% | 0% | 77% |
| score < −2 | 7% | 100% | 87% |
| score < 0 | 15% | 100% | 93% |
| score < −4 or under 60% of the question's words in the context | 9% | 0% | 87% |
| **score < −4, or < −1 with a word no document mentions (chosen)** | **4% (3 of 67)** | **67% (2 of 3)** | **87% (26 of 30)** |

**Held-out check:** the rule above was chosen on the questions it is scored on. Choosing both
cut-offs on 80% of the questions (at most 5% mistakes) and scoring the other 20%, 5 folds
repeated 20 times: **6.1% mistakes, 83.5% of unanswerable questions withheld**. The upper
cut-off was −1 in 97 of 100 repeats; the lower one varied (−7 in 56, −4 in 20), so −4 is not a
sharp optimum. Expect the held-out figures, not the in-sample ones.

**Production path:** `POST /chat` gave the same outcome counts: answerable 64 answered and 3
`low_relevance`; unanswerable 23 `low_relevance`, 3 `unknown_terms`, 4 passed to the model.

**Conflict check** (answers on the 67 answerable questions with at least one report; the
documents are mostly consistent, so nearly all are false alarms)

| Rule | Answers flagged |
|---|---|
| similar sentences with any different numbers | 48 |
| different amounts of the same unit | 8 |
| the same, ignoring numbers after labels such as "Phase" (chosen) | 7 |

On 12 contradictions written by hand it found 8 (7 before sums of money were added after
seeing the misses, so 8 is slightly flattering).

- **Conclusion:** the reranker's score separates the groups well. The chosen rule is the default
  (TECHNICAL_DECISIONS TD-084).
- **Limits:** 100 questions, one corpus, one author (KNOWN_ISSUES KI-062). Two of the 15
  near-domain questions that pass share all their words with the documents; only the language
  model can recognise those. Whether it does is unmeasured until the API key exists (KI-057).

## EXP-K-1: The benchmark through the evaluation backend, and which differences are real

- **Date:** 2026-12-22 (run by Claude)
- **Phase:** Backend Phase 14
- **Git commit:** code `860c5d1` (`backend/experiments/evaluation_benchmark.py`). The runs ran
  on the working tree just before that commit and record the previous commit, `596f682`
  (KNOWN_ISSUES KI-069); the two later changes do not touch scoring. Corpus `f0aabfe`.
- **Dataset version:** `knowrix-docs-golden` v1, stored through `POST /evaluation/datasets`:
  the three question sets merged (45 paraphrased + 25 keyword answerable, 30 unanswerable),
  content hash `243422e8…56d2`. Documents: 23 files, corpus fingerprint `fddc9d2112c5…`.
- **Question:** does the evaluation backend reproduce the earlier experiments through its
  API, and which of the earlier differences are larger than the noise of 70 questions?
- **Method:** six runs through `POST /evaluation/run` on the live server (real embedding model
  and reranker; the answering model was the stand-in, so the answer runs are `simulated`), then
  `GET /evaluation/compare` on three pairs (paired bootstrap, 5,000 draws, 95% interval).
- **Results, retrieval (70 answerable questions):**

| Retriever | Recall@5 | Recall@10 | Precision@5 | MRR | NDCG@10 | p50 / p95 ms | Run (100 questions) |
|---|---|---|---|---|---|---|---|
| dense | 0.605 | 0.800 | 0.174 | 0.571 | 0.585 | 23 / 30 | 5.3 s |
| sparse | 0.686 | 0.779 | 0.197 | 0.586 | 0.607 | 21 / 30 | 5.3 s |
| hybrid (RRF) | 0.721 | 0.888 | 0.209 | 0.629 | 0.657 | 32 / 40 | 5.3 s |
| hybrid + reranking | **0.786** | **0.888** | **0.229** | **0.667** | **0.689** | 481 / 647 | 52.8 s |

Reranked, per question set: keyword questions recall@5 0.92, MRR 0.74; paraphrased questions
0.71 and 0.63. The same figures as EXP-B-1 and EXP-C-1 (hybrid recall@10 0.89 against 0.80
dense; reranking MRR +0.04).

- **Results, comparisons:**

| Pair | Clear change (95% interval excludes 0) | No clear change |
|---|---|---|
| hybrid → reranking | recall@3 +0.098 (+0.012 to +0.188), precision@3 +0.048, NDCG@3 +0.071 | **MRR +0.039 (−0.022 to +0.102)**, recall@5 +0.064 (−0.014 to +0.148), NDCG@10; recall@10 identical (reranking reorders the same 10 candidates) |
| dense → sparse | recall@3 +0.119 (+0.009 to +0.233), precision@3 +0.057 | every metric at 1, 5 and 10 (e.g. recall@10 −0.021, −0.133 to +0.090) |
| abstention off → on | abstention accuracy +0.21 (+0.11 to +0.31) | context metrics identical (abstention does not change the context) |

With 13 metrics per pair, about one may cross the line by chance.

- **Results, answers (simulated; only the retrieval-based metrics are real):** abstention
  accuracy 0.91: 26 of 30 unanswerable questions withheld and 5 of 70 answerable ones (the
  3 of 67 of EXP-J-1 plus 2 of the 3 whose evidence retrieval misses), the same as EXP-J-1.
  Context recall 0.843 and context precision 0.652 (paraphrased 0.77 / 0.62, keyword 0.98 /
  0.71). Citation correctness 0.25 says nothing: the stand-in cites the first sentence of the
  first chunk.
- **Latency and cost:** retrieval runs 5 s (53 s reranked) for 100 questions; answer runs 42
  and 48 s; corpus upload and processing 46 s. Cost 0 (no paid model).
- **Observations:** reranking's MRR gain, the figure TD-082 quoted, is not distinguishable from
  noise on 70 questions; its gain in the top 3, which decides what fits in the answer's
  context, is. Dense and sparse search are not distinguishable at 5 or 10 results.
- **Conclusion:** the evaluation backend reproduces Experiments B, C and J exactly through its
  API. Reranking stays (TD-082): its clear effect is on the top 3 results. Future tuning needs
  more questions (KNOWN_ISSUES KI-070). The dataset, the six runs and their 600 per-question
  results are stored in the development database.

## EXP-L-1: Load test before and after caching

- **Date:** 2026-12-22 (run by Claude)
- **Phase:** Backend Phase 16
- **Git commit:** baseline on `35816ca` (Phase 15); after on the working tree committed as
  `809828f` (`backend/experiments/load_test.py`). Corpus `f0aabfe` (23 files).
- **Dataset version:** the 70 answerable questions of `knowrix-docs-retrieval` v1 and
  `knowrix-docs-keywords` v1.
- **Question:** what do searches and answers cost in latency, throughput, CPU and money, and
  what does caching change?
- **Method:** the server on the development laptop (12 cores; jobs inline, stand-in answer
  model, real embedding model and reranker, rate limits raised for the test), a throwaway
  account with the corpus. Each scenario sends the 70 questions twice ("cold", then "warm":
  the same questions again) with 1 and 4 clients at once; the after run empties the cache
  before every scenario and concurrency level. CPU time and memory of the server process from
  Windows. The baseline was run twice; the quieter second run is reported (the first was
  within about 15%). Cost per query prices the stand-in's token counts at Claude Opus 5.5's
  rates ($4 / $20 per million): an estimate until real answers exist.
- **Results (client latency p50 / p95 in ms, throughput in requests per second):**

| Scenario, clients | Before (cold = warm) | After, cold | After, warm (cached) | Throughput before → after warm |
|---|---|---|---|---|
| reranked search, 1 | 466 / 529 | 469 / 550 | **19 / 22** | 2.2 → 50.8 |
| reranked search, 4 | 1,575 / 1,945 | 1,612 / 1,893 | **37 / 50** | 2.5 → 105.8 |
| answer (stand-in model), 1 | 486 / 560 | 506 / 581 | **62 / 73** | 2.0 → 15.0 |
| answer (stand-in model), 4 | 1,618 / 1,964 | 1,691 / 2,021 | **123 / 150** | 2.5 → 30.9 |
| hybrid search, 1 | 49 / 58 | 55 / 64 | 19 / 21 | 20 → 52 |
| hybrid search, 4 | 142 / 222 | 146 / 241 | 31 / 37 | 27 → 125 |
| dense search, 1 | 32 / 35 | 42 / 47 | 18 / 20 | 29 → 54 |
| sparse search, 1 | 32 / 37 | 37 / 50 | 19 / 22 | 31 → 52 |
| document list, 1 / 4 | 18 / 31 | 18 / 32 | (not cached) | 55 / 127 → 57 / 119 |

Error rate: 0 in every run of the second baseline and the after run (the first baseline had 2
connection errors out of 140 in one run, not repeated).

| Resource (server process) | Before | After |
|---|---|---|
| CPU for 140 reranked searches (one client) | 413 s | 211 s (70 cold, 70 cached) |
| CPU per reranked search, uncached | about 3 s (all cores) | the same |
| Memory (working set) | 0.85–1.34 GB | 1.37–1.86 GB (highest during 4 concurrent rerankings) |
| Estimated cost per answer | $0.0075 (1,591 input, 55 output tokens) | $0.0075 cold, **$0 cached** |

- **Observations:** the reranker's CPU sets the limit: about 2.2–2.5 reranked searches or
  answers per second, whatever the concurrency, so four clients wait about four times longer.
  A cached search answers in about 4 ms inside the server (19 ms at the client, the rest is
  HTTP and authentication). A cache miss costs 5–10 ms more on the fast searches (dense,
  sparse, hybrid): a Redis round trip takes about 1.1 ms through Docker Desktop's network, and
  a miss makes up to four of them plus the documents' fingerprint query (about 1 ms); it is not
  measurable next to reranking. The database queries behind a search take 2–7 ms
  (`experiments/query_plans.py`, 24 documents, about 900 chunks): the planner rightly scans the
  small tables, and HNSW is not used at this size (KI-040). No index was added. Sixteen
  logins at once took 1.6 s while a health check still answered in 7.8 ms at the median
  (3.1 ms idle): password hashing no longer holds up other requests (not measured before the
  change).
- **Conclusion:** cache reranked search results and answers (TD-087): repeated questions are
  25× faster and answers repeated within an hour cost nothing. Uncached work is unchanged.
  Throughput for new questions needs a faster reranker or CPU (KI-054, Phase 20).

## EXP-L-2: The final benchmark on the production stack

- **Date:** 2026-12-23 (run by Claude)
- **Phase:** final benchmarking (ROADMAP Phase 20)
- **Git commit:** `08c8d1c` (main after Frontend Phase 6); corpus `f0aabfe` (23 files).
- **Question:** how fast and how stable is the finished system, deployed as it would be, with
  every request passing through the web server?
- **Method:** `experiments/load_test.py --base-url http://localhost:8080/api/v1 --scenarios dense
  sparse hybrid retrieve --questions 40`, against `docker-compose.prod.yml` on the development
  laptop (12 CPU threads, Docker Desktop), rate limits raised for the run only (a temporary,
  ignored settings file, deleted afterwards). Run 1: concurrency 1 then 4; its "4 users cold"
  rows were served from the cache filled by the single-user pass, so run 2 measured 4 users
  cold again after clearing Redis. Container CPU and memory sampled with `docker stats` every
  3 to 4 seconds.
- **Results (p50 / p95, throughput; errors 0 in every row):**

| Method | 1 user, cold | 1 user, repeated | 4 users, cold | 4 users, repeated |
|---|---|---|---|---|
| By meaning (dense) | 32 / 36 ms, 20 req/s | 12 / 14 ms, 81 req/s | 64 / 327 ms, 50 req/s | 34 / 58 ms, 106 req/s |
| Exact words (sparse) | 25 / 32 ms, 38 req/s | 13 / 15 ms, 77 req/s | 55 / 184 ms, 57 req/s | 31 / 37 ms, 129 req/s |
| Meaning and words (hybrid) | 31 / 38 ms, 30 req/s | 14 / 16 ms, 72 req/s | 93 / 120 ms, 41 req/s | 29 / 34 ms, 138 req/s |
| Best match (hybrid + reranking) | 328 / 404 ms, 3.0 req/s | 17 / 22 ms, 57 req/s | 1,195 / 1,480 ms, 3.4 req/s | 32 / 37 ms, 122 req/s |

- **Resources (peak):** API 840 MiB and 873% CPU (the reranker), worker 610 MiB and 800% CPU
  (reading and embedding the uploads), PostgreSQL 89 MiB, Redis 10 MiB, web 17 MiB.
- **Conclusion:** the deployed system matches the development measurements (EXP-L-1, EXP-K-1)
  with nginx in front: the fast methods scale with users, reranking saturates the CPU at about
  3 new questions a second (KI-054), and the cache serves repeats in 12 to 48 ms. No errors,
  no timeouts.
