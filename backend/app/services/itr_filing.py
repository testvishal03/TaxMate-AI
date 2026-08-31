import hashlib,json
from datetime import UTC,datetime
from decimal import Decimal
from sqlalchemy import delete,select,update
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.logging import log_event
from app.itr_drafts import get_draft_mapper
from app.itr_rules import ITRFilingProfile,TriState,get_itr_rule_set
from app.models import (CanonicalTaxValue,CanonicalValueStatus,ITRDraft,ITRDraftStatus,ITRDraftValidationResult,
    ITRFormRecommendation,ITRFormType,ITRRecommendationStatus,ITRValidationSeverity,NormalizedItemType,
    PreparationAnswer,PreparationRequirement,PreparationSession,RequirementStatus,TaxCalculationRun,TaxDataAuditEvent,TaxProfile)
from app.services.canonical_tax_data import CanonicalTaxDataService

ZERO=Decimal("0")

class ITRFilingProfileBuilder:
    FACTS={
      "CONFIRM_RESIDENTIAL_STATUS":("residential_status","unknown"),"CONFIRM_FOREIGN_ASSETS":("foreign_assets_present",TriState.UNKNOWN),
      "CONFIRM_FOREIGN_INCOME":("foreign_income_present",TriState.UNKNOWN),"CONFIRM_COMPANY_DIRECTOR_STATUS":("director_in_company",TriState.UNKNOWN),
      "CONFIRM_UNLISTED_EQUITY":("unlisted_equity_holding",TriState.UNKNOWN),"CONFIRM_BUSINESS_INCOME":("business_income_present",TriState.UNKNOWN),
      "CONFIRM_PROFESSIONAL_INCOME":("professional_income_present",TriState.UNKNOWN),"CONFIRM_BROUGHT_FORWARD_LOSS":("brought_forward_loss_present",TriState.UNKNOWN),
      "CONFIRM_LOSS_CARRY_FORWARD":("loss_carry_forward_required",TriState.UNKNOWN),"CONFIRM_AGRICULTURAL_INCOME":("agricultural_income_over_5000",TriState.UNKNOWN),
      "CONFIRM_TDS_194N":("tds_194n_present",TriState.UNKNOWN),"CONFIRM_DEFERRED_ESOP_TAX":("deferred_esop_tax_present",TriState.UNKNOWN),
      "CONFIRM_HOUSE_PROPERTY_COUNT":("house_property_count",None),"CONFIRM_HOUSE_PROPERTY_LOSS":("house_property_loss_present",TriState.UNKNOWN),
    }
    def __init__(self,db:Session):self.db=db
    def build(self,user_id):
        profile=self.db.scalar(select(TaxProfile).where(TaxProfile.user_id==user_id))
        if not profile:raise AppError("TAX_PROFILE_REQUIRED","Complete your tax profile first.",409)
        canonical=CanonicalTaxDataService(self.db).rebuild(user_id);fingerprint=CanonicalTaxDataService(self.db).fingerprint(user_id)
        cmap={(x.item_type,x.item_subtype):x for x in canonical}
        calc=self.db.scalar(select(TaxCalculationRun).where(TaxCalculationRun.user_id==user_id,TaxCalculationRun.financial_year==profile.financial_year).order_by(TaxCalculationRun.created_at.desc()))
        session=self.db.scalar(select(PreparationSession).where(PreparationSession.user_id==user_id,PreparationSession.financial_year==profile.financial_year).order_by(PreparationSession.created_at.desc()))
        answers={}
        if session:
            for row in self.db.scalars(select(PreparationAnswer).where(PreparationAnswer.preparation_session_id==session.id)):
                answers[row.question_code]=row.answer_value_json.get("value")
        facts={field:default for field,default in self.FACTS.values()}
        for code,(field,default) in self.FACTS.items():
            if code in answers:
                value=answers[code]
                facts[field]=TriState(value) if isinstance(default,TriState) else value
        if not profile.has_house_property:
            facts["house_property_count"]=0;facts["house_property_loss_present"]=TriState.NO
        def amount(kind,subtype="aggregate"):
            value=cmap.get((kind,subtype))
            return value.canonical_amount if value and value.canonical_amount is not None else ZERO
        stcg=sum((x.canonical_amount or ZERO for x in canonical if x.item_type==NormalizedItemType.CAPITAL_GAIN and ":short_term:SECTION_111A" in x.item_subtype),ZERO)
        ltcg=sum((x.canonical_amount or ZERO for x in canonical if x.item_type==NormalizedItemType.CAPITAL_GAIN and ":long_term:SECTION_112A" in x.item_subtype),ZERO)
        other_capital=any(x.item_type==NormalizedItemType.CAPITAL_LOSS or (x.item_type==NormalizedItemType.CAPITAL_GAIN and not x.item_subtype.endswith(("SECTION_111A","SECTION_112A"))) or x.status in {CanonicalValueStatus.CONFLICTED,CanonicalValueStatus.UNSUPPORTED} for x in canonical)
        open_blocking=[x.requirement_code for x in self.db.scalars(select(PreparationRequirement).where(PreparationRequirement.user_id==user_id,PreparationRequirement.financial_year==profile.financial_year,PreparationRequirement.status==RequirementStatus.OPEN)) if x.priority.value=="blocking" and not x.requirement_code.startswith("CONFIRM_")]
        return ITRFilingProfile(user_id=user_id,financial_year=profile.financial_year,assessment_year=profile.assessment_year,
          salary_income_present=amount(NormalizedItemType.SALARY)>0,number_of_employers=profile.number_of_employers,
          house_property_income_present=TriState.YES if profile.has_house_property else TriState.NO,
          bank_interest_present=amount(NormalizedItemType.BANK_INTEREST)>0,deposit_interest_present=amount(NormalizedItemType.DEPOSIT_INTEREST)>0,dividend_income_present=amount(NormalizedItemType.DIVIDEND)>0,other_source_income_present=amount(NormalizedItemType.OTHER_INCOME)>0,
          capital_gains_present=stcg>0 or ltcg>0 or other_capital,listed_equity_stcg=stcg,listed_equity_ltcg=ltcg,other_capital_gains_present=other_capital,
          total_income=Decimal(str(calc.taxable_income)) if calc is not None and not calc.is_stale else None,tax_calculation_status=calc.status.value if calc is not None else None,calculation_run_id=calc.id if calc is not None else None,calculation_is_stale=calc is None or calc.is_stale,
          blocking_requirements=open_blocking,unsupported_flags=[],canonical_data_version=fingerprint,**facts)

class ITRFormRecommendationService:
    def __init__(self,db:Session):self.db=db
    def evaluate(self,user_id):
        log_event("itr_recommendation_started",user_id=user_id)
        profile=ITRFilingProfileBuilder(self.db).build(user_id);rules=get_itr_rule_set(profile.assessment_year)
        if not rules:raise AppError("ITR_FORM_UNSUPPORTED",f"ITR rules for AY {profile.assessment_year} are not supported.",422)
        results=[rule.evaluate(profile) for rule in rules];eligible={x.form_type:x for x in results if x.eligible};itr1=next(x for x in results if x.form_type=="ITR-1")
        if profile.blocking_requirements:form,status,primary=None,"blocked","Resolve blocking preparation requirements before form recommendation."
        elif "ITR-1" in eligible:form,status,primary="ITR-1","recommended","ITR-1 is the simplest supported form currently eligible for your prepared data."
        elif itr1.status=="needs_review":form,status,primary=None,"needs_review","TaxMate must resolve ITR-1 eligibility facts before selecting a more complex form."
        elif "ITR-2" in eligible:form,status,primary="ITR-2","recommended","ITR-2 is currently eligible; ITR-1 is not suitable for the prepared income profile."
        elif any(x.status=="needs_review" for x in results):form,status,primary=None,"needs_review","TaxMate needs eligibility confirmations or a current calculation before recommending a form."
        else:form,status,primary=None,"unsupported","TaxMate's current ITR-1/ITR-2 scope does not cover this filing profile."
        selected=next((x for x in results if x.form_type==form),None)
        reasons=[r.model_dump(mode="json") for x in (selected and [selected] or results) for r in x.supporting_reasons]
        blocks=[r.model_dump(mode="json") for x in (selected and [selected] or results) for r in x.blocking_reasons]
        unknowns=[r.model_dump(mode="json") for x in (selected and [selected] or results) for r in x.unknown_requirements]
        snapshot=profile.model_dump(mode="json");latest=self.db.scalar(select(ITRFormRecommendation).where(ITRFormRecommendation.user_id==user_id,ITRFormRecommendation.financial_year==profile.financial_year).order_by(ITRFormRecommendation.created_at.desc()))
        if latest and latest.profile_snapshot_json==snapshot and not latest.is_stale:return latest
        if latest:latest.is_stale=True;latest.status=ITRRecommendationStatus.STALE
        row=ITRFormRecommendation(user_id=user_id,financial_year=profile.financial_year,assessment_year=profile.assessment_year,recommended_form=ITRFormType(form) if form else None,status=ITRRecommendationStatus(status),eligibility_json={x.form_type:x.model_dump(mode="json") for x in results},profile_snapshot_json=snapshot,primary_reason=primary,reasons_json=reasons,blocking_reasons_json=blocks,warnings_json=unknowns,rule_version=rules[0].rule_version,canonical_data_version=profile.canonical_data_version,calculation_run_id=profile.calculation_run_id,is_stale=False)
        self.db.add(row);self.db.flush();self.db.add(TaxDataAuditEvent(user_id=user_id,event_type="itr_recommendation_generated",entity_type="itr_form_recommendation",entity_id=row.id,before_json={},after_json={"form_type":form,"status":status,"rule_version":row.rule_version},reason="Deterministic AY-specific eligibility evaluation"));self.db.commit();self.db.refresh(row)
        log_event("itr_recommendation_completed",user_id=user_id,recommendation_id=row.id,status=status,form_type=form);return row
    def response(self,row):return {"id":row.id,"financial_year":row.financial_year,"assessment_year":row.assessment_year,"recommended_form":row.recommended_form.value if row.recommended_form else None,"status":row.status.value,"eligibility_results":row.eligibility_json,"primary_reason":row.primary_reason,"reasons":row.reasons_json,"blocking_reasons":row.blocking_reasons_json,"warnings":row.warnings_json,"preparation_complete":row.status==ITRRecommendationStatus.RECOMMENDED,"rule_version":row.rule_version,"canonical_data_version":row.canonical_data_version,"calculation_run_id":row.calculation_run_id,"is_stale":row.is_stale,"created_at":row.created_at}

class ITRFilingSummaryService:
    def __init__(self,db:Session):self.db=db
    def build(self,user_id,recommendation=None):
        recommendation=recommendation or ITRFormRecommendationService(self.db).evaluate(user_id)
        recommended_form=recommendation.recommended_form
        if recommendation.status!=ITRRecommendationStatus.RECOMMENDED or recommended_form is None:raise AppError("ITR_RECOMMENDATION_NEEDS_REVIEW","Resolve form eligibility before building the filing summary.",409)
        calculation_run_id=recommendation.calculation_run_id
        if calculation_run_id is None:raise AppError("ITR_DRAFT_GENERATION_BLOCKED","Run a current deterministic tax calculation first.",409)
        calc=self.db.get(TaxCalculationRun,calculation_run_id)
        if not calc or calc.is_stale:raise AppError("ITR_DRAFT_GENERATION_BLOCKED","Run a current deterministic tax calculation first.",409)
        inp=calc.input_snapshot_json;result=calc.result_snapshot_json;canonical=CanonicalTaxDataService(self.db).list(user_id)
        provenance={(x.item_type.value,x.item_subtype):{"canonical_tax_value_id":x.id,"source_document_id":x.source_document_id,"status":x.status.value} for x in canonical}
        gains={"listed_equity_stcg":{"amount":"0.00","tax_treatment_code":"SECTION_111A","provenance":None},"listed_equity_ltcg":{"amount":"0.00","tax_treatment_code":"SECTION_112A","provenance":None}}
        for gain in inp.get("capital_gains",[]):
            key="listed_equity_stcg" if gain["tax_treatment_code"]=="SECTION_111A" else "listed_equity_ltcg"
            gains[key]["amount"]=str(Decimal(gains[key]["amount"])+Decimal(gain["amount"]));gains[key]["provenance"]={"source_document_id":gain.get("document_id"),"calculation_run_id":calc.id}
        other={name:{"amount":inp[name]["amount"],"provenance":{"source_document_id":inp[name].get("document_id"),"calculation_run_id":calc.id}} for name in ("bank_interest","deposit_interest","dividend","other_income")}
        deductions=[{"code":x["code"],"reported":x["reported_amount"],"eligible":x["eligible_amount"],"claimed":x["claimed_amount"],"status":x["status"]} for x in result.get("deductions",[])]
        return {"financial_year":calc.financial_year,"assessment_year":calc.assessment_year,"recommended_form":recommended_form.value,
          "salary":{"amount":inp["salary"]["amount"],"number_of_employers":recommendation.profile_snapshot_json["number_of_employers"],"provenance":provenance.get(("salary","aggregate"),{"source_document_id":inp["salary"].get("document_id"),"calculation_run_id":calc.id})},
          "house_property":{"supported":False,"amount":"0.00"},"other_sources":other,"capital_gains":gains,"gross_total_income":result["gross_total_income"],"deductions":deductions,"total_income":result["taxable_income"],
          "tax_computation":{"tax_before_credits":result["gross_tax_liability"],"estimated_payable":result["estimated_tax_payable"],"estimated_refund":result["estimated_refund"],"regime":result["regime"]},
          "taxes_paid":{"tds":{"amount":result["tds_credit"],"provenance":{"source_document_id":inp["tds_credit"].get("document_id"),"calculation_run_id":calc.id}}},
          "warnings":result.get("warnings",[]),"blocking_items":recommendation.blocking_reasons_json,"calculation_run_id":calc.id,"canonical_data_version":recommendation.canonical_data_version}
