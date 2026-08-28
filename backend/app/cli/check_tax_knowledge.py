from sqlalchemy import func, select

from app.ai.retrieval import TaxKnowledgeRetrievalService
from app.core.database import SessionLocal
from app.models import KnowledgeChunk, KnowledgeDocument, KnowledgeEmbedding, KnowledgeProcessingStatus, KnowledgeSource


def main():
    with SessionLocal() as db:
        active_documents=select(KnowledgeDocument.id).where(KnowledgeDocument.processing_status==KnowledgeProcessingStatus.PROCESSED)
        active_chunks=select(KnowledgeChunk.id).where(KnowledgeChunk.knowledge_document_id.in_(active_documents))
        stats={"active_sources":db.scalar(select(func.count(KnowledgeSource.id)).where(KnowledgeSource.is_active.is_(True))),
               "active_documents":db.scalar(select(func.count()).select_from(active_documents.subquery())),
               "active_chunks":db.scalar(select(func.count()).select_from(active_chunks.subquery())),
               "active_embeddings":db.scalar(select(func.count(KnowledgeEmbedding.id)).where(KnowledgeEmbedding.chunk_id.in_(active_chunks)))}
        print(stats)
        retrieval=TaxKnowledgeRetrievalService(db)
        for query,topic in (("What is AIS?","ais"),("What is Form 26AS?","form26as"),("What is 80C?","section_80c"),("Explain a TDS difference","tds")):
            results=retrieval.retrieve(query,"2026-27",topic=topic)
            print({"query":query,"matches":[{"topic":x.chunk.topic.value,"source":x.source.title,"score":round(x.score,4)} for x in results]})


if __name__=="__main__":main()
