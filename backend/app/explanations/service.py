class TaxExplanationService:
    EXPLANATIONS = {
        "gross_salary": "This is your salary before applicable deductions and adjustments are considered.",
        "standard_deduction": "This is a fixed deduction available against eligible salary income, subject to rules for the relevant assessment year and tax regime.",
        "income_chargeable_under_salaries": "This is salary income remaining after applicable salary adjustments shown in Form 16.",
        "total_taxable_income": "This is the amount of income used for tax computation after applicable adjustments and deductions.",
        "section_80c": "Section 80C covers certain eligible investments and payments, subject to the tax rules, assessment year, tax regime, and applicable limits.",
        "section_80ccd_1b": "This field records an eligible NPS deduction reported in Form 16; eligibility depends on the applicable rules and regime.",
        "section_80d": "This field records eligible health-insurance-related deductions reported in Form 16, subject to applicable rules.",
        "income_tax": "This is the income tax reported in your Form 16 before other components may be added.",
        "surcharge": "Surcharge is an additional tax component that may apply under the rules for the relevant assessment year.",
        "health_education_cess": "This is the health and education cess reported as part of your tax calculation.",
        "total_tax_payable": "This is the total tax liability reported in the document; it is not independently recalculated by TaxMate in this milestone.",
        "tds_deducted": "TDS is tax that your employer has already deducted from your salary and deposited with the government.",
    }

    def all(self) -> dict[str, str]: return dict(self.EXPLANATIONS)
    def explain(self, field_name: str) -> str | None: return self.EXPLANATIONS.get(field_name)

