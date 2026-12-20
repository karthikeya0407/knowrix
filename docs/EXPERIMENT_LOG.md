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
| A | Dense vs sparse retrieval | Not run |
| B | Dense-only vs hybrid retrieval | Not run |
| C | Hybrid vs hybrid + reranking | Not run |
| D | Chunking strategies | Part 1 run (chunk shape, EXP-D-1); part 2 (search quality) in Phase 8 |
| E | Embedding models | Part 1 run (speed, size, input limits, EXP-E-1); part 2 (search quality) in Phase 8 |
| F | Top-K values | Not run |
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
