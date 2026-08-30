from decimal import Decimal
from enum import Enum
from typing import Literal
from pydantic import BaseModel,Field


class TriState(str,Enum):
    YES="yes";NO="no";UNKNOWN="unknown"


class ITRFilingProfile(BaseModel):
    user_id:str;financial_year:str;assessment_year:str
    residential_status:Literal["resident_ordinary","resident_not_ordinary","non_resident","unknown"]="unknown"
    age_category:Literal["below_60","senior","super_senior","unknown"]="below_60"
    salary_income_present:bool=False;number_of_employers:int=0
    house_property_count:int|None=None;house_property_income_present:TriState=TriState.UNKNOWN;house_property_loss_present:TriState=TriState.UNKNOWN
    bank_interest_present:bool=False;deposit_interest_present:bool=False;dividend_income_present:bool=False;other_source_income_present:bool=False
    capital_gains_present:bool=False;listed_equity_stcg:Decimal=Decimal("0");listed_equity_ltcg:Decimal=Decimal("0");other_capital_gains_present:bool=False
    foreign_income_present:TriState=TriState.UNKNOWN;foreign_assets_present:TriState=TriState.UNKNOWN
    business_income_present:TriState=TriState.UNKNOWN;professional_income_present:TriState=TriState.UNKNOWN
    agricultural_income_over_5000:TriState=TriState.UNKNOWN;director_in_company:TriState=TriState.UNKNOWN;unlisted_equity_holding:TriState=TriState.UNKNOWN
    brought_forward_loss_present:TriState=TriState.UNKNOWN;loss_carry_forward_required:TriState=TriState.UNKNOWN
    tds_194n_present:TriState=TriState.UNKNOWN;deferred_esop_tax_present:TriState=TriState.UNKNOWN
    total_income:Decimal|None=None;tax_calculation_status:str|None=None;calculation_run_id:str|None=None;calculation_is_stale:bool=True
    blocking_requirements:list[str]=Field(default_factory=list);unsupported_flags:list[str]=Field(default_factory=list);canonical_data_version:str


class EligibilityReason(BaseModel):
    code:str;message:str;field:str|None=None


class ITREligibilityResult(BaseModel):
    form_type:Literal["ITR-1","ITR-2"];assessment_year:str;eligible:bool
    status:Literal["eligible","ineligible","needs_review","unsupported"]
    blocking_reasons:list[EligibilityReason]=Field(default_factory=list);warning_reasons:list[EligibilityReason]=Field(default_factory=list)
    supporting_reasons:list[EligibilityReason]=Field(default_factory=list);unknown_requirements:list[EligibilityReason]=Field(default_factory=list)
    rule_version:str;source_metadata:list[dict]=Field(default_factory=list)
