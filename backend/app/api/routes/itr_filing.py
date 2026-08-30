from fastapi import APIRouter,Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.api.dependencies.auth import current_user
from app.core.database import get_db
from app.models import User
from app.services.itr_drafts import ITRDraftService
from app.services.itr_filing import ITRFilingSummaryService,ITRFormRecommendationService

router=APIRouter(tags=["ITR filing draft"])

@router.get("/itr/recommendation",response_model=None)
def recommendation(user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRFormRecommendationService(db);return service.response(service.evaluate(user.id))

@router.post("/itr/recommendation/evaluate",response_model=None)
def evaluate_recommendation(user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRFormRecommendationService(db);return service.response(service.evaluate(user.id))

@router.get("/itr/filing-summary",response_model=None)
def filing_summary(user:User=Depends(current_user),db:Session=Depends(get_db)):return ITRFilingSummaryService(db).build(user.id)

@router.post("/itr-drafts/generate",response_model=None)
def generate(user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRDraftService(db);return service.response(service.generate(user.id))

@router.get("/itr-drafts",response_model=None)
def list_drafts(user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRDraftService(db);return [service.response(x,include_payload=False) for x in service.list(user.id)]

@router.get("/itr-drafts/{draft_id}",response_model=None)
def draft(draft_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRDraftService(db);return service.response(service.owned(user.id,draft_id))

@router.get("/itr-drafts/{draft_id}/validation",response_model=None)
def validation(draft_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRDraftService(db);draft=service.owned(user.id,draft_id);return service.response(draft,include_payload=False)["validations"]

@router.get("/itr-drafts/{draft_id}/export",response_model=None)
def export(draft_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRDraftService(db);payload=service.export(user.id,draft_id);form=payload["taxmate_metadata"]["form_type"].lower().replace("-","")
    filename=f"taxmate_{form}_ay{payload['taxmate_metadata']['assessment_year']}_draft.json"
    return JSONResponse(payload,media_type="application/json",headers={"Content-Disposition":f'attachment; filename="{filename}"',"X-TaxMate-Draft-Status":"internal_draft"})
