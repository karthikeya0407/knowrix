"""The schema, repositories and transactions, checked against the real PostgreSQL."""

import asyncio

import pytest
from alembic import command
from alembic.config import Config
from fastapi import BackgroundTasks, Request
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ConflictError
from app.db.session import SessionDep
from app.main import create_app
from app.models import Document, Role, User
from app.repositories.users import RoleRepository, UserRepository

pytestmark = pytest.mark.integration


async def _user_role(session: AsyncSession) -> Role:
    """The "user" role, created by the migrations."""
    role = await RoleRepository(session).get_by_name("user")
    assert role is not None
    return role


async def _make_user(session: AsyncSession, email: str = "ada@example.com") -> User:
    role = await _user_role(session)
    return await UserRepository(session).add(
        User(email=email, password_hash="not-a-real-hash", role_id=role.id)
    )


def test_migrations_match_the_models(
    migrated_database: None,
    test_settings: Settings,
    alembic_test_config: Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fails if a model was changed without writing a new migration."""
    monkeypatch.setenv("KNOWRIX_DATABASE_NAME", test_settings.database_name)
    command.check(alembic_test_config)


@pytest.mark.anyio
async def test_user_is_saved_with_database_defaults(session: AsyncSession) -> None:
    user = await _make_user(session)
    await session.refresh(user)

    assert user.id.version == 7
    assert user.is_active is True
    assert user.created_at is not None


@pytest.mark.anyio
async def test_user_lookup_by_email_ignores_case(session: AsyncSession) -> None:
    user = await _make_user(session)

    found = await UserRepository(session).get_by_email("ADA@Example.com")

    assert found is not None
    assert found.id == user.id


@pytest.mark.anyio
async def test_duplicate_email_raises_conflict(session: AsyncSession) -> None:
    user = await _make_user(session)

    with pytest.raises(ConflictError, match="already exists"):
        await UserRepository(session).add(
            User(email="ada@example.com", password_hash="x", role_id=user.role_id)
        )


@pytest.mark.anyio
async def test_uppercase_email_is_rejected_by_the_database(session: AsyncSession) -> None:
    role = await _user_role(session)

    with pytest.raises(ConflictError, match="database rule"):
        await UserRepository(session).add(
            User(email="Ada@Example.com", password_hash="x", role_id=role.id)
        )


@pytest.mark.anyio
async def test_migrations_create_the_default_roles(session: AsyncSession) -> None:
    roles = RoleRepository(session)

    assert await roles.get_by_name("user") is not None
    assert await roles.get_by_name("administrator") is not None


@pytest.mark.anyio
async def test_role_in_use_cannot_be_deleted(session: AsyncSession) -> None:
    user = await _make_user(session)
    role = await RoleRepository(session).get(user.role_id)
    assert role is not None

    with pytest.raises(ConflictError, match="still in use"):
        await RoleRepository(session).delete(role)


@pytest.mark.anyio
async def test_deleting_a_user_deletes_their_documents(session: AsyncSession) -> None:
    user = await _make_user(session)
    session.add(
        Document(
            owner_id=user.id,
            title="Handbook",
            original_filename="handbook.pdf",
            content_type="application/pdf",
        )
    )
    await session.flush()

    await UserRepository(session).delete(user)

    # Only this user's documents: other tests may have left documents of their own.
    remaining = await session.scalar(
        select(func.count()).select_from(Document).where(Document.owner_id == user.id)
    )
    assert remaining == 0


def test_failed_request_rolls_back_its_changes(
    migrated_database: None, test_settings: Settings
) -> None:
    """A request that fails after writing must leave nothing behind in the database."""
    app = create_app(test_settings)

    async def create_role_then_fail(name: str, session: SessionDep) -> None:
        await RoleRepository(session).add(Role(name=name))
        raise RuntimeError("something went wrong after the insert")

    async def create_role(name: str, session: SessionDep) -> None:
        await RoleRepository(session).add(Role(name=name))
        await session.commit()

    async def count_roles(name: str, session: SessionDep) -> int:
        return await session.scalar(select(func.count()).where(Role.name == name)) or 0

    app.add_api_route("/roles/{name}/fail", create_role_then_fail, methods=["POST"])
    app.add_api_route("/roles/{name}", create_role, methods=["POST"])
    app.add_api_route("/roles/{name}/count", count_roles)

    with TestClient(
        app,
        raise_server_exceptions=False,
        backend_options={"loop_factory": asyncio.SelectorEventLoop},
    ) as client:
        assert client.post("/roles/rolled-back/fail").status_code == 500
        assert client.get("/roles/rolled-back/count").json() == 0

        assert client.post("/roles/committed").status_code == 200
        assert client.get("/roles/committed/count").json() == 1


def test_a_request_returns_its_connection_before_background_work_starts(
    migrated_database: None, test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Background work (document processing) runs after the response, with sessions of its
    own. The request's connection must be back in the pool by then: otherwise every upload
    keeps one connection for the whole processing run, and a burst of uploads exhausts the
    pool until requests fail with a timeout (found in the Phase 8 service evaluation)."""
    # The health monitor (Phase 17) queries the database at startup and could hold a
    # connection at the moment this test counts them; it is not what this test is about.
    import contextlib

    import app.main as main_module

    @contextlib.asynccontextmanager
    async def no_monitor(_app):
        yield

    monkeypatch.setattr(main_module, "health_monitor", no_monitor)
    app = create_app(test_settings)
    seen: list[int] = []

    async def query_then_work(
        request: Request, session: SessionDep, background_tasks: BackgroundTasks
    ) -> int:
        result = await session.scalar(select(func.count()).select_from(Role))
        # Reading after a commit starts a new transaction, as building a response does.
        await session.commit()
        await session.scalar(select(func.count()).select_from(Role))
        engine = request.app.state.database.engine
        background_tasks.add_task(lambda: seen.append(engine.pool.checkedout()))
        return result or 0

    app.add_api_route("/work", query_then_work, methods=["POST"])
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as client:
        assert client.post("/work").status_code == 200
    assert seen == [0]
