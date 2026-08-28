import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import log_event
from app.explanations import TaxExplanationService
from app.models import (AISExtraction, AISTransaction, AmountSemantic, Document, DocumentExtractedField, DocumentType,
                        DocumentValidationResult, Form16Extraction, ProcessingStatus, Severity)
from app.models import (CapitalGainsExtraction, CapitalGainsItem, Form26ASExtraction, Form26ASTDSEntry,
                        NormalizedItemType, NormalizedTaxItem)
from app.models.entities import MONEY_FIELDS
from app.parsers import AISParser, CapitalGainsParser, Form16Parser, Form26ASParser
from app.repositories import DocumentRepository
from app.schemas import ExtractionOut
from app.storage import LocalDocumentStorage
from app.utils.privacy import mask_pan, mask_tan
from app.validators import Form16Validator


class DocumentService:
    def __init__(self, db: Session):
        self.db, self.repo = db, DocumentRepository(db)
        self.storage = LocalDocumentStorage(get_settings().upload_dir)

    def upload(self, user_id: str, filename: str, content_type: str, content: bytes, document_type: DocumentType = DocumentType.FORM_16) -> Document:
        settings = get_settings()
        safe_name = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(filename or "form16.pdf").name)[:255]
        if not safe_name.lower().endswith(".pdf") or content_type not in {"application/pdf", "application/x-pdf"}:
            raise AppError("INVALID_DOCUMENT_TYPE", "Tax documents must be uploaded as PDF files.", 415)
        if len(content) > settings.max_upload_size_mb * 1024 * 1024:
            raise AppError("DOCUMENT_TOO_LARGE", f"Maximum upload size is {settings.max_upload_size_mb} MB.", 413)
        if not content.startswith(b"%PDF-"):
            raise AppError("INVALID_PDF", "The uploaded file is not a valid PDF.", 415)
        stored = f"{uuid.uuid4()}.pdf"
        path = self.storage.save(stored, content)
        if document_type not in {DocumentType.FORM_16, DocumentType.AIS, DocumentType.FORM_26AS, DocumentType.CAPITAL_GAINS_STATEMENT}:
            raise AppError("INVALID_DOCUMENT_TYPE", "This document type is not supported yet.", 422)
        document = Document(user_id=user_id, document_type=document_type, original_filename=safe_name, stored_filename=stored, file_path=str(path), mime_type="application/pdf", file_size=len(content))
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
        if document.document_type == DocumentType.AIS:
            return self._process_ais(document, user_id)
        if document.document_type == DocumentType.FORM_26AS:
            return self._process_26as(document, user_id)
        if document.document_type == DocumentType.CAPITAL_GAINS_STATEMENT:
            return self._process_capital_gains(document, user_id)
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
            self._clear_normalized(document.id)
            if extraction.gross_salary is not None:
                self.db.add(NormalizedTaxItem(user_id=user_id, financial_year=extraction.financial_year, assessment_year=extraction.assessment_year, source_document_id=document.id, source_document_type=DocumentType.FORM_16, source_extraction_id=extraction.id, item_type=NormalizedItemType.SALARY, source_name=extraction.employer_name, source_identifier=extraction.employer_tan, amount=extraction.gross_salary, amount_semantic=AmountSemantic.SALARY, confidence=extraction.confidence_score, needs_review=False, metadata_json={"field":"gross_salary"}))
            if extraction.tds_deducted is not None:
                self.db.add(NormalizedTaxItem(user_id=user_id, financial_year=extraction.financial_year, assessment_year=extraction.assessment_year, source_document_id=document.id, source_document_type=DocumentType.FORM_16, source_extraction_id=extraction.id, item_type=NormalizedItemType.TDS, source_name=extraction.employer_name, source_identifier=extraction.employer_tan, amount=extraction.tds_deducted, amount_semantic=AmountSemantic.TAX_DEDUCTED, confidence=extraction.confidence_score, needs_review=False, metadata_json={"field":"tds_deducted"}))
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

    def _clear_normalized(self, document_id: str) -> None:
        self.db.execute(delete(NormalizedTaxItem).where(NormalizedTaxItem.source_document_id == document_id))

    def _prepare(self, document: Document, parser):
        document.processing_status=ProcessingStatus.PROCESSING; document.processing_error_code=None; self.db.commit()
        text,pages=parser.extract_text(document.file_path)
        if len(text.strip()) < 80:
            document.processing_status=ProcessingStatus.NEEDS_REVIEW; document.processing_error_code="SCANNED_PDF_NOT_SUPPORTED"; document.processed_at=datetime.now(UTC); self.db.commit(); return None
        return text,pages

    def _process_ais(self, document: Document, user_id: str) -> Document:
        try:
            parser=AISParser(); prepared=self._prepare(document,parser)
            if not prepared:return document
            text,pages=prepared; result=parser.parse(text,pages)
            if result.detection_confidence < .5: raise AppError("UNSUPPORTED_AIS_LAYOUT","This PDF does not appear to be a supported AIS.",422)
            extraction=self.db.scalar(select(AISExtraction).where(AISExtraction.document_id==document.id))
            if extraction:self.db.execute(delete(AISTransaction).where(AISTransaction.ais_extraction_id==extraction.id))
            else: extraction=AISExtraction(document_id=document.id,user_id=user_id);self.db.add(extraction)
            extraction.financial_year=result.financial_year;extraction.assessment_year=result.assessment_year;extraction.taxpayer_name=result.taxpayer_name;extraction.taxpayer_pan_protected=result.taxpayer_pan;extraction.overall_confidence=Decimal(str(result.detection_confidence));extraction.raw_text=text;extraction.raw_extraction_json={"parser":parser.VERSION};self.db.flush();self._clear_normalized(document.id)
            mapping={"salary":NormalizedItemType.SALARY,"bank_interest":NormalizedItemType.BANK_INTEREST,"deposit_interest":NormalizedItemType.DEPOSIT_INTEREST,"dividend":NormalizedItemType.DIVIDEND,"securities_transaction":NormalizedItemType.SECURITIES_TRANSACTION,"mutual_fund_transaction":NormalizedItemType.MUTUAL_FUND_TRANSACTION,"other_income":NormalizedItemType.OTHER_INCOME,"tds_related":NormalizedItemType.TDS}
            for item in result.transactions:
                row=AISTransaction(ais_extraction_id=extraction.id,document_id=document.id,user_id=user_id,category=item.category,information_source=item.information_source,source_identifier=item.source_identifier,description=item.description,reported_amount=item.reported_amount,amount_semantic=item.amount_semantic,financial_year=result.financial_year,confidence=Decimal(str(item.confidence)),needs_review=item.needs_review,source_text=item.source_text,page_number=item.page_number,metadata_json={"parser":parser.VERSION});self.db.add(row);self.db.flush()
                self.db.add(NormalizedTaxItem(user_id=user_id,financial_year=result.financial_year,assessment_year=result.assessment_year,source_document_id=document.id,source_document_type=DocumentType.AIS,source_extraction_id=extraction.id,source_record_id=row.id,item_type=mapping.get(item.category.value,NormalizedItemType.UNKNOWN),source_name=item.information_source,source_identifier=item.source_identifier,amount=item.reported_amount,amount_semantic=item.amount_semantic,confidence=Decimal(str(item.confidence)),needs_review=item.needs_review,metadata_json={"category":item.category.value}))
            review=not result.transactions or any(x.needs_review for x in result.transactions);document.processing_status=ProcessingStatus.NEEDS_REVIEW if review else ProcessingStatus.PROCESSED;document.processed_at=datetime.now(UTC);self.db.commit();return document
        except AppError:self.db.rollback();raise
        except Exception as exc:self.db.rollback();raise AppError("AIS_PROCESSING_FAILED","We couldn't process this AIS.",422) from exc

    def _process_26as(self, document: Document, user_id: str) -> Document:
        try:
            parser=Form26ASParser();prepared=self._prepare(document,parser)
            if not prepared:return document
            text,pages=prepared;result=parser.parse(text,pages)
            if result.detection_confidence < .5:raise AppError("UNSUPPORTED_FORM26AS_LAYOUT","This PDF does not appear to be a supported Form 26AS.",422)
            extraction=self.db.scalar(select(Form26ASExtraction).where(Form26ASExtraction.document_id==document.id))
            if extraction:self.db.execute(delete(Form26ASTDSEntry).where(Form26ASTDSEntry.form26as_extraction_id==extraction.id))
            else:extraction=Form26ASExtraction(document_id=document.id,user_id=user_id);self.db.add(extraction)
            extraction.financial_year=result.financial_year;extraction.assessment_year=result.assessment_year;extraction.taxpayer_name=result.taxpayer_name;extraction.taxpayer_pan_protected=result.taxpayer_pan;extraction.overall_confidence=Decimal(str(result.detection_confidence));extraction.raw_text=text;extraction.raw_extraction_json={"parser":parser.VERSION};self.db.flush();self._clear_normalized(document.id)
            for item in result.entries:
                row=Form26ASTDSEntry(form26as_extraction_id=extraction.id,document_id=document.id,user_id=user_id,deductor_name=item.deductor_name,deductor_tan=item.deductor_tan,section_code=item.section_code,financial_year=result.financial_year,amount_paid_or_credited=item.amount_paid,tax_deducted=item.tax_deducted,tax_deposited=item.tax_deposited,status="available",confidence=Decimal(str(item.confidence)),needs_review=item.needs_review,source_text=item.source_text,page_number=item.page_number,metadata_json={"parser":parser.VERSION});self.db.add(row);self.db.flush()
                self.db.add(NormalizedTaxItem(user_id=user_id,financial_year=result.financial_year,assessment_year=result.assessment_year,source_document_id=document.id,source_document_type=DocumentType.FORM_26AS,source_extraction_id=extraction.id,source_record_id=row.id,item_type=NormalizedItemType.TDS,source_name=item.deductor_name,source_identifier=item.deductor_tan,amount=item.tax_deposited if item.tax_deposited is not None else item.tax_deducted,amount_semantic=AmountSemantic.TAX_DEPOSITED if item.tax_deposited is not None else AmountSemantic.TAX_DEDUCTED,confidence=Decimal(str(item.confidence)),needs_review=item.needs_review,metadata_json={"section_code":item.section_code}))
            review=not result.entries or any(x.needs_review for x in result.entries);document.processing_status=ProcessingStatus.NEEDS_REVIEW if review else ProcessingStatus.PROCESSED;document.processed_at=datetime.now(UTC);self.db.commit();return document
        except AppError:self.db.rollback();raise
        except Exception as exc:self.db.rollback();raise AppError("FORM26AS_PROCESSING_FAILED","We couldn't process this Form 26AS.",422) from exc

    def _process_capital_gains(self, document: Document, user_id: str) -> Document:
        try:
            parser=CapitalGainsParser();prepared=self._prepare(document,parser)
            if not prepared:return document
            text,pages=prepared;result=parser.parse(text,pages)
            if result.detection_confidence < .5:raise AppError("UNSUPPORTED_CAPITAL_GAINS_LAYOUT","This PDF does not appear to be a supported capital-gains summary.",422)
            extraction=self.db.scalar(select(CapitalGainsExtraction).where(CapitalGainsExtraction.document_id==document.id))
            if extraction:self.db.execute(delete(CapitalGainsItem).where(CapitalGainsItem.capital_gains_extraction_id==extraction.id))
            else:extraction=CapitalGainsExtraction(document_id=document.id,user_id=user_id);self.db.add(extraction)
            extraction.broker_name=result.broker_name;extraction.financial_year=result.financial_year;extraction.assessment_year=result.assessment_year;extraction.raw_text=text;extraction.raw_extraction_json={"parser":parser.VERSION};extraction.overall_confidence=Decimal(str(result.detection_confidence));self.db.flush();self._clear_normalized(document.id)
            extraction.short_term_gain=sum((x.gain_amount or Decimal("0")) for x in result.items if x.gain_type.value=="short_term") or None
            extraction.long_term_gain=sum((x.gain_amount or Decimal("0")) for x in result.items if x.gain_type.value=="long_term") or None
            extraction.short_term_loss=sum((x.loss_amount or Decimal("0")) for x in result.items if x.gain_type.value=="short_term") or None
            extraction.long_term_loss=sum((x.loss_amount or Decimal("0")) for x in result.items if x.gain_type.value=="long_term") or None
            for item in result.items:
                row=CapitalGainsItem(capital_gains_extraction_id=extraction.id,document_id=document.id,user_id=user_id,financial_year=result.financial_year,asset_category=item.asset_category,gain_type=item.gain_type,gain_amount=item.gain_amount,loss_amount=item.loss_amount,tax_treatment_code=item.tax_treatment_code,confidence=Decimal(str(item.confidence)),needs_review=item.needs_review,source_text=item.source_text,page_number=item.page_number,metadata_json={"parser":parser.VERSION});self.db.add(row);self.db.flush()
                value=item.gain_amount if item.gain_amount is not None else item.loss_amount
                self.db.add(NormalizedTaxItem(user_id=user_id,financial_year=result.financial_year,assessment_year=result.assessment_year,source_document_id=document.id,source_document_type=DocumentType.CAPITAL_GAINS_STATEMENT,source_extraction_id=extraction.id,source_record_id=row.id,item_type=NormalizedItemType.CAPITAL_GAIN if item.gain_amount is not None else NormalizedItemType.CAPITAL_LOSS,item_subtype=f"{item.asset_category.value}:{item.gain_type.value}:{item.tax_treatment_code}",source_name=result.broker_name,amount=value,amount_semantic=AmountSemantic.TAXABLE_GAIN if item.gain_amount is not None else AmountSemantic.CAPITAL_LOSS,confidence=Decimal(str(item.confidence)),needs_review=item.needs_review,metadata_json={"asset_category":item.asset_category.value,"gain_type":item.gain_type.value,"tax_treatment_code":item.tax_treatment_code}))
            review=not result.items or any(x.needs_review for x in result.items);document.processing_status=ProcessingStatus.NEEDS_REVIEW if review else ProcessingStatus.PROCESSED;document.processed_at=datetime.now(UTC);self.db.commit();return document
        except AppError:self.db.rollback();raise
        except Exception as exc:self.db.rollback();raise AppError("CAPITAL_GAINS_PROCESSING_FAILED","We couldn't process this capital-gains statement.",422) from exc

    def extraction_response(self, document_id: str, user_id: str) -> ExtractionOut:
        document = self.get(document_id, user_id)
        if document.document_type == DocumentType.AIS:
            extraction=self.db.scalar(select(AISExtraction).where(AISExtraction.document_id==document.id))
            if not extraction: raise AppError("EXTRACTION_NOT_FOUND","Process this document before viewing extraction.",404)
            return {"kind":"AIS","document_id":document.id,"financial_year":extraction.financial_year,"assessment_year":extraction.assessment_year,"taxpayer_name":extraction.taxpayer_name,"taxpayer_pan_masked":mask_pan(extraction.taxpayer_pan_protected),"confidence_score":extraction.overall_confidence,"records":[{"id":x.id,"category":x.category.value,"amount":x.reported_amount,"amount_semantic":x.amount_semantic.value,"source_name":x.information_source,"source_identifier":x.source_identifier,"confidence":x.confidence,"needs_review":x.needs_review,"source_text":x.source_text,"page_number":x.page_number} for x in extraction.transactions]}
        if document.document_type == DocumentType.FORM_26AS:
            extraction=self.db.scalar(select(Form26ASExtraction).where(Form26ASExtraction.document_id==document.id))
            if not extraction: raise AppError("EXTRACTION_NOT_FOUND","Process this document before viewing extraction.",404)
            return {"kind":"FORM_26AS","document_id":document.id,"financial_year":extraction.financial_year,"assessment_year":extraction.assessment_year,"taxpayer_name":extraction.taxpayer_name,"taxpayer_pan_masked":mask_pan(extraction.taxpayer_pan_protected),"confidence_score":extraction.overall_confidence,"records":[{"id":x.id,"category":"tds","amount":x.tax_deposited if x.tax_deposited is not None else x.tax_deducted,"amount_semantic":"tax_deposited" if x.tax_deposited is not None else "tax_deducted","source_name":x.deductor_name,"source_identifier":mask_tan(x.deductor_tan),"confidence":x.confidence,"needs_review":x.needs_review,"source_text":x.source_text.replace(x.deductor_tan,mask_tan(x.deductor_tan) or "") if x.deductor_tan else x.source_text,"page_number":x.page_number} for x in extraction.tds_entries]}
        if document.document_type == DocumentType.CAPITAL_GAINS_STATEMENT:
            extraction=self.db.scalar(select(CapitalGainsExtraction).where(CapitalGainsExtraction.document_id==document.id))
            if not extraction:raise AppError("EXTRACTION_NOT_FOUND","Process this document before viewing extraction.",404)
            return {"kind":"CAPITAL_GAINS_STATEMENT","document_id":document.id,"financial_year":extraction.financial_year,"assessment_year":extraction.assessment_year,"broker_name":extraction.broker_name,"confidence_score":extraction.overall_confidence,"records":[{"id":x.id,"category":x.asset_category.value,"gain_type":x.gain_type.value,"amount":x.gain_amount if x.gain_amount is not None else x.loss_amount,"amount_semantic":"taxable_gain" if x.gain_amount is not None else "capital_loss","tax_treatment_code":x.tax_treatment_code,"confidence":x.confidence,"needs_review":x.needs_review,"source_text":x.source_text,"page_number":x.page_number} for x in extraction.items]}
        extraction = document.extraction
        if not extraction: raise AppError("EXTRACTION_NOT_FOUND", "Process this document before viewing extraction.", 404)
        values = {name: getattr(extraction, name) for name in MONEY_FIELDS}
        value=ExtractionOut(document_id=document.id, employee_name=extraction.employee_name, employee_pan_masked=mask_pan(extraction.employee_pan_protected), employer_name=extraction.employer_name, employer_tan_masked=mask_tan(extraction.employer_tan), financial_year=extraction.financial_year, assessment_year=extraction.assessment_year, values=values, confidence_score=extraction.confidence_score, fields=document.extracted_fields, validations=document.validation_results, explanations=TaxExplanationService().all())
        return {"kind":"FORM_16",**value.model_dump()}
