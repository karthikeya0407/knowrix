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
| D | Chunking strategies | Not run |
| E | Embedding models | Not run |
| F | Top-K values | Not run |
| G | RRF parameters | Not run |
| H | Reranking candidate sizes | Not run |
| I | Context token budgets | Not run |
| J | Abstention enabled vs disabled | Not run |

## Results

No experiments run yet.
