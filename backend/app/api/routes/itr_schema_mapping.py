from fastapi import APIRouter,Depends,Query
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.auth import current_user
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models import ITRFormType,ITRSchemaSource,User
from app.services.itr_schema_mapping import ITRSchemaMappingService,PreFilingReviewService

router=APIRouter(tags=["ITR official schema and pre-filing review"])

@router.get("/itr-schemas/{assessment_year}/{form_type}",response_model=None)
def schema_metadata(assessment_year:str,form_type:str,db:Session=Depends(get_db),user:User=Depends(current_user)):
    try:form=ITRFormType(form_type.upper())
    except ValueError:raise AppError("ITR_SCHEMA_NOT_AVAILABLE","Unsupported ITR form.",404)
    source=db.scalar(select(ITRSchemaSource).where(ITRSchemaSource.assessment_year==assessment_year,ITRSchemaSource.form_type==form,ITRSchemaSource.is_active.is_(True)))
    if not source:raise AppError("ITR_SCHEMA_NOT_AVAILABLE","Active official schema metadata was not found.",404)
    return {"assessment_year":source.assessment_year,"form_type":source.form_type.value,"schema_version":source.schema_version,"authority":source.authority,"source_url":source.source_url,"verified_at":source.verified_at,"active":source.is_active,"content_hash_prefix":source.content_hash[:12]}

@router.post("/itr-schema-drafts/generate",response_model=None)
def generate(user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRSchemaMappingService(db);return service.response(service.generate(user.id))

@router.get("/itr-schema-drafts",response_model=None)
def list_drafts(user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRSchemaMappingService(db);return [service.response(x,False) for x in service.list(user.id)]

@router.get("/itr-schema-drafts/{draft_id}",response_model=None)
def draft(draft_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRSchemaMappingService(db);return service.response(service.owned(user.id,draft_id))

@router.get("/itr-schema-drafts/{draft_id}/validation",response_model=None)
def validation(draft_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRSchemaMappingService(db);return service.response(service.owned(user.id,draft_id),False)["validations"]

@router.get("/itr-schema-drafts/{draft_id}/provenance",response_model=None)
def provenance(draft_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):return ITRSchemaMappingService(db).provenance(user.id,draft_id)

@router.get("/itr-schema-drafts/{draft_id}/compatibility",response_model=None)
def compatibility(draft_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=ITRSchemaMappingService(db).owned(user.id,draft_id);return {"schema_valid":row.validation_status=="schema_valid","cross_field_valid":row.cross_field_status=="cross_field_valid","taxmate_data_complete":not any(x.blocking for x in row.mapping_issues),"unsupported_fields":[x.code for x in row.mapping_issues],"manual_review_required":bool(row.mapping_issues),"compatibility_status":row.compatibility_status,"import_compatibility":row.import_compatibility,"portal_import_ready":False}

@router.get("/itr-schema-drafts/{draft_id}/export",response_model=None)
def export(draft_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRSchemaMappingService(db);row=service.owned(user.id,draft_id);payload=service.export(user.id,draft_id);form=row.form_type.value.lower().replace("-","");filename=f"taxmate_{form}_ay{row.assessment_year}_schema_draft.json";return JSONResponse(payload,headers={"Content-Disposition":f'attachment; filename="{filename}"',"X-TaxMate-Import-Compatibility":"unverified"})

@router.get("/itr-schema-drafts/{draft_id}/review-package",response_model=None)
def review_package(draft_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=ITRSchemaMappingService(db);row=service.owned(user.id,draft_id);payload=service.export(user.id,draft_id,True);form=row.form_type.value.lower().replace("-","");filename=f"taxmate_{form}_ay{row.assessment_year}_review_package.json";return JSONResponse(payload,headers={"Content-Disposition":f'attachment; filename="{filename}"'})

@router.get("/pre-filing-review",response_model=None)
def pre_filing_review(user:User=Depends(current_user),db:Session=Depends(get_db)):return PreFilingReviewService(db).build(user.id)
