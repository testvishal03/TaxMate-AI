from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import current_user
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models import User
from app.schemas import (TaxCalculationInputOut, TaxCalculationListItem,
                         TaxCalculationOut, TaxCalculationRequest, TaxComparisonOut)
from app.services.tax_calculations import TaxCalculationService
from app.tax_rules.registry import get_rule_set

router = APIRouter(tags=["Tax calculations"])


@router.get("/tax-calculations/input", response_model=TaxCalculationInputOut)
def input_preview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return TaxCalculationService(db).preview_input(user.id)


@router.post("/tax-calculations/run", response_model=TaxCalculationOut)
def run(payload: TaxCalculationRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    service = TaxCalculationService(db)
    return service.response(service.run(user.id, payload.regime))


@router.get("/tax-calculations", response_model=list[TaxCalculationListItem])
def history(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return TaxCalculationService(db).list(user.id)


@router.post("/tax-calculations/compare", response_model=TaxComparisonOut)
def compare(user: User = Depends(current_user), db: Session = Depends(get_db)):
    service = TaxCalculationService(db)
    return service.comparison_response(*service.compare(user.id))


@router.get("/tax-calculations/comparison/latest", response_model=TaxComparisonOut)
def latest_comparison(user: User = Depends(current_user), db: Session = Depends(get_db)):
    service = TaxCalculationService(db)
    return service.comparison_response(*service.latest_comparison(user.id))


@router.get("/tax-calculations/{run_id}", response_model=TaxCalculationOut)
def detail(run_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    service = TaxCalculationService(db)
    return service.response(service.get(user.id, run_id))


@router.get("/tax-rules/{assessment_year}")
def rule_metadata(assessment_year: str, _: User = Depends(current_user)):
    rules = get_rule_set(assessment_year)
    if not rules: raise AppError("ASSESSMENT_YEAR_UNSUPPORTED", "Rules for this assessment year are not available.", 404)
    return rules.metadata()
