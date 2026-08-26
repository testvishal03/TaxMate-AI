from decimal import Decimal

from app.parsers.form16 import Form16Parser
from app.utils.money import normalize_currency
from app.utils.privacy import mask_pan
from app.validators.form16 import Form16Validator


SYNTHETIC_FORM16 = """
FORM NO. 16
Certificate under section 203
Employee Name: Demo Employee
Employee PAN: ABCDE1234F
Employer Name: Example Technologies Pvt Ltd
Employer TAN: ABCD12345E
Financial Year: 2025-26
Assessment Year: 2026-27
Gross Salary: INR 1,200,000.00
Standard Deduction: INR 50,000.00
Income Chargeable Under the Head Salaries: INR 1,150,000.00
Section 80C: INR 100,000.00
Total Taxable Income: INR 1,050,000.00
Income Tax: INR 100,000.00
Health and Education Cess: INR 4,000.00
Total Tax Payable: INR 104,000.00
Tax Deducted at Source: INR 104,000.00
"""


def test_pan_masking():
    assert mask_pan("ABCDE1234F") == "XXXXX1234F"
    assert mask_pan(None) is None


def test_currency_normalization():
    assert normalize_currency("₹ 1,20,000.50") == Decimal("120000.50")
    assert normalize_currency("unknown") is None


def test_form16_detection_and_fields():
    result = Form16Parser().parse(SYNTHETIC_FORM16)
    assert result.detection_confidence >= .75
    assert result.fields["employee_pan"].normalized_value == "ABCDE1234F"
    assert result.fields["gross_salary"].normalized_value == "1200000.00"
    assert not [issue for issue in Form16Validator().validate(result) if issue.severity == "error"]


def test_non_form16_has_low_detection():
    assert Form16Parser().detection_confidence("ordinary bank statement") < .5

