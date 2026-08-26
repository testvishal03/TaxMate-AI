from app.models import Document, ProcessingStatus, TaxProfile
from app.schemas import ReadinessItem, ReadinessOut


DISCLAIMER = "This readiness score is a preparation indicator only. It does not confirm that your income-tax return is complete, accurate, or ready for submission."


class ReadinessService:
    def calculate(self, profile: TaxProfile | None, documents: list[Document]) -> ReadinessOut:
        form16s = [d for d in documents if d.document_type.value == "FORM_16"]
        items = [
            ReadinessItem(label="Tax profile completed", complete=profile is not None, detail="Your questionnaire has been saved." if profile else "Complete the tax questionnaire."),
            ReadinessItem(label="Form 16 uploaded", complete=bool(form16s), detail="A Form 16 is available." if form16s else "Upload your Form 16 PDF."),
            ReadinessItem(label="Form 16 processed", complete=any(d.processing_status in {ProcessingStatus.PROCESSED, ProcessingStatus.NEEDS_REVIEW} for d in form16s), detail="Extraction is available." if any(d.processing_status in {ProcessingStatus.PROCESSED, ProcessingStatus.NEEDS_REVIEW} for d in form16s) else "Process the uploaded Form 16."),
            ReadinessItem(label="AIS reviewed", complete=bool(profile and profile.has_ais), detail="Marked as available." if profile and profile.has_ais else "AIS has not been marked as reviewed."),
            ReadinessItem(label="Form 26AS reviewed", complete=bool(profile and profile.has_form26as), detail="Marked as checked." if profile and profile.has_form26as else "Form 26AS has not been marked as reviewed."),
        ]
        return ReadinessOut(score=round(sum(i.complete for i in items) / len(items) * 100), items=items, disclaimer=DISCLAIMER)

