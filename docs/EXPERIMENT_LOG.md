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
| B | Dense-only vs hybrid retrieval | Not run |
| C | Hybrid vs hybrid + reranking | Not run |
| D | Chunking strategies | Run: chunk shape (EXP-D-1), search quality (EXP-D-2) |
| E | Embedding models | Run: speed, size, limits (EXP-E-1); search quality and query prefixes (EXP-E-2) |
| F | Top-K values | Partly: recall and context size at K = 1, 3, 5, 10 for dense search (EXP-E-2, EXP-D-2); the final K with token budgets and answers in Phases 12–13 |
| G | RRF parameters | Not run |
| H | Reranking candidate sizes | Not run |
| I | Context token budgets | Not run |
| J | Abstention enabled vs disabled | Not run |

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
  headings in Phase 14.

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
