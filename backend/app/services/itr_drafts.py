import hashlib,json
from datetime import UTC,datetime
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.logging import log_event
from app.itr_drafts import get_draft_mapper
from app.models import (ITRDraft,ITRDraftStatus,ITRDraftValidationResult,ITRFormRecommendation,
    ITRRecommendationStatus,ITRValidationSeverity,TaxCalculationRun,TaxDataAuditEvent)
from app.services.canonical_tax_data import CanonicalTaxDataService
from app.services.itr_filing import ITRFilingSummaryService,ITRFormRecommendationService


class ITRDraftValidationService:
    def __init__(self,db:Session):self.db=db
    def validate(self,draft,recommendation,calculation,current_fingerprint):
        issues=[]
        def add(severity,code,path,message,metadata=None):issues.append(dict(severity=severity,code=code,field_path=path,message=message,metadata_json=metadata or {}))
        recommended_form=recommendation.recommended_form
        if recommendation.status!=ITRRecommendationStatus.RECOMMENDED or recommended_form is None or recommended_form!=draft.form_type:add("blocking","ITR_FORM_NOT_ELIGIBLE","form","The recommended form is no longer currently eligible.")
        if draft.canonical_data_version!=current_fingerprint:add("blocking","ITR_DRAFT_STALE",None,"Canonical tax data changed after draft generation.")
        if calculation.is_stale:add("blocking","ITR_CALCULATION_STALE","tax_computation","The deterministic tax calculation is stale.")
        payload=draft.draft_json
        salary=Decimal(str(payload["income"]["salary"]["amount"]))
        if salary<=0:add("blocking","ITR_SALARY_MISSING","income.salary","A supported salary amount is required in the current TaxMate scope.")
        if payload["review"].get("blocking_items"):add("blocking","ITR_PREPARATION_BLOCKERS","review.blocking_items","Blocking preparation items remain unresolved.")
        draft_total=Decimal(str(payload["tax_computation"]["total_income"]))
        calc_total=Decimal(str(calculation.result_snapshot_json["taxable_income"]))
        if draft_total!=calc_total:add("blocking","ITR_TOTAL_INCOME_MISMATCH","tax_computation.total_income","Draft total income does not match the authoritative calculation.",{"calculation_run_id":calculation.id})
        draft_tds=Decimal(str(payload["taxes_paid"]["tds"]["amount"]));calc_tds=Decimal(str(calculation.result_snapshot_json["tds_credit"]))
        if draft_tds!=calc_tds:add("blocking","ITR_TDS_MISMATCH","taxes_paid.tds","Draft TDS does not match the current calculation credit.",{"calculation_run_id":calculation.id})
        if not issues:add("info","ITR_DRAFT_READY_FOR_REVIEW",None,"TaxMate deterministic draft validation passed. Manual review is still required.")
        return issues


class ITRDraftService:
    SCHEMA_VERSION="taxmate-internal-draft-v1"
    def __init__(self,db:Session):self.db=db
    def generate(self,user_id):
        log_event("itr_draft_generation_started",user_id=user_id)
        recommendation=ITRFormRecommendationService(self.db).evaluate(user_id)
        recommended_form=recommendation.recommended_form
        if recommendation.status!=ITRRecommendationStatus.RECOMMENDED or recommended_form is None:raise AppError("ITR_DRAFT_GENERATION_BLOCKED",recommendation.primary_reason,409)
        summary=ITRFilingSummaryService(self.db).build(user_id,recommendation);calc=self.db.get(TaxCalculationRun,summary["calculation_run_id"])
        if calc is None:raise AppError("ITR_DRAFT_GENERATION_BLOCKED","The authoritative tax calculation could not be found.",409)
        mapper=get_draft_mapper(recommended_form.value)
        if not mapper:raise AppError("ITR_SCHEMA_UNSUPPORTED","No internal mapper exists for the recommended form.",422)
        draft_json=mapper.map(summary,recommendation.profile_snapshot_json)
        draft_json["tax_computation"]["total_income"]=summary["total_income"]
        fingerprint=recommendation.canonical_data_version
        source_hash=hashlib.sha256(json.dumps({"canonical":fingerprint,"calculation":calc.id,"form":recommended_form.value,"rule":recommendation.rule_version},sort_keys=True).encode()).hexdigest()
        existing=self.db.scalar(select(ITRDraft).where(ITRDraft.user_id==user_id,ITRDraft.source_fingerprint==source_hash,ITRDraft.is_stale.is_(False)).order_by(ITRDraft.created_at.desc()))
        if existing:return self.refresh(existing,user_id)
        draft=ITRDraft(user_id=user_id,financial_year=recommendation.financial_year,assessment_year=recommendation.assessment_year,form_type=recommended_form,status=ITRDraftStatus.INTERNAL_DRAFT,draft_json=draft_json,schema_version=self.SCHEMA_VERSION,schema_reference=None,validation_status="pending",canonical_data_version=fingerprint,source_fingerprint=source_hash,calculation_run_id=calc.id,recommendation_id=recommendation.id,rule_version=recommendation.rule_version,is_stale=False)
        self.db.add(draft);self.db.flush();issues=ITRDraftValidationService(self.db).validate(draft,recommendation,calc,fingerprint)
        blocking=any(x["severity"] in {"error","blocking"} for x in issues);draft.validation_status="blocked" if blocking else "passed";draft.status=ITRDraftStatus.NEEDS_REVIEW if blocking else ITRDraftStatus.INTERNAL_DRAFT
        for issue in issues:self.db.add(ITRDraftValidationResult(draft_id=draft.id,user_id=user_id,severity=ITRValidationSeverity(issue["severity"]),code=issue["code"],field_path=issue["field_path"],message=issue["message"],metadata_json=issue["metadata_json"]))
        self.db.add(TaxDataAuditEvent(user_id=user_id,event_type="itr_draft_generated",entity_type="itr_draft",entity_id=draft.id,before_json={},after_json={"form_type":draft.form_type.value,"schema_version":draft.schema_version,"validation_status":draft.validation_status},reason="Generated from current canonical data and deterministic calculation"));self.db.commit();self.db.refresh(draft)
        log_event("itr_draft_generated",user_id=user_id,draft_id=draft.id,form_type=draft.form_type.value,validation_status=draft.validation_status);return draft
    def list(self,user_id):
        values=list(self.db.scalars(select(ITRDraft).where(ITRDraft.user_id==user_id).order_by(ITRDraft.created_at.desc())))
        for value in values:self.refresh(value,user_id,commit=False)
        self.db.commit();return values
    def owned(self,user_id,draft_id):
        value=self.db.scalar(select(ITRDraft).where(ITRDraft.id==draft_id,ITRDraft.user_id==user_id))
        if not value:raise AppError("ITR_DRAFT_NOT_FOUND","ITR draft was not found.",404)
        return self.refresh(value,user_id)
    def refresh(self,draft,user_id,commit=True):
        current=CanonicalTaxDataService(self.db).fingerprint(user_id);calc=self.db.get(TaxCalculationRun,draft.calculation_run_id)
        if current!=draft.canonical_data_version or not calc or calc.is_stale:
            if not draft.is_stale:self.db.add(TaxDataAuditEvent(user_id=user_id,event_type="itr_draft_stale",entity_type="itr_draft",entity_id=draft.id,before_json={"is_stale":False},after_json={"is_stale":True},reason="Canonical data or calculation changed"))
            draft.is_stale=True;draft.status=ITRDraftStatus.STALE;draft.validation_status="stale"
        if commit:self.db.commit();self.db.refresh(draft)
        return draft
    def validation(self,user_id,draft_id):return self.owned(user_id,draft_id).validations
    def response(self,draft,include_payload=True):
        return {"id":draft.id,"financial_year":draft.financial_year,"assessment_year":draft.assessment_year,"form_type":draft.form_type.value,"status":draft.status.value,"format_status":"internal_draft","portal_submission_ready":False,"schema_version":draft.schema_version,"schema_reference":draft.schema_reference,"validation_status":draft.validation_status,"canonical_data_version":draft.canonical_data_version,"calculation_run_id":draft.calculation_run_id,"recommendation_id":draft.recommendation_id,"rule_version":draft.rule_version,"is_stale":draft.is_stale,"draft_json":draft.draft_json if include_payload else None,"validations":[{"id":x.id,"severity":x.severity.value,"code":x.code,"field_path":x.field_path,"message":x.message,"metadata_json":x.metadata_json,"created_at":x.created_at} for x in draft.validations],"created_at":draft.created_at,"updated_at":draft.updated_at}
    def export(self,user_id,draft_id):
        draft=self.owned(user_id,draft_id)
        if draft.is_stale:raise AppError("ITR_DRAFT_STALE","Regenerate the draft after refreshing tax data and calculation.",409)
        if draft.validation_status!="passed" or any(x.severity in {ITRValidationSeverity.ERROR,ITRValidationSeverity.BLOCKING} for x in draft.validations):raise AppError("ITR_DRAFT_EXPORT_BLOCKED","Resolve blocking validation issues before export.",409)
        self.db.add(TaxDataAuditEvent(user_id=user_id,event_type="itr_draft_exported",entity_type="itr_draft",entity_id=draft.id,before_json={},after_json={"form_type":draft.form_type.value,"draft_version":draft.schema_version},reason="User exported reviewed TaxMate draft"));self.db.commit()
        log_event("itr_draft_exported",user_id=user_id,draft_id=draft.id,form_type=draft.form_type.value)
        return {"taxmate_metadata":{"assessment_year":draft.assessment_year,"financial_year":draft.financial_year,"form_type":draft.form_type.value,"draft_status":"internal_draft","portal_submission_ready":False,"generated_at":draft.created_at.isoformat(),"rule_version":draft.rule_version,"schema_version":draft.schema_version,"disclaimer":"TaxMate preparation draft only; not submitted and not guaranteed portal-import-compatible."},"draft":draft.draft_json}
