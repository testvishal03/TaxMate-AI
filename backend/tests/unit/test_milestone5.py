from decimal import Decimal

from app.models import CapitalAssetCategory,CapitalGainType
from app.parsers.capital_gains import CapitalGainsParser
from app.tax_rules.ay_2026_27 import AY202627RuleSet
from app.tax_rules.base import CapitalGainInput,SourceAmount,TaxCalculationInput


def test_capital_gains_summary_parser_is_conservative():
    text="""DEMO BROKER CAPITAL GAINS STATEMENT
Financial Year: 2025-26
Assessment Year: 2026-27
Short Term and Long Term summary
Listed Equity STCG: INR 100000.00
Listed Equity LTCG: INR 225000.00
Mutual Fund LTCG: INR 50000.00
Listed Equity STCL: INR 12000.00
"""
    result=CapitalGainsParser().parse(text)
    assert result.detection_confidence==1
    assert result.broker_name=="DEMO BROKER"
    assert len(result.items)==4
    assert result.items[0].asset_category==CapitalAssetCategory.LISTED_EQUITY
    assert result.items[0].tax_treatment_code=="SECTION_111A"
    assert result.items[1].gain_type==CapitalGainType.LONG_TERM
    assert result.items[1].tax_treatment_code=="SECTION_112A"
    assert result.items[2].needs_review
    assert result.items[3].loss_amount==Decimal("12000.00") and result.items[3].needs_review


def test_supported_listed_equity_special_rate_tax():
    zero=SourceAmount(amount=0,source="test")
    data=TaxCalculationInput(user_id="u",financial_year="2025-26",assessment_year="2026-27",
        salary=SourceAmount(amount="1575000",source="Form 16"),bank_interest=zero,deposit_interest=zero,
        dividend=zero,other_income=zero,tds_credit=zero,capital_gains=[
            CapitalGainInput(amount="100000",gain_type="short_term",asset_category="listed_equity",tax_treatment_code="SECTION_111A",source="broker"),
            CapitalGainInput(amount="225000",gain_type="long_term",asset_category="listed_equity",tax_treatment_code="SECTION_112A",source="broker")])
    result=AY202627RuleSet().calculate(data,"new")
    assert result.special_rate_tax==Decimal("32500.00")
    assert result.taxable_income==Decimal("1825000")
    assert any(x.code=="SPECIAL_RATE_CAPITAL_GAINS" for x in result.trace)
