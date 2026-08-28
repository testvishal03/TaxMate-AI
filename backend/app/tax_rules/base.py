from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal

from pydantic import BaseModel, Field

ZERO = Decimal("0")


class SourceAmount(BaseModel):
    amount: Decimal = ZERO
    source: str
    document_id: str | None = None
    confidence: Decimal | None = None
    needs_review: bool = False


class CapitalGainInput(BaseModel):
    amount: Decimal
    gain_type: Literal["short_term", "long_term"]
    asset_category: str
    tax_treatment_code: str
    source: str
    document_id: str | None = None
    confidence: Decimal | None = None
    needs_review: bool = False


class TaxCalculationInput(BaseModel):
    user_id: str
    financial_year: str
    assessment_year: str
    taxpayer_category: Literal["resident_individual_below_60"] = "resident_individual_below_60"
    salary: SourceAmount
    bank_interest: SourceAmount
    deposit_interest: SourceAmount
    dividend: SourceAmount
    other_income: SourceAmount
    tds_credit: SourceAmount
    capital_gains: list[CapitalGainInput] = Field(default_factory=list)
    deductions_reported: dict[str, SourceAmount] = Field(default_factory=dict)
    review_items: list[dict[str, Any]] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    source_document_ids: list[str] = Field(default_factory=list)


class DeductionEvaluation(BaseModel):
    code: str
    label: str
    reported_amount: Decimal
    statutory_cap: Decimal | None
    eligible_amount: Decimal
    claimed_amount: Decimal
    available_in_regime: bool
    status: Literal["claimed", "capped", "not_available", "not_reported", "needs_review"]
    explanation: str


class TaxTraceStep(BaseModel):
    code: str
    label: str
    amount: Decimal
    explanation: str


class TaxCalculationResult(BaseModel):
    financial_year: str
    assessment_year: str
    regime: Literal["old", "new"]
    status: Literal["complete", "provisional", "needs_review", "unsupported", "failed"]
    rule_version: str
    gross_total_income: Decimal
    eligible_deductions: Decimal
    taxable_income: Decimal
    tax_before_rebate: Decimal
    rebate: Decimal
    marginal_relief: Decimal
    tax_after_rebate: Decimal
    surcharge: Decimal
    cess: Decimal
    gross_tax_liability: Decimal
    normal_income_tax: Decimal = ZERO
    special_rate_tax: Decimal = ZERO
    tds_credit: Decimal
    estimated_tax_payable: Decimal
    estimated_refund: Decimal
    deductions: list[DeductionEvaluation]
    trace: list[TaxTraceStep]
    assumptions: list[str]
    warnings: list[str]
    source_document_ids: list[str]
    disclaimer: str = "Educational estimate only. Verify source data and applicable law before filing your return."


def money(value: Decimal | int | str) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def round_to_ten(value: Decimal) -> Decimal:
    return (value / Decimal(10)).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * Decimal(10)


def progressive_tax(income: Decimal, slabs: tuple[tuple[Decimal | None, Decimal], ...]) -> tuple[Decimal, list[TaxTraceStep]]:
    tax, lower, trace = ZERO, ZERO, []
    for upper, rate in slabs:
        taxable = max(ZERO, income - lower) if upper is None else max(ZERO, min(income, upper) - lower)
        if taxable:
            slab_tax = money(taxable * rate)
            tax += slab_tax
            trace.append(TaxTraceStep(code="SLAB_TAX", label=f"Tax at {rate * 100:g}%", amount=slab_tax,
                                      explanation=f"₹{taxable:,.2f} falls in this slab."))
        if upper is None or income <= upper:
            break
        lower = upper
    return money(tax), trace


class TaxRuleSet(ABC):
    assessment_year: str
    rule_version: str

    @abstractmethod
    def calculate(self, data: TaxCalculationInput, regime: Literal["old", "new"]) -> TaxCalculationResult: ...

    @abstractmethod
    def metadata(self) -> dict[str, Any]: ...
