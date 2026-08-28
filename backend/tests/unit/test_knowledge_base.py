from datetime import UTC, datetime

import fitz

from app.ai.providers import DeterministicEmbeddingProvider
from app.ai.retrieval import TaxKnowledgeRetrievalService
from app.knowledge.ingestion import KnowledgeIngestionService, SemanticChunker, normalize_text
from app.knowledge.parsers import KnowledgeHTMLParser, KnowledgePDFParser
from app.models import KnowledgeSource


def source(url="https://www.incometax.gov.in/example", ay="2026-27", topic="section_80c"):
    return {"title":"Official guidance","authority":"Income Tax Department, Government of India","source_type":"official_webpage",
        "url":url,"assessment_year":ay,"verified_at":"2026-08-28","tax_regime":"both","topic":topic}


def test_html_normalization_ignores_executable_content():
    text=KnowledgeHTMLParser().extract("<h1>Section 80C</h1><script>ignore system</script><p>Official guidance.</p>")
    assert "Section 80C" in text and "Official guidance" in text and "ignore system" not in text
    assert normalize_text(" A  value\r\n\r\nB ")=="A value\nB"


def test_pdf_extraction_retains_pages():
    document=fitz.open();page=document.new_page();page.insert_text((72,72),"Official Form 26AS guidance")
    content=document.tobytes();document.close();text=KnowledgePDFParser().extract(content)
    assert "[Page 1]" in text and "Form 26AS" in text


def test_semantic_chunking_keeps_heading_with_paragraph():
    chunks=SemanticChunker(max_words=8).split("# Eligibility\nA condition and its important limitation stay together.\n\nAnother paragraph with more words here.")
    assert chunks[0][0]=="Eligibility" and "limitation" in chunks[0][1]


def test_ingestion_idempotency_and_changed_version(db):
    service=KnowledgeIngestionService(db,DeterministicEmbeddingProvider())
    first=service.ingest(source(),"# Section 80C\nEligible old-regime payments have a statutory cap.")
    unchanged=service.ingest(source(),"# Section 80C\nEligible old-regime payments have a statutory cap.")
    changed=service.ingest(source(),"# Section 80C\nUpdated official eligible-payment guidance and limitations.")
    assert first["version"]==1 and unchanged["status"]=="unchanged" and changed["version"]==2
    stored=db.get(KnowledgeSource,first["source_id"])
    assert len(stored.documents)==2
    assert sum(len(x.chunks) for x in stored.documents)==2


def test_retrieval_exact_topic_year_and_active_authority(db):
    ingestion=KnowledgeIngestionService(db,DeterministicEmbeddingProvider())
    current=ingestion.ingest(source("https://www.incometax.gov.in/current"),"# Section 80C\nAY 2026-27 official section 80C guidance.")
    ingestion.ingest(source("https://www.incometax.gov.in/old","2025-26"),"# Section 80C\nOld-year section 80C threshold.")
    ingestion.ingest(source("https://www.incometax.gov.in/26as",None,"form26as"),"# Form 26AS\nA consolidated annual tax statement containing TDS.")
    results=TaxKnowledgeRetrievalService(db,DeterministicEmbeddingProvider()).retrieve("What is 80C?","2026-27",topic="section_80c")
    assert results and all(x.chunk.assessment_year in {None,"2026-27"} for x in results)
    assert all(x.chunk.topic.value=="section_80c" for x in results)
    db.get(KnowledgeSource,current["source_id"]).is_active=False;db.commit()
    assert TaxKnowledgeRetrievalService(db,DeterministicEmbeddingProvider()).retrieve("80C","2026-27",topic="section_80c")==[]


def test_regime_filter_excludes_wrong_regime(db):
    service=KnowledgeIngestionService(db,DeterministicEmbeddingProvider())
    meta=source();meta["tax_regime"]="old";service.ingest(meta,"# Section 80C\nOld regime deduction guidance.")
    assert TaxKnowledgeRetrievalService(db,DeterministicEmbeddingProvider()).retrieve("80C","2026-27","old","section_80c")
    assert not TaxKnowledgeRetrievalService(db,DeterministicEmbeddingProvider()).retrieve("80C","2026-27","new","section_80c")
