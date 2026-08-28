from fastapi import APIRouter,Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import current_user
from app.core.database import get_db
from app.models import User
from app.schemas import CanonicalConfirmRequest,CanonicalCorrectionRequest,CanonicalTaxValueOut
from app.services.canonical_tax_data import CanonicalTaxDataService

router=APIRouter(prefix="/canonical-tax-data",tags=["Canonical tax data"])

@router.get("",response_model=list[CanonicalTaxValueOut])
def list_values(user:User=Depends(current_user),db:Session=Depends(get_db)):return CanonicalTaxDataService(db).rebuild(user.id)

@router.post("/{value_id}/confirm",response_model=CanonicalTaxValueOut)
def confirm(value_id:str,payload:CanonicalConfirmRequest,user:User=Depends(current_user),db:Session=Depends(get_db)):return CanonicalTaxDataService(db).confirm(user.id,value_id,payload.confirmed_amount,payload.source_document_id)

@router.post("/{value_id}/correct",response_model=CanonicalTaxValueOut)
def correct(value_id:str,payload:CanonicalCorrectionRequest,user:User=Depends(current_user),db:Session=Depends(get_db)):return CanonicalTaxDataService(db).correct(user.id,value_id,payload.corrected_amount,payload.correction_reason,payload.explanation,payload.supporting_document_id)
