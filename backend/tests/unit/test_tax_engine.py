from decimal import Decimal

import pytest

from app.tax_rules.ay_2026_27 import AY202627RuleSet
from app.tax_rules.base import SourceAmount, TaxCalculationInput, round_to_ten

D = Decimal


def calculation_input(taxable: str, regime: str, deductions=None, tds="0", reviews=None):
    standard = D("50000") if regime == "old" else D("75000")
    zero = SourceAmount(amount=0, source="test")
    return TaxCalculationInput(user_id="u", financial_year="2025-26", assessment_year="2026-27",
        salary=SourceAmount(amount=D(taxable)+standard, source="test Form 16"), bank_interest=zero,
        deposit_interest=zero, dividend=zero, other_income=zero,
        tds_credit=SourceAmount(amount=D(tds), source="test 26AS"),
        deductions_reported=deductions or {}, review_items=reviews or [])


@pytest.mark.parametrize(("regime", "taxable", "expected_tax"), [
    ("old", "250000", "0"), ("old", "500000", "12500"), ("old", "1000000", "112500"),
    ("new", "400000", "0"), ("new", "800000", "20000"), ("new", "1200000", "60000"),
    ("new", "1600000", "120000"), ("new", "2400000", "300000"),
])
def test_slab_boundaries(regime, taxable, expected_tax):
    result = AY202627RuleSet().calculate(calculation_input(taxable, regime), regime)
    assert result.taxable_income == D(taxable)
    assert result.tax_before_rebate == D(expected_tax)


def test_old_regime_rebate_stops_above_five_lakh():
    at_limit = AY202627RuleSet().calculate(calculation_input("500000", "old"), "old")
    above = AY202627RuleSet().calculate(calculation_input("500010", "old"), "old")
    assert at_limit.gross_tax_liability == 0
    assert above.rebate == 0
    assert above.gross_tax_liability == D("13002.08")


def test_new_regime_rebate_and_marginal_relief():
    at_limit = AY202627RuleSet().calculate(calculation_input("1200000", "new"), "new")
    above = AY202627RuleSet().calculate(calculation_input("1200010", "new"), "new")
    assert at_limit.gross_tax_liability == 0
    assert above.marginal_relief == D("59991.50")
    assert above.gross_tax_liability == D("10.40")
    assert above.estimated_tax_payable == D("10")


def test_old_deductions_are_capped_and_new_does_not_claim_them():
    claims = {"80C": SourceAmount(amount="200000", source="Form 16"),
              "80CCD_1B": SourceAmount(amount="70000", source="Form 16"),
              "80D": SourceAmount(amount="40000", source="Form 16")}
    old = AY202627RuleSet().calculate(calculation_input("1000000", "old", claims), "old")
    new = AY202627RuleSet().calculate(calculation_input("1000000", "new", claims), "new")
    assert old.eligible_deductions == D("275000")  # 50k standard + 225k capped claims
    assert [x.status for x in old.deductions[1:4]] == ["capped", "capped", "capped"]
    assert new.eligible_deductions == D("75000")
    assert all(x.status == "not_available" for x in new.deductions[1:4])


def test_tds_changes_balance_not_tax_liability():
    no_tds = AY202627RuleSet().calculate(calculation_input("1500000", "new"), "new")
    with_tds = AY202627RuleSet().calculate(calculation_input("1500000", "new", tds="150000"), "new")
    assert with_tds.gross_tax_liability == no_tds.gross_tax_liability
    assert with_tds.estimated_refund == round_to_ten(D("150000") - no_tds.gross_tax_liability)


def test_transaction_value_is_warning_not_income():
    result = AY202627RuleSet().calculate(calculation_input("800000", "new", reviews=[{"message": "₹9 lakh securities turnover excluded"}]), "new")
    assert result.taxable_income == D("800000")
    assert result.status == "provisional"
    assert "turnover excluded" in result.warnings[0]


def test_surcharge_scope_is_explicitly_unsupported():
    result = AY202627RuleSet().calculate(calculation_input("5000010", "new"), "new")
    assert result.status == "unsupported"
    assert result.surcharge == 0
    assert any("surcharge" in warning.lower() for warning in result.warnings)


@pytest.mark.parametrize(("value", "expected"), [("4.99", "0"), ("5.00", "10"), ("14.99", "10"), ("15.00", "20")])
def test_section_288_rounding(value, expected):
    assert round_to_ten(D(value)) == D(expected)
