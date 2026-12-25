from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models import Recommendation
from app.schemas.billing import DatasetScopeLiteral
from app.schemas.recommendation import (
    EvidenceLevelLiteral,
    OptimizeAnalyzeRequest,
    OptimizeAnalyzeResponse,
    RecommendationResponse,
    RecommendationUpdateRequest,
    RecStatusLiteral,
    SavingsSummaryResponse,
)
from app.services.recommendation_service import (
    _to_dto,
    analyze_recommendations,
    get_savings_summary,
    list_recommendations,
    update_recommendation_status,
)

router = APIRouter(tags=["Optimization Engine & Savings"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/recommendations", response_model=list[RecommendationResponse])
def get_recommendations(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    evidence_level: EvidenceLevelLiteral | None = Query(default=None),
    status: RecStatusLiteral | None = Query(default=None),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[RecommendationResponse]:
    return list_recommendations(
        db, ctx.org.id, dataset_scope, evidence_level=evidence_level, status=status
    )


@router.get("/recommendations/{rec_id}", response_model=RecommendationResponse)
def get_recommendation(
    rec_id: UUID,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> RecommendationResponse:
    row = db.scalar(
        select(Recommendation).where(
            Recommendation.id == rec_id, Recommendation.org_id == ctx.org.id
        )
    )
    if row is None:
        raise NotFoundError("Recommendation not found.")
    return _to_dto(row)


@router.post("/recommendations/analyze", response_model=OptimizeAnalyzeResponse, status_code=201)
def run_analyze(
    payload: OptimizeAnalyzeRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> OptimizeAnalyzeResponse:
    return analyze_recommendations(
        db,
        org_id=ctx.org.id,
        user_id=ctx.user.id,
        dataset_scope=payload.dataset_scope,
        ip_address=_client_ip(request),
    )


@router.patch("/recommendations/{rec_id}", response_model=RecommendationResponse)
def patch_recommendation(
    rec_id: UUID,
    payload: RecommendationUpdateRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> RecommendationResponse:
    return update_recommendation_status(
        db,
        org_id=ctx.org.id,
        user_id=ctx.user.id,
        rec_id=rec_id,
        payload=payload,
        ip_address=_client_ip(request),
    )


@router.get("/savings/summary", response_model=SavingsSummaryResponse)
def savings_summary(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> SavingsSummaryResponse:
    return get_savings_summary(db, ctx.org.id, dataset_scope)
