"""Evaluation endpoints (Phase 14, administrators only): golden datasets, evaluation runs,
their per-question results, and comparisons between runs.

Runs measure the administrator's own documents. Upload the corpus with the evaluation account
first; a run checks that every evidence quote is found in it before it starts.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status

from app.api.dependencies import (
    EmbedderDep,
    LLMProviderDep,
    RerankerDep,
    SessionFactoryDep,
    SettingsDep,
    get_judge,
    require_role,
)
from app.db.session import SessionDep
from app.evaluation.judge import Judge
from app.models import User
from app.schemas.evaluation import (
    ComparisonResponse,
    DatasetCreateRequest,
    DatasetDetailResponse,
    DatasetListResponse,
    DatasetResponse,
    ResultListResponse,
    RunCreateRequest,
    RunDetailResponse,
    RunListResponse,
)
from app.services.documents import ADMIN_ROLE
from app.services.evaluation import EvaluationRunner, EvaluationService

router = APIRouter(prefix="/evaluation", tags=["evaluation"])

Administrator = Annotated[User, Depends(require_role(ADMIN_ROLE))]
JudgeDep = Annotated[Judge, Depends(get_judge)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.post(
    "/datasets",
    response_model=DatasetResponse,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "The same questions are already stored as this version."}},
)
async def create_dataset(
    body: DatasetCreateRequest,
    response: Response,
    user: Administrator,
    session: SessionDep,
    settings: SettingsDep,
) -> DatasetResponse:
    """Store a golden dataset as the next version of its name. Versions never change; sending
    the same questions again returns the existing version (200)."""
    dataset, created = await EvaluationService(session, settings, user).create_dataset(body)
    if not created:
        response.status_code = status.HTTP_200_OK
    return dataset


@router.get("/datasets", response_model=DatasetListResponse)
async def list_datasets(
    user: Administrator,
    session: SessionDep,
    settings: SettingsDep,
    limit: Limit = 20,
    offset: Offset = 0,
) -> DatasetListResponse:
    return await EvaluationService(session, settings, user).list_datasets(limit, offset)


@router.get("/datasets/{dataset_id}", response_model=DatasetDetailResponse)
async def get_dataset(
    dataset_id: uuid.UUID, user: Administrator, session: SessionDep, settings: SettingsDep
) -> DatasetDetailResponse:
    return await EvaluationService(session, settings, user).get_dataset(dataset_id)


@router.post("/run", response_model=RunDetailResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_run(
    body: RunCreateRequest,
    background_tasks: BackgroundTasks,
    user: Administrator,
    session: SessionDep,
    settings: SettingsDep,
    embedder: EmbedderDep,
    reranker: RerankerDep,
    session_factory: SessionFactoryDep,
    provider: LLMProviderDep,
    judge: JudgeDep,
) -> RunDetailResponse:
    """Measure the pipeline on a dataset, in the background (one run at a time). Follow it at
    /evaluation/runs/{id}."""
    run = await EvaluationService(session, settings, user).start_run(body)
    runner = EvaluationRunner(
        session_factory,
        settings,
        embedder=embedder,
        reranker=reranker,
        provider=provider,
        judge=judge,
    )
    background_tasks.add_task(runner.run, run.id)
    return run


@router.get("/runs", response_model=RunListResponse)
async def list_runs(
    user: Administrator,
    session: SessionDep,
    settings: SettingsDep,
    dataset_id: uuid.UUID | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> RunListResponse:
    """Runs, newest first (optionally of one dataset), with their summary metrics."""
    return await EvaluationService(session, settings, user).list_runs(dataset_id, limit, offset)


@router.get("/runs/{run_id}", response_model=RunDetailResponse)
async def get_run(
    run_id: uuid.UUID, user: Administrator, session: SessionDep, settings: SettingsDep
) -> RunDetailResponse:
    """A run's status, progress, metrics, settings and the documents it measured."""
    return await EvaluationService(session, settings, user).get_run(run_id)


@router.get("/runs/{run_id}/results", response_model=ResultListResponse)
async def list_results(
    run_id: uuid.UUID,
    user: Administrator,
    session: SessionDep,
    settings: SettingsDep,
    limit: Limit = 50,
    offset: Offset = 0,
) -> ResultListResponse:
    """Each question's metrics and what was found, answered and cited, in dataset order."""
    return await EvaluationService(session, settings, user).list_results(run_id, limit, offset)


@router.get("/compare", response_model=ComparisonResponse)
async def compare_runs(
    baseline: uuid.UUID,
    candidate: uuid.UUID,
    user: Administrator,
    session: SessionDep,
    settings: SettingsDep,
) -> ComparisonResponse:
    """Question-by-question comparison of two finished runs on the same questions: each
    metric's difference with a 95% confidence interval, and a verdict."""
    return await EvaluationService(session, settings, user).compare_runs(baseline, candidate)
