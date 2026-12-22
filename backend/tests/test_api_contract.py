"""The API contract (Phase 19): the OpenAPI schema must match the committed snapshot, so a
change to any endpoint, field, type or status code is a visible, deliberate change.

After an intended change, update the snapshot and commit it with the change:
    uv run python -m tests.test_api_contract
"""

import json
import sys
from pathlib import Path

from app.core.config import Settings
from app.main import create_app
from tests.fakes import FakeDatabase

SNAPSHOT = Path(__file__).with_name("contract") / "openapi.json"


def current_schema() -> dict:
    settings = Settings(
        _env_file=None,
        environment="test",
        jwt_secret_key="contract-test-secret-key-0123456789",
        embedding_provider="hashing",
        rerank_provider="word-overlap",
        llm_provider="fake",
        task_backend="inline",
        cache_backend="none",
    )
    return create_app(settings, database=FakeDatabase()).openapi()


def _render(schema: dict) -> str:
    return json.dumps(schema, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _breaking(old: dict, new: dict) -> list[str]:
    """What a client written against `old` would notice: removed paths or methods, and removed
    or newly required request fields."""
    problems = []
    for path, operations in old["paths"].items():
        for method in operations:
            if method not in new["paths"].get(path, {}):
                problems.append(f"removed: {method.upper()} {path}")
    old_schemas = old.get("components", {}).get("schemas", {})
    new_schemas = new.get("components", {}).get("schemas", {})
    for name, schema in old_schemas.items():
        if name not in new_schemas:
            continue
        old_fields = set(schema.get("properties", {}))
        new_fields = set(new_schemas[name].get("properties", {}))
        for field in sorted(old_fields - new_fields):
            problems.append(f"removed field: {name}.{field}")
        newly_required = set(new_schemas[name].get("required", [])) - set(
            schema.get("required", [])
        )
        for field in sorted(newly_required & old_fields):
            problems.append(f"now required: {name}.{field}")
    return problems


def test_the_api_matches_its_committed_contract() -> None:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    schema = json.loads(_render(current_schema()))
    breaking = _breaking(snapshot, schema)
    assert not breaking, "breaking API changes (need /api/v2, rule 10): " + "; ".join(breaking)
    assert schema == snapshot, (
        "The API changed. If intended, run `uv run python -m tests.test_api_contract` and "
        "commit tests/contract/openapi.json with the change."
    )


def test_every_route_documents_its_errors_and_needs_a_login_unless_public() -> None:
    schema = current_schema()
    public = {
        "/api/v1/health",
        "/api/v1/health/ready",
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
    }
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            assert operation.get("responses"), (method, path)
            assert path.startswith("/api/v1/"), path
            if path not in public:
                assert operation.get("security"), f"{method.upper()} {path} has no login"


if __name__ == "__main__":
    SNAPSHOT.parent.mkdir(exist_ok=True)
    SNAPSHOT.write_text(_render(current_schema()), encoding="utf-8", newline="\n")
    print(f"wrote {SNAPSHOT}", file=sys.stderr)
