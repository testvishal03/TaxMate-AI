from app.tax_rules.ay_2026_27 import AY202627RuleSet
from app.tax_rules.base import TaxRuleSet

_RULES: dict[str, TaxRuleSet] = {"2026-27": AY202627RuleSet()}


def get_rule_set(assessment_year: str) -> TaxRuleSet | None:
    return _RULES.get(assessment_year)


def supported_assessment_years() -> list[str]:
    return sorted(_RULES)
