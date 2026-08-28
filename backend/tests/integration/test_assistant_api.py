from app.knowledge.ingestion import KnowledgeIngestionService
from pathlib import Path


def seed(db):
    meta={"title":"AIS FAQ","authority":"Income Tax Department, Government of India","source_type":"faq","url":"https://www.incometax.gov.in/api-ais-test",
        "assessment_year":None,"verified_at":"2026-08-28","tax_regime":"not_applicable","topic":"ais"}
    KnowledgeIngestionService(db).ingest(meta,"# AIS\nAIS gives a taxpayer a comprehensive view of reported information before filing.")


def test_conversation_api_citations_and_ownership(client,auth,db):
    headers,_=auth;seed(db)
    created=client.post("/api/assistant/conversations",headers=headers,json={})
    assert created.status_code==200;conversation_id=created.json()["id"]
    answer=client.post(f"/api/assistant/conversations/{conversation_id}/messages",headers=headers,json={"message":"What is AIS?","use_my_tax_data":False})
    assert answer.status_code==200 and answer.json()["status"]=="grounded"
    assert answer.json()["citations"][0]["url"].startswith("https://www.incometax.gov.in/")
    detail=client.get(f"/api/assistant/conversations/{conversation_id}",headers=headers)
    assert [x["role"] for x in detail.json()["messages"]]==["user","assistant"]
    client.post("/api/auth/register",json={"full_name":"Other User","email":"other@example.com","password":"StrongPass123"})
    other=client.post("/api/auth/login",json={"email":"other@example.com","password":"StrongPass123"}).json()
    other_headers={"Authorization":f"Bearer {other['access_token']}"}
    assert client.get(f"/api/assistant/conversations/{conversation_id}",headers=other_headers).status_code==404
    assert client.post(f"/api/assistant/conversations/{conversation_id}/messages",headers=other_headers,json={"message":"What is AIS?"}).status_code==404


def test_assistant_status_and_shortcut(client,auth,db):
    headers,_=auth;seed(db)
    assert client.get("/api/assistant/status",headers=headers).json()["enabled"] is True
    response=client.post("/api/assistant/ask",headers=headers,json={"message":"What is AIS?","use_my_tax_data":False})
    assert response.status_code==200 and response.json()["used_user_context"] is False


def test_supported_assistant_question_smoke_set(client,auth,db):
    headers,_=auth
    manifest=Path(__file__).parents[2]/"app"/"knowledge"/"sources"/"verified_sources.json"
    KnowledgeIngestionService(db).ingest_manifest(manifest)
    conversation=client.post("/api/assistant/conversations",headers=headers,json={}).json()["id"]
    questions=("What is AIS?","What is Form 26AS?","What is 80C?","Why is my new regime tax lower?",
               "Explain my TDS difference.","Why was my car loan ignored?","What information am I missing?",
               "Why is my calculation provisional?")
    for question in questions:
        response=client.post(f"/api/assistant/conversations/{conversation}/messages",headers=headers,
            json={"message":question,"use_my_tax_data":True})
        assert response.status_code==200,question
        assert response.json()["status"] in {"grounded","partial"},question
        assert response.json()["answer"],question
