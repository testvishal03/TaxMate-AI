from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models import User
from app.schemas import (AssistantAskRequest, AssistantAskResponse, AssistantConversationCreate,
                         AssistantConversationDetail, AssistantConversationOut)
from app.services.tax_assistant import TaxAssistantService

router=APIRouter(prefix="/assistant",tags=["Tax assistant"])


@router.get("/status")
def status(_:User=Depends(current_user)):
    settings=get_settings();return {"enabled":settings.ai_enabled,"provider":settings.llm_provider if settings.ai_enabled else None,
        "disclaimer":"Tax calculations come from deterministic rules, not the language model."}


@router.post("/conversations",response_model=AssistantConversationOut)
def create(payload:AssistantConversationCreate,user:User=Depends(current_user),db:Session=Depends(get_db)):
    return TaxAssistantService(db).create_conversation(user.id,payload.title)


@router.get("/conversations",response_model=list[AssistantConversationOut])
def conversations(user:User=Depends(current_user),db:Session=Depends(get_db)):
    return TaxAssistantService(db).list_conversations(user.id)


@router.get("/conversations/{conversation_id}",response_model=AssistantConversationDetail)
def conversation(conversation_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    return TaxAssistantService(db).conversation(user.id,conversation_id)


@router.post("/conversations/{conversation_id}/messages",response_model=AssistantAskResponse)
def ask(conversation_id:str,payload:AssistantAskRequest,user:User=Depends(current_user),db:Session=Depends(get_db)):
    return TaxAssistantService(db).ask(user.id,conversation_id,payload.message,payload.use_my_tax_data)


@router.post("/ask",response_model=AssistantAskResponse)
def ask_shortcut(payload:AssistantAskRequest,user:User=Depends(current_user),db:Session=Depends(get_db)):
    service=TaxAssistantService(db);conversation=service.create_conversation(user.id)
    return service.ask(user.id,conversation.id,payload.message,payload.use_my_tax_data)
