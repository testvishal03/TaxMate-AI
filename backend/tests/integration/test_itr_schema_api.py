from tests.integration.test_itr_filing_api import prepared_user

from app.itr_schemas.ingestion import ITRSchemaIngestionService

def test_schema_mapping_review_provenance_export_and_ownership(client,auth,db):
    headers,_=auth;ITRSchemaIngestionService(db).ingest_manifest();prepared_user(client,headers)
    mapped=client.post("/api/itr-schema-drafts/generate",headers=headers)
    assert mapped.status_code==200;body=mapped.json();assert body["form_type"]=="ITR-1" and body["schema_version"]=="V1.1"
    assert body["import_compatibility"]=="import_compatibility_unverified" and body["portal_import_ready"] is False
    provenance=client.get(f"/api/itr-schema-drafts/{body['id']}/provenance",headers=headers)
    assert provenance.status_code==200 and any(x["mapping_rule_code"]=="MAP_SALARY_CANONICAL" for x in provenance.json())
    review=client.get("/api/pre-filing-review",headers=headers);assert review.status_code==200 and review.json()["overall_status"] in {"blocked","validation_failed"}
    package=client.get(f"/api/itr-schema-drafts/{body['id']}/review-package",headers=headers);assert package.status_code==200 and "review_package.json" in package.headers["content-disposition"]
    assert client.get(f"/api/itr-schema-drafts/{body['id']}/export",headers=headers).status_code==409
    client.post("/api/auth/register",json={"full_name":"Other M7","email":"other-m7@example.com","password":"Password123"});token=client.post("/api/auth/login",json={"email":"other-m7@example.com","password":"Password123"}).json()["access_token"]
    assert client.get(f"/api/itr-schema-drafts/{body['id']}/provenance",headers={"Authorization":f"Bearer {token}"}).status_code==404

def test_schema_draft_becomes_stale_after_canonical_correction(client,auth,db):
    headers,_=auth;ITRSchemaIngestionService(db).ingest_manifest();prepared_user(client,headers);mapped=client.post("/api/itr-schema-drafts/generate",headers=headers).json()
    salary=next(x for x in client.get("/api/canonical-tax-data",headers=headers).json() if x["item_type"]=="salary")
    client.post(f"/api/canonical-tax-data/{salary['id']}/correct",headers=headers,json={"corrected_amount":"1250000","correction_reason":"user_verified_document","explanation":"Verified"})
    current=client.get(f"/api/itr-schema-drafts/{mapped['id']}",headers=headers).json();assert current["is_stale"] is True
    assert client.get(f"/api/itr-schema-drafts/{mapped['id']}/export",headers=headers).status_code==409
