import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from app.parsers.common import extract_pdf_text, labeled, marker_confidence
from app.parsers.form16 import DocumentParser
from app.utils.money import normalize_currency


@dataclass
class TDSData:
    deductor_name: str; deductor_tan: str | None; section_code: str | None
    amount_paid: Decimal | None; tax_deducted: Decimal; tax_deposited: Decimal | None
    confidence: float; needs_review: bool; source_text: str; page_number: int | None = None


@dataclass
class Form26ASParseResult:
    text: str; detection_confidence: float; financial_year: str | None; assessment_year: str | None
    taxpayer_name: str | None; taxpayer_pan: str | None; entries: list[TDSData]


class Form26ASParser(DocumentParser):
    VERSION = "form26as-rule-parser-v1"
    MARKERS = ("form 26as", "tax credit statement", "tax deducted at source", "deductor", "tan", "tax deposited")
    def extract_text(self, file_path: str | Path): return extract_pdf_text(file_path)
    def detection_confidence(self, text: str): return marker_confidence(text, self.MARKERS)
    def parse(self, text: str, pages: list[str] | None = None) -> Form26ASParseResult:
        entries=[]
        pattern=re.compile(r"(?im)^\s*deductor\s*[:=]\s*([^|\n]+)\s*\|\s*tan\s*[:=]\s*([A-Z]{4}[0-9]{5}[A-Z])(?:\s*\|\s*section\s*[:=]\s*([^|\n]+))?\s*\|\s*amount(?: paid)?\s*[:=]\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)\s*\|\s*tax deducted\s*[:=]\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)(?:\s*\|\s*tax deposited\s*[:=]\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?))?\s*$")
        for m in pattern.finditer(text):
            deducted=normalize_currency(m.group(5)); deposited=normalize_currency(m.group(6)); paid=normalize_currency(m.group(4))
            if deducted is not None: entries.append(TDSData(m.group(1).strip(),m.group(2),m.group(3).strip() if m.group(3) else None,paid,deducted,deposited,.92,deposited is None,m.group(0)[:350]))
        return Form26ASParseResult(text,self.detection_confidence(text),labeled(text,r"financial year",r"20\d{2}-\d{2}"),labeled(text,r"assessment year",r"20\d{2}-\d{2}"),labeled(text,r"(?:taxpayer name|name of taxpayer)"),labeled(text,r"(?:pan|taxpayer pan)",r"[A-Z]{5}[0-9]{4}[A-Z]"),entries)

