from decimal import Decimal
from decimal import Decimal
from typing import Any

from app.itr_rules.ay_2026_27 import ITR1AY202627Rule,ITR2AY202627Rule
from app.itr_rules.models import ITRFilingProfile,TriState

def profile(**changes:Any):
    data:dict[str,Any]=dict(user_id="u",financial_year="2025-26",assessment_year="2026-27",residential_status="resident_ordinary",
      salary_income_present=True,number_of_employers=1,house_property_count=0,house_property_income_present=TriState.NO,house_property_loss_present=TriState.NO,
      foreign_income_present=TriState.NO,foreign_assets_present=TriState.NO,business_income_present=TriState.NO,professional_income_present=TriState.NO,
      agricultural_income_over_5000=TriState.NO,director_in_company=TriState.NO,unlisted_equity_holding=TriState.NO,brought_forward_loss_present=TriState.NO,loss_carry_forward_required=TriState.NO,
      tds_194n_present=TriState.NO,deferred_esop_tax_present=TriState.NO,total_income=Decimal("900000"),tax_calculation_status="complete",calculation_run_id="calc",calculation_is_stale=False,canonical_data_version="f")
    data.update(changes);return ITRFilingProfile(**data)

def test_itr1_salary_interest_and_small_112a_ltcg_are_eligible():
    result=ITR1AY202627Rule().evaluate(profile(bank_interest_present=True,listed_equity_ltcg=Decimal("125000"),capital_gains_present=True))
    assert result.status=="eligible"
    assert {x.code for x in result.supporting_reasons}>={"ITR1_SALARY_SUPPORTED","ITR1_112A_LTCG_WITHIN_LIMIT"}

def test_itr1_stcg_and_excess_ltcg_are_ineligible():
    result=ITR1AY202627Rule().evaluate(profile(listed_equity_stcg=Decimal("1"),listed_equity_ltcg=Decimal("125001"),capital_gains_present=True))
    assert result.status=="ineligible"
    assert {x.code for x in result.blocking_reasons}>={"ITR1_CAPITAL_GAINS_NOT_ALLOWED","ITR1_112A_LTCG_LIMIT_EXCEEDED"}

def test_itr1_unknown_is_not_treated_as_false():
    result=ITR1AY202627Rule().evaluate(profile(foreign_assets_present=TriState.UNKNOWN))
    assert result.status=="needs_review" and not result.eligible
    assert "ITR1_UNKNOWN_FOREIGN_ASSET_STATUS" in {x.code for x in result.unknown_requirements}

def test_itr1_two_houses_supported_but_three_not_supported():
    assert ITR1AY202627Rule().evaluate(profile(house_property_count=2,house_property_income_present=TriState.YES)).eligible
    result=ITR1AY202627Rule().evaluate(profile(house_property_count=3,house_property_income_present=TriState.YES))
    assert "ITR1_MULTIPLE_HOUSE_PROPERTIES" in {x.code for x in result.blocking_reasons}

def test_itr2_supports_listed_equity_gains_but_not_business_or_losses():
    eligible=ITR2AY202627Rule().evaluate(profile(capital_gains_present=True,listed_equity_stcg=Decimal("42000"),listed_equity_ltcg=Decimal("68000")))
    assert eligible.status=="eligible"
    business=ITR2AY202627Rule().evaluate(profile(business_income_present=TriState.YES))
    assert business.status=="unsupported" and "ITR2_BUSINESS_INCOME_NOT_SUPPORTED" in {x.code for x in business.blocking_reasons}
    loss=ITR2AY202627Rule().evaluate(profile(other_capital_gains_present=True))
    assert loss.status=="unsupported"
