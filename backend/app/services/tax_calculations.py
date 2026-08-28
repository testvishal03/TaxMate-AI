from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import (CalculationRegime, CalculationStatus, Document, DocumentType,
                        Form16Extraction, NormalizedItemType, NormalizedTaxItem,
                        ProcessingStatus, ReconciliationResult, ReconciliationRun,
                        TaxCalculationRun, TaxRegimeComparison)
from app.repositories import TaxProfileRepository
from app.tax_rules.base import CapitalGainInput, SourceAmount, TaxCalculationInput
from app.services.canonical_tax_data import CanonicalTaxDataService
from app.tax_rules.registry import get_rule_set

ZERO = Decimal("0")
STATUS_ORDER = {"complete": 0, "provisional": 1, "needs_review": 2, "unsupported": 3, "failed": 4}


class TaxCalculationInputBuilder:
    """Builds one canonical input from only the latest processed document of each type."""

    def __init__(self, db: Session): self.db = db

    def _latest_documents(self, user_id: str):
        docs = self.db.scalars(select(Document).where(
            Document.user_id == user_id,
            Document.processing_status.in_([ProcessingStatus.PROCESSED, ProcessingStatus.NEEDS_REVIEW]),
        ).order_by(Document.uploaded_at.desc())).all()
        latest = {}
        for doc in docs: latest.setdefault(doc.document_type, doc)
        return latest

    def build(self, user_id: str) -> TaxCalculationInput:
        profile = TaxProfileRepository(self.db).for_user(user_id)
        if not profile: raise AppError("TAX_PROFILE_REQUIRED", "Complete your tax profile first.", 422)
        rule = get_rule_set(profile.assessment_year)
        if not rule: raise AppError("ASSESSMENT_YEAR_UNSUPPORTED", f"Tax rules for AY {profile.assessment_year} are not available.", 422)
        if profile.employment_type.value != "salaried":
            raise AppError("TAXPAYER_CATEGORY_UNSUPPORTED", "Milestone 3 supports salaried resident individuals below 60 only.", 422)
        latest = self._latest_documents(user_id)
        doc_ids = [d.id for d in latest.values()]
        items = self.db.scalars(select(NormalizedTaxItem).where(
            NormalizedTaxItem.user_id == user_id,
            NormalizedTaxItem.source_document_id.in_(doc_ids or ["-"]),
            NormalizedTaxItem.financial_year == profile.financial_year,
        )).all()
        canonical = CanonicalTaxDataService(self.db).rebuild(user_id)
        canonical_map={(x.item_type,x.item_subtype):x for x in canonical}
        by_source = {(d.document_type, d.id): d for d in latest.values()}

        def total(item_type, document_type):
            selected = [x for x in items if x.item_type == item_type and x.source_document_type == document_type]
            amount = sum((x.amount or ZERO for x in selected), ZERO)
            confidence = min((x.confidence for x in selected), default=None)
            return amount, confidence, any(x.needs_review for x in selected)

        assumptions, review_items = [], []
        form16_doc = latest.get(DocumentType.FORM_16)
        ais_doc = latest.get(DocumentType.AIS)
        form26_doc = latest.get(DocumentType.FORM_26AS)
        salary, conf, review = total(NormalizedItemType.SALARY, DocumentType.FORM_16)
        salary_source, salary_doc = "latest Form 16", form16_doc
        if not form16_doc or salary == ZERO:
            salary, conf, review = total(NormalizedItemType.SALARY, DocumentType.AIS)
            salary_source, salary_doc = "latest AIS (Form 16 unavailable)", ais_doc
            if salary: assumptions.append("Salary uses AIS because no structured Form 16 salary was available.")
        if salary == ZERO and profile.annual_salary is not None:
            salary = profile.annual_salary; salary_source = "tax profile estimate"; salary_doc = None; review = True
            assumptions.append("Salary uses the profile estimate because no processed salary source was available.")
        canonical_salary=canonical_map.get((NormalizedItemType.SALARY,"aggregate"))
        if canonical_salary and canonical_salary.canonical_amount is not None:
            salary=canonical_salary.canonical_amount;salary_source="tax profile estimate" if canonical_salary.source_type=="tax_profile" else f"canonical tax data ({canonical_salary.source_type})";salary_doc=next((d for d in latest.values() if d.id==canonical_salary.source_document_id),None);conf=canonical_salary.confidence;review=False

        def ais_amount(kind, label):
            amount, confidence, needs_review = total(kind, DocumentType.AIS)
            return SourceAmount(amount=amount, source=f"latest AIS: {label}", document_id=ais_doc.id if ais_doc else None,
                                confidence=confidence, needs_review=needs_review)

        tds, tds_conf, tds_review = total(NormalizedItemType.TDS, DocumentType.FORM_26AS)
        tds_source, tds_doc = "latest Form 26AS", form26_doc
        form16_tds, _, _ = total(NormalizedItemType.TDS, DocumentType.FORM_16)
        if form26_doc and form16_tds and abs(tds - form16_tds) > Decimal("0.50"):
            assumptions.append("TDS differs between Form 16 and Form 26AS; Form 26AS deposited credit is used.")
        if not form26_doc:
            tds, tds_conf, tds_review = form16_tds, conf, review
            tds_source, tds_doc = "latest Form 16 (Form 26AS unavailable)", form16_doc
            assumptions.append("TDS uses Form 16 because a processed Form 26AS was unavailable.")
        canonical_tds=canonical_map.get((NormalizedItemType.TDS,"aggregate"))
        if canonical_tds and canonical_tds.canonical_amount is not None:
            tds=canonical_tds.canonical_amount;tds_source=f"canonical tax data ({canonical_tds.source_type})";tds_doc=next((d for d in latest.values() if d.id==canonical_tds.source_document_id),None);tds_conf=canonical_tds.confidence;tds_review=False

        extraction = self.db.scalar(select(Form16Extraction).where(Form16Extraction.document_id == form16_doc.id)) if form16_doc else None
        deductions = {}
        if extraction:
            for code, field in (("80C", "section_80c"), ("80CCD_1B", "section_80ccd_1b"),
                                ("80D", "section_80d"), ("PROFESSIONAL_TAX", "professional_tax")):
                value = getattr(extraction, field)
                if value is not None:
                    deductions[code] = SourceAmount(amount=value, source=f"Form 16 field {field}", document_id=form16_doc.id,
                                                    confidence=extraction.confidence_score, needs_review=form16_doc.processing_status == ProcessingStatus.NEEDS_REVIEW)
        for code in ("80C","80CCD_1B","80D","PROFESSIONAL_TAX"):
            value=canonical_map.get((NormalizedItemType.UNKNOWN,code))
            if value and value.canonical_amount is not None:
                deductions[code]=SourceAmount(amount=value.canonical_amount,source=f"canonical tax data ({value.source_type})",document_id=value.source_document_id,confidence=value.confidence,needs_review=False)
        for kind, label in ((NormalizedItemType.SECURITIES_TRANSACTION, "Securities transaction value"),
                            (NormalizedItemType.MUTUAL_FUND_TRANSACTION, "Mutual-fund transaction value"),
                            (NormalizedItemType.CAPITAL_GAIN_RELATED, "Capital-gains-related information")):
            amount, _, _ = total(kind, DocumentType.AIS)
            if amount:
                review_items.append({"code": kind.value, "amount": str(amount),
                    "message": f"{label} of ₹{amount:,.2f} is excluded: transaction value is not taxable gain. Add a capital-gains statement for a supported calculation."})
        if profile.has_home_loan: review_items.append({"code": "home_loan", "message": "Home-loan interest needs a structured certificate; no amount was assumed."})
        if profile.has_house_property: review_items.append({"code": "house_property", "severity": "unsupported", "message": "House-property income or loss is outside this milestone and is excluded from the estimate."})
        capital_gains=[]
        for value in canonical:
            if value.item_type not in {NormalizedItemType.CAPITAL_GAIN,NormalizedItemType.CAPITAL_LOSS}:continue
            parts=value.item_subtype.split(":")
            if value.item_type==NormalizedItemType.CAPITAL_LOSS or value.canonical_amount is None or len(parts)!=3 or parts[2] not in {"SECTION_111A","SECTION_112A"}:
                review_items.append({"code":"capital_gains_review","severity":"unsupported","message":"A capital loss or unsupported capital-gains classification requires professional review."});continue
            capital_gains.append(CapitalGainInput(amount=value.canonical_amount,asset_category=parts[0],gain_type=parts[1],tax_treatment_code=parts[2],source=value.source_type,document_id=value.source_document_id,confidence=value.confidence,needs_review=value.status.value in {"needs_review","conflicted","unsupported"}))
        if profile.has_capital_gains and not capital_gains: review_items.append({"code": "capital_gains", "severity": "unsupported", "message": "Capital gains were indicated, but no supported broker gain summary is available."})
        elif profile.has_stocks or profile.has_mutual_funds:
            review_items.append({"code": "investments", "message": "Confirm whether stocks or mutual funds were sold; transaction values are not automatically treated as gains."})
        if profile.has_education_loan: review_items.append({"code": "80E", "message": "Education-loan interest needs a structured amount; no section 80E deduction was assumed."})
        if profile.has_life_insurance and "80C" not in deductions: review_items.append({"code": "life_insurance", "message": "Life-insurance selection alone does not establish an 80C amount."})
        if profile.has_car_loan: review_items.append({"code": "car_loan", "message": "A personal car loan is not deducted in this salaried-income calculation."})

        latest_rec = self.db.scalar(select(ReconciliationRun).where(
            ReconciliationRun.user_id == user_id, ReconciliationRun.financial_year == profile.financial_year
        ).order_by(ReconciliationRun.created_at.desc()))
        if latest_rec:
            rec_items = self.db.scalars(select(ReconciliationResult).where(
                ReconciliationResult.run_id == latest_rec.id, ReconciliationResult.needs_review.is_(True))).all()
            for item in rec_items:
                if item.code not in {x.get("code") for x in review_items}:
                    review_items.append({"code": item.code, "message": item.message})
        return TaxCalculationInput(user_id=user_id, financial_year=profile.financial_year,
            assessment_year=profile.assessment_year,
            salary=SourceAmount(amount=salary, source=salary_source, document_id=salary_doc.id if salary_doc else None,
                                confidence=conf, needs_review=review),
            bank_interest=self._canonical_source(canonical_map,NormalizedItemType.BANK_INTEREST,ais_amount(NormalizedItemType.BANK_INTEREST, "bank interest")),
            deposit_interest=self._canonical_source(canonical_map,NormalizedItemType.DEPOSIT_INTEREST,ais_amount(NormalizedItemType.DEPOSIT_INTEREST, "deposit interest")),
            dividend=self._canonical_source(canonical_map,NormalizedItemType.DIVIDEND,ais_amount(NormalizedItemType.DIVIDEND, "dividend")),
            other_income=self._canonical_source(canonical_map,NormalizedItemType.OTHER_INCOME,ais_amount(NormalizedItemType.OTHER_INCOME, "other normal income")),
            tds_credit=SourceAmount(amount=tds, source=tds_source, document_id=tds_doc.id if tds_doc else None,
                                    confidence=tds_conf, needs_review=tds_review),
            capital_gains=capital_gains,deductions_reported=deductions, review_items=review_items, assumptions=assumptions,
            source_document_ids=sorted(doc_ids))

    @staticmethod
    def _canonical_source(canonical_map,item_type,fallback):
        value=canonical_map.get((item_type,"aggregate"))
        if not value or value.canonical_amount is None:return fallback
        return SourceAmount(amount=value.canonical_amount,source=f"canonical tax data ({value.source_type})",document_id=value.source_document_id,confidence=value.confidence,needs_review=False)


class TaxCalculationService:
    def __init__(self, db: Session): self.db = db

    def preview_input(self, user_id: str): return TaxCalculationInputBuilder(self.db).build(user_id)

    def run(self, user_id: str, regime: str):
        if regime not in {"old", "new"}: raise AppError("INVALID_TAX_REGIME", "Regime must be old or new.", 422)
        data = self.preview_input(user_id); rules = get_rule_set(data.assessment_year)
        snapshot = data.model_dump(mode="json")
        digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        existing = self.db.scalar(select(TaxCalculationRun).where(TaxCalculationRun.user_id == user_id,
            TaxCalculationRun.input_hash == digest, TaxCalculationRun.regime == CalculationRegime(regime),
            TaxCalculationRun.rule_version == rules.rule_version))
        fingerprint=CanonicalTaxDataService(self.db).fingerprint(user_id)
        if existing and not existing.is_stale: return existing
        result = rules.calculate(data, regime)
        run = existing or TaxCalculationRun(user_id=user_id, financial_year=data.financial_year,
            assessment_year=data.assessment_year,regime=CalculationRegime(regime))
        run.status=CalculationStatus(result.status);run.input_hash=digest;run.input_snapshot_json=snapshot
        run.result_snapshot_json=result.model_dump(mode="json");run.gross_total_income=result.gross_total_income
        run.eligible_deductions=result.eligible_deductions;run.taxable_income=result.taxable_income
        run.gross_tax_liability=result.gross_tax_liability;run.tds_credit=result.tds_credit
        run.estimated_tax_payable=result.estimated_tax_payable;run.estimated_refund=result.estimated_refund
        run.rule_version=result.rule_version;run.canonical_data_fingerprint=fingerprint;run.is_stale=False
        run.completed_at=datetime.now(UTC)
        self.db.add(run)
        try: self.db.commit()
        except IntegrityError:
            self.db.rollback()
            return self.db.scalar(select(TaxCalculationRun).where(TaxCalculationRun.user_id == user_id,
                TaxCalculationRun.input_hash == digest, TaxCalculationRun.regime == CalculationRegime(regime),
                TaxCalculationRun.rule_version == rules.rule_version))
        self.db.refresh(run); return run

    @staticmethod
    def response(run):
        return {"id": run.id, "created_at": run.created_at, "is_stale":run.is_stale,"canonical_data_fingerprint":run.canonical_data_fingerprint,"input": run.input_snapshot_json, **run.result_snapshot_json}

    def list(self, user_id: str):
        return self.db.scalars(select(TaxCalculationRun).where(TaxCalculationRun.user_id == user_id).order_by(TaxCalculationRun.created_at.desc())).all()

    def get(self, user_id: str, run_id: str):
        value = self.db.scalar(select(TaxCalculationRun).where(TaxCalculationRun.id == run_id, TaxCalculationRun.user_id == user_id))
        if not value: raise AppError("TAX_CALCULATION_NOT_FOUND", "Tax calculation was not found.", 404)
        return value

    def compare(self, user_id: str):
        old, new = self.run(user_id, "old"), self.run(user_id, "new")
        old_tax = old.estimated_tax_payable - old.estimated_refund
        new_tax = new.estimated_tax_payable - new.estimated_refund
        lower = CalculationRegime.OLD if old_tax < new_tax else CalculationRegime.NEW if new_tax < old_tax else None
        status = max((old.status, new.status), key=lambda x: STATUS_ORDER[x.value])
        comparison = self.db.scalar(select(TaxRegimeComparison).where(
            TaxRegimeComparison.old_regime_run_id == old.id, TaxRegimeComparison.new_regime_run_id == new.id))
        if not comparison:
            comparison = TaxRegimeComparison(user_id=user_id, financial_year=old.financial_year,
                assessment_year=old.assessment_year, old_regime_run_id=old.id, new_regime_run_id=new.id,
                old_regime_tax=old_tax, new_regime_tax=new_tax, difference_amount=abs(old_tax-new_tax),
                lower_tax_regime=lower, status=status)
            self.db.add(comparison); self.db.commit(); self.db.refresh(comparison)
        return comparison, old, new

    def latest_comparison(self, user_id: str):
        comparison = self.db.scalar(select(TaxRegimeComparison).where(TaxRegimeComparison.user_id == user_id).order_by(TaxRegimeComparison.created_at.desc()))
        if not comparison: raise AppError("TAX_COMPARISON_NOT_FOUND", "Run a regime comparison first.", 404)
        return comparison, self.get(user_id, comparison.old_regime_run_id), self.get(user_id, comparison.new_regime_run_id)

    def comparison_response(self, comparison, old, new):
        return {"id": comparison.id, "financial_year": comparison.financial_year,
            "assessment_year": comparison.assessment_year, "status": comparison.status.value,
            "lower_tax_regime": comparison.lower_tax_regime.value if comparison.lower_tax_regime else None,
            "difference_amount": comparison.difference_amount, "created_at": comparison.created_at,
            "old": self.response(old), "new": self.response(new)}
