from app.models import (DocumentType, NormalizedItemType, RequirementPriority,
                        RequirementType)


class PreparationRuleEngine:
    """Pure requirement definitions; database state is supplied as booleans."""
    def evaluate(self,state:dict) -> list[dict]:
        rules=[]
        def add(code,kind,title,description,priority,reason,document=None,item=None):
            rules.append(dict(requirement_code=code,requirement_type=kind,title=title,description=description,
                priority=priority,reason=reason,related_document_type=document,related_item_type=item,metadata_json={}))
        if not state["form16"]:add("FORM16_REQUIRED",RequirementType.MISSING_DOCUMENT,"Upload Form 16","Upload and process the Form 16 for each employer.",RequirementPriority.HIGH,"Salary and employer TDS need a primary source.",DocumentType.FORM_16)
        if state["form16"] and not state["form26as"]:add("FORM26AS_RECOMMENDED",RequirementType.MISSING_DOCUMENT,"Add Form 26AS","Use Form 26AS to verify deposited TDS credit.",RequirementPriority.MEDIUM,"TDS has not been independently verified.",DocumentType.FORM_26AS)
        if state["investment_activity"] and not state["capital_statement"]:add("CAPITAL_GAINS_STATEMENT_REQUIRED",RequirementType.CAPITAL_GAINS_INFORMATION,"Upload a capital-gains statement","AIS reports investment activity, but sale proceeds are not taxable gains.",RequirementPriority.BLOCKING,"A broker gain/loss summary is required before calculation.",DocumentType.CAPITAL_GAINS_STATEMENT,NormalizedItemType.CAPITAL_GAIN)
        if state["capital_review"]:add("CAPITAL_GAINS_REVIEW",RequirementType.UNSUPPORTED_INCOME,"Review capital gains","At least one gain/loss classification is unsupported or uncertain.",RequirementPriority.BLOCKING,"No unsupported asset or loss is approximated.",DocumentType.CAPITAL_GAINS_STATEMENT,NormalizedItemType.CAPITAL_GAIN)
        for item in state["conflicts"]:
            add(f"CANONICAL_CONFLICT_{item.value.upper()}",RequirementType.CONFIRMATION_REQUIRED,f"Confirm {item.value.replace('_',' ')}", "Choose the correct source or enter a verified correction.",RequirementPriority.BLOCKING,"Processed sources disagree.",item=item)
        if state["home_loan_missing"]:add("HOME_LOAN_DETAILS_REQUIRED",RequirementType.MISSING_VALUE,"Add home-loan details","A home loan was selected but no structured interest value is available.",RequirementPriority.HIGH,"No deduction is inferred from a yes/no answer.",DocumentType.HOME_LOAN_CERTIFICATE)
        if state["health_missing"]:add("80D_DETAILS_REQUIRED",RequirementType.MISSING_VALUE,"Confirm health-insurance amount","Add a verified Section 80D amount or supporting document.",RequirementPriority.HIGH,"No deduction is inferred from a yes/no answer.",DocumentType.HEALTH_INSURANCE_PROOF)
        if state["calculation_stale"]:add("CALCULATION_STALE",RequirementType.CALCULATION_ISSUE,"Recalculate tax","Canonical tax data changed after the last calculation.",RequirementPriority.HIGH,"The previous result is stale.")
        if state["reconciliation_issue"]:add("RECONCILIATION_ISSUE",RequirementType.RECONCILIATION_ISSUE,"Review reconciliation differences","Resolve source differences before relying on the result.",RequirementPriority.HIGH,"The latest reconciliation has warnings or errors.")
        for question in state.get("eligibility_questions",[]):
            rules.append(dict(requirement_code=question["code"],requirement_type=RequirementType.PROFILE_QUESTION,title=question["title"],description=question["question"],priority=RequirementPriority.BLOCKING,reason="This fact is required for deterministic ITR form eligibility.",related_document_type=None,related_item_type=None,metadata_json={"question":question["question"],"answer_type":question["answer_type"],"options":question["options"]}))
        return rules
