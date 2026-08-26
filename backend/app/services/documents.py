import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import log_event
from app.explanations import TaxExplanationService
from app.models import (Document, DocumentExtractedField, DocumentType,
                        DocumentValidationResult, Form16Extraction, ProcessingStatus, Severity)
from app.models.entities import MONEY_FIELDS
from app.parsers import Form16Parser
from app.repositories import DocumentRepository
from app.schemas import ExtractionOut
from app.storage import LocalDocumentStorage
from app.utils.privacy import mask_pan, mask_tan
from app.validators import Form16Validator


class DocumentService:
    def __init__(self, db: Session):
        self.db, self.repo = db, DocumentRepository(db)
        self.storage = LocalDocumentStorage(get_settings().upload_dir)

    def upload(self, user_id: str, filename: str, content_type: str, content: bytes) -> Document:
        settings = get_settings()
        safe_name = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(filename or "form16.pdf").name)[:255]
        if not safe_name.lower().endswith(".pdf") or content_type not in {"application/pdf", "application/x-pdf"}:
            raise AppError("INVALID_DOCUMENT_TYPE", "Form 16 must be a PDF file.", 415)
        if len(content) > settings.max_upload_size_mb * 1024 * 1024:
            raise AppError("DOCUMENT_TOO_LARGE", f"Maximum upload size is {settings.max_upload_size_mb} MB.", 413)
        if not content.startswith(b"%PDF-"):
            raise AppError("INVALID_PDF", "The uploaded file is not a valid PDF.", 415)
        stored = f"{uuid.uuid4()}.pdf"
        path = self.storage.save(stored, content)
        document = Document(user_id=user_id, document_type=DocumentType.FORM_16, original_filename=safe_name, stored_filename=stored, file_path=str(path), mime_type="application/pdf", file_size=len(content))
        try:
            self.db.add(document); self.db.commit(); self.db.refresh(document)
        except Exception:
            self.db.rollback(); self.storage.delete(stored); raise
        log_event("document_uploaded", user_id=user_id, document_id=document.id)
        return document

    def get(self, document_id: str, user_id: str) -> Document:
        document = self.repo.owned(document_id, user_id)
        if not document: raise AppError("DOCUMENT_NOT_FOUND", "Document was not found.", 404)
        return document

    def delete(self, document_id: str, user_id: str) -> None:
        document = self.get(document_id, user_id)
        stored = document.stored_filename
        self.db.delete(document); self.db.commit(); self.storage.delete(stored)


class DocumentProcessingService(DocumentService):
    def process(self, document_id: str, user_id: str) -> Document:
        document = self.get(document_id, user_id)
        parser = Form16Parser(); document.processing_status = ProcessingStatus.PROCESSING; document.processing_error_code = None
        self.db.commit(); log_event("document_processing_started", user_id=user_id, document_id=document.id)
        try:
            text, pages = parser.extract_text(document.file_path)
            if len(text.strip()) < 100:
                document.processing_status = ProcessingStatus.NEEDS_REVIEW
                document.processing_error_code = "SCANNED_PDF_NOT_SUPPORTED"
                document.processed_at = datetime.now(UTC); self.db.commit(); return document
            parsed = parser.parse(text, pages)
            if parsed.detection_confidence < .5:
                raise AppError("NOT_FORM16", "This PDF does not appear to be a Form 16.", 422)
            issues = Form16Validator().validate(parsed)
            existing = document.extraction
            if existing:
                self.db.execute(delete(DocumentValidationResult).where(DocumentValidationResult.document_id == document.id))
                self.db.execute(delete(DocumentExtractedField).where(DocumentExtractedField.document_id == document.id))
                extraction = existing
            else:
                extraction = Form16Extraction(document_id=document.id, user_id=user_id); self.db.add(extraction)
            for name in ("employee_name", "employer_name", "employer_tan", "financial_year", "assessment_year"):
                setattr(extraction, name, parsed.fields[name].normalized_value if name in parsed.fields else None)
            extraction.employee_pan_protected = parsed.fields.get("employee_pan").normalized_value if parsed.fields.get("employee_pan") else None
            for name in MONEY_FIELDS:
                setattr(extraction, name, Decimal(parsed.fields[name].normalized_value) if name in parsed.fields else None)
            confidences = [f.confidence for f in parsed.fields.values()]
            extraction.confidence_score = Decimal(str(round((sum(confidences) / len(confidences)) if confidences else 0, 4)))
            extraction.raw_text = text
            extraction.raw_extraction_json = {"parser": parser.VERSION, "detection_confidence": parsed.detection_confidence}
            self.db.flush()
            for field in parsed.fields.values():
                stored_value = mask_pan(field.normalized_value) if field.name == "employee_pan" else field.normalized_value
                self.db.add(DocumentExtractedField(document_id=document.id, field_name=field.name, field_value=stored_value, normalized_value=stored_value, confidence=Decimal(str(field.confidence)), source_text=field.source_text.replace(field.raw_value, mask_pan(field.raw_value) or "") if field.name == "employee_pan" else field.source_text, page_number=field.page_number, needs_review=field.needs_review, metadata_json={"parser": parser.VERSION, "strategy": "nearby-label", "currency_normalized": field.name in MONEY_FIELDS}))
            for issue in issues:
                self.db.add(DocumentValidationResult(document_id=document.id, extraction_id=extraction.id, severity=Severity(issue.severity), code=issue.code, field_name=issue.field_name, message=issue.message, metadata_json={}))
            needs_review = extraction.confidence_score < Decimal("0.75") or any(i.severity in {"warning", "error"} for i in issues)
            document.processing_status = ProcessingStatus.NEEDS_REVIEW if needs_review else ProcessingStatus.PROCESSED
            document.processed_at = datetime.now(UTC); self.db.commit(); self.db.refresh(document)
            log_event("document_processing_completed", user_id=user_id, document_id=document.id)
            return document
        except AppError as exc:
            self.db.rollback(); document = self.get(document_id, user_id); document.processing_status = ProcessingStatus.FAILED; document.processing_error_code = exc.code; self.db.commit(); raise
        except Exception as exc:
            self.db.rollback(); document = self.get(document_id, user_id); document.processing_status = ProcessingStatus.FAILED; document.processing_error_code = "DOCUMENT_PROCESSING_FAILED"; self.db.commit(); log_event("document_processing_failed", user_id=user_id, document_id=document.id)
            raise AppError("DOCUMENT_PROCESSING_FAILED", "We couldn't process this Form 16.", 422) from exc

    def extraction_response(self, document_id: str, user_id: str) -> ExtractionOut:
        document = self.get(document_id, user_id)
        extraction = document.extraction
        if not extraction: raise AppError("EXTRACTION_NOT_FOUND", "Process this document before viewing extraction.", 404)
        values = {name: getattr(extraction, name) for name in MONEY_FIELDS}
        return ExtractionOut(document_id=document.id, employee_name=extraction.employee_name, employee_pan_masked=mask_pan(extraction.employee_pan_protected), employer_name=extraction.employer_name, employer_tan_masked=mask_tan(extraction.employer_tan), financial_year=extraction.financial_year, assessment_year=extraction.assessment_year, values=values, confidence_score=extraction.confidence_score, fields=document.extracted_fields, validations=document.validation_results, explanations=TaxExplanationService().all())

