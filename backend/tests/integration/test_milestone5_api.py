def profile_payload():
    return {"financial_year":"2025-26","assessment_year":"2026-27","employment_type":"salaried",
        "number_of_employers":1,"annual_salary":"1200000","preferred_tax_regime":"undecided"}


def test_correction_is_audited_and_invalidates_calculation(client,auth):
    headers,_=auth
    assert client.put("/api/tax-profile",headers=headers,json=profile_payload()).status_code==200
    run=client.post("/api/tax-calculations/run",headers=headers,json={"regime":"new"}).json()
    values=client.get("/api/canonical-tax-data",headers=headers).json()
    salary=next(x for x in values if x["item_type"]=="salary")
    corrected=client.post(f"/api/canonical-tax-data/{salary['id']}/correct",headers=headers,json={
        "corrected_amount":"1250000","correction_reason":"user_verified_document","explanation":"Verified annual total"})
    assert corrected.status_code==200 and corrected.json()["status"]=="user_corrected"
    history=client.get("/api/tax-calculations",headers=headers).json()
    assert next(x for x in history if x["id"]==run["id"])["is_stale"] is True
    rerun=client.post("/api/tax-calculations/run",headers=headers,json={"regime":"new"}).json()
    assert rerun["input"]["salary"]["amount"]=="1250000.00"


def test_preparation_returns_prioritized_next_action(client,auth):
    headers,_=auth
    client.put("/api/tax-profile",headers=headers,json={**profile_payload(),"has_stocks":True})
    response=client.post("/api/itr-preparation/start",headers=headers)
    assert response.status_code==200
    body=response.json()
    assert body["blocking_count"]>=1
    assert body["next_action"]["requirement_code"]=="CAPITAL_GAINS_STATEMENT_REQUIRED"
