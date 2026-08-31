from decimal import Decimal

from sqlalchemy import select

from app.ai.sanitization import sanitize_ai_context
from app.models import (Document, ReconciliationResult, ReconciliationRun, TaxCalculationRun,
                        TaxProfile, TaxRegimeComparison)
from app.services.readiness import ReadinessService
from app.services.itr_filing import ITRFormRecommendationService
from app.models import ITRDraft,ITRSchemaMappedDraft


def amount(value): return f"₹{Decimal(value):,.2f}"


class TaxAssistantContextService:
    def __init__(self,db):self.db=db

    def build(self,user_id,category):
        profile=self.db.scalar(select(TaxProfile).where(TaxProfile.user_id==user_id))
        docs=self.db.scalars(select(Document).where(Document.user_id==user_id)).all()
        rec=self.db.scalar(select(ReconciliationRun).where(ReconciliationRun.user_id==user_id).order_by(ReconciliationRun.created_at.desc()))
        comparison=self.db.scalar(select(TaxRegimeComparison).where(TaxRegimeComparison.user_id==user_id).order_by(TaxRegimeComparison.created_at.desc()))
        context={"answer_facts":[],"review_guidance":[],"links":[],"assessment_year":profile.assessment_year if profile else None}
        if category in {"general_tax_question","document_question","deduction_question"} and profile:
            selected={k:getattr(profile,k) for k in ("has_car_loan","has_life_insurance","has_health_insurance","has_nps","has_home_loan","has_education_loan")}
            context["profile_flags"]=selected
        if category in {"user_calculation_question","tax_regime_question"}:
            if comparison:
                old=self.db.get(TaxCalculationRun,comparison.old_regime_run_id);new=self.db.get(TaxCalculationRun,comparison.new_regime_run_id)
                context["deterministic_comparison"]={"old_tax":str(comparison.old_regime_tax),"new_tax":str(comparison.new_regime_tax),
                    "difference":str(comparison.difference_amount),"lower_regime":comparison.lower_tax_regime.value if comparison.lower_tax_regime else None,
                    "old_taxable_income":str(old.taxable_income),"new_taxable_income":str(new.taxable_income),
                    "old_deductions":str(old.eligible_deductions),"new_deductions":str(new.eligible_deductions)}
                if comparison.lower_tax_regime:
                    context["answer_facts"].append(f"the {comparison.lower_tax_regime.value} regime has the lower saved estimate by {amount(comparison.difference_amount)}.")
                context["links"].append({"label":"View tax calculation","path":"/tax-calculation"})
            latest=self.db.scalar(select(TaxCalculationRun).where(TaxCalculationRun.user_id==user_id).order_by(TaxCalculationRun.created_at.desc()))
            if latest:
                result=latest.result_snapshot_json
                context["latest_calculation"]={k:result.get(k) for k in ("regime","status","taxable_income","gross_tax_liability","tds_credit","estimated_tax_payable","estimated_refund","trace","warnings")}
                context["answer_facts"].append(f"the latest {latest.regime.value}-regime estimate records tax payable {amount(latest.estimated_tax_payable)} and refund {amount(latest.estimated_refund)}.")
        if category=="user_reconciliation_question" and rec:
            results=self.db.scalars(select(ReconciliationResult).where(ReconciliationResult.run_id==rec.id)).all()
            context["reconciliation"]=[{"code":x.code,"status":x.status.value,"primary_amount":str(x.primary_amount) if x.primary_amount is not None else None,
                "comparison_amount":str(x.comparison_amount) if x.comparison_amount is not None else None,"difference":str(x.difference_amount) if x.difference_amount is not None else None,
                "message":x.message} for x in results]
            context["review_guidance"].extend(x.message for x in results if x.needs_review)
            context["links"].append({"label":"View reconciliation","path":"/reconciliation"})
        if category=="missing_information_question":
            readiness=ReadinessService().calculate(profile,docs,rec)
            missing=[{"label":x.label,"detail":x.detail} for x in readiness.items if not x.complete]
            context["readiness"]={"score":readiness.score,"missing":missing}
            context["answer_facts"].append(f"your deterministic preparation-readiness score is {readiness.score} percent.")
            context["review_guidance"].extend(x["detail"] for x in missing)
            if rec:
                context["review_guidance"].append(f"Reconciliation has {rec.warning_count} warning(s) and {rec.error_count} error(s).")
            context["links"].extend([{"label":"View documents","path":"/documents"},{"label":"View reconciliation","path":"/reconciliation"}])
        if category=="itr_filing_question" and profile:
            try:
                service=ITRFormRecommendationService(self.db);recommendation=service.evaluate(user_id);result=service.response(recommendation)
                context["itr_form_recommendation"]={k:result[k] for k in ("recommended_form","status","primary_reason","eligibility_results","blocking_reasons","warnings","is_stale")}
                context["answer_facts"].append(f"the deterministic ITR recommendation status is {result['status']}" + (f" and the current recommended form is {result['recommended_form']}." if result["recommended_form"] else "."))
            except Exception:
                context["review_guidance"].append("Complete preparation eligibility questions and a current tax calculation before relying on a form recommendation.")
            draft=self.db.scalar(select(ITRDraft).where(ITRDraft.user_id==user_id).order_by(ITRDraft.created_at.desc()))
            if draft:context["itr_draft"]={"id":draft.id,"form_type":draft.form_type.value,"status":draft.status.value,"validation_status":draft.validation_status,"is_stale":draft.is_stale,"portal_submission_ready":False}
            context["links"].append({"label":"Open ITR filing","path":"/itr-filing"})
        if category=="pre_filing_question" and profile:
            mapped=self.db.scalar(select(ITRSchemaMappedDraft).where(ITRSchemaMappedDraft.user_id==user_id).order_by(ITRSchemaMappedDraft.created_at.desc()))
            if mapped:
                context["pre_filing_review"]={"schema_mapped_draft_id":mapped.id,"form_type":mapped.form_type.value,"schema_version":mapped.schema_version,"mapping_status":mapped.status,"schema_validation_status":mapped.validation_status,"cross_field_status":mapped.cross_field_status,"compatibility_status":mapped.compatibility_status,"import_compatibility":mapped.import_compatibility,"is_stale":mapped.is_stale,"blocking_items":[{"code":x.code,"message":x.message} for x in mapped.mapping_issues if x.blocking]+[{"code":x.code,"message":x.message} for x in mapped.validations if x.severity in {"error","blocking"}],"mapped_fields":[{"schema_path":x.schema_path,"mapping_rule_code":x.mapping_rule_code,"source_type":x.source_type} for x in mapped.field_mappings]}
                context["answer_facts"].append(f"the persisted official-schema validation status is {mapped.validation_status}, cross-field status is {mapped.cross_field_status}, and import compatibility is {mapped.import_compatibility}.")
                if mapped.import_compatibility!="import_compatibility_verified":context["review_guidance"].append("Schema validation does not guarantee direct Income Tax utility or portal import acceptance; compatibility is unverified.")
            else:context["review_guidance"].append("Generate an official-schema mapping before relying on pre-filing validation or compatibility status.")
            context["links"].append({"label":"Open pre-filing review","path":"/pre-filing-review"})
        return sanitize_ai_context(context)
