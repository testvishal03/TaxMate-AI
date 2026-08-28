from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (KnowledgeChunk, KnowledgeDocument, KnowledgeEmbedding, KnowledgeProcessingStatus,
                        KnowledgeSource, KnowledgeTaxRegime, KnowledgeTopic)


@dataclass
class RetrievedChunk:
    chunk: KnowledgeChunk
    source: KnowledgeSource
    score: float


class VectorStore(Protocol):
    def upsert(self, chunk: KnowledgeChunk, vector: list[float], provider: str, model_name: str) -> None: ...
    def search(self, query_vector: list[float], query: str, assessment_year: str | None,
               tax_regime: str | None, topic: str | None, limit: int) -> list[RetrievedChunk]: ...


class MySQLVectorStore:
    """Portable relational vector store. Exact metadata filtering precedes in-process cosine ranking."""
    def __init__(self, db: Session): self.db=db

    def upsert(self, chunk, vector, provider, model_name):
        value=self.db.scalar(select(KnowledgeEmbedding).where(KnowledgeEmbedding.chunk_id==chunk.id))
        if value:
            value.vector_json=vector;value.provider=provider;value.model_name=model_name;value.dimensions=len(vector)
        else:self.db.add(KnowledgeEmbedding(chunk_id=chunk.id,provider=provider,model_name=model_name,dimensions=len(vector),vector_json=vector))

    @staticmethod
    def _cosine(a,b):
        if len(a)!=len(b):return 0.0
        denom=math.sqrt(sum(x*x for x in a))*math.sqrt(sum(x*x for x in b))
        return sum(x*y for x,y in zip(a,b))/denom if denom else 0.0

    def search(self, query_vector, query, assessment_year, tax_regime, topic, limit):
        statement=select(KnowledgeChunk,KnowledgeSource,KnowledgeEmbedding).join(KnowledgeSource,KnowledgeSource.id==KnowledgeChunk.source_id).join(KnowledgeEmbedding,KnowledgeEmbedding.chunk_id==KnowledgeChunk.id).join(KnowledgeDocument,KnowledgeDocument.id==KnowledgeChunk.knowledge_document_id).where(
            KnowledgeSource.is_active.is_(True),KnowledgeSource.is_authoritative.is_(True),KnowledgeDocument.processing_status==KnowledgeProcessingStatus.PROCESSED)
        # Year-neutral text may supplement an exact year; another explicit year may not.
        if assessment_year:statement=statement.where((KnowledgeChunk.assessment_year==assessment_year)|(KnowledgeChunk.assessment_year.is_(None)))
        if tax_regime:
            requested=KnowledgeTaxRegime(tax_regime)
            statement=statement.where(KnowledgeChunk.tax_regime.in_([requested,KnowledgeTaxRegime.BOTH,KnowledgeTaxRegime.NOT_APPLICABLE]))
        if topic:statement=statement.where(KnowledgeChunk.topic==KnowledgeTopic(topic))
        exact=set(re.findall(r"(?:80c|80d|80ccd(?:\(1b\))?|26as|87a|form\s*16|ais|tds)",query.lower()))
        results=[]
        for chunk,source,embedding in self.db.execute(statement).all():
            semantic=self._cosine(query_vector,[float(x) for x in embedding.vector_json])
            content=chunk.content.lower();keyword=sum(1 for token in exact if token.replace(" ","") in content.replace(" ",""))*0.20
            year_bonus=0.20 if assessment_year and chunk.assessment_year==assessment_year else 0
            topic_bonus=0.15 if topic and chunk.topic.value==topic else 0
            authority_bonus=0.10 if source.is_authoritative else 0
            results.append(RetrievedChunk(chunk,source,semantic+keyword+year_bonus+topic_bonus+authority_bonus))
        return sorted(results,key=lambda x:(x.score,-x.chunk.chunk_index),reverse=True)[:limit]
