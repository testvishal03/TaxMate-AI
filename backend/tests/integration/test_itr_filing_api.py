import fitz

def make_pdf():
    pdf=fitz.open();page=pdf.new_page();page.insert_text((72,72),"FORM NO. 16\nCertificate under section 203\nEmployee Name: Demo Employee\nEmployee PAN: ABCDE1234F\nEmployer Name: Example Technologies\nEmployer TAN: ABCD12345E\nFinancial Year: 2025-26\nAssessment Year: 2026-27\nGross Salary: INR 1200000.00\nStandard Deduction: INR 50000.00\nTotal Taxable Income: INR 1050000.00\nTax Deducted at Source: INR 104000.00");data=pdf.tobytes();pdf.close();return data

PROFILE={"financial_year":"2025-26","assessment_year":"2026-27","employment_type":"salaried","number_of_employers":1,"annual_salary":"1200000","preferred_tax_regime":"undecided"}
ANSWERS={"CONFIRM_RESIDENTIAL_STATUS":"resident_ordinary","CONFIRM_FOREIGN_ASSETS":"no","CONFIRM_FOREIGN_INCOME":"no","CONFIRM_COMPANY_DIRECTOR_STATUS":"no","CONFIRM_UNLISTED_EQUITY":"no","CONFIRM_BUSINESS_INCOME":"no","CONFIRM_PROFESSIONAL_INCOME":"no","CONFIRM_BROUGHT_FORWARD_LOSS":"no","CONFIRM_LOSS_CARRY_FORWARD":"no","CONFIRM_AGRICULTURAL_INCOME":"no","CONFIRM_TDS_194N":"no","CONFIRM_DEFERRED_ESOP_TAX":"no"}

def prepared_user(client,headers):
    assert client.put("/api/tax-profile",headers=headers,json=PROFILE).status_code==200
    uploaded=client.post("/api/documents/upload",headers=headers,files={"file":("form16.pdf",make_pdf(),"application/pdf")}).json()
    assert client.post(f"/api/documents/{uploaded['id']}/process",headers=headers).status_code==200
    assert client.post("/api/tax-calculations/run",headers=headers,json={"regime":"new"}).status_code==200
    for code,value in ANSWERS.items():assert client.post("/api/itr-preparation/answers",headers=headers,json={"question_code":code,"value":value}).status_code==200

def test_itr1_recommendation_summary_draft_validation_and_export(client,auth):
    headers,_=auth;prepared_user(client,headers)
    rec=client.get("/api/itr/recommendation",headers=headers)
    assert rec.status_code==200 and rec.json()["recommended_form"]=="ITR-1"
    summary=client.get("/api/itr/filing-summary",headers=headers)
    assert summary.status_code==200 and summary.json()["salary"]["amount"]=="1200000.00"
    generated=client.post("/api/itr-drafts/generate",headers=headers)
    assert generated.status_code==200;draft=generated.json()
    assert draft["format_status"]=="internal_draft" and draft["portal_submission_ready"] is False
    assert draft["validation_status"]=="passed"
    exported=client.get(f"/api/itr-drafts/{draft['id']}/export",headers=headers)
    assert exported.status_code==200 and "ABCDE1234F" not in exported.text
    assert "taxmate_itr1_ay2026-27_draft.json" in exported.headers["content-disposition"]

def test_correction_stales_draft_and_blocks_export(client,auth):
    headers,_=auth;prepared_user(client,headers)
    draft=client.post("/api/itr-drafts/generate",headers=headers).json()
    salary=next(x for x in client.get("/api/canonical-tax-data",headers=headers).json() if x["item_type"]=="salary")
    client.post(f"/api/canonical-tax-data/{salary['id']}/correct",headers=headers,json={"corrected_amount":"1250000","correction_reason":"user_verified_document","explanation":"Verified"})
    current=client.get(f"/api/itr-drafts/{draft['id']}",headers=headers)
    assert current.json()["is_stale"] is True
    assert client.get(f"/api/itr-drafts/{draft['id']}/export",headers=headers).status_code==409

def test_cross_user_draft_access_is_denied(client,auth):
    headers,_=auth;prepared_user(client,headers);draft=client.post("/api/itr-drafts/generate",headers=headers).json()
    client.post("/api/auth/register",json={"full_name":"Other User","email":"other-m6@example.com","password":"Password123"})
    token=client.post("/api/auth/login",json={"email":"other-m6@example.com","password":"Password123"}).json()["access_token"]
    assert client.get(f"/api/itr-drafts/{draft['id']}/export",headers={"Authorization":f"Bearer {token}"}).status_code==404
