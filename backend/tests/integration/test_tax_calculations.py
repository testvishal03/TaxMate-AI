def profile_payload():
    return {"financial_year":"2025-26","assessment_year":"2026-27","employment_type":"salaried",
        "number_of_employers":1,"annual_salary":"1275000","has_form16":False,"has_ais":False,
        "has_form26as":False,"has_bank_interest":False,"has_fd_interest":False,"has_house_property":False,
        "has_home_loan":False,"has_car_loan":False,"has_life_insurance":False,"has_health_insurance":False,
        "has_nps":False,"has_mutual_funds":False,"has_stocks":False,"has_capital_gains":False,
        "has_education_loan":False,"has_other_income":False,"preferred_tax_regime":"undecided"}


def test_run_compare_history_and_idempotency(client, auth):
    headers, _ = auth
    assert client.put("/api/tax-profile", headers=headers, json=profile_payload()).status_code == 200
    first = client.post("/api/tax-calculations/run", headers=headers, json={"regime":"new"})
    second = client.post("/api/tax-calculations/run", headers=headers, json={"regime":"new"})
    assert first.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["input"]["salary"]["source"] == "tax profile estimate"
    comparison = client.post("/api/tax-calculations/compare", headers=headers)
    assert comparison.status_code == 200
    assert comparison.json()["old"]["regime"] == "old"
    assert comparison.json()["new"]["regime"] == "new"
    assert comparison.json()["lower_tax_regime"] in {"old", "new", None}
    assert len(client.get("/api/tax-calculations", headers=headers).json()) == 2
    latest = client.get("/api/tax-calculations/comparison/latest", headers=headers)
    assert latest.status_code == 200
    assert latest.json()["id"] == comparison.json()["id"]


def test_rules_metadata_and_unsupported_year(client, auth):
    headers, _ = auth
    metadata = client.get("/api/tax-rules/2026-27", headers=headers)
    assert metadata.status_code == 200
    assert metadata.json()["rule_version"] == "AY2026-27.v1.0.0"
    assert client.get("/api/tax-rules/2025-26", headers=headers).status_code == 404
