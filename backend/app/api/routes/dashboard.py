from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import current_user
from app.core.database import get_db
from app.models import ITRDraft, ITRFormRecommendation, ITRRecommendationStatus, ITRSchemaMappedDraft, ReconciliationRun, User
from sqlalchemy import select
from app.repositories import DocumentRepository, TaxProfileRepository
from app.schemas import ReadinessOut
from app.services.readiness import ReadinessService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/readiness", response_model=ReadinessOut)
def readiness(user: User = Depends(current_user), db: Session = Depends(get_db)):
    run=db.scalar(select(ReconciliationRun).where(ReconciliationRun.user_id==user.id).order_by(ReconciliationRun.created_at.desc()))
    value=ReadinessService().calculate(TaxProfileRepository(db).for_user(user.id), DocumentRepository(db).for_user(user.id),run)
    recommendation=db.scalar(select(ITRFormRecommendation).where(ITRFormRecommendation.user_id==user.id).order_by(ITRFormRecommendation.created_at.desc()))
    draft=db.scalar(select(ITRDraft).where(ITRDraft.user_id==user.id).order_by(ITRDraft.created_at.desc()))
    schema_draft=db.scalar(select(ITRSchemaMappedDraft).where(ITRSchemaMappedDraft.user_id==user.id).order_by(ITRSchemaMappedDraft.created_at.desc()))
    filing_status="not_ready"
    if recommendation:filing_status="ready_for_draft" if recommendation.status==ITRRecommendationStatus.RECOMMENDED and not recommendation.is_stale else "needs_review"
    if draft and not draft.is_stale:filing_status="export_ready" if draft.validation_status=="passed" else "draft_ready"
    return value.model_copy(update={"filing_status":filing_status,"form_eligibility":{"recommended_form":recommendation.recommended_form.value if recommendation and recommendation.recommended_form else None,"status":recommendation.status.value,"is_stale":recommendation.is_stale} if recommendation else None,"draft_status":{"id":draft.id,"status":draft.status.value,"validation_status":draft.validation_status,"is_stale":draft.is_stale} if draft else None,"pre_filing_status":{"id":schema_draft.id,"schema_version":schema_draft.schema_version,"mapping_status":schema_draft.status,"schema_validation_status":schema_draft.validation_status,"cross_field_status":schema_draft.cross_field_status,"import_compatibility":schema_draft.import_compatibility,"is_stale":schema_draft.is_stale} if schema_draft else None,"blocking_items":recommendation.blocking_reasons_json if recommendation else []})
