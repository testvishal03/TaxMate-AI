from decimal import Decimal
from app.parsers.ais import AISParser
from app.parsers.form26as import Form26ASParser
from app.models import AISCategory, AmountSemantic

AIS_TEXT="""ANNUAL INFORMATION STATEMENT
Income Tax Department
Taxpayer Information
Taxpayer Name: Demo Employee
PAN: ABCDE1234F
Financial Year: 2025-26
Assessment Year: 2026-27
Information Source
Reported Value
Salary | Example Technologies amount: INR 850000.00
Bank Interest | Example Bank amount: INR 12640.00
Dividend | Example Company amount: INR 1400.00
Securities Transaction | Example Broker amount: INR 280000.00
Unknown | Example Source amount: INR 50.00
"""
FORM26_TEXT="""FORM 26AS
Tax Credit Statement
Tax Deducted at Source
Taxpayer Name: Demo Employee
PAN: ABCDE1234F
Financial Year: 2025-26
Assessment Year: 2026-27
Deductor TAN Tax Deposited
Deductor: Example Technologies | TAN: ABCD12345E | Section: 192 | Amount: INR 425000 | Tax Deducted: INR 25000 | Tax Deposited: INR 25000
Deductor: Example Technologies | TAN: ABCD12345E | Section: 192 | Amount: INR 425000 | Tax Deducted: INR 26900 | Tax Deposited: INR 26900
"""

def test_ais_detection_categories_and_semantics():
    result=AISParser().parse(AIS_TEXT)
    assert result.detection_confidence >= .8
    assert len(result.transactions)==5
    security=next(x for x in result.transactions if x.category==AISCategory.SECURITIES_TRANSACTION)
    assert security.reported_amount==Decimal("280000.00")
    assert security.amount_semantic==AmountSemantic.GROSS_TRANSACTION_VALUE
    assert next(x for x in result.transactions if x.category==AISCategory.UNKNOWN).needs_review

def test_26as_multiple_entries_and_aggregation():
    result=Form26ASParser().parse(FORM26_TEXT)
    assert result.detection_confidence >= .8
    assert len(result.entries)==2
    assert sum(x.tax_deposited for x in result.entries if x.tax_deposited)==Decimal("51900.00")
    assert result.entries[0].deductor_tan=="ABCD12345E"
