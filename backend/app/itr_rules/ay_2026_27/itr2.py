from app.itr_rules.base import ITRFormRule
from app.itr_rules.models import ITRFilingProfile,ITREligibilityResult,TriState
from app.itr_rules.ay_2026_27.common import RULE_VERSION,SOURCES,reason

class ITR2AY202627Rule(ITRFormRule):
    form_type="ITR-2";assessment_year="2026-27";rule_version=RULE_VERSION
    def evaluate(self,profile:ITRFilingProfile):
        p=profile
        blocked=[];unknowns=[];support=[];warnings=[]
        for field,label in (("business_income_present","business income"),("professional_income_present","professional income")):
            value=getattr(p,field)
            if value==TriState.UNKNOWN:unknowns.append(reason(f"ITR2_UNKNOWN_{field.upper()}",f"Confirm whether {label} exists.",field))
            elif value==TriState.YES:blocked.append(reason("ITR2_BUSINESS_INCOME_NOT_SUPPORTED" if field.startswith("business") else "ITR2_PROFESSIONAL_INCOME_NOT_SUPPORTED",f"TaxMate's ITR-2 scope does not cover {label}.",field))
        if p.residential_status=="unknown":unknowns.append(reason("ITR2_UNKNOWN_RESIDENTIAL_STATUS","Confirm residential status.","residential_status"))
        elif p.residential_status!="resident_ordinary":blocked.append(reason("ITR2_COMPLEX_UNSUPPORTED_CASE","Although ITR-2 can cover non-residents, TaxMate's current calculation/draft scope is resident individuals only.","residential_status"))
        for field,label in (("foreign_assets_present","foreign assets"),("foreign_income_present","foreign income"),("brought_forward_loss_present","brought-forward losses"),("loss_carry_forward_required","loss carry-forward")):
            value=getattr(p,field)
            if value==TriState.UNKNOWN:unknowns.append(reason(f"ITR2_UNKNOWN_{field.upper()}",f"Confirm {label} status.",field))
            elif value==TriState.YES:blocked.append(reason("ITR2_COMPLEX_UNSUPPORTED_CASE",f"{label.title()} require mapping outside TaxMate's current draft scope.",field))
        if p.other_capital_gains_present:blocked.append(reason("ITR2_COMPLEX_UNSUPPORTED_CASE","Unsupported capital-gains categories or losses require review."))
        if p.tax_calculation_status in {"unsupported","failed"}:blocked.append(reason("ITR2_COMPLEX_UNSUPPORTED_CASE","The current tax calculation contains an unsupported condition.","tax_calculation_status"))
        if p.salary_income_present:support.append(reason("ITR2_SALARY_SUPPORTED","Salary income is supported."))
        if p.capital_gains_present:support.append(reason("ITR2_CAPITAL_GAINS_SUPPORTED","Supported listed-equity capital gains can be represented separately."))
        if p.bank_interest_present or p.deposit_interest_present or p.dividend_income_present:support.append(reason("ITR2_OTHER_SOURCES_SUPPORTED","Supported other-source income is included."))
        if p.calculation_is_stale:unknowns.append(reason("ITR2_CALCULATION_NOT_CURRENT","A current deterministic calculation is required.","calculation_run_id"))
        status="unsupported" if blocked else "needs_review" if unknowns else "eligible"
        return ITREligibilityResult(form_type=self.form_type,assessment_year=p.assessment_year,eligible=status=="eligible",status=status,blocking_reasons=blocked,warning_reasons=warnings,supporting_reasons=support,unknown_requirements=unknowns,rule_version=self.rule_version,source_metadata=SOURCES)
