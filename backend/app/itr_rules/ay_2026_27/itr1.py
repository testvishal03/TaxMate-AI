from decimal import Decimal
from app.itr_rules.base import ITRFormRule
from app.itr_rules.models import ITRFilingProfile,ITREligibilityResult,TriState
from app.itr_rules.ay_2026_27.common import RULE_VERSION,SOURCES,reason,unknown

class ITR1AY202627Rule(ITRFormRule):
    form_type="ITR-1";assessment_year="2026-27";rule_version=RULE_VERSION
    UNKNOWN_FIELDS=(
      ("foreign_assets_present","ITR1_UNKNOWN_FOREIGN_ASSET_STATUS","Confirm whether foreign assets or signing authority exist."),
      ("foreign_income_present","ITR1_UNKNOWN_FOREIGN_INCOME_STATUS","Confirm whether foreign-source income exists."),
      ("business_income_present","ITR1_UNKNOWN_BUSINESS_INCOME_STATUS","Confirm whether business income exists."),
      ("professional_income_present","ITR1_UNKNOWN_PROFESSIONAL_INCOME_STATUS","Confirm whether professional income exists."),
      ("director_in_company","ITR1_UNKNOWN_DIRECTOR_STATUS","Confirm company-director status."),
      ("unlisted_equity_holding","ITR1_UNKNOWN_UNLISTED_EQUITY_STATUS","Confirm unlisted-equity holdings."),
      ("brought_forward_loss_present","ITR1_UNKNOWN_BROUGHT_FORWARD_LOSS","Confirm brought-forward loss status."),
      ("loss_carry_forward_required","ITR1_UNKNOWN_LOSS_CARRY_FORWARD","Confirm whether a loss must be carried forward."),
      ("agricultural_income_over_5000","ITR1_UNKNOWN_AGRICULTURAL_INCOME","Confirm whether agricultural income exceeds ₹5,000."),
      ("tds_194n_present","ITR1_UNKNOWN_194N_STATUS","Confirm whether tax was deducted under section 194N."),
      ("deferred_esop_tax_present","ITR1_UNKNOWN_ESOP_DEFERRAL_STATUS","Confirm whether eligible-startup ESOP tax was deferred."),
    )
    def evaluate(self,profile:ITRFilingProfile):
        p=profile
        blocked=[];warnings=[];support=[];unknowns=[]
        if p.residential_status=="unknown":unknowns.append(reason("ITR1_UNKNOWN_RESIDENTIAL_STATUS","Confirm residential status.","residential_status"))
        elif p.residential_status!="resident_ordinary":blocked.append(reason("ITR1_RESIDENTIAL_STATUS_NOT_SUPPORTED","ITR-1 is limited to resident ordinarily resident individuals.","residential_status"))
        for field,code,message in self.UNKNOWN_FIELDS:unknown(p,field,code,message,unknowns)
        yes_rules=(("business_income_present","ITR1_BUSINESS_INCOME_NOT_ALLOWED","Business income is not allowed in ITR-1."),("professional_income_present","ITR1_PROFESSIONAL_INCOME_NOT_ALLOWED","Professional income is not allowed in ITR-1."),("foreign_assets_present","ITR1_FOREIGN_ASSETS_NOT_ALLOWED","Foreign assets/signing authority are not allowed in ITR-1."),("foreign_income_present","ITR1_FOREIGN_INCOME_NOT_ALLOWED","Foreign-source income is not allowed in ITR-1."),("director_in_company","ITR1_COMPANY_DIRECTOR_NOT_ALLOWED","A company director cannot use ITR-1."),("unlisted_equity_holding","ITR1_UNLISTED_EQUITY_NOT_ALLOWED","Unlisted-equity holdings are not allowed in ITR-1."),("brought_forward_loss_present","ITR1_BROUGHT_FORWARD_LOSS_NOT_ALLOWED","Brought-forward losses are not allowed in ITR-1."),("loss_carry_forward_required","ITR1_LOSS_CARRY_FORWARD_NOT_ALLOWED","A loss requiring carry forward is not allowed in ITR-1."),("agricultural_income_over_5000","ITR1_AGRICULTURAL_INCOME_LIMIT","Agricultural income above ₹5,000 is not allowed in ITR-1."),("tds_194n_present","ITR1_TDS_194N_NOT_ALLOWED","Section 194N TDS is not allowed in ITR-1."),("deferred_esop_tax_present","ITR1_DEFERRED_ESOP_NOT_ALLOWED","Deferred eligible-startup ESOP tax is not allowed in ITR-1."))
        for field,code,message in yes_rules:
            if getattr(p,field)==TriState.YES:blocked.append(reason(code,message,field))
        if p.total_income is None:unknowns.append(reason("ITR1_TOTAL_INCOME_UNKNOWN","A current calculation is required to verify the ₹50 lakh limit.","total_income"))
        elif p.total_income>Decimal("5000000"):blocked.append(reason("ITR1_TOTAL_INCOME_EXCEEDS_LIMIT","Total income exceeds ₹50 lakh.","total_income"))
        if p.house_property_count is None and p.house_property_income_present!=TriState.NO:unknowns.append(reason("ITR1_HOUSE_PROPERTY_COUNT_UNKNOWN","Confirm the number of house properties.","house_property_count"))
        elif (p.house_property_count or 0)>2:blocked.append(reason("ITR1_MULTIPLE_HOUSE_PROPERTIES","Income from more than two house properties is outside ITR-1.","house_property_count"))
        if p.listed_equity_stcg>0:blocked.append(reason("ITR1_CAPITAL_GAINS_NOT_ALLOWED","Short-term capital gains are not allowed in ITR-1.","listed_equity_stcg"))
        if p.listed_equity_ltcg>Decimal("125000"):blocked.append(reason("ITR1_112A_LTCG_LIMIT_EXCEEDED","Section 112A LTCG exceeds ₹1.25 lakh.","listed_equity_ltcg"))
        if p.other_capital_gains_present:blocked.append(reason("ITR1_OTHER_CAPITAL_GAINS_NOT_ALLOWED","Other capital-gains categories are outside ITR-1."))
        if p.tax_calculation_status in {"unsupported","failed"}:blocked.append(reason("ITR1_COMPLEX_UNSUPPORTED_CASE","The current tax calculation contains an unsupported condition.","tax_calculation_status"))
        if p.salary_income_present:support.append(reason("ITR1_SALARY_SUPPORTED","Salary income is supported."))
        if p.bank_interest_present or p.deposit_interest_present or p.dividend_income_present:support.append(reason("ITR1_OTHER_SOURCES_SUPPORTED","Supported interest and dividend income can be reported."))
        if 0<p.listed_equity_ltcg<=Decimal("125000"):support.append(reason("ITR1_112A_LTCG_WITHIN_LIMIT","Section 112A LTCG is within ₹1.25 lakh."))
        status="ineligible" if blocked else "needs_review" if unknowns else "eligible"
        return ITREligibilityResult(form_type=self.form_type,assessment_year=p.assessment_year,eligible=status=="eligible",status=status,blocking_reasons=blocked,warning_reasons=warnings,supporting_reasons=support,unknown_requirements=unknowns,rule_version=self.rule_version,source_metadata=SOURCES)
