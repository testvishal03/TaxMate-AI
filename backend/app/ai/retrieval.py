from app.ai.providers import embedding_provider
from app.ai.vector_store import MySQLVectorStore
from app.core.config import get_settings


class TaxKnowledgeRetrievalService:
    def __init__(self, db, embeddings=None, store=None):
        self.db=db;self.embeddings=embeddings or embedding_provider();self.store=store or MySQLVectorStore(db)

    def retrieve(self, query, assessment_year, tax_regime=None, topic=None):
        settings=get_settings();vector=self.embeddings.embed_query(query)
        return self.store.search(vector,query,assessment_year,tax_regime,topic,settings.ai_max_retrieved_chunks)
