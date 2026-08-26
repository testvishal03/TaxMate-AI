from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.dependencies.auth import current_user
from app.core.database import get_db
from app.models import User
from app.schemas import ReconciliationResultOut, ReconciliationSummaryOut
from app.services.reconciliation import TaxReconciliationService

router=APIRouter(prefix="/reconciliation",tags=["Reconciliation"])
@router.post("/run",response_model=ReconciliationSummaryOut)
def run(user:User=Depends(current_user),db:Session=Depends(get_db)):return TaxReconciliationService(db).run(user.id)
@router.get("",response_model=ReconciliationSummaryOut)
@router.get("/summary",response_model=ReconciliationSummaryOut)
def summary(user:User=Depends(current_user),db:Session=Depends(get_db)):return TaxReconciliationService(db).latest(user.id)
@router.get("/{result_id}",response_model=ReconciliationResultOut)
def result(result_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):return TaxReconciliationService(db).result(user.id,result_id)
