import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import (AmountSemantic, CanonicalTaxValue, CanonicalValueStatus, CorrectionReason, CorrectionStatus,
                        Document, DocumentType, Form16Extraction, NormalizedItemType, NormalizedTaxItem,
                        ProcessingStatus, ReconciliationRun, TaxCalculationRun, TaxDataAuditEvent, TaxProfile,
                        ITRDraft, ITRDraftStatus, ITRFormRecommendation, ITRRecommendationStatus,
                        TaxValueCorrection)


class CanonicalTaxDataService:
    def __init__(self, db: Session): self.db=db

    def period(self, user_id: str) -> tuple[str,str]:
        profile=self.db.scalar(select(TaxProfile).where(TaxProfile.user_id==user_id))
        if not profile: raise AppError("TAX_PROFILE_REQUIRED","Complete your tax profile first.",409)
        return profile.financial_year,profile.assessment_year

    def rebuild(self, user_id: str) -> list[CanonicalTaxValue]:
        fy,ay=self.period(user_id)
        documents=list(self.db.scalars(select(Document).where(Document.user_id==user_id,Document.processing_status.in_([ProcessingStatus.PROCESSED,ProcessingStatus.NEEDS_REVIEW])).order_by(Document.uploaded_at.desc())))
        latest={}
        for document in documents:latest.setdefault(document.document_type,document.id)
        rows=list(self.db.scalars(select(NormalizedTaxItem).where(NormalizedTaxItem.user_id==user_id,NormalizedTaxItem.financial_year==fy,NormalizedTaxItem.source_document_id.in_(list(latest.values()) or ["-"]))))
        grouped={}
        for row in rows:
            key=(row.item_type,row.item_subtype or "aggregate")
            grouped.setdefault(key,{}).setdefault(row.source_document_id,[]).append(row)
        existing={(x.item_type,x.item_subtype):x for x in self.db.scalars(select(CanonicalTaxValue).where(CanonicalTaxValue.user_id==user_id,CanonicalTaxValue.financial_year==fy))}
        desired_keys=set(grouped)
        for key,by_document in grouped.items():
            current=existing.get(key)
            if current and current.status in {CanonicalValueStatus.USER_CONFIRMED,CanonicalValueStatus.USER_CORRECTED}:
                continue
            candidates=[]
            for document_id,items in by_document.items():
                candidates.append({"document_id":document_id,"source_type":items[0].source_document_type.value,
                    "amount":sum((x.amount or Decimal("0")) for x in items),"confidence":min(x.confidence for x in items),
                    "record_ids":[x.id for x in items],"extraction_id":items[0].source_extraction_id})
            amounts={str(x["amount"]):x["amount"] for x in candidates}
            selected=max(candidates,key=lambda x:(x["confidence"],x["source_type"]=="FORM_26AS"))
            conflict=len(amounts)>1
            value=current or CanonicalTaxValue(user_id=user_id,financial_year=fy,assessment_year=ay,item_type=key[0],item_subtype=key[1])
            value.canonical_amount=None if conflict else selected["amount"]
            value.amount_semantic=by_document[selected["document_id"]][0].amount_semantic
            value.source_type="conflict" if conflict else selected["source_type"]
            value.source_document_id=None if conflict else selected["document_id"]
            value.source_extraction_id=None if conflict else selected["extraction_id"]
            value.source_record_id=None if conflict else selected["record_ids"][0]
            value.selection_reason="Different source totals require confirmation." if conflict else "Selected from the best available processed source."
            value.status=CanonicalValueStatus.CONFLICTED if conflict else CanonicalValueStatus.SYSTEM_SELECTED
            value.confidence=Decimal("0") if conflict else selected["confidence"]
            value.user_confirmed=False
            value.metadata_json={"candidates":[{**x,"amount":str(x["amount"]),"confidence":str(x["confidence"])} for x in candidates]}
            if not current:self.db.add(value)
        # A profile salary is a fallback only when documents do not provide salary.
        profile=self.db.scalar(select(TaxProfile).where(TaxProfile.user_id==user_id))
        salary_key=(NormalizedItemType.SALARY,"aggregate")
        if profile and profile.annual_salary is not None and salary_key not in grouped:
            desired_keys.add(salary_key);current=existing.get(salary_key)
            if not current or current.status not in {CanonicalValueStatus.USER_CONFIRMED,CanonicalValueStatus.USER_CORRECTED}:
                value=current or CanonicalTaxValue(user_id=user_id,financial_year=fy,assessment_year=ay,item_type=NormalizedItemType.SALARY,item_subtype="aggregate")
                value.canonical_amount=profile.annual_salary;value.amount_semantic=AmountSemantic.SALARY;value.source_type="tax_profile";value.source_document_id=None;value.source_extraction_id=None;value.source_record_id=None;value.selection_reason="No processed salary document; using the user-entered profile amount.";value.status=CanonicalValueStatus.SYSTEM_SELECTED;value.confidence=Decimal("0.70");value.user_confirmed=False;value.metadata_json={}
                if not current:self.db.add(value)
        # Form 16 deduction fields are canonical correction targets even though they are not income items.
        form16=self.db.execute(select(Form16Extraction,Document).join(Document,Document.id==Form16Extraction.document_id).where(Document.user_id==user_id,Form16Extraction.financial_year==fy,Document.processing_status.in_([ProcessingStatus.PROCESSED,ProcessingStatus.NEEDS_REVIEW])).order_by(Document.uploaded_at.desc())).first()
        if form16:
            extraction,document=form16
            for subtype,field in (("80C","section_80c"),("80CCD_1B","section_80ccd_1b"),("80D","section_80d"),("PROFESSIONAL_TAX","professional_tax")):
                amount=getattr(extraction,field)
                key=(NormalizedItemType.UNKNOWN,subtype);current=existing.get(key)
                if amount is not None:desired_keys.add(key)
                if amount is None or (current and current.status in {CanonicalValueStatus.USER_CONFIRMED,CanonicalValueStatus.USER_CORRECTED}):continue
                value=current or CanonicalTaxValue(user_id=user_id,financial_year=fy,assessment_year=ay,item_type=NormalizedItemType.UNKNOWN,item_subtype=subtype)
                value.canonical_amount=amount;value.amount_semantic=AmountSemantic.UNKNOWN;value.source_type=DocumentType.FORM_16.value;value.source_document_id=document.id;value.source_extraction_id=extraction.id;value.source_record_id=None;value.selection_reason=f"Selected Form 16 field {field}.";value.status=CanonicalValueStatus.SYSTEM_SELECTED;value.confidence=extraction.confidence_score;value.user_confirmed=False;value.metadata_json={"field":field}
                if not current:self.db.add(value)
        for key,value in existing.items():
            if key not in desired_keys and value.status not in {CanonicalValueStatus.USER_CONFIRMED,CanonicalValueStatus.USER_CORRECTED}:
                self.db.delete(value)
        self.db.flush()
        return self.list(user_id, rebuild=False)

    def list(self,user_id: str,rebuild: bool=True) -> list[CanonicalTaxValue]:
        fy,_=self.period(user_id)
        if rebuild:self.rebuild(user_id)
        return list(self.db.scalars(select(CanonicalTaxValue).where(CanonicalTaxValue.user_id==user_id,CanonicalTaxValue.financial_year==fy).order_by(CanonicalTaxValue.item_type,CanonicalTaxValue.item_subtype)))

    def fingerprint(self,user_id: str) -> str:
        payload=[{"id":x.id,"type":x.item_type.value,"subtype":x.item_subtype,"amount":str(x.canonical_amount) if x.canonical_amount is not None else None,"status":x.status.value,"updated":x.updated_at.isoformat() if x.updated_at else None} for x in self.list(user_id)]
        return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()

    def get_owned(self,user_id: str,value_id: str) -> CanonicalTaxValue:
        value=self.db.scalar(select(CanonicalTaxValue).where(CanonicalTaxValue.id==value_id,CanonicalTaxValue.user_id==user_id))
        if not value:raise AppError("CANONICAL_VALUE_NOT_FOUND","Canonical tax value was not found.",404)
        return value

    def confirm(self,user_id: str,value_id: str,confirmed_amount: Decimal | None=None,source_document_id: str | None=None):
        value=self.get_owned(user_id,value_id);before=self._snapshot(value)
        if source_document_id:
            candidate=next((x for x in value.metadata_json.get("candidates",[]) if x.get("document_id")==source_document_id),None)
            if not candidate:raise AppError("INVALID_CANONICAL_SOURCE","That source is not a candidate for this value.",422)
            confirmed_amount=Decimal(candidate["amount"]);value.source_document_id=source_document_id;value.source_type=candidate["source_type"]
        if confirmed_amount is not None:value.canonical_amount=confirmed_amount
        if value.canonical_amount is None:raise AppError("CONFIRMED_AMOUNT_REQUIRED","Select a source or provide the confirmed amount.",422)
        value.status=CanonicalValueStatus.USER_CONFIRMED;value.user_confirmed=True;value.selection_reason="Confirmed by the user."
        self._audit(user_id,"canonical_value_confirmed",value,before,"User confirmation");self._mark_stale(user_id);self.db.commit();self.db.refresh(value);return value

    def correct(self,user_id: str,value_id: str,amount: Decimal,reason: CorrectionReason,explanation: str | None,supporting_document_id: str | None):
        value=self.get_owned(user_id,value_id)
        if supporting_document_id and not self.db.scalar(select(Document.id).where(Document.id==supporting_document_id,Document.user_id==user_id)):
            raise AppError("DOCUMENT_NOT_FOUND","Supporting document was not found.",404)
        before=self._snapshot(value)
        for old in self.db.scalars(select(TaxValueCorrection).where(TaxValueCorrection.canonical_tax_value_id==value.id,TaxValueCorrection.status==CorrectionStatus.ACCEPTED)):
            old.status=CorrectionStatus.SUPERSEDED
        correction=TaxValueCorrection(user_id=user_id,canonical_tax_value_id=value.id,original_value=value.canonical_amount,corrected_value=amount,correction_reason=reason,explanation=explanation,supporting_document_id=supporting_document_id,status=CorrectionStatus.ACCEPTED)
        self.db.add(correction);value.canonical_amount=amount;value.status=CanonicalValueStatus.USER_CORRECTED;value.user_confirmed=True;value.source_type="user_correction";value.selection_reason="Corrected by the user with an auditable reason."
        self._audit(user_id,"canonical_value_corrected",value,before,reason.value);self._mark_stale(user_id);self.db.commit();self.db.refresh(value);return value

    def _snapshot(self,value):return {"amount":str(value.canonical_amount) if value.canonical_amount is not None else None,"status":value.status.value,"source_type":value.source_type}
    def _audit(self,user_id,event_type,value,before,reason):
        self.db.add(TaxDataAuditEvent(user_id=user_id,event_type=event_type,entity_type="canonical_tax_value",entity_id=value.id,before_json=before,after_json=self._snapshot(value),reason=reason))
    def _mark_stale(self,user_id):
        self.db.execute(update(TaxCalculationRun).where(TaxCalculationRun.user_id==user_id).values(is_stale=True))
        self.db.execute(update(ReconciliationRun).where(ReconciliationRun.user_id==user_id).values(is_stale=True))
        self.db.execute(update(ITRFormRecommendation).where(ITRFormRecommendation.user_id==user_id).values(is_stale=True,status=ITRRecommendationStatus.STALE))
        self.db.execute(update(ITRDraft).where(ITRDraft.user_id==user_id).values(is_stale=True,status=ITRDraftStatus.STALE,validation_status="stale"))
        from app.models import ITRSchemaMappedDraft
        self.db.execute(update(ITRSchemaMappedDraft).where(ITRSchemaMappedDraft.user_id==user_id).values(is_stale=True,status="stale",compatibility_status="not_assessed"))
