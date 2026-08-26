from decimal import Decimal
from app.models import (AmountSemantic, Document, DocumentType, NormalizedItemType,
    NormalizedTaxItem, ProcessingStatus, TaxProfile, EmploymentType, TaxRegime, User)
from app.services.reconciliation import TaxReconciliationService
import fitz

def add_item(db,user,doc,item_type,amount,semantic,identifier="ABCD12345E"):
    db.add(NormalizedTaxItem(user_id=user.id,financial_year="2025-26",assessment_year="2026-27",source_document_id=doc.id,source_document_type=doc.document_type,item_type=item_type,source_name="Example Technologies",source_identifier=identifier,amount=Decimal(amount),amount_semantic=semantic,confidence=Decimal("0.9"),needs_review=False,metadata_json={}))

def scenario(db):
    user=User(full_name="Demo",email="rec@example.com",password_hash="x");db.add(user);db.flush()
    db.add(TaxProfile(user_id=user.id,financial_year="2025-26",assessment_year="2026-27",employment_type=EmploymentType.SALARIED,number_of_employers=1,preferred_tax_regime=TaxRegime.UNDECIDED));docs={}
    for kind in (DocumentType.FORM_16,DocumentType.AIS,DocumentType.FORM_26AS):
        d=Document(user_id=user.id,document_type=kind,original_filename=f"{kind.value}.pdf",stored_filename=f"{kind.value}.pdf",file_path="x",mime_type="application/pdf",file_size=1,processing_status=ProcessingStatus.PROCESSED);db.add(d);db.flush();docs[kind]=d
    add_item(db,user,docs[DocumentType.FORM_16],NormalizedItemType.SALARY,"850000",AmountSemantic.SALARY)
    add_item(db,user,docs[DocumentType.AIS],NormalizedItemType.SALARY,"850000",AmountSemantic.SALARY)
    add_item(db,user,docs[DocumentType.FORM_16],NormalizedItemType.TDS,"54200",AmountSemantic.TAX_DEDUCTED)
    add_item(db,user,docs[DocumentType.FORM_26AS],NormalizedItemType.TDS,"25000",AmountSemantic.TAX_DEPOSITED)
    add_item(db,user,docs[DocumentType.FORM_26AS],NormalizedItemType.TDS,"26900",AmountSemantic.TAX_DEPOSITED)
    add_item(db,user,docs[DocumentType.AIS],NormalizedItemType.BANK_INTEREST,"12640",AmountSemantic.INTEREST,None)
    add_item(db,user,docs[DocumentType.AIS],NormalizedItemType.SECURITIES_TRANSACTION,"280000",AmountSemantic.GROSS_TRANSACTION_VALUE,None)
    db.commit();return user

def test_reconciliation_expected_scenario_and_idempotency(db):
    user=scenario(db);service=TaxReconciliationService(db);first=service.run(user.id)
    codes={r.code:r for r in first.results}
    assert codes["SALARY_MATCHED"].status.value=="matched"
    assert codes["TDS_AMOUNT_DIFFERENCE"].difference_amount==Decimal("2300.00")
    assert codes["AIS_BANK_INTEREST_ADDITIONAL"].needs_review
    assert "not taxable profit" in codes["AIS_SECURITY_TRANSACTION_REVIEW"].message
    second=service.run(user.id)
    assert second.result_count==first.result_count

def test_reconciliation_result_ownership(db):
    user=scenario(db);result=TaxReconciliationService(db).run(user.id).results[0]
    other=User(full_name="Other",email="other-rec@example.com",password_hash="x");db.add(other);db.commit()
    import pytest
    with pytest.raises(Exception):TaxReconciliationService(db).result(other.id,result.id)

def pdf_bytes(text):
    pdf=fitz.open();page=pdf.new_page();page.insert_text((50,50),text,fontsize=8);value=pdf.tobytes();pdf.close();return value

def test_full_three_document_api_flow(client,auth):
    headers,_=auth
    profile={"financial_year":"2025-26","assessment_year":"2026-27","employment_type":"salaried","number_of_employers":1,"preferred_tax_regime":"undecided"}
    assert client.put("/api/tax-profile",json=profile,headers=headers).status_code==200
    texts={
      "FORM_16":"FORM NO. 16\nCertificate under section 203\nEmployer: Example Technologies\nEmployee: Demo Employee\nTAN: ABCD12345E\nPAN: ABCDE1234F\nFinancial Year: 2025-26\nAssessment Year: 2026-27\nGross Salary: INR 850000\nTax Deducted at Source: INR 54200",
      "AIS":"ANNUAL INFORMATION STATEMENT\nIncome Tax Department\nTaxpayer Information\nFinancial Year: 2025-26\nAssessment Year: 2026-27\nInformation Source\nReported Value\nSalary | Example Technologies amount: INR 850000\nBank Interest | Example Bank amount: INR 12640\nSecurities Transaction | Example Broker amount: INR 280000",
      "FORM_26AS":"FORM 26AS\nTax Credit Statement\nTax Deducted at Source\nFinancial Year: 2025-26\nAssessment Year: 2026-27\nDeductor TAN Tax Deposited\nDeductor: Example Technologies | TAN: ABCD12345E | Section: 192 | Amount: INR 850000 | Tax Deducted: INR 51900 | Tax Deposited: INR 51900"
    }
    for kind,text in texts.items():
        uploaded=client.post("/api/documents/upload",headers=headers,data={"document_type":kind},files={"file":(f"{kind}.pdf",pdf_bytes(text),"application/pdf")})
        assert uploaded.status_code==201,uploaded.text
        processed=client.post(f"/api/documents/{uploaded.json()['id']}/process",headers=headers)
        assert processed.status_code==200,processed.text
    first=client.post("/api/reconciliation/run",headers=headers)
    assert first.status_code==200,first.text
    assert {r["code"] for r in first.json()["results"]}>={"SALARY_MATCHED","TDS_AMOUNT_DIFFERENCE","AIS_BANK_INTEREST_ADDITIONAL","AIS_SECURITY_TRANSACTION_REVIEW"}
    second=client.post("/api/reconciliation/run",headers=headers)
    assert second.status_code==200
    assert second.json()["result_count"]==first.json()["result_count"]
