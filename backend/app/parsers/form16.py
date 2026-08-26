import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import fitz

from app.utils.money import normalize_currency


@dataclass
class ParsedField:
    name: str
    raw_value: str
    normalized_value: str
    confidence: float
    source_text: str
    page_number: int | None = None
    needs_review: bool = False


@dataclass
class ParseResult:
    text: str
    detection_confidence: float
    fields: dict[str, ParsedField] = field(default_factory=dict)


class DocumentParser(ABC):
    @abstractmethod
    def extract_text(self, file_path: str | Path) -> tuple[str, list[str]]: ...


class Form16Parser(DocumentParser):
    VERSION = "form16-rule-parser-v1"
    MARKERS = ("form no. 16", "certificate under section 203", "employer", "employee", "tan", "pan", "tax deducted at source", "salary")
    MONEY_LABELS = {
        "gross_salary": (r"gross salary",),
        "salary_under_section_17_1": (r"salary(?: as per provisions contained)? under section 17\s*\(?1\)?", r"section 17\s*\(?1\)?"),
        "perquisites_17_2": (r"perquisites? under section 17\s*\(?2\)?",),
        "profits_in_lieu_17_3": (r"profits? in lieu.*17\s*\(?3\)?",),
        "standard_deduction": (r"standard deduction",),
        "professional_tax": (r"professional tax", r"tax on employment"),
        "income_chargeable_under_salaries": (r"income chargeable under the head salaries",),
        "chapter_vi_a_deductions": (r"aggregate of deductible amount under chapter vi-a", r"chapter vi-a deductions"),
        "section_80c": (r"section 80c(?!cd)", r"80c deduction"),
        "section_80ccd_1b": (r"80ccd\s*\(?1b\)?",),
        "section_80d": (r"section 80d", r"80d deduction"),
        "total_taxable_income": (r"total taxable income", r"total income"),
        "income_tax": (r"income tax",),
        "surcharge": (r"surcharge",),
        "health_education_cess": (r"health and education cess", r"health & education cess"),
        "total_tax_payable": (r"total tax payable", r"tax payable"),
        "tds_deducted": (r"total.*tax deducted", r"tds deducted", r"tax deducted at source"),
    }

    def extract_text(self, file_path: str | Path) -> tuple[str, list[str]]:
        pages: list[str] = []
        with fitz.open(str(file_path)) as pdf:
            for page in pdf:
                pages.append(page.get_text("text"))
        return "\n".join(pages), pages

    def detection_confidence(self, text: str) -> float:
        lowered = text.lower()
        found = sum(marker in lowered for marker in self.MARKERS)
        return round(found / len(self.MARKERS), 2)

    @staticmethod
    def _find(text: str, label_pattern: str, value_pattern: str, flags: int = re.I) -> re.Match | None:
        return re.search(rf"(?:{label_pattern})\s*[:\-]?\s*({value_pattern})", text, flags)

    def parse(self, text: str, pages: list[str] | None = None) -> ParseResult:
        result = ParseResult(text=text, detection_confidence=self.detection_confidence(text))
        identity = {
            "employee_name": (r"(?:name of (?:the )?employee|employee name)", r"[^\n\r]{2,100}"),
            "employee_pan": (r"(?:pan of (?:the )?employee|employee pan|pan)", r"[A-Z]{5}[0-9]{4}[A-Z]"),
            "employer_name": (r"(?:name of (?:the )?employer|employer name|employer)", r"[^\n\r]{2,150}"),
            "employer_tan": (r"(?:tan of (?:the )?deductor|employer tan|tan)", r"[A-Z]{4}[0-9]{5}[A-Z]"),
            "financial_year": (r"financial year", r"20\d{2}-\d{2}"),
            "assessment_year": (r"assessment year", r"20\d{2}-\d{2}"),
        }
        for name, (label, value) in identity.items():
            match = self._find(text, label, value)
            if match:
                raw = match.group(1).strip()
                confidence = .94 if name in {"employee_pan", "employer_tan"} else .88
                result.fields[name] = ParsedField(name, raw, raw, confidence, match.group(0)[:250], needs_review=confidence < .75)
        amount_pattern = r"(?:Rs\.?|INR|₹)?\s*[\d,]+(?:\.\d{1,2})?"
        for name, labels in self.MONEY_LABELS.items():
            candidates = [self._find(text, label, amount_pattern) for label in labels]
            match = next((m for m in candidates if m), None)
            if match:
                raw = match.group(1).strip()
                amount: Decimal | None = normalize_currency(raw)
                if amount is not None:
                    confidence = .86 if len([m for m in candidates if m]) == 1 else .72
                    result.fields[name] = ParsedField(name, raw, str(amount), confidence, match.group(0)[:250], needs_review=confidence < .75)
        return result

