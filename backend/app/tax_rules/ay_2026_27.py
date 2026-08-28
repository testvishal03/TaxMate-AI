from decimal import Decimal
from typing import Literal

from app.tax_rules.base import (ZERO, DeductionEvaluation, TaxCalculationInput,
                                TaxCalculationResult, TaxRuleSet, TaxTraceStep,
                                money, progressive_tax, round_to_ten)

D = Decimal


class AY202627RuleSet(TaxRuleSet):
    """AY 2026-27 normal-rate rules for a resident salaried individual below 60."""

    assessment_year = "2026-27"
    rule_version = "AY2026-27.v1.0.0"
    OLD_SLABS = ((D("250000"), ZERO), (D("500000"), D(".05")), (D("1000000"), D(".20")), (None, D(".30")))
    NEW_SLABS = ((D("400000"), ZERO), (D("800000"), D(".05")), (D("1200000"), D(".10")),
                 (D("1600000"), D(".15")), (D("2000000"), D(".20")), (D("2400000"), D(".25")), (None, D(".30")))
    SOURCES = (
        "https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1?fromCampaign=true",
        "https://www.incometaxindia.gov.in/w/special-regimes-for-taxation-of-individuals-huf-aop-boi-ajp-companies-and-co-operative-societies",
        "https://incometaxindia.gov.in/News/BudgetHighlights_2025-26.pdf",
        "https://incometaxindia.gov.in/Documents/income-tax-act-1961-as-amended-by-finance-act-2025.pdf",
    )

    def metadata(self):
        return {"assessment_year": self.assessment_year, "rule_version": self.rule_version,
                "scope": "Resident salaried individual below 60; normal-rate income plus verified listed-equity sections 111A and 112A",
                "verified_on": "2026-08-28", "sources": list(self.SOURCES)}

    @staticmethod
    def _deduction(data, code, label, cap, regime):
        item = data.deductions_reported.get(code)
        reported = max(ZERO, item.amount) if item else ZERO
        eligible = min(reported, cap)
        allowed = regime == "old"
        claimed = eligible if allowed else ZERO
        if not item: status = "not_reported"
        elif not allowed: status = "not_available"
        elif reported > eligible: status = "capped"
        else: status = "claimed"
        explanation = (f"Reported amount limited to the statutory cap of ₹{cap:,.0f}." if status == "capped"
                       else "Not deductible in the selected new tax regime." if status == "not_available"
                       else "Claimed from the latest structured Form 16 data." if status == "claimed"
                       else "No structured amount was found; no deduction was assumed.")
        return DeductionEvaluation(code=code, label=label, reported_amount=money(reported), statutory_cap=cap,
            eligible_amount=money(eligible), claimed_amount=money(claimed), available_in_regime=allowed,
            status=status, explanation=explanation)

    def calculate(self, data: TaxCalculationInput, regime: Literal["old", "new"]):
        salary = max(ZERO, data.salary.amount)
        normal_items = (data.bank_interest, data.deposit_interest, data.dividend, data.other_income)
        normal_gross = money(salary + sum((max(ZERO, x.amount) for x in normal_items), ZERO))
        special_total = money(sum((max(ZERO,x.amount) for x in data.capital_gains),ZERO))
        gross = money(normal_gross + special_total)
        standard = min(salary, D("50000") if regime == "old" else D("75000"))
        deductions = [DeductionEvaluation(code="STANDARD_DEDUCTION", label="Standard deduction", reported_amount=standard,
            statutory_cap=standard, eligible_amount=standard, claimed_amount=standard, available_in_regime=True,
            status="claimed" if salary else "not_reported", explanation=f"AY 2026-27 {regime}-regime standard deduction applied against salary.")]
        deductions.extend([self._deduction(data, "80C", "Section 80C", D("150000"), regime),
                           self._deduction(data, "80CCD_1B", "Section 80CCD(1B)", D("50000"), regime),
                           self._deduction(data, "80D", "Section 80D", D("25000"), regime),
                           self._deduction(data, "PROFESSIONAL_TAX", "Professional tax", D("2500"), regime)])
        claimed = money(sum((x.claimed_amount for x in deductions), ZERO))
        normal_taxable = round_to_ten(max(ZERO, normal_gross - claimed))
        taxable = round_to_ten(normal_taxable + special_total)
        tax, slab_trace = progressive_tax(normal_taxable, self.OLD_SLABS if regime == "old" else self.NEW_SLABS)
        stcg=sum((x.amount for x in data.capital_gains if x.tax_treatment_code=="SECTION_111A"),ZERO)
        ltcg=sum((x.amount for x in data.capital_gains if x.tax_treatment_code=="SECTION_112A"),ZERO)
        special_tax=money(stcg*D(".20")+max(ZERO,ltcg-D("125000"))*D(".125"))
        rebate_limit, rebate_cap = (D("500000"), D("12500")) if regime == "old" else (D("1200000"), D("60000"))
        rebate = min(tax, rebate_cap) if taxable <= rebate_limit else ZERO
        marginal = max(ZERO, tax - (taxable - rebate_limit)) if regime == "new" and taxable > rebate_limit and not data.capital_gains else ZERO
        normal_after_rebate = money(max(ZERO, tax - rebate - marginal))
        after_rebate = money(normal_after_rebate+special_tax)
        unsupported_surcharge = taxable > D("5000000")
        cess = money(after_rebate * D(".04"))
        liability = money(after_rebate + cess)
        tds = money(max(ZERO, data.tds_credit.amount))
        payable, refund = round_to_ten(max(ZERO, liability - tds)), round_to_ten(max(ZERO, tds - liability))
        trace = [TaxTraceStep(code="GROSS_TOTAL_INCOME", label="Gross total income", amount=gross, explanation="Canonical salary and normal-rate income included once."),
                 TaxTraceStep(code="ELIGIBLE_DEDUCTIONS", label="Eligible deductions", amount=-claimed, explanation="Only supported structured deductions are claimed."),
                 TaxTraceStep(code="TAXABLE_INCOME", label="Rounded taxable income", amount=taxable, explanation="Rounded to nearest ₹10 under section 288A.")] + slab_trace + [
                 TaxTraceStep(code="SPECIAL_RATE_CAPITAL_GAINS",label="Special-rate capital-gains tax",amount=special_tax,explanation="Listed-equity STCG under section 111A is taxed at 20%; section 112A LTCG above ₹1,25,000 is taxed at 12.5%."),
                 TaxTraceStep(code="REBATE", label="Section 87A rebate", amount=-rebate, explanation="Applied within the regime-specific threshold."),
                 TaxTraceStep(code="MARGINAL_RELIEF", label="Marginal relief", amount=-marginal, explanation="New-regime relief immediately above ₹12 lakh."),
                 TaxTraceStep(code="CESS", label="Health and education cess (4%)", amount=cess, explanation="Four percent of tax after relief."),
                 TaxTraceStep(code="TDS", label="TDS credit", amount=-tds, explanation=f"Credit sourced from {data.tds_credit.source}."),
                 TaxTraceStep(code="NET_RESULT", label="Estimated payable / refund", amount=payable-refund, explanation="Rounded to nearest ₹10 under section 288B.")]
        warnings = [str(x.get("message", "Review a source item.")) for x in data.review_items]
        included_sources = [data.salary, data.bank_interest, data.deposit_interest, data.dividend, data.other_income, data.tds_credit]
        source_needs_review = any(x.needs_review and x.amount != ZERO for x in included_sources) or any(
            x.needs_review and x.amount != ZERO for x in data.deductions_reported.values())
        if source_needs_review:
            warnings.append("At least one included source amount or deduction is marked for review.")
        unsupported_item = any(x.get("severity") == "unsupported" for x in data.review_items)
        if data.capital_gains and normal_taxable < (D("250000") if regime=="old" else D("400000")):
            unsupported_item=True;warnings.append("Unused basic-exemption adjustment against special-rate gains is not implemented; professional review is required.")
        if data.capital_gains and regime=="new" and taxable>D("1200000") and taxable<=D("1270000"):
            unsupported_item=True;warnings.append("Marginal-relief interaction with special-rate gains is outside the supported calculation scope.")
        if unsupported_surcharge: warnings.append("Taxable income exceeds ₹50 lakh; surcharge is outside this milestone and has not been estimated.")
        if salary == ZERO: warnings.append("No reliable salary amount was found.")
        status = "unsupported" if unsupported_surcharge or unsupported_item else ("needs_review" if salary == ZERO or source_needs_review else ("provisional" if warnings or data.assumptions else "complete"))
        return TaxCalculationResult(financial_year=data.financial_year, assessment_year=data.assessment_year, regime=regime,
            status=status, rule_version=self.rule_version, gross_total_income=gross, eligible_deductions=claimed,
            taxable_income=taxable, tax_before_rebate=tax, rebate=money(rebate), marginal_relief=money(marginal),
            tax_after_rebate=after_rebate, surcharge=ZERO, cess=cess, gross_tax_liability=liability,normal_income_tax=normal_after_rebate,special_rate_tax=special_tax,
            tds_credit=tds, estimated_tax_payable=payable, estimated_refund=refund, deductions=deductions,
            trace=trace, assumptions=list(data.assumptions), warnings=warnings, source_document_ids=data.source_document_ids)
