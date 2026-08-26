import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from app.models import AISCategory, AmountSemantic
from app.parsers.common import extract_pdf_text, labeled, marker_confidence
from app.parsers.form16 import DocumentParser
from app.utils.money import normalize_currency


@dataclass
class AISTransactionData:
    category: AISCategory; amount_semantic: AmountSemantic; reported_amount: Decimal
    information_source: str | None; source_identifier: str | None; description: str
    confidence: float; needs_review: bool; source_text: str; page_number: int | None = None


@dataclass
class AISParseResult:
    text: str; detection_confidence: float; financial_year: str | None; assessment_year: str | None
    taxpayer_name: str | None; taxpayer_pan: str | None; transactions: list[AISTransactionData]


class AISParser(DocumentParser):
    VERSION = "ais-rule-parser-v1"
    MARKERS = ("annual information statement", "income tax department", "taxpayer information", "financial year", "information source", "reported value")
    CATEGORY_MAP = {
        "salary": (AISCategory.SALARY, AmountSemantic.SALARY), "bank interest": (AISCategory.BANK_INTEREST, AmountSemantic.INTEREST),
        "savings interest": (AISCategory.BANK_INTEREST, AmountSemantic.INTEREST), "deposit interest": (AISCategory.DEPOSIT_INTEREST, AmountSemantic.INTEREST),
        "fixed deposit interest": (AISCategory.DEPOSIT_INTEREST, AmountSemantic.INTEREST), "dividend": (AISCategory.DIVIDEND, AmountSemantic.DIVIDEND),
        "securities transaction": (AISCategory.SECURITIES_TRANSACTION, AmountSemantic.GROSS_TRANSACTION_VALUE), "sale of securities": (AISCategory.SECURITIES_TRANSACTION, AmountSemantic.GROSS_TRANSACTION_VALUE),
        "mutual fund transaction": (AISCategory.MUTUAL_FUND_TRANSACTION, AmountSemantic.GROSS_TRANSACTION_VALUE), "rent": (AISCategory.RENT, AmountSemantic.INCOME),
        "tds": (AISCategory.TDS_RELATED, AmountSemantic.TAX_DEDUCTED), "other income": (AISCategory.OTHER_INCOME, AmountSemantic.INCOME),
    }
    def extract_text(self, file_path: str | Path): return extract_pdf_text(file_path)
    def detection_confidence(self, text: str): return marker_confidence(text, self.MARKERS)
    def parse(self, text: str, pages: list[str] | None = None) -> AISParseResult:
        transactions: list[AISTransactionData] = []
        # Synthetic and common text exports: Category | Source | TAN/identifier | Amount.
        pattern = re.compile(r"(?im)^\s*(salary|bank interest|savings interest|deposit interest|fixed deposit interest|dividend|securities transaction|sale of securities|mutual fund transaction|rent|tds|other income|unknown)\s*(?:\||:)[ \t]*(?:source\s*[:=]?[ \t]*)?([^|\n]*?)(?:\||[ \t]+amount\s*[:=])[ \t]*(?:id\s*[:=]?[ \t]*([A-Z0-9]{8,12})\s*\|)?[ \t]*(?:INR|Rs\.?|₹)?[ \t]*([\d,]+(?:\.\d{1,2})?)\s*$")
        for match in pattern.finditer(text):
            label = match.group(1).lower(); category, semantic = self.CATEGORY_MAP.get(label, (AISCategory.UNKNOWN, AmountSemantic.UNKNOWN))
            amount = normalize_currency(match.group(4)); source = match.group(2).strip() or None
            if amount is not None: transactions.append(AISTransactionData(category, semantic, amount, source, match.group(3), label, .9 if category != AISCategory.UNKNOWN else .55, category == AISCategory.UNKNOWN, match.group(0)[:300]))
        return AISParseResult(text, self.detection_confidence(text), labeled(text, r"financial year", r"20\d{2}-\d{2}"), labeled(text, r"assessment year", r"20\d{2}-\d{2}"), labeled(text, r"(?:taxpayer name|name of taxpayer)"), labeled(text, r"(?:pan|taxpayer pan)", r"[A-Z]{5}[0-9]{4}[A-Z]"), transactions)

