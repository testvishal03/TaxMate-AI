from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.logging import log_event
from app.models import (Document, DocumentType, NormalizedItemType, NormalizedTaxItem,
    ProcessingStatus, ReconciliationResult, ReconciliationRun, ReconciliationStatus, Severity)
from app.repositories import TaxProfileRepository
from app.utils.identity import organizations_match
from app.services.canonical_tax_data import CanonicalTaxDataService

ABSOLUTE_AMOUNT_TOLERANCE = Decimal("0.50")  # conservative rounding tolerance only


class TaxReconciliationService:
    def __init__(self, db: Session): self.db=db
    def _latest_documents(self,user_id:str)->dict[DocumentType,Document]:
        docs=list(self.db.scalars(select(Document).where(Document.user_id==user_id,Document.processing_status.in_([ProcessingStatus.PROCESSED,ProcessingStatus.NEEDS_REVIEW])).order_by(Document.uploaded_at.desc())))
        latest={}
        for d in docs: latest.setdefault(d.document_type,d)
        return latest
    def run(self,user_id:str)->ReconciliationRun:
        profile=TaxProfileRepository(self.db).for_user(user_id)
        if not profile:raise AppError("RECONCILIATION_DOCUMENTS_MISSING","Complete your tax profile first.",422)
        latest=self._latest_documents(user_id); required={DocumentType.FORM_16,DocumentType.AIS,DocumentType.FORM_26AS}
        if not required.issubset(latest):raise AppError("RECONCILIATION_DOCUMENTS_MISSING","Process Form 16, AIS, and Form 26AS before running reconciliation.",422)
        ids=[latest[t].id for t in required]
        items=list(self.db.scalars(select(NormalizedTaxItem).where(NormalizedTaxItem.user_id==user_id,NormalizedTaxItem.source_document_id.in_(ids))))
        self.db.execute(delete(ReconciliationRun).where(ReconciliationRun.user_id==user_id,ReconciliationRun.financial_year==profile.financial_year))
        fingerprint=CanonicalTaxDataService(self.db).fingerprint(user_id)
        run=ReconciliationRun(user_id=user_id,financial_year=profile.financial_year,assessment_year=profile.assessment_year,status="processing",canonical_data_fingerprint=fingerprint,is_stale=False);self.db.add(run);self.db.flush()
        years={i.financial_year for i in items if i.financial_year}
        if years and years != {profile.financial_year}:
            self._add(run,NormalizedItemType.UNKNOWN,None,None,ReconciliationStatus.NOT_COMPARABLE,Severity.ERROR,"SOURCE_YEAR_MISMATCH",f"The processed documents do not all belong to financial year {profile.financial_year}. Their amounts were not compared.",True)
        else:
            self._compare(run,items,NormalizedItemType.SALARY,DocumentType.FORM_16,DocumentType.AIS,"SALARY")
            self._compare(run,items,NormalizedItemType.TDS,DocumentType.FORM_16,DocumentType.FORM_26AS,"TDS")
            for item_type,code,label in [(NormalizedItemType.BANK_INTEREST,"AIS_BANK_INTEREST_ADDITIONAL","bank interest"),(NormalizedItemType.DEPOSIT_INTEREST,"AIS_DEPOSIT_INTEREST_ADDITIONAL","deposit interest"),(NormalizedItemType.DIVIDEND,"AIS_DIVIDEND_ADDITIONAL","dividend")]:
                subset=[i for i in items if i.source_document_type==DocumentType.AIS and i.item_type==item_type]
                if subset:
                    amount=sum((i.amount or Decimal(0) for i in subset),Decimal(0));self._add(run,item_type,subset[0],None,ReconciliationStatus.ADDITIONAL_INFORMATION,Severity.WARNING,code,f"AIS contains {label} of ₹{amount:,.2f} that was not found in Form 16. Review this information before preparing your return.",True,amount,None)
            for item_type,code,label in [(NormalizedItemType.SECURITIES_TRANSACTION,"AIS_SECURITY_TRANSACTION_REVIEW","securities"),(NormalizedItemType.MUTUAL_FUND_TRANSACTION,"AIS_MUTUAL_FUND_TRANSACTION_REVIEW","mutual-fund")]:
                subset=[i for i in items if i.source_document_type==DocumentType.AIS and i.item_type==item_type]
                if subset:
                    amount=sum((i.amount or Decimal(0) for i in subset),Decimal(0));self._add(run,item_type,subset[0],None,ReconciliationStatus.NEEDS_REVIEW,Severity.WARNING,code,f"AIS contains {label} transactions totaling ₹{amount:,.2f}. This may be transaction value, not taxable profit; a capital-gains statement may be required later.",True,amount,None)
        self.db.flush();results=list(run.results);run.result_count=len(results);run.warning_count=sum(r.severity==Severity.WARNING for r in results);run.error_count=sum(r.severity==Severity.ERROR for r in results);run.status="completed";run.completed_at=datetime.now(UTC);self.db.commit();self.db.refresh(run);log_event("reconciliation_completed",user_id=user_id,reconciliation_run_id=run.id,result_count=run.result_count);return run
    def _compare(self,run,items,item_type,left_type,right_type,prefix):
        left=[i for i in items if i.item_type==item_type and i.source_document_type==left_type];right=[i for i in items if i.item_type==item_type and i.source_document_type==right_type]
        if not left or not right:
            status=ReconciliationStatus.MISSING_FROM_AIS if right_type==DocumentType.AIS else ReconciliationStatus.MISSING_FROM_26AS
            self._add(run,item_type,left[0] if left else None,right[0] if right else None,status,Severity.WARNING,f"{prefix}_SOURCE_MISSING",f"{prefix.title()} information was not available in both expected documents.",True);return
        if prefix=="SALARY" and organizations_match(left[0].source_name,left[0].source_identifier,right[0].source_name,right[0].source_identifier) is False:
            self._add(run,item_type,left[0],right[0],ReconciliationStatus.NEEDS_REVIEW,Severity.WARNING,"SOURCE_IDENTIFIER_MISMATCH","Employer identifiers differ between Form 16 and AIS. Please verify that the records refer to the same employer.",True);return
        a=sum((i.amount or Decimal(0) for i in left),Decimal(0));b=sum((i.amount or Decimal(0) for i in right),Decimal(0));diff=abs(a-b)
        if diff==0:status,severity,code=ReconciliationStatus.MATCHED,Severity.INFO,f"{prefix}_MATCHED"
        elif diff<=ABSOLUTE_AMOUNT_TOLERANCE:status,severity,code=ReconciliationStatus.MATCHED_WITH_TOLERANCE,Severity.INFO,f"{prefix}_MATCHED_WITH_TOLERANCE"
        else:status,severity,code=ReconciliationStatus.DIFFERENT,Severity.WARNING,f"{prefix}_AMOUNT_DIFFERENCE"
        message=(f"{prefix.title()} matches across the compared documents." if severity==Severity.INFO else f"{prefix.title()} differs: {left_type.value} shows ₹{a:,.2f}, while {right_type.value} shows ₹{b:,.2f}. Difference: ₹{diff:,.2f}. Please verify the source documents.")
        self._add(run,item_type,left[0],right[0],status,severity,code,message,severity!=Severity.INFO,a,b,diff)
    def _add(self,run,item_type,primary,comparison,status,severity,code,message,review,primary_amount=None,comparison_amount=None,difference=None):
        def source(item):
            if not item:return None
            doc=self.db.get(Document,item.source_document_id)
            return {"document_id":item.source_document_id,"document_type":item.source_document_type.value,"filename":doc.original_filename if doc else None,"page_number":item.metadata_json.get("page_number")}
        run.results.append(ReconciliationResult(user_id=run.user_id,financial_year=run.financial_year,assessment_year=run.assessment_year,item_type=item_type,primary_item_id=primary.id if primary else None,comparison_item_id=comparison.id if comparison else None,primary_document_id=primary.source_document_id if primary else None,comparison_document_id=comparison.source_document_id if comparison else None,primary_amount=primary_amount if primary_amount is not None else (primary.amount if primary else None),comparison_amount=comparison_amount if comparison_amount is not None else (comparison.amount if comparison else None),difference_amount=difference,status=status,severity=severity,code=code,message=message,confidence=Decimal("0.90"),needs_review=review,metadata_json={"primary_source":source(primary),"comparison_source":source(comparison)}))
    def latest(self,user_id:str)->ReconciliationRun:
        run=self.db.scalar(select(ReconciliationRun).where(ReconciliationRun.user_id==user_id).order_by(ReconciliationRun.created_at.desc()))
        if not run:raise AppError("RECONCILIATION_NOT_FOUND","Run reconciliation first.",404)
        return run
    def result(self,user_id:str,result_id:str)->ReconciliationResult:
        value=self.db.scalar(select(ReconciliationResult).where(ReconciliationResult.id==result_id,ReconciliationResult.user_id==user_id))
        if not value:raise AppError("RECONCILIATION_NOT_FOUND","Reconciliation result was not found.",404)
        return value
