from app.tax_rules.base import TaxRuleSet


class AY202627RuleSet(TaxRuleSet):
    """Architecture placeholder. No slab, deduction, or tax computation is implemented."""
    assessment_year = "2026-27"

    def validate_context(self, context: dict) -> list[str]:
        return []

