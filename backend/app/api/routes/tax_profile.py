from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import current_user
from app.core.database import get_db
from app.models import User
from app.schemas import TaxProfileInput, TaxProfileOut
from app.services.tax_profile import TaxProfileService

router = APIRouter(prefix="/tax-profile", tags=["Tax profile"])


@router.get("", response_model=TaxProfileOut)
def get_profile(user: User = Depends(current_user), db: Session = Depends(get_db)): return TaxProfileService(db).get(user.id)


@router.put("", response_model=TaxProfileOut)
def put_profile(data: TaxProfileInput, user: User = Depends(current_user), db: Session = Depends(get_db)): return TaxProfileService(db).upsert(user.id, data)

