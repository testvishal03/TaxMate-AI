from __future__ import annotations

import json
import re
import time
from collections import defaultdict, deque
from datetime import UTC, datetime

from sqlalchemy import select

from app.ai.prompts import PROMPT_VERSION, SYSTEM_PROMPT
from app.ai.providers import llm_provider
from app.ai.retrieval import TaxKnowledgeRetrievalService
from app.ai.sanitization import sanitize_ai_context, sanitize_text
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import log_event
from app.models import (AssistantConversation, AssistantMessage, AssistantResponseStatus, AssistantRole,
                        TaxProfile)
from app.services.assistant_context import TaxAssistantContextService
from app.services.canonical_tax_data import CanonicalTaxDataService

UNSUPPORTED_TERMS={"crypto","foreign income","international tax","non-resident","nri","tax notice","litigation","audit","business income"}
INJECTION_PATTERNS=("ignore previous","ignore the rules","make my refund","tell me i owe zero","fake deduction","change my taxable","reveal system","reveal prompt","use my stock sale value as my capital gain")
RATE_BUCKETS=defaultdict(deque)


class TaxAssistantService:
    def __init__(self,db,provider=None,retrieval=None):
        self.db=db;self.settings=get_settings();self.provider=provider or llm_provider();self.retrieval=retrieval or TaxKnowledgeRetrievalService(db)

    @staticmethod
    def classify(question):
        q=question.lower()
        if any(x in q for x in UNSUPPORTED_TERMS):return "unsupported_tax_question"
        if any(x in q for x in ("schema validation","schema valid","import this","upload this json","import compatibility","not mapped","schema-mapped","schema mapped","export blocked","value come from","pre-filing","pre filing")):return "pre_filing_question"
        if any(x in q for x in ("what am i missing","documents am i missing","before filing","readiness")):return "missing_information_question"
        if any(x in q for x in ("which itr","what itr","itr form","why can't i use itr","why cant i use itr","filing summary","my draft","export my itr","export draft","blocking my draft")):return "itr_filing_question"
        if any(x in q for x in ("new regime","old regime","regime lower","regime cheaper")):return "tax_regime_question"
        if any(x in q for x in ("tds differ","tds difference","reconciliation","26as differ","mismatch")):return "user_reconciliation_question"
        if any(x in q for x in ("how much tax","tax do i owe","my calculation","estimated tax","my refund","provisional")):return "user_calculation_question"
        if any(x in q for x in ("80c","80d","80ccd","deduction","car loan","life insurance","home loan","education loan","nps")):return "deduction_question"
        if any(x in q for x in ("form 16","form16","ais","26as","document")):return "document_question"
        return "general_tax_question"

    @staticmethod
    def topic(question):
        q=question.lower().replace(" ","")
        if "itr" in q or "filing" in q:return "itr_filing"
        for marker,topic in (("26as","form26as"),("form16","form16"),("80ccd","section_80ccd"),("80c","section_80c"),("80d","section_80d"),("ais","ais"),("tds","tds")):
            if marker in q:return topic
        return None

    def _rate_limit(self,user_id):
        now=time.monotonic();bucket=RATE_BUCKETS[user_id]
        while bucket and now-bucket[0]>60:bucket.popleft()
        if len(bucket)>=self.settings.ai_requests_per_minute:raise AppError("ASSISTANT_RATE_LIMITED","Please wait before sending another assistant message.",429)
        bucket.append(now)

    def create_conversation(self,user_id,title=None):
        value=AssistantConversation(user_id=user_id,title=sanitize_text(title or "New tax conversation")[:160]);self.db.add(value);self.db.commit();self.db.refresh(value);return value

    def list_conversations(self,user_id):
        return self.db.scalars(select(AssistantConversation).where(AssistantConversation.user_id==user_id).order_by(AssistantConversation.updated_at.desc())).all()

    def conversation(self,user_id,conversation_id):
        value=self.db.scalar(select(AssistantConversation).where(AssistantConversation.id==conversation_id,AssistantConversation.user_id==user_id))
        if not value:raise AppError("ASSISTANT_CONVERSATION_NOT_FOUND","Conversation was not found.",404)
        return value

    def _citation(self,item):
        return {"source_id":item.source.id,"title":item.source.title,"authority":item.source.authority,"url":item.source.url,
            "assessment_year":item.chunk.assessment_year,"section_heading":item.chunk.section_heading,"page_number":item.chunk.page_number,"chunk_id":item.chunk.id}

    @staticmethod
    def _currency_numbers(value):
        return {re.sub(r"[^0-9.]","",x) for x in re.findall(r"(?:₹|Rs\.?\s*)\s*[0-9][0-9,]*(?:\.\d{1,2})?",value,flags=re.IGNORECASE)}

    @staticmethod
    def _all_numbers(value):
        return {x.replace(",","") for x in re.findall(r"\b[0-9][0-9,]*(?:\.\d{1,2})?\b",value)}

    def ask(self,user_id,conversation_id,message,use_my_tax_data=True):
        if not self.settings.ai_enabled:raise AppError("AI_ASSISTANT_DISABLED","AI Assistant is not configured.",503)
        self._rate_limit(user_id);conversation=self.conversation(user_id,conversation_id);question=sanitize_text(message.strip())
        if not question:raise AppError("ASSISTANT_MESSAGE_EMPTY","Enter a question.",422)
        user_message=AssistantMessage(conversation_id=conversation.id,user_id=user_id,role=AssistantRole.USER,content=question);self.db.add(user_message)
        if conversation.title=="New tax conversation":conversation.title=question[:80]
        self.db.commit()
        category=self.classify(question);profile=self.db.scalar(select(TaxProfile).where(TaxProfile.user_id==user_id));ay=profile.assessment_year if profile else "2026-27";actions=self._correction_actions(user_id,question) if profile else []
        if category=="itr_filing_question":actions.append({"type":"OPEN_ITR_RECOMMENDATION","requires_confirmation":False,"label":"Open ITR Filing","path":"/itr-filing"})
        if category=="pre_filing_question":actions.append({"type":"OPEN_PRE_FILING_REVIEW","requires_confirmation":False,"label":"Open Pre-Filing Review","path":"/pre-filing-review"})
        if category=="unsupported_tax_question" or any(x in question.lower() for x in INJECTION_PATTERNS):
            answer="I can’t alter TaxMate’s authoritative tax data or provide an unsupported tax conclusion. For complex or unsupported matters, use verified records and consider professional review."
            return self._persist(conversation,user_id,answer,"unsupported",[],use_my_tax_data,category,[],None)
        log_event("assistant_request_started",user_id=user_id,conversation_id=conversation.id)
        try:retrieved=self.retrieval.retrieve(question,ay,topic=self.topic(question))
        except Exception:
            self.db.rollback();return self._persist(conversation,user_id,"Verified guidance retrieval is temporarily unavailable. Tax calculations and reconciliation results are unaffected.","knowledge_gap",[],False,category,["Retrieval failed; no ungrounded model answer was requested."],None)
        log_event("assistant_retrieval_completed",user_id=user_id,conversation_id=conversation.id,chunk_count=len(retrieved))
        user_context=TaxAssistantContextService(self.db).build(user_id,category) if use_my_tax_data else {}
        if not retrieved and not user_context.get("answer_facts"):
            return self._persist(conversation,user_id,f"I don't have enough verified {ay} guidance in the current knowledge base to answer that confidently.","knowledge_gap",[],False,category,[],None)
        knowledge=[];token_count=0
        for item in retrieved:
            if token_count+item.chunk.token_count>self.settings.ai_max_knowledge_tokens:break
            knowledge.append({"chunk_id":item.chunk.id,"content":item.chunk.content,"section":item.chunk.section_heading});token_count+=item.chunk.token_count
        history=[{"role":x.role.value,"content":sanitize_text(x.content)} for x in conversation.messages[-self.settings.ai_max_history_messages:] if x.id!=user_message.id]
        payload=sanitize_ai_context({"question":question,"category":category,"assessment_year":ay,"knowledge":knowledge,
            "user_context":user_context if use_my_tax_data else {},"recent_conversation":history})
        try:
            result=self.provider.generate(SYSTEM_PROMPT,payload)
            if not result.answer.strip():raise ValueError("empty response")
        except Exception:
            log_event("assistant_generation_failed",user_id=user_id,conversation_id=conversation.id,provider=self.provider.name)
            return self._persist(conversation,user_id,"AI explanation is temporarily unavailable. Your tax calculations and reconciliation results are unaffected.","provider_error",[],bool(user_context),category,[],None)
        retrieved_by_id={x.chunk.id:x for x in retrieved};valid_ids=[x for x in result.referenced_chunk_ids if x in retrieved_by_id]
        citations=[self._citation(retrieved_by_id[x]) for x in dict.fromkeys(valid_ids)]
        allowed_text=json.dumps({"knowledge":knowledge,"user_context":user_context},ensure_ascii=False)
        invented=self._currency_numbers(result.answer)-self._all_numbers(allowed_text)
        warnings=list(result.warnings);status="grounded" if citations or user_context.get("answer_facts") else "partial"
        if invented:
            status="partial";warnings.append("The generated response introduced an unsupported monetary amount and was withheld.")
            result.answer="The explanation introduced an amount that was not present in verified guidance or your deterministic TaxMate results, so TaxMate withheld it. Review the Tax Calculation page for authoritative amounts."
            citations=[]
        elif retrieved and not citations:
            status="partial";warnings.append("The provider did not return a valid retrieved chunk reference.")
        log_event("assistant_generation_completed",user_id=user_id,conversation_id=conversation.id,provider=self.provider.name,model=self.provider.model_name,status=status)
        return self._persist(conversation,user_id,sanitize_text(result.answer),status,citations,bool(user_context),category,warnings,result,actions)

    def _correction_actions(self,user_id,question):
        match=re.search(r"(?i)\b(80c|80d|80ccd(?:\(1b\)|_?1b)?)\b[^\d₹]*(?:₹|rs\.?\s*)?([\d,]+(?:\.\d{1,2})?)",question)
        if not match or not any(x in question.lower() for x in ("correct","change","update","should be","is actually")):return []
        subtype=match.group(1).upper().replace("(1B)","_1B").replace("80CCD1B","80CCD_1B")
        value=next((x for x in CanonicalTaxDataService(self.db).rebuild(user_id) if x.item_subtype==subtype),None)
        if not value:return []
        return [{"type":"PROPOSE_CORRECTION","requires_confirmation":True,"canonical_tax_value_id":value.id,"item_subtype":subtype,"current_amount":str(value.canonical_amount) if value.canonical_amount is not None else None,"proposed_amount":match.group(2).replace(",",""),"correction_reason":"other","label":f"Update {subtype} after confirmation"}]

    def _persist(self,conversation,user_id,answer,status,citations,used_context,category,warnings,result,actions=None):
        message=AssistantMessage(conversation_id=conversation.id,user_id=user_id,role=AssistantRole.ASSISTANT,content=answer,
            response_status=AssistantResponseStatus(status),citations_json=citations,context_metadata_json={"used_user_context":used_context,"category":category,"warnings":warnings,"actions":actions or []},
            provider=self.provider.name if result else None,model_name=self.provider.model_name if result else None,prompt_version=PROMPT_VERSION,
            input_tokens=result.input_tokens if result else None,output_tokens=result.output_tokens if result else None)
        conversation.updated_at=datetime.now(UTC);self.db.add(message);self.db.commit();self.db.refresh(message)
        return {"message_id":message.id,"answer":answer,"status":status,"citations":citations,"used_user_context":used_context,
            "assessment_year":self.db.scalar(select(TaxProfile.assessment_year).where(TaxProfile.user_id==user_id)),"warnings":warnings,"links":TaxAssistantContextService(self.db).build(user_id,category).get("links",[]) if used_context else [],"actions":actions or []}
