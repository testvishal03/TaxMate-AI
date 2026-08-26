import fitz


def test_registration_login_duplicate_and_wrong_password(client):
    user = {"full_name": "Demo User", "email": "User@Example.com", "password": "Password123"}
    assert client.post("/api/auth/register", json=user).status_code == 201
    assert client.post("/api/auth/register", json=user).status_code == 409
    assert client.post("/api/auth/login", json={"email": user["email"], "password": "wrong"}).status_code == 401
    response = client.post("/api/auth/login", json={"email": user["email"], "password": user["password"]})
    assert response.status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"}).status_code == 200


def test_refresh_rotation_and_logout(client, auth):
    _, tokens = auth
    rotated = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert rotated.status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    fresh = rotated.json()["refresh_token"]
    assert client.post("/api/auth/logout", json={"refresh_token": fresh}).status_code == 204
    assert client.post("/api/auth/refresh", json={"refresh_token": fresh}).status_code == 401


def test_tax_profile_crud(client, auth):
    headers, _ = auth
    data = {"financial_year": "2025-26", "assessment_year": "2026-27", "employment_type": "salaried", "number_of_employers": 1, "preferred_tax_regime": "undecided"}
    assert client.put("/api/tax-profile", json=data, headers=headers).status_code == 200
    assert client.get("/api/tax-profile", headers=headers).json()["financial_year"] == "2025-26"


def make_pdf() -> bytes:
    pdf = fitz.open(); page = pdf.new_page()
    page.insert_text((72, 72), "FORM NO. 16\nCertificate under section 203\nEmployee Name: Demo Employee\nEmployee PAN: ABCDE1234F\nEmployer Name: Example Technologies\nEmployer TAN: ABCD12345E\nFinancial Year: 2025-26\nAssessment Year: 2026-27\nGross Salary: INR 1200000.00\nStandard Deduction: INR 50000.00\nTotal Taxable Income: INR 1050000.00\nTax Deducted at Source: INR 104000.00")
    data = pdf.tobytes(); pdf.close(); return data


def test_upload_validation_processing_idempotency_and_masking(client, auth):
    headers, _ = auth
    invalid = client.post("/api/documents/upload", headers=headers, files={"file": ("bad.txt", b"hello", "text/plain")})
    assert invalid.status_code == 415
    uploaded = client.post("/api/documents/upload", headers=headers, files={"file": ("form16.pdf", make_pdf(), "application/pdf")})
    assert uploaded.status_code == 201
    document_id = uploaded.json()["id"]
    assert client.post(f"/api/documents/{document_id}/process", headers=headers).status_code == 200
    assert client.post(f"/api/documents/{document_id}/process", headers=headers).status_code == 200
    extraction = client.get(f"/api/documents/{document_id}/extraction", headers=headers)
    assert extraction.status_code == 200
    assert extraction.json()["employee_pan_masked"] == "XXXXX1234F"
    assert "ABCDE1234F" not in extraction.text


def test_document_ownership(client, auth):
    headers, _ = auth
    uploaded = client.post("/api/documents/upload", headers=headers, files={"file": ("form16.pdf", make_pdf(), "application/pdf")}).json()
    other = {"full_name": "Other User", "email": "other@example.com", "password": "Password123"}
    client.post("/api/auth/register", json=other)
    token = client.post("/api/auth/login", json={"email": other["email"], "password": other["password"]}).json()["access_token"]
    assert client.get(f"/api/documents/{uploaded['id']}", headers={"Authorization": f"Bearer {token}"}).status_code == 404
