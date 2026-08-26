import re
from dataclasses import dataclass
from decimal import Decimal

from app.parsers.form16 import ParseResult


@dataclass
class ValidationIssue:
    severity: str
    code: str
    field_name: str | None
    message: str


class Form16Validator:
    def validate(self, result: ParseResult) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        values = {name: field.normalized_value for name, field in result.fields.items()}
        for name in ("gross_salary", "total_taxable_income", "tds_deducted", "total_tax_payable"):
            if name in values and Decimal(values[name]) < 0:
                issues.append(ValidationIssue("error", "FORM16_NEGATIVE_VALUE", name, f"{name.replace('_', ' ').title()} cannot be negative."))
        pan = values.get("employee_pan")
        if pan and not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", pan):
            issues.append(ValidationIssue("warning", "FORM16_PAN_FORMAT", "employee_pan", "Please verify the PAN format."))
        tan = values.get("employer_tan")
        if tan and not re.fullmatch(r"[A-Z]{4}[0-9]{5}[A-Z]", tan):
            issues.append(ValidationIssue("warning", "FORM16_TAN_FORMAT", "employer_tan", "Please verify the TAN format."))
        fy, ay = values.get("financial_year"), values.get("assessment_year")
        if fy and ay:
            fy_start, ay_start = int(fy[:4]), int(ay[:4])
            if ay_start != fy_start + 1:
                issues.append(ValidationIssue("warning", "FORM16_YEAR_MISMATCH", "assessment_year", "Assessment year should normally follow the financial year."))
        for parsed in result.fields.values():
            if parsed.needs_review:
                issues.append(ValidationIssue("warning", "FORM16_FIELD_REVIEW_REQUIRED", parsed.name, f"Please verify the extracted {parsed.name.replace('_', ' ')} value."))
        return issues

