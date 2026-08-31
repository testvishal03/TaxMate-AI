import hashlib,json,re
from datetime import UTC,datetime
from decimal import Decimal

from jsonschema import Draft4Validator,FormatChecker
from sqlalchemy import select,update

from app.core.exceptions import AppError
from app.core.logging import log_event
from app.itr_schemas import get_official_schema_adapter
from app.itr_schemas.models import SchemaMappingContext
from app.models import (CanonicalTaxValue,CanonicalValueStatus,ITRDraft,ITRFieldMapping,ITRFormRecommendation,
    ITRRecommendationStatus,ITRSchemaArtifact,ITRSchemaMappedDraft,ITRSchemaMappingIssue,ITRSchemaSource,
    ITRSchemaValidationResult,TaxCalculationRun,TaxDataAuditEvent)
from app.services.canonical_tax_data import CanonicalTaxDataService
from app.services.itr_drafts import ITRDraftService
from app.services.itr_filing import ITRFormRecommendationService

def stable_hash(value)->str:return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()
def schema_path(parts):return ".".join(str(x) for x in parts)

class ITRSchemaValidationService:
    CODES={"required":"SCHEMA_REQUIRED_FIELD_MISSING","type":"SCHEMA_TYPE_MISMATCH","enum":"SCHEMA_ENUM_INVALID","format":"SCHEMA_FORMAT_INVALID","additionalProperties":"SCHEMA_ADDITIONAL_PROPERTY"}
    def validate(self,payload,schema):
        issues=[]
        for error in sorted(Draft4Validator(schema,format_checker=FormatChecker()).iter_errors(payload),key=lambda x:list(x.absolute_path)):
            code=self.CODES.get(error.validator,"SCHEMA_VALIDATION_FAILED");path=schema_path(error.absolute_path)
            if error.validator=="required":
                match=re.search(r"'([^']+)' is a required property",error.message)
                if match:path=".".join(x for x in (path,match.group(1)) if x)
            issues.append({"severity":"blocking","code":code,"schema_path":path or None,"message":error.message,"metadata_json":{"validator":error.validator,"validation_kind":"schema"}})
        if not issues:issues.append({"severity":"info","code":"SCHEMA_VALID","schema_path":None,"message":"Mapped payload passes the controlled official JSON Schema.","metadata_json":{"validation_kind":"schema"}})
        return issues

class ITRCrossFieldValidationService:
    def validate(self,semantic,draft,recommendation,calculation):
        expected={"salary":draft["income"]["salary"]["amount"],"stcg":draft["capital_gains"]["listed_equity_stcg"]["amount"],"ltcg":draft["capital_gains"]["listed_equity_ltcg"]["amount"],"total_income":calculation.result_snapshot_json["taxable_income"],"tax_liability":calculation.result_snapshot_json["gross_tax_liability"],"tds":calculation.result_snapshot_json["tds_credit"]}
        issues=[]
        for key,value in expected.items():
            authoritative=int(Decimal(str(value or 0)).quantize(Decimal("1")))
            if semantic.get(key)!=authoritative:issues.append({"severity":"blocking","code":f"CROSS_FIELD_{key.upper()}_MISMATCH","schema_path":None,"message":f"Mapped {key.replace('_',' ')} does not match the current authoritative TaxMate value.","metadata_json":{"validation_kind":"cross_field","calculation_run_id":calculation.id}})
        claimed=sum(int(Decimal(str(x["claimed"])).quantize(Decimal("1"))) for x in draft.get("deductions",[]))
        if semantic.get("deductions")!=claimed:issues.append({"severity":"blocking","code":"CROSS_FIELD_DEDUCTION_MISMATCH","schema_path":None,"message":"Mapped deductions do not match deterministic claimed amounts.","metadata_json":{"validation_kind":"cross_field"}})
        if recommendation.is_stale or recommendation.status!=ITRRecommendationStatus.RECOMMENDED:issues.append({"severity":"blocking","code":"FORM_ELIGIBILITY_CHANGED","schema_path":None,"message":"The deterministic ITR recommendation is no longer current.","metadata_json":{"validation_kind":"eligibility"}})
        if not issues:issues.append({"severity":"info","code":"CROSS_FIELD_VALID","schema_path":None,"message":"Mapped totals match current canonical data and deterministic calculation outputs.","metadata_json":{"validation_kind":"cross_field"}})
        return issues

class ITRSchemaMappingService:
    def __init__(self,db):self.db=db
    def active_source(self,assessment_year,form_type):
        source=self.db.scalar(select(ITRSchemaSource).where(ITRSchemaSource.assessment_year==assessment_year,ITRSchemaSource.form_type==form_type,ITRSchemaSource.is_active.is_(True)).order_by(ITRSchemaSource.created_at.desc()))
        if not source:raise AppError("ITR_SCHEMA_NOT_AVAILABLE",f"No active controlled official schema is available for {form_type.value} AY {assessment_year}.",409)
        return source
    def generate(self,user_id):
        recommendation=ITRFormRecommendationService(self.db).evaluate(user_id)
        if recommendation.status!=ITRRecommendationStatus.RECOMMENDED or recommendation.is_stale or recommendation.recommended_form is None:raise AppError("PRE_FILING_REVIEW_BLOCKED","A current eligible ITR recommendation is required.",409)
        draft=ITRDraftService(self.db).generate(user_id)
        if draft.is_stale or draft.validation_status!="passed":raise AppError("PRE_FILING_REVIEW_BLOCKED","A current validated TaxMate internal draft is required.",409)
        calculation=self.db.get(TaxCalculationRun,draft.calculation_run_id)
        if not calculation or calculation.is_stale:raise AppError("PRE_FILING_REVIEW_BLOCKED","A current deterministic tax calculation is required.",409)
        source=self.active_source(draft.assessment_year,draft.form_type);artifact=self.db.scalar(select(ITRSchemaArtifact).where(ITRSchemaArtifact.schema_source_id==source.id,ITRSchemaArtifact.artifact_type=="json_schema",ITRSchemaArtifact.processing_status=="processed"))
        if not artifact:raise AppError("ITR_SCHEMA_NOT_AVAILABLE","The active schema artifact is unavailable.",409)
        adapter=get_official_schema_adapter(draft.assessment_year,draft.form_type.value)
        if not adapter:raise AppError("ITR_SCHEMA_MAPPING_UNSUPPORTED","No controlled adapter exists for this assessment year and form.",422)
        canonical=list(self.db.scalars(select(CanonicalTaxValue).where(CanonicalTaxValue.user_id==user_id,CanonicalTaxValue.financial_year==draft.financial_year)))
        conflicts=[x for x in canonical if x.status in {CanonicalValueStatus.CONFLICTED,CanonicalValueStatus.UNSUPPORTED,CanonicalValueStatus.NEEDS_REVIEW}]
        context=SchemaMappingContext(draft.draft_json,calculation.result_snapshot_json,recommendation.profile_snapshot_json,{f"{x.item_type.value}:{x.item_subtype}":x for x in canonical});mapped=adapter.map(context,source.schema_version)
        fingerprint=stable_hash({"taxmate_draft":draft.source_fingerprint,"canonical":draft.canonical_data_version,"calculation":calculation.id,"recommendation":recommendation.id,"schema":source.content_hash,"adapter":adapter.adapter_version})
        existing=self.db.scalar(select(ITRSchemaMappedDraft).where(ITRSchemaMappedDraft.user_id==user_id,ITRSchemaMappedDraft.source_fingerprint==fingerprint))
        if existing:return self.refresh(existing,user_id)
        self.db.execute(update(ITRSchemaMappedDraft).where(ITRSchemaMappedDraft.user_id==user_id,ITRSchemaMappedDraft.assessment_year==draft.assessment_year,ITRSchemaMappedDraft.form_type==draft.form_type,ITRSchemaMappedDraft.is_stale.is_(False)).values(is_stale=True,status="stale"))
        issues=list(mapped.issues)
        for value in conflicts:issues.append({"issue_type":"unknown_user_fact","schema_path":None,"code":"CANONICAL_CONFLICT_UNRESOLVED","message":f"Canonical {value.item_type.value} data still requires review.","blocking":True})
        row=ITRSchemaMappedDraft(user_id=user_id,itr_draft_id=draft.id,assessment_year=draft.assessment_year,form_type=draft.form_type,schema_source_id=source.id,schema_version=source.schema_version,adapter_version=adapter.adapter_version,status="needs_review" if any(x["blocking"] for x in issues) else "mapped",mapped_payload_json=mapped.payload,source_fingerprint=fingerprint,validation_status="not_assessed",cross_field_status="not_assessed",compatibility_status="not_assessed",import_compatibility="import_compatibility_unverified",coverage_json={"mapped_sections":mapped.mapped_sections,"mapped_field_count":len(mapped.provenance),"unmapped_field_count":len(issues),"semantic_values":mapped.semantic_values},is_stale=False)
        self.db.add(row);self.db.flush()
        for item in mapped.provenance:
            key=item.get("canonical_key");canonical_value=next((value for name,value in context.canonical.items() if key and (name==key or name.endswith(key))),None);self.db.add(ITRFieldMapping(schema_mapped_draft_id=row.id,schema_path=item["schema_path"],source_type=item["source_type"],source_id=canonical_value.source_document_id if canonical_value else None,canonical_tax_value_id=canonical_value.id if canonical_value else None,calculation_run_id=calculation.id if item["source_type"]=="calculation" else None,recommendation_id=recommendation.id,mapping_rule_code=item["mapping_rule_code"],value_hash=stable_hash(item["value"])))
        for item in issues:self.db.add(ITRSchemaMappingIssue(schema_mapped_draft_id=row.id,**item))
        schema_results=ITRSchemaValidationService().validate(mapped.payload,artifact.normalized_schema_json);cross_results=ITRCrossFieldValidationService().validate(mapped.semantic_values,draft.draft_json,recommendation,calculation)
        for item in schema_results+cross_results:self.db.add(ITRSchemaValidationResult(schema_mapped_draft_id=row.id,user_id=user_id,**item))
        row.validation_status="schema_invalid" if any(x["severity"] in {"error","blocking"} for x in schema_results) else "schema_valid";row.cross_field_status="cross_field_invalid" if any(x["severity"] in {"error","blocking"} for x in cross_results) else "cross_field_valid"
        row.compatibility_status="failed" if row.validation_status=="schema_invalid" or row.cross_field_status=="cross_field_invalid" else "manual_review_required" if issues else "schema_only"
        self.db.add(TaxDataAuditEvent(user_id=user_id,event_type="itr_schema_draft_mapped",entity_type="itr_schema_mapped_draft",entity_id=row.id,before_json={},after_json={"source_fingerprint":fingerprint,"schema_version":source.schema_version,"adapter_version":adapter.adapter_version,"status":row.status},reason="Mapped current TaxMate internal draft through controlled official adapter"));self.db.add(TaxDataAuditEvent(user_id=user_id,event_type="itr_schema_draft_validated",entity_type="itr_schema_mapped_draft",entity_id=row.id,before_json={},after_json={"schema_status":row.validation_status,"cross_field_status":row.cross_field_status,"validation_count":len(schema_results)+len(cross_results)},reason="Official schema and deterministic cross-field validation"))
        self.db.commit();self.db.refresh(row);log_event("itr_schema_draft_validated",user_id=user_id,schema_mapped_draft_id=row.id,form_type=row.form_type.value,schema_version=row.schema_version,status=row.validation_status,validation_count=len(schema_results)+len(cross_results));return row
    def list(self,user_id):
        rows=list(self.db.scalars(select(ITRSchemaMappedDraft).where(ITRSchemaMappedDraft.user_id==user_id).order_by(ITRSchemaMappedDraft.created_at.desc())))
        for row in rows:self.refresh(row,user_id,commit=False)
        self.db.commit();return rows
    def owned(self,user_id,draft_id):
        row=self.db.scalar(select(ITRSchemaMappedDraft).where(ITRSchemaMappedDraft.id==draft_id,ITRSchemaMappedDraft.user_id==user_id))
        if not row:raise AppError("ITR_SCHEMA_DRAFT_NOT_FOUND","Schema-mapped ITR draft was not found.",404)
        return self.refresh(row,user_id)
    def refresh(self,row,user_id,commit=True):
        draft=self.db.get(ITRDraft,row.itr_draft_id);source=self.db.get(ITRSchemaSource,row.schema_source_id);active=self.db.scalar(select(ITRSchemaSource.id).where(ITRSchemaSource.assessment_year==row.assessment_year,ITRSchemaSource.form_type==row.form_type,ITRSchemaSource.is_active.is_(True)))
        calculation=self.db.get(TaxCalculationRun,draft.calculation_run_id) if draft else None
        stale=not draft or draft.is_stale or not calculation or calculation.is_stale or not source or active!=source.id or CanonicalTaxDataService(self.db).fingerprint(user_id)!=draft.canonical_data_version
        if stale and not row.is_stale:
            row.is_stale=True;row.status="stale";row.compatibility_status="not_assessed";self.db.add(TaxDataAuditEvent(user_id=user_id,event_type="itr_schema_draft_stale",entity_type="itr_schema_mapped_draft",entity_id=row.id,before_json={"is_stale":False},after_json={"is_stale":True},reason="TaxMate data, calculation, draft, recommendation, or active schema changed"))
        if commit:self.db.commit();self.db.refresh(row)
        return row
    def response(self,row,include_payload=True):
        return {"id":row.id,"itr_draft_id":row.itr_draft_id,"assessment_year":row.assessment_year,"form_type":row.form_type.value,"schema_source_id":row.schema_source_id,"schema_version":row.schema_version,"adapter_version":row.adapter_version,"status":row.status,"mapped_payload":row.mapped_payload_json if include_payload else None,"validation_status":row.validation_status,"cross_field_status":row.cross_field_status,"compatibility_status":row.compatibility_status,"import_compatibility":row.import_compatibility,"portal_import_ready":row.import_compatibility=="import_compatibility_verified","coverage":row.coverage_json,"is_stale":row.is_stale,"mapping_issues":[{"issue_type":x.issue_type,"schema_path":x.schema_path,"code":x.code,"message":x.message,"blocking":x.blocking} for x in row.mapping_issues],"validations":[{"severity":x.severity,"code":x.code,"schema_path":x.schema_path,"message":x.message,"metadata_json":x.metadata_json} for x in row.validations],"created_at":row.created_at,"updated_at":row.updated_at}
    def provenance(self,user_id,draft_id):
        row=self.owned(user_id,draft_id);return [{"schema_path":x.schema_path,"source_type":x.source_type,"source_id":x.source_id,"canonical_tax_value_id":x.canonical_tax_value_id,"calculation_run_id":x.calculation_run_id,"recommendation_id":x.recommendation_id,"mapping_rule_code":x.mapping_rule_code,"value_hash_prefix":x.value_hash[:12]} for x in row.field_mappings]
    def export(self,user_id,draft_id,review_package=False):
        row=self.owned(user_id,draft_id)
        if review_package:
            self._audit_export(row,user_id,"review_package_exported");return {"taxmate_review_metadata":{"form_type":row.form_type.value,"assessment_year":row.assessment_year,"schema_version":row.schema_version,"adapter_version":row.adapter_version,"schema_validation":row.validation_status,"cross_field_validation":row.cross_field_status,"import_compatibility":row.import_compatibility,"is_stale":row.is_stale,"disclaimer":"TaxMate pre-filing review package; not proof of filing and not a guaranteed portal import file."},"mapped_payload":row.mapped_payload_json,"mapping_issues":self.response(row,False)["mapping_issues"],"validations":self.response(row,False)["validations"]}
        if row.is_stale or row.validation_status!="schema_valid" or row.cross_field_status!="cross_field_valid" or any(x.blocking for x in row.mapping_issues):raise AppError("ITR_EXPORT_BLOCKED","Schema-mapped JSON export requires a current schema-valid, cross-field-valid draft with no blocking mapping issues.",409)
        self._audit_export(row,user_id,"schema_draft_exported");return row.mapped_payload_json
    def _audit_export(self,row,user_id,event):
        self.db.add(TaxDataAuditEvent(user_id=user_id,event_type=event,entity_type="itr_schema_mapped_draft",entity_id=row.id,before_json={},after_json={"schema_version":row.schema_version,"source_fingerprint":row.source_fingerprint,"validation_status":row.validation_status},reason="User exported pre-filing artifact"));self.db.commit()

class PreFilingReviewService:
    def __init__(self,db):self.db=db
    def build(self,user_id):
        mapping=ITRSchemaMappingService(self.db);row=self.db.scalar(select(ITRSchemaMappedDraft).where(ITRSchemaMappedDraft.user_id==user_id).order_by(ITRSchemaMappedDraft.created_at.desc()))
        if not row:
            try:row=mapping.generate(user_id)
            except AppError as error:return {"overall_status":"blocked","form_type":None,"assessment_year":None,"blocking_items":[{"code":error.code,"message":error.message}],"warnings":[],"confirmations":[],"informational_items":[],"ready_for_validated_export":False,"checklist":[],"generated_at":datetime.now(UTC)}
        row=mapping.refresh(row,user_id);response=mapping.response(row,False);blocking=[x for x in response["mapping_issues"] if x["blocking"]]+[x for x in response["validations"] if x["severity"] in {"error","blocking"}]
        warnings=[x for x in response["mapping_issues"] if not x["blocking"]]+[x for x in response["validations"] if x["severity"]=="warning"]
        ready=not row.is_stale and row.validation_status=="schema_valid" and row.cross_field_status=="cross_field_valid" and not blocking
        status="blocked" if row.is_stale or any(x.get("code","").startswith(("SCHEMA_PERSONAL","SCHEMA_FILING","SCHEMA_VERIFICATION","SCHEMA_BANK","CANONICAL")) for x in blocking) else "validation_failed" if blocking else "validated_export_ready" if ready else "validated"
        result={"schema_mapped_draft_id":row.id,"form_type":row.form_type.value,"assessment_year":row.assessment_year,"overall_status":status,"recommendation_status":"current" if not row.is_stale else "stale","draft_status":"current" if not row.is_stale else "stale","schema_mapping_status":row.status,"schema_validation_status":row.validation_status,"cross_field_status":row.cross_field_status,"compatibility_status":row.compatibility_status,"import_compatibility":row.import_compatibility,"blocking_items":blocking,"warnings":warnings,"confirmations":[],"informational_items":[{"code":"IMPORT_COMPATIBILITY_UNVERIFIED","message":"Schema validation does not establish direct Income Tax utility or portal import compatibility."}],"coverage":row.coverage_json,"ready_for_validated_export":ready,"checklist":[{"label":"ITR form recommendation current","complete":not row.is_stale},{"label":"TaxMate internal draft current","complete":not row.is_stale},{"label":"Official schema mapped","complete":row.status in {"mapped","mapped_with_warnings","needs_review"}},{"label":"Schema validation passed","complete":row.validation_status=="schema_valid"},{"label":"Cross-field validation passed","complete":row.cross_field_status=="cross_field_valid"},{"label":"Import compatibility verified","complete":row.import_compatibility=="import_compatibility_verified"}],"generated_at":datetime.now(UTC)}
        self.db.add(TaxDataAuditEvent(user_id=user_id,event_type="pre_filing_review_generated",entity_type="itr_schema_mapped_draft",entity_id=row.id,before_json={},after_json={"overall_status":status,"blocking_count":len(blocking),"ready_for_validated_export":ready},reason="Aggregated deterministic pre-filing review"));self.db.commit();return result
