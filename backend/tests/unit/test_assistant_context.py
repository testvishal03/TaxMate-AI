from decimal import Decimal

from app.models import (CalculationRegime, CalculationStatus, TaxCalculationRun,
                        TaxProfile, TaxRegimeComparison, EmploymentType, User)
from app.services.assistant_context import TaxAssistantContextService


def test_regime_context_uses_exact_deterministic_results_and_no_identity(db):
    user=User(full_name="Sensitive Name",email="sensitive@example.com",password_hash="secret-hash");db.add(user);db.flush()
    db.add(TaxProfile(user_id=user.id,financial_year="2025-26",assessment_year="2026-27",employment_type=EmploymentType.SALARIED))
    common={"user_id":user.id,"financial_year":"2025-26","assessment_year":"2026-27","status":CalculationStatus.COMPLETE,
        "input_hash":"a"*64,"input_snapshot_json":{},"result_snapshot_json":{},"gross_total_income":Decimal("1200000"),
        "eligible_deductions":Decimal("0"),"taxable_income":Decimal("1125000"),"gross_tax_liability":Decimal("50000"),
        "tds_credit":Decimal("0"),"estimated_refund":Decimal("0"),"rule_version":"test"}
    old=TaxCalculationRun(**common,regime=CalculationRegime.OLD,estimated_tax_payable=Decimal("72300"));db.add(old);db.flush()
    newer={**common,"input_hash":"b"*64,"taxable_income":Decimal("1100000"),"gross_tax_liability":Decimal("54100")}
    new=TaxCalculationRun(**newer,regime=CalculationRegime.NEW,estimated_tax_payable=Decimal("54100"));db.add(new);db.flush()
    db.add(TaxRegimeComparison(user_id=user.id,financial_year="2025-26",assessment_year="2026-27",old_regime_run_id=old.id,
        new_regime_run_id=new.id,old_regime_tax=Decimal("72300"),new_regime_tax=Decimal("54100"),difference_amount=Decimal("18200"),
        lower_tax_regime=CalculationRegime.NEW,status=CalculationStatus.COMPLETE));db.commit()
    context=TaxAssistantContextService(db).build(user.id,"tax_regime_question");rendered=str(context)
    assert context["deterministic_comparison"]["difference"]=="18200.00"
    assert context["deterministic_comparison"]["old_tax"]=="72300.00"
    assert "Sensitive Name" not in rendered and "sensitive@example.com" not in rendered and "secret-hash" not in rendered
