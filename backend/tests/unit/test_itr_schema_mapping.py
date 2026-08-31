import hashlib,json
from pathlib import Path

from app.itr_schemas.adapters import ITR1AY202627SchemaAdapter,ITR2AY202627SchemaAdapter
from app.itr_schemas.ingestion import ITRSchemaIngestionService
from app.itr_schemas.models import SchemaMappingContext
from app.models import ITRSchemaSource
from app.services.itr_schema_mapping import ITRSchemaValidationService

def draft(stcg="0",ltcg="0"):
    return {"assessment_year":"2026-27","income":{"salary":{"amount":"900000"},"other_sources":{"bank_interest":{"amount":"14000"},"deposit_interest":{"amount":"0"},"dividend":{"amount":"0"},"other_income":{"amount":"0"}}},"capital_gains":{"listed_equity_stcg":{"amount":stcg},"listed_equity_ltcg":{"amount":ltcg}},"deductions":[{"code":"80C","reported":"200000","eligible":"150000","claimed":"150000","status":"capped"}],"tax_computation":{"total_income":"874000","tax_before_credits":"65000","estimated_payable":"5000","estimated_refund":"0"},"taxes_paid":{"tds":{"amount":"60000"}}}

def context(**changes):
    value=draft(**changes);return SchemaMappingContext(value,{"taxable_income":"874000","gross_tax_liability":"65000","tds_credit":"60000"},{}, {})

def test_itr1_maps_claimed_deduction_not_reported():
    result=ITR1AY202627SchemaAdapter().map(context(),"V1.1");income=result.payload["ITR"]["ITR1"]["ITR1_IncomeDeductions"]
    assert income["DeductUndChapVIA"]["Section80C"]==150000
    assert income["DeductUndChapVIA"]["Section80C"]!=200000

def test_itr2_keeps_stcg_ltcg_separate_and_never_maps_turnover():
    result=ITR2AY202627SchemaAdapter().map(context(stcg="42000",ltcg="68000"),"V1.2");cap=result.payload["ITR"]["ITR2"]["PartB-TI"]["CapGain"]
    assert cap["ShortTerm"]["ShortTerm20Per"]==42000
    assert cap["LongTerm"]["LongTerm12_5Per"]==68000
    assert "300000" not in json.dumps(result.payload)

def test_schema_validation_codes_required_type_enum_and_extra_property():
    schema={"$schema":"http://json-schema.org/draft-04/schema#","type":"object","additionalProperties":False,"properties":{"kind":{"type":"string","enum":["ITR-1"]},"amount":{"type":"integer"}},"required":["kind","amount"]}
    service=ITRSchemaValidationService();assert service.validate({"kind":"ITR-1","amount":1},schema)[0]["code"]=="SCHEMA_VALID"
    assert {x["code"] for x in service.validate({"kind":"ITR-2","amount":"1","extra":1},schema)}=={"SCHEMA_ENUM_INVALID","SCHEMA_TYPE_MISMATCH","SCHEMA_ADDITIONAL_PROPERTY"}
    assert service.validate({},schema)[0]["code"]=="SCHEMA_REQUIRED_FIELD_MISSING"

def test_official_schema_ingestion_is_hash_verified_and_idempotent(db):
    service=ITRSchemaIngestionService(db);first=service.ingest_manifest();second=service.ingest_manifest()
    assert {x["status"] for x in first}=={"ingested"};assert {x["status"] for x in second}=={"unchanged"}
    assert db.query(ITRSchemaSource).count()==2
    base=Path(__file__).parents[2]/"app"/"itr_schemas"/"artifacts"/"ay_2026_27"
    assert hashlib.sha256((base/"ITR-1_2026_Main_V1.1.json").read_bytes()).hexdigest()=="6a0ef9f64065431879dcc724869d8455a640bcf11279d1818eb19f11448ce763"
