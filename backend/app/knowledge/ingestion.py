from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.providers import embedding_provider
from app.ai.vector_store import MySQLVectorStore
from app.core.logging import log_event
from app.models import (KnowledgeChunk, KnowledgeDocument, KnowledgeProcessingStatus,
                        KnowledgeSource, KnowledgeSourceType, KnowledgeTaxRegime, KnowledgeTopic)


def normalize_text(value: str) -> str:
    value=value.replace("\r\n","\n").replace("\r","\n").replace("\u00a0"," ")
    return "\n".join(re.sub(r"[ \t]+"," ",line).strip() for line in value.splitlines() if line.strip())


def infer_topic(heading: str, content: str, default: str) -> KnowledgeTopic:
    heading_value=heading.lower().replace(" ","")
    heading_checks=(("taxcreditmismatch",KnowledgeTopic.TDS),("26as",KnowledgeTopic.FORM26AS),("form16",KnowledgeTopic.FORM16),
                    ("80ccd",KnowledgeTopic.SECTION_80CCD),("80c",KnowledgeTopic.SECTION_80C),("80d",KnowledgeTopic.SECTION_80D),("ais",KnowledgeTopic.AIS))
    heading_match=next((topic for marker,topic in heading_checks if marker in heading_value),None)
    if heading_match:return heading_match
    value=content[:180].lower().replace(" ","")
    checks=(("taxcreditmismatch",KnowledgeTopic.TDS),("26as",KnowledgeTopic.FORM26AS),("form16",KnowledgeTopic.FORM16),("80ccd",KnowledgeTopic.SECTION_80CCD),
            ("80c",KnowledgeTopic.SECTION_80C),("80d",KnowledgeTopic.SECTION_80D),("ais",KnowledgeTopic.AIS),
            ("taxcreditmismatch",KnowledgeTopic.RECONCILIATION),("oldandnewregimes",KnowledgeTopic.NEW_REGIME))
    return next((topic for marker,topic in checks if marker in value),KnowledgeTopic(default))


class SemanticChunker:
    def __init__(self, max_words=220, overlap_paragraphs=1): self.max_words=max_words;self.overlap=overlap_paragraphs

    def split(self, text):
        sections=[];heading="General";paragraphs=[]
        for block in re.split(r"\n{2,}|(?=^#{1,4}\s)",text,flags=re.MULTILINE):
            block=block.strip()
            if not block:continue
            if block.startswith("#"):
                if paragraphs:sections.append((heading,paragraphs));paragraphs=[]
                lines=block.splitlines();heading=lines[0].lstrip("# ").strip();paragraphs.extend(lines[1:])
            else:paragraphs.append(block)
        if paragraphs:sections.append((heading,paragraphs))
        chunks=[]
        for heading,paras in sections:
            current=[]
            for para in paras:
                if current and sum(len(x.split()) for x in current)+len(para.split())>self.max_words:
                    chunks.append((heading,"\n\n".join(current)));current=current[-self.overlap:] if self.overlap else []
                current.append(para)
            if current:chunks.append((heading,"\n\n".join(current)))
        return chunks


class KnowledgeIngestionService:
    def __init__(self, db: Session, embeddings=None, store=None):
        self.db=db;self.embeddings=embeddings or embedding_provider();self.store=store or MySQLVectorStore(db);self.chunker=SemanticChunker()

    def ingest_manifest(self, path: str | Path, force: bool = False):
        manifest=json.loads(Path(path).read_text(encoding="utf-8"));results=[]
        for item in manifest["sources"]:results.append(self.ingest(item,item["content"],force=force))
        return results

    def ingest(self, metadata: dict, raw_text: str, force: bool = False):
        log_event("knowledge_ingestion_started",url=metadata["url"])
        normalized=normalize_text(raw_text);digest=hashlib.sha256(normalized.encode()).hexdigest();url_hash=hashlib.sha256(metadata["url"].encode()).hexdigest()
        source=self.db.scalar(select(KnowledgeSource).where(KnowledgeSource.url_hash==url_hash,KnowledgeSource.assessment_year==metadata.get("assessment_year")))
        if source and source.content_hash==digest and not force:
            count=self.db.scalar(select(func.count(KnowledgeChunk.id)).join(KnowledgeDocument,KnowledgeDocument.id==KnowledgeChunk.knowledge_document_id).where(
                KnowledgeChunk.source_id==source.id,KnowledgeDocument.processing_status==KnowledgeProcessingStatus.PROCESSED)) or 0
            return {"source_id":source.id,"status":"unchanged","chunks":count}
        verified=datetime.fromisoformat(metadata.get("verified_at","2026-08-28")).replace(tzinfo=UTC)
        if not source:
            source=KnowledgeSource(title=metadata["title"],authority=metadata["authority"],source_type=KnowledgeSourceType(metadata["source_type"]),
                url=metadata["url"],url_hash=url_hash,assessment_year=metadata.get("assessment_year"),financial_year=metadata.get("financial_year"),
                verified_at=verified,content_hash=digest,is_active=True,is_authoritative=metadata.get("is_authoritative",True),metadata_json=metadata.get("metadata",{}));self.db.add(source);self.db.flush()
        else:
            source.title=metadata["title"];source.authority=metadata["authority"];source.content_hash=digest;source.verified_at=verified;source.is_active=True
            for document in source.documents:
                if document.processing_status==KnowledgeProcessingStatus.PROCESSED:document.processing_status=KnowledgeProcessingStatus.SUPERSEDED
        version=(self.db.scalar(select(func.max(KnowledgeDocument.document_version)).where(KnowledgeDocument.source_id==source.id)) or 0)+1
        document=KnowledgeDocument(source_id=source.id,title=metadata["title"],raw_text=raw_text,normalized_text=normalized,
            document_version=version,content_hash=digest,processing_status=KnowledgeProcessingStatus.PENDING);self.db.add(document);self.db.flush()
        parts=self.chunker.split(normalized);vectors=self.embeddings.embed_documents([x[1] for x in parts])
        for index,((heading,content),vector) in enumerate(zip(parts,vectors)):
            chunk=KnowledgeChunk(knowledge_document_id=document.id,source_id=source.id,chunk_index=index,content=content,
                token_count=len(content.split()),assessment_year=metadata.get("assessment_year"),tax_regime=KnowledgeTaxRegime(metadata.get("tax_regime","not_applicable")),
                topic=infer_topic(heading,content,metadata.get("topic","other")),section_heading=heading,page_number=metadata.get("page_number"),
                content_hash=hashlib.sha256(content.encode()).hexdigest(),metadata_json={"document_version":version});self.db.add(chunk);self.db.flush()
            self.store.upsert(chunk,vector,self.embeddings.name,self.embeddings.model_name)
        document.processing_status=KnowledgeProcessingStatus.PROCESSED;self.db.commit()
        log_event("knowledge_ingestion_completed",source_id=source.id,chunk_count=len(parts));return {"source_id":source.id,"status":"ingested","chunks":len(parts),"version":version}
