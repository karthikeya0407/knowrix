# Backend Phase 17 Report: Observability and Monitoring

- **Date:** 2026-12-22
- **Status:** Complete
- **Commits:** `e859b21` (code), documentation commit to follow

## Objective

End-to-end backend observability (master instruction): OpenTelemetry instrumentation with one
trace per user request, capturing request and trace IDs, document processing, embedding, dense
and sparse retrieval, fusion, reranking and model durations, total latency, token usage, errors
and model metadata, with the GenAI semantic conventions; structured logs, Prometheus metrics,
Grafana dashboards, health and error monitoring; no secrets or private content.

## Delivered

| Requirement | Evidence |
|---|---|
| One trace per request | FastAPI instrumentation; `X-Trace-ID` on every response |
| Request ID and trace ID | `knowrix.request_id` on the server span; both in every log line |
| Document processing duration | `job.ingestion`, `job.embedding` spans in the upload's trace (API → worker) and `knowrix.step.duration` |
| Embedding, dense, sparse, fusion, reranking durations | `embeddings <model>`, `retrieval.dense`, `retrieval.sparse`, `retrieval.fusion`, `retrieval.rerank` spans and step metrics |
| LLM generation duration, tokens, model metadata | `chat <model>` client span (GenAI conventions), `gen_ai.client.operation.duration`, `gen_ai.client.token.usage` |
| Total request latency | the server span; `http.server.request.duration` per route |
| Errors | spans marked failed with `error.type`; `knowrix.errors` by code; alert on the 5xx ratio |
| Structured logs | JSON with request, trace and span IDs |
| Prometheus metrics | `GET /metrics` and OTLP push; 17 metric families |
| Grafana dashboards | a provisioned 27-panel dashboard (requests, steps, answers, tokens, cost, cache, jobs, health) |
| Health monitoring | dependency, waiting-job and dead-letter gauges; worker and queue gauges; alerts for silent services |
| Error monitoring | error counts, trace IDs in error responses and logs, 8 alert rules |
| No secrets or private content | tested: no question, passage or answer in any span or metric |
| Tests | 9 new (4 unit, 5 end-to-end); 452 in total |

## Verification (2026-12-22)

| Check | Result |
|---|---|
| Full test suite | **452 passed**, 0 failed, 0 skipped (160 against PostgreSQL) |
| Trace across processes | an upload trace with 103 spans from the API and the worker |
| Prometheus | 17 metric families received; 8 alert rules loaded and healthy |
| Grafana | data source healthy; dashboard provisioned; panels return data; login required |
| Overhead | exporting: 2–7 ms per fast search; within noise for reranked search and answers |

## Problems met and how they were solved

- **A library warning broke every test file** (FastAPI and OpenTelemetry 1.46); that one
  warning is ignored by its text (KI-083).
- **The model span could stay open** when the caller stopped at the result; it now ends when the
  result arrives (found by a test).
- **The API cannot be scraped** from a container (it listens on 127.0.0.1); metrics are pushed
  over OTLP to Prometheus instead.
- **Grafana's Jaeger data source no longer works with Jaeger 2.23**; traces are read in Jaeger's
  interface (KI-079).
- **Older HTTP metric names** appeared until the stable conventions were switched on.

## Incomplete or deferred work

| Item | Status |
|---|---|
| Traces inside Grafana | needs Tempo or a newer data source (KI-079) |
| Durable traces, log shipping, alert notifications | with hosting, Phase 20 (KI-080) |
| Real model tokens and cost in the dashboard | waiting for the API key (KI-057) |

## Next

Phase 18 (Security and Reliability Testing).
