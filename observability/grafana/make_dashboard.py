"""Builds dashboards/knowrix-overview.json (Phase 17). Run after changing a panel:

    python observability/grafana/make_dashboard.py

Metric names are as Prometheus stores the OpenTelemetry metrics pushed over OTLP (dots become
underscores; units and `_total` are added).
"""

import json
from pathlib import Path

DS = {"type": "prometheus", "uid": "prometheus"}
HTTP = "http_server_request_duration_seconds"
STEP = "knowrix_step_duration_seconds"
panels: list[dict] = []
y = 0


def row(title: str) -> None:
    global y
    panels.append(
        {
            "type": "row",
            "title": title,
            "collapsed": False,
            "gridPos": {"h": 1, "w": 24, "x": 0, "y": y},
            "id": len(panels) + 1,
            "panels": [],
        }
    )
    y += 1


def panel(
    title: str,
    targets: list[tuple[str, str]],
    *,
    kind: str = "timeseries",
    unit: str = "short",
    width: int = 12,
    height: int = 8,
    x: int = 0,
    description: str = "",
    thresholds: list | None = None,
) -> None:
    item = {
        "type": kind,
        "title": title,
        "description": description,
        "datasource": DS,
        "gridPos": {"h": height, "w": width, "x": x, "y": y},
        "id": len(panels) + 1,
        "targets": [
            {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": chr(65 + i)}
            for i, (expr, legend) in enumerate(targets)
        ],
        "fieldConfig": {"defaults": {"unit": unit}, "overrides": []},
        "options": {},
    }
    if kind == "stat":
        item["options"] = {"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "value"}
        if thresholds:
            item["fieldConfig"]["defaults"]["thresholds"] = {
                "mode": "absolute",
                "steps": thresholds,
            }
    else:
        item["fieldConfig"]["defaults"]["custom"] = {"lineWidth": 1, "fillOpacity": 10}
        item["options"] = {"legend": {"displayMode": "list", "placement": "bottom"}}
    panels.append(item)


def next_row(height: int = 8) -> None:
    global y
    y += height


GREEN_RED = [{"color": "green", "value": None}, {"color": "red", "value": 1}]

row("Overview")
stats = [
    ("Requests per second", f"sum(rate({HTTP}_count[5m]))", "reqps", None),
    (
        "Server errors",
        f'(sum(rate({HTTP}_count{{http_response_status_code=~"5.."}}[5m])) or vector(0)) '
        f"/ clamp_min(sum(rate({HTTP}_count[5m])), 1e-9)",
        "percentunit",
        [{"color": "green", "value": None}, {"color": "red", "value": 0.05}],
    ),
    (
        "p95 latency",
        f"histogram_quantile(0.95, sum by (le) (rate({HTTP}_bucket[5m])))",
        "s",
        None,
    ),
    ("Answers (1 h)", "sum(increase(knowrix_answers_total[1h]))", "short", None),
    ("Model cost (24 h)", "sum(increase(knowrix_llm_cost_usd_total[24h]))", "currencyUSD", None),
    ("Dead letters", "max(knowrix_jobs_dead_letters)", "short", GREEN_RED),
]
for i, (title, expr, unit, thresholds) in enumerate(stats):
    panel(
        title,
        [(expr, "")],
        kind="stat",
        unit=unit,
        width=4,
        height=4,
        x=4 * i,
        thresholds=thresholds,
    )
next_row(4)

row("Requests")
panel(
    "Requests per second by route",
    [
        (
            f"sum by (http_route, http_request_method) (rate({HTTP}_count[5m]))",
            "{{http_request_method}} {{http_route}}",
        )
    ],
    unit="reqps",
)
panel(
    "Latency by route (p50 dashed, p95)",
    [
        (
            f"histogram_quantile(0.95, sum by (le, http_route) (rate({HTTP}_bucket[5m])))",
            "p95 {{http_route}}",
        ),
        (
            f"histogram_quantile(0.5, sum by (le, http_route) (rate({HTTP}_bucket[5m])))",
            "p50 {{http_route}}",
        ),
    ],
    unit="s",
    x=12,
)
next_row()
panel(
    "Errors by code",
    [
        (
            "sum by (code, http_response_status_code) (rate(knowrix_errors_total[5m]))",
            "{{http_response_status_code}} {{code}}",
        )
    ],
    unit="reqps",
)
panel(
    "Rate-limit refusals by group",
    [("sum by (group) (rate(knowrix_rate_limit_rejections_total[5m]))", "{{group}}")],
    unit="reqps",
    x=12,
)
next_row()

row("Pipeline steps")
panel(
    "Step duration p95",
    [(f"histogram_quantile(0.95, sum by (le, step) (rate({STEP}_bucket[5m])))", "{{step}}")],
    unit="s",
    description="embedding, dense, sparse, hybrid, fusion, rerank, context; jobs: "
    "job.ingestion, job.embedding, embedding.documents, job.evaluation",
)
panel(
    "Step duration p50",
    [(f"histogram_quantile(0.5, sum by (le, step) (rate({STEP}_bucket[5m])))", "{{step}}")],
    unit="s",
    x=12,
)
next_row()
panel(
    "Cache hit ratio by kind",
    [
        (
            'sum by (kind) (rate(knowrix_cache_requests_total{result="hit"}[5m])) '
            "/ clamp_min(sum by (kind) (rate(knowrix_cache_requests_total[5m])), 1e-9)",
            "{{kind}}",
        )
    ],
    unit="percentunit",
)
panel(
    "Database connections in use",
    [("sum by (state) (db_client_connection_count)", "{{state}}")],
    x=12,
)
next_row()

row("Answers and model")
panel(
    "Answers by outcome",
    [
        (
            "sum by (status, abstention, cached) (rate(knowrix_answers_total[5m]))",
            "{{status}} {{abstention}} cached={{cached}}",
        )
    ],
    unit="reqps",
)
panel(
    "Model call duration p95",
    [
        (
            "histogram_quantile(0.95, sum by (le, gen_ai_request_model) "
            "(rate(gen_ai_client_operation_duration_seconds_bucket[5m])))",
            "{{gen_ai_request_model}}",
        )
    ],
    unit="s",
    x=12,
)
next_row()
panel(
    "Tokens per minute",
    [
        (
            "sum by (gen_ai_token_type) (rate(gen_ai_client_token_usage_sum[5m])) * 60",
            "{{gen_ai_token_type}}",
        )
    ],
)
panel(
    "Model cost per hour (US dollars)",
    [
        (
            "sum by (gen_ai_request_model) (rate(knowrix_llm_cost_usd_total[5m])) * 3600",
            "{{gen_ai_request_model}}",
        )
    ],
    unit="currencyUSD",
    x=12,
)
next_row()

row("Jobs and health")
panel(
    "Jobs by kind and outcome",
    [("sum by (kind, outcome) (rate(knowrix_jobs_total[5m])) * 60", "{{kind}} {{outcome}}")],
    unit="short",
    description="per minute",
)
panel(
    "Queue lengths and waiting jobs",
    [
        ("sum by (queue) (knowrix_queue_length)", "queue {{queue}}"),
        ("max(knowrix_jobs_waiting)", "jobs waiting (database)"),
    ],
    x=12,
)
next_row()
panel(
    "Dependencies up (1 = healthy)",
    [("min by (dependency) (knowrix_dependency_up)", "{{dependency}}")],
    width=12,
)
panel("Workers reporting", [("count(knowrix_worker_up)", "workers")], x=12)
next_row()

dashboard = {
    "uid": "knowrix-overview",
    "title": "Knowrix overview",
    "description": "Requests, pipeline steps, answers, tokens, cost, cache, jobs and health "
    "(Phase 17). Traces: Jaeger at http://127.0.0.1:16686 (search by the X-Trace-ID of a "
    "response).",
    "tags": ["knowrix"],
    "timezone": "browser",
    "schemaVersion": 41,
    "version": 1,
    "refresh": "30s",
    "time": {"from": "now-1h", "to": "now"},
    "editable": False,
    "links": [
        {
            "title": "Traces (Jaeger)",
            "type": "link",
            "url": "http://127.0.0.1:16686",
            "targetBlank": True,
        },
        {
            "title": "Alerts (Prometheus)",
            "type": "link",
            "url": "http://127.0.0.1:9090/alerts",
            "targetBlank": True,
        },
    ],
    "panels": panels,
}
target = Path(__file__).with_name("dashboards") / "knowrix-overview.json"
target.write_text(json.dumps(dashboard, indent=2) + "\n", encoding="utf-8", newline="\n")
print(f"wrote {target} with {len(panels)} panels")
