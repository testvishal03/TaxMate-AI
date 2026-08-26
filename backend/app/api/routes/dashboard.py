from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import current_user
from app.core.database import get_db
from app.models import User
from app.repositories import DocumentRepository, TaxProfileRepository
from app.schemas import ReadinessOut
from app.services.readiness import ReadinessService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/readiness", response_model=ReadinessOut)
def readiness(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ReadinessService().calculate(TaxProfileRepository(db).for_user(user.id), DocumentRepository(db).for_user(user.id))

