from fastapi import APIRouter,Depends
from sqlalchemy.orm import Session
from app.api.dependencies.auth import current_user
from app.core.database import get_db
from app.models import User
from app.schemas import PreparationAnswerRequest,PreparationRequirementOut,PreparationSummaryOut
from app.services.preparation import PreparationService

router=APIRouter(prefix="/itr-preparation",tags=["ITR preparation"])
@router.post("/start",response_model=PreparationSummaryOut)
def start(user:User=Depends(current_user),db:Session=Depends(get_db)):return PreparationService(db).summary(user.id)
@router.get("",response_model=PreparationSummaryOut)
def current(user:User=Depends(current_user),db:Session=Depends(get_db)):return PreparationService(db).summary(user.id)
@router.get("/requirements",response_model=list[PreparationRequirementOut])
def requirements(user:User=Depends(current_user),db:Session=Depends(get_db)):return PreparationService(db).sync(user.id)
@router.get("/next-action",response_model=PreparationRequirementOut|None)
def next_action(user:User=Depends(current_user),db:Session=Depends(get_db)):return PreparationService(db).next(user.id)
@router.post("/requirements/{requirement_id}/dismiss",response_model=PreparationRequirementOut)
def dismiss(requirement_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):return PreparationService(db).resolve(user.id,requirement_id)
@router.get("/eligibility-questions",response_model=None)
def eligibility_questions(user:User=Depends(current_user),db:Session=Depends(get_db)):return PreparationService(db).eligibility_questions(user.id)
@router.post("/answers",response_model=None)
def answer(payload:PreparationAnswerRequest,user:User=Depends(current_user),db:Session=Depends(get_db)):return PreparationService(db).answer(user.id,payload.question_code,payload.value)
