from app.itr_rules.ay_2026_27 import ITR1AY202627Rule,ITR2AY202627Rule

RULES={"2026-27":[ITR1AY202627Rule(),ITR2AY202627Rule()]}
def get_itr_rule_set(assessment_year:str):return RULES.get(assessment_year)
