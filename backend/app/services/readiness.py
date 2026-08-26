from app.models import Document, DocumentType, ProcessingStatus, ReconciliationRun, TaxProfile
from app.schemas import ReadinessItem, ReadinessOut


DISCLAIMER = "This readiness score is a preparation indicator only. It does not confirm that your income-tax return is complete, accurate, or ready for submission."


class ReadinessService:
    def calculate(self, profile: TaxProfile | None, documents: list[Document], reconciliation: ReconciliationRun | None = None) -> ReadinessOut:
        form16s = [d for d in documents if d.document_type.value == "FORM_16"]
        processed=lambda kind:any(d.document_type==kind and d.processing_status in {ProcessingStatus.PROCESSED,ProcessingStatus.NEEDS_REVIEW} for d in documents)
        items = [
            ReadinessItem(label="Tax profile completed", complete=profile is not None, detail="Your questionnaire has been saved." if profile else "Complete the tax questionnaire."),
            ReadinessItem(label="Form 16 uploaded", complete=bool(form16s), detail="A Form 16 is available." if form16s else "Upload your Form 16 PDF."),
            ReadinessItem(label="Form 16 processed", complete=any(d.processing_status in {ProcessingStatus.PROCESSED, ProcessingStatus.NEEDS_REVIEW} for d in form16s), detail="Extraction is available." if any(d.processing_status in {ProcessingStatus.PROCESSED, ProcessingStatus.NEEDS_REVIEW} for d in form16s) else "Process the uploaded Form 16."),
            ReadinessItem(label="AIS processed", complete=processed(DocumentType.AIS), detail="AIS extraction is available." if processed(DocumentType.AIS) else "Upload and process AIS."),
            ReadinessItem(label="Form 26AS processed", complete=processed(DocumentType.FORM_26AS), detail="Form 26AS extraction is available." if processed(DocumentType.FORM_26AS) else "Upload and process Form 26AS."),
            ReadinessItem(label="Reconciliation completed", complete=reconciliation is not None and reconciliation.status=="completed", detail="Tax data checks have run." if reconciliation else "Run the tax data check."),
            ReadinessItem(label="Reconciliation warnings resolved", complete=bool(reconciliation and reconciliation.warning_count==0 and reconciliation.error_count==0), detail="No reconciliation warnings remain." if reconciliation and reconciliation.warning_count==0 else "Review reconciliation warnings."),
        ]
        return ReadinessOut(score=round(sum(i.complete for i in items) / len(items) * 100), items=items, disclaimer=DISCLAIMER)
