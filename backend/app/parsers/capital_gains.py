import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from app.models import CapitalAssetCategory, CapitalGainType
from app.parsers.common import extract_pdf_text, labeled, marker_confidence
from app.parsers.form16 import DocumentParser
from app.utils.money import normalize_currency


@dataclass
class CapitalGainItemData:
    asset_category: CapitalAssetCategory
    gain_type: CapitalGainType
    gain_amount: Decimal | None
    loss_amount: Decimal | None
    tax_treatment_code: str
    confidence: float
    needs_review: bool
    source_text: str
    page_number: int | None = None


@dataclass
class CapitalGainsParseResult:
    text: str
    detection_confidence: float
    broker_name: str | None
    financial_year: str | None
    assessment_year: str | None
    items: list[CapitalGainItemData]


class CapitalGainsParser(DocumentParser):
    """Conservative parser for broker summary statements, not trade ledgers."""

    VERSION = "capital-gains-summary-v1"
    MARKERS = ("capital gains", "financial year", "short term", "long term")
    ROW = re.compile(
        r"(?im)^\s*(listed\s+equity|equity|equity\s+shares?|mutual\s+fund|other\s+securit(?:y|ies))?\s*"
        r"(STCG|LTCG|STCL|LTCL|short[ -]term\s+(?:capital\s+)?(?:gain|loss)|long[ -]term\s+(?:capital\s+)?(?:gain|loss))"
        r"\s*(?:\||:|-)?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)\s*$"
    )

    def extract_text(self, file_path: str | Path):
        return extract_pdf_text(file_path)

    def detection_confidence(self, text: str):
        return marker_confidence(text, self.MARKERS)

    def parse(self, text: str, pages: list[str] | None = None) -> CapitalGainsParseResult:
        items: list[CapitalGainItemData] = []
        for match in self.ROW.finditer(text):
            asset_label = (match.group(1) or "").lower()
            period_label = match.group(2).lower()
            amount = normalize_currency(match.group(3))
            if amount is None:
                continue
            if "equity" in asset_label:
                category = CapitalAssetCategory.LISTED_EQUITY
            elif "mutual" in asset_label:
                category = CapitalAssetCategory.OTHER_MUTUAL_FUND
            elif "secur" in asset_label:
                category = CapitalAssetCategory.OTHER_SECURITY
            else:
                category = CapitalAssetCategory.UNKNOWN
            short = period_label.startswith("st") or period_label.startswith("short")
            gain_type = CapitalGainType.SHORT_TERM if short else CapitalGainType.LONG_TERM
            is_loss = period_label in {"stcl", "ltcl"} or "loss" in period_label
            supported = category == CapitalAssetCategory.LISTED_EQUITY and not is_loss
            treatment = "SECTION_111A" if short and category == CapitalAssetCategory.LISTED_EQUITY else (
                "SECTION_112A" if not short and category == CapitalAssetCategory.LISTED_EQUITY else "UNSUPPORTED_REVIEW"
            )
            items.append(CapitalGainItemData(
                asset_category=category,
                gain_type=gain_type,
                gain_amount=None if is_loss else amount,
                loss_amount=amount if is_loss else None,
                tax_treatment_code=treatment,
                confidence=.92 if supported else .62,
                needs_review=not supported,
                source_text=match.group(0)[:300],
            ))
        broker = labeled(text, r"broker name")
        if not broker:
            heading = re.search(r"(?im)^\s*([^\n]{2,100}?)\s+capital gains (?:statement|report)\s*$", text)
            broker = heading.group(1).strip() if heading else None
        return CapitalGainsParseResult(
            text=text,
            detection_confidence=self.detection_confidence(text),
            broker_name=broker,
            financial_year=labeled(text, r"financial year", r"20\d{2}-\d{2}"),
            assessment_year=labeled(text, r"assessment year", r"20\d{2}-\d{2}"),
            items=items,
        )
