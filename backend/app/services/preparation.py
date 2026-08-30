from datetime import UTC,datetime

from sqlalchemy import select,update
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import (CanonicalValueStatus, CapitalGainsItem, Document, DocumentType, NormalizedItemType,
                        NormalizedTaxItem, PreparationAnswer, PreparationRequirement, PreparationSession, PreparationStatus,
                        ProcessingStatus, ReconciliationRun, RequirementPriority, RequirementStatus,
                        TaxCalculationRun, TaxProfile, ITRDraft, ITRDraftStatus, ITRFormRecommendation, ITRRecommendationStatus)
from app.preparation import PreparationRuleEngine
from app.services.canonical_tax_data import CanonicalTaxDataService


class PreparationService:
    ORDER={RequirementPriority.BLOCKING:0,RequirementPriority.HIGH:1,RequirementPriority.MEDIUM:2,RequirementPriority.LOW:3}
    def __init__(self,db:Session):self.db=db
    ELIGIBILITY_QUESTIONS=[
      {"code":"CONFIRM_RESIDENTIAL_STATUS","title":"Confirm residential status","question":"What was your residential status for this financial year?","answer_type":"choice","options":["resident_ordinary","resident_not_ordinary","non_resident"]},
      {"code":"CONFIRM_FOREIGN_ASSETS","title":"Confirm foreign assets","question":"Did you hold any foreign asset or foreign-account signing authority?","answer_type":"yes_no","options":["yes","no"]},
      {"code":"CONFIRM_FOREIGN_INCOME","title":"Confirm foreign income","question":"Did you receive income from a source outside India?","answer_type":"yes_no","options":["yes","no"]},
      {"code":"CONFIRM_COMPANY_DIRECTOR_STATUS","title":"Confirm company-director status","question":"Were you a director in a company at any time during the year?","answer_type":"yes_no","options":["yes","no"]},
      {"code":"CONFIRM_UNLISTED_EQUITY","title":"Confirm unlisted-equity holdings","question":"Did you hold unlisted equity shares at any time during the year?","answer_type":"yes_no","options":["yes","no"]},
      {"code":"CONFIRM_BUSINESS_INCOME","title":"Confirm business income","question":"Did you have any business income?","answer_type":"yes_no","options":["yes","no"]},
      {"code":"CONFIRM_PROFESSIONAL_INCOME","title":"Confirm professional income","question":"Did you have any professional income?","answer_type":"yes_no","options":["yes","no"]},
      {"code":"CONFIRM_BROUGHT_FORWARD_LOSS","title":"Confirm brought-forward losses","question":"Do you have a brought-forward loss from an earlier year?","answer_type":"yes_no","options":["yes","no"]},
      {"code":"CONFIRM_LOSS_CARRY_FORWARD","title":"Confirm loss carry-forward","question":"Does any current-year loss need to be carried forward?","answer_type":"yes_no","options":["yes","no"]},
      {"code":"CONFIRM_AGRICULTURAL_INCOME","title":"Confirm agricultural income","question":"Was agricultural income more than ₹5,000?","answer_type":"yes_no","options":["yes","no"]},
      {"code":"CONFIRM_TDS_194N","title":"Confirm section 194N TDS","question":"Was any tax deducted under section 194N?","answer_type":"yes_no","options":["yes","no"]},
      {"code":"CONFIRM_DEFERRED_ESOP_TAX","title":"Confirm deferred ESOP tax","question":"Was tax on eligible-startup ESOP income deferred?","answer_type":"yes_no","options":["yes","no"]},
    ]

    def _profile(self,user_id):
        value=self.db.scalar(select(TaxProfile).where(TaxProfile.user_id==user_id))
        if not value:raise AppError("TAX_PROFILE_REQUIRED","Complete your tax profile first.",409)
        return value

    def sync(self,user_id:str):
        profile=self._profile(user_id);canonical=CanonicalTaxDataService(self.db).rebuild(user_id)
        docs=list(self.db.scalars(select(Document).where(Document.user_id==user_id,Document.processing_status.in_([ProcessingStatus.PROCESSED,ProcessingStatus.NEEDS_REVIEW]))))
        kinds={x.document_type for x in docs}
        activity=self.db.scalar(select(NormalizedTaxItem.id).where(NormalizedTaxItem.user_id==user_id,NormalizedTaxItem.financial_year==profile.financial_year,NormalizedTaxItem.item_type.in_([NormalizedItemType.SECURITIES_TRANSACTION,NormalizedItemType.MUTUAL_FUND_TRANSACTION]))) is not None
        capital_review=self.db.scalar(select(CapitalGainsItem.id).where(CapitalGainsItem.user_id==user_id,CapitalGainsItem.financial_year==profile.financial_year,CapitalGainsItem.needs_review.is_(True))) is not None
        latest_calc=self.db.scalar(select(TaxCalculationRun).where(TaxCalculationRun.user_id==user_id,TaxCalculationRun.financial_year==profile.financial_year).order_by(TaxCalculationRun.created_at.desc()))
        latest_rec=self.db.scalar(select(ReconciliationRun).where(ReconciliationRun.user_id==user_id,ReconciliationRun.financial_year==profile.financial_year).order_by(ReconciliationRun.created_at.desc()))
        present={x.item_type for x in canonical if x.canonical_amount is not None}
        session=self.db.scalar(select(PreparationSession).where(PreparationSession.user_id==user_id,PreparationSession.financial_year==profile.financial_year).order_by(PreparationSession.created_at.desc()))
        answered=set(self.db.scalars(select(PreparationAnswer.question_code).where(PreparationAnswer.preparation_session_id==session.id))) if session else set()
        questions=list(self.ELIGIBILITY_QUESTIONS)
        if profile.has_house_property:questions += [{"code":"CONFIRM_HOUSE_PROPERTY_COUNT","title":"Confirm house-property count","question":"How many house properties had reportable income?","answer_type":"integer","options":[]},{"code":"CONFIRM_HOUSE_PROPERTY_LOSS","title":"Confirm house-property loss","question":"Was there a house-property loss?","answer_type":"yes_no","options":["yes","no"]}]
        state={"form16":DocumentType.FORM_16 in kinds,"form26as":DocumentType.FORM_26AS in kinds,"capital_statement":DocumentType.CAPITAL_GAINS_STATEMENT in kinds,
            "investment_activity":activity or profile.has_stocks or profile.has_mutual_funds or profile.has_capital_gains,"capital_review":capital_review,
            "conflicts":[x.item_type for x in canonical if x.status==CanonicalValueStatus.CONFLICTED],"home_loan_missing":profile.has_home_loan and NormalizedItemType.HOUSE_PROPERTY_RELATED not in present,
            "health_missing":profile.has_health_insurance and not any(x.item_subtype=="80D" for x in canonical),"calculation_stale":bool(latest_calc and latest_calc.is_stale),
            "reconciliation_issue":bool(latest_rec and (latest_rec.warning_count or latest_rec.error_count)),"eligibility_questions":[x for x in questions if x["code"] not in answered]}
        desired=PreparationRuleEngine().evaluate(state);desired_codes={x["requirement_code"] for x in desired}
        current={x.requirement_code:x for x in self.db.scalars(select(PreparationRequirement).where(PreparationRequirement.user_id==user_id,PreparationRequirement.financial_year==profile.financial_year))}
        for spec in desired:
            row=current.get(spec["requirement_code"])
            if row:
                for key,value in spec.items():setattr(row,key,value)
                if row.status in {RequirementStatus.RESOLVED,RequirementStatus.NOT_APPLICABLE}:row.status=RequirementStatus.OPEN;row.resolved_at=None
            else:
                spec.pop("status",None);self.db.add(PreparationRequirement(user_id=user_id,financial_year=profile.financial_year,assessment_year=profile.assessment_year,status=RequirementStatus.OPEN,**spec))
        for code,row in current.items():
            if code not in desired_codes and row.status==RequirementStatus.OPEN:row.status=RequirementStatus.RESOLVED;row.resolved_at=datetime.now(UTC)
        self.db.commit();return self.requirements(user_id,sync=False)

    def requirements(self,user_id,sync=True):
        profile=self._profile(user_id)
        if sync:return self.sync(user_id)
        values=list(self.db.scalars(select(PreparationRequirement).where(PreparationRequirement.user_id==user_id,PreparationRequirement.financial_year==profile.financial_year)))
        return sorted(values,key=lambda x:(x.status!=RequirementStatus.OPEN,self.ORDER[x.priority],x.created_at))

    def next(self,user_id):return next((x for x in self.sync(user_id) if x.status==RequirementStatus.OPEN),None)

    def start(self,user_id):
        profile=self._profile(user_id)
        session=self.db.scalar(select(PreparationSession).where(PreparationSession.user_id==user_id,PreparationSession.financial_year==profile.financial_year,PreparationSession.status.in_([PreparationStatus.IN_PROGRESS,PreparationStatus.NEEDS_REVIEW,PreparationStatus.READY_FOR_NEXT_STAGE])).order_by(PreparationSession.created_at.desc()))
        if not session:session=PreparationSession(user_id=user_id,financial_year=profile.financial_year,assessment_year=profile.assessment_year,status=PreparationStatus.IN_PROGRESS,metadata_json={});self.db.add(session);self.db.commit();self.db.refresh(session)
        reqs=self.sync(user_id);session.status=PreparationStatus.NEEDS_REVIEW if any(x.priority==RequirementPriority.BLOCKING and x.status==RequirementStatus.OPEN for x in reqs) else PreparationStatus.READY_FOR_NEXT_STAGE;self.db.commit();return session

    def summary(self,user_id):
        session=self.start(user_id);requirements=self.requirements(user_id,sync=False);open_items=[x for x in requirements if x.status==RequirementStatus.OPEN]
        return {"session":session,"requirements":requirements,"next_action":open_items[0] if open_items else None,"blocking_count":sum(x.priority==RequirementPriority.BLOCKING for x in open_items),"open_count":len(open_items),"ready":not any(x.priority==RequirementPriority.BLOCKING for x in open_items)}

    def resolve(self,user_id,requirement_id):
        row=self.db.scalar(select(PreparationRequirement).where(PreparationRequirement.id==requirement_id,PreparationRequirement.user_id==user_id))
        if not row:raise AppError("PREPARATION_REQUIREMENT_NOT_FOUND","Preparation requirement was not found.",404)
        row.status=RequirementStatus.DISMISSED;row.resolved_at=datetime.now(UTC);self.db.commit();self.db.refresh(row);return row

    def answer(self,user_id,question_code,value):
        profile=self._profile(user_id);session=self.start(user_id)
        question=next((x for x in self.ELIGIBILITY_QUESTIONS if x["code"]==question_code),None)
        if not question and question_code in {"CONFIRM_HOUSE_PROPERTY_COUNT","CONFIRM_HOUSE_PROPERTY_LOSS"} and profile.has_house_property:
            question={"answer_type":"integer" if question_code.endswith("COUNT") else "yes_no","options":[] if question_code.endswith("COUNT") else ["yes","no"]}
        if not question:raise AppError("PREPARATION_QUESTION_NOT_FOUND","Eligibility question was not found or is not applicable.",404)
        if question["answer_type"] in {"yes_no","choice"} and value not in question["options"]:raise AppError("INVALID_PREPARATION_ANSWER","Select one of the allowed answers.",422)
        if question["answer_type"]=="integer":
            try:value=int(value)
            except (TypeError,ValueError):raise AppError("INVALID_PREPARATION_ANSWER","Enter a whole-number property count.",422)
            if value<0 or value>100:raise AppError("INVALID_PREPARATION_ANSWER","House-property count is outside the supported range.",422)
        row=self.db.scalar(select(PreparationAnswer).where(PreparationAnswer.preparation_session_id==session.id,PreparationAnswer.question_code==question_code))
        if row:row.answer_value_json={"value":value};row.answer_type=question["answer_type"];row.status="confirmed"
        else:self.db.add(PreparationAnswer(preparation_session_id=session.id,user_id=user_id,question_code=question_code,answer_type=question["answer_type"],answer_value_json={"value":value},status="confirmed"))
        self.db.execute(update(ITRFormRecommendation).where(ITRFormRecommendation.user_id==user_id).values(is_stale=True,status=ITRRecommendationStatus.STALE))
        self.db.execute(update(ITRDraft).where(ITRDraft.user_id==user_id).values(is_stale=True,status=ITRDraftStatus.STALE,validation_status="stale"))
        self.db.commit();self.sync(user_id);return {"question_code":question_code,"value":value,"status":"confirmed"}

    def eligibility_questions(self,user_id):
        self.sync(user_id);profile=self._profile(user_id);session=self.db.scalar(select(PreparationSession).where(PreparationSession.user_id==user_id,PreparationSession.financial_year==profile.financial_year).order_by(PreparationSession.created_at.desc()))
        answers={x.question_code:x.answer_value_json.get("value") for x in self.db.scalars(select(PreparationAnswer).where(PreparationAnswer.preparation_session_id==session.id))} if session else {}
        applicable=list(self.ELIGIBILITY_QUESTIONS)
        if profile.has_house_property:applicable += [{"code":"CONFIRM_HOUSE_PROPERTY_COUNT","title":"Confirm house-property count","question":"How many house properties had reportable income?","answer_type":"integer","options":[]},{"code":"CONFIRM_HOUSE_PROPERTY_LOSS","title":"Confirm house-property loss","question":"Was there a house-property loss?","answer_type":"yes_no","options":["yes","no"]}]
        return [{**x,"answer":answers.get(x["code"]),"answered":x["code"] in answers} for x in applicable]
