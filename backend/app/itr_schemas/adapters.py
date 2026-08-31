from decimal import Decimal,ROUND_HALF_UP
from typing import Protocol

from app.itr_schemas.models import SchemaMappedResult,SchemaMappingContext

def rupees(value)->int:return int(Decimal(str(value or 0)).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
def path(form,*parts):return ".".join(("ITR",form,*parts))
def provenance(schema_path,rule,value,source_type="canonical",canonical_key=None):
    return {"schema_path":schema_path,"mapping_rule_code":rule,"value":value,"source_type":source_type,"canonical_key":canonical_key}
def issue(issue_type,schema_path,code,message,blocking=True):return {"issue_type":issue_type,"schema_path":schema_path,"code":code,"message":message,"blocking":blocking}

class OfficialITRSchemaAdapter(Protocol):
    form_type:str;assessment_year:str;adapter_version:str
    def map(self,context:SchemaMappingContext,schema_version:str)->SchemaMappedResult:...

DEDUCTION_FIELDS={"80C":"Section80C","80CCD_1B":"Section80CCD1B","80D":"Section80D","80E":"Section80E"}

class BaseAdapter:
    assessment_year="2026-27";form_type=""
    def amounts(self,draft):
        income=draft["income"];other=income["other_sources"];gains=draft["capital_gains"]
        salary=rupees(income["salary"]["amount"]);bank=rupees(other["bank_interest"]["amount"]);deposit=rupees(other["deposit_interest"]["amount"]);dividend=rupees(other["dividend"]["amount"]);other_income=rupees(other["other_income"]["amount"])
        stcg=rupees(gains["listed_equity_stcg"]["amount"]);ltcg=rupees(gains["listed_equity_ltcg"]["amount"]);tds=rupees(draft["taxes_paid"]["tds"]["amount"]);total=rupees(draft["tax_computation"]["total_income"]);tax=rupees(draft["tax_computation"]["tax_before_credits"])
        claimed={x["code"]:rupees(x["claimed"]) for x in draft.get("deductions",[]) if rupees(x["claimed"])>0};deduction_total=sum(claimed.values());other_total=bank+deposit+dividend+other_income
        return locals()
    def common_issues(self,form):
        root=path(form)
        return [issue("missing_taxmate_data",root+".PersonalInfo","SCHEMA_PERSONAL_INFO_REQUIRED","Official personal information including PAN, date of birth and address is not collected by the current TaxMate profile."),issue("unknown_user_fact",root+".FilingStatus","SCHEMA_FILING_SECTION_REQUIRED","Return filing section and related legal declarations require user confirmation."),issue("missing_taxmate_data",root+".Verification","SCHEMA_VERIFICATION_REQUIRED","Verification declaration details are not available in TaxMate."),issue("missing_taxmate_data",root+".Refund.BankAccountDtls","SCHEMA_BANK_DETAILS_REQUIRED","Official refund bank-account details are not collected by TaxMate.")]

class ITR1AY202627SchemaAdapter(BaseAdapter):
    form_type="ITR-1";adapter_version="AY2026_27_ITR1_ADAPTER_V1"
    def map(self,context,schema_version):
        a=self.amounts(context.taxmate_draft);form="ITR1";base=path(form)
        deductions={DEDUCTION_FIELDS[k]:v for k,v in a["claimed"].items() if k in DEDUCTION_FIELDS};deductions["TotalChapVIADeductions"]=a["deduction_total"]
        income={"GrossSalary":a["salary"],"IncomeFromSal":a["salary"],"IncomeOthSrc":a["other_total"],"GrossTotIncome":a["salary"]+a["other_total"]+a["stcg"],"GrossTotIncomeIncLTCG112A":a["salary"]+a["other_total"]+a["stcg"]+a["ltcg"],"UsrDeductUndChapVIA":deductions,"DeductUndChapVIA":deductions,"TotalIncome":a["total"]}
        data={"Form_ITR1":{"FormName":"ITR-1","Description":"Resident individual income-tax return","AssessmentYear":"2026","SchemaVer":"Ver1.0","FormVer":"Ver1.0"},"ITR1_IncomeDeductions":income,"ITR1_TaxComputation":{"GrossTaxLiability":a["tax"]},"TaxPaid":{"TaxesPaid":{"TDS":a["tds"],"TotalTaxesPaid":a["tds"]},"BalTaxPayable":rupees(context.taxmate_draft["tax_computation"]["estimated_payable"])},"Refund":{"RefundDue":rupees(context.taxmate_draft["tax_computation"]["estimated_refund"])}}
        if a["ltcg"]:data["LTCG112A"]={"LongCap112A":a["ltcg"]}
        payload={"ITR":{form:data}};prov=[]
        fields=[("ITR1_IncomeDeductions.GrossSalary","MAP_SALARY_CANONICAL",a["salary"],"salary:aggregate"),("ITR1_IncomeDeductions.IncomeOthSrc","MAP_OTHER_SOURCES_CANONICAL",a["other_total"],"other_sources"),("ITR1_IncomeDeductions.TotalIncome","MAP_TOTAL_INCOME_CALCULATION",a["total"],None),("ITR1_TaxComputation.GrossTaxLiability","MAP_TAX_LIABILITY_CALCULATION",a["tax"],None),("TaxPaid.TaxesPaid.TDS","MAP_TDS_RECONCILED",a["tds"],"tds:aggregate")]
        for p,r,v,k in fields:prov.append(provenance(base+"."+p,r,v,"calculation" if "CALCULATION" in r else "canonical",k))
        if a["ltcg"]:prov.append(provenance(base+".LTCG112A.LongCap112A","MAP_LTCG_112A",a["ltcg"],canonical_key="long_term:SECTION_112A"))
        for code,value in a["claimed"].items():
            if code in DEDUCTION_FIELDS:prov.append(provenance(base+".ITR1_IncomeDeductions.DeductUndChapVIA."+DEDUCTION_FIELDS[code],"MAP_"+code.replace("_","")+"_CLAIMED",value,"calculation"))
        issues=self.common_issues(form)
        if a["ltcg"]:issues.append(issue("missing_taxmate_data",base+".LTCG112A","SCHEMA_CAPITAL_GAIN_DETAIL_REQUIRED","TaxMate has the canonical section 112A gain but not every official sale-consideration and cost field."))
        semantics={"salary":a["salary"],"other_sources":a["other_total"],"stcg":0,"ltcg":a["ltcg"],"deductions":a["deduction_total"],"total_income":a["total"],"tax_liability":a["tax"],"tds":a["tds"]}
        return SchemaMappedResult(self.assessment_year,self.form_type,schema_version,self.adapter_version,payload,prov,issues,["filing_form","salary","other_sources","deductions","tax_computation","tds"]+(["ltcg_112a"] if a["ltcg"] else []),semantics)

class ITR2AY202627SchemaAdapter(BaseAdapter):
    form_type="ITR-2";adapter_version="AY2026_27_ITR2_ADAPTER_V1"
    def map(self,context,schema_version):
        a=self.amounts(context.taxmate_draft);form="ITR2";base=path(form);cg=a["stcg"]+a["ltcg"]
        claimed={DEDUCTION_FIELDS[k]:v for k,v in a["claimed"].items() if k in DEDUCTION_FIELDS};claimed["TotalChapVIADeductions"]=a["deduction_total"]
        cap={"ShortTerm":{"ShortTerm20Per":a["stcg"],"ShortTerm30Per":0,"ShortTermAppRate":0,"ShortTermSplRateDTAA":0,"TotalShortTerm":a["stcg"]},"LongTerm":{"LongTerm12_5Per":a["ltcg"],"LongTermSplRateDTAA":0,"TotalLongTerm":a["ltcg"]},"ShortTermLongTermTotal":cg,"CapGains30Per115BBH":0,"TotalCapGains":cg}
        os={"OtherSrcThanOwnRaceHorse":a["other_total"],"IncChargblSplRate":0,"FromOwnRaceHorse":0,"TotIncFromOS":a["other_total"]}
        ti={"Salaries":a["salary"],"IncomeFromHP":0,"CapGain":cap,"IncFromOS":os,"TotalTI":a["salary"]+a["other_total"]+cg,"GrossTotalIncome":a["salary"]+a["other_total"]+cg,"IncChargeTaxSplRate111A112":cg,"DeductionsUnderScheduleVIA":a["deduction_total"],"TotalIncome":a["total"]}
        tax_paid={"TaxesPaid":{"TDS":a["tds"],"TotalTaxesPaid":a["tds"]},"BalTaxPayable":rupees(context.taxmate_draft["tax_computation"]["estimated_payable"])}
        data={"Form_ITR2":{"FormName":"ITR-2","Description":"Individuals and HUFs without business or professional income","AssessmentYear":"2026","SchemaVer":"Ver1.0","FormVer":"Ver1.0"},"ScheduleS":{"TotalGrossSalary":a["salary"],"NetSalary":a["salary"],"TotIncUnderHeadSalaries":a["salary"]},"ScheduleVIA":{"UsrDeductUndChapVIA":claimed,"DeductUndChapVIA":claimed},"PartB-TI":ti,"PartB_TTI":{"ComputationOfTaxLiability":{"GrossTaxLiability":a["tax"]},"TaxPaid":tax_paid,"Refund":{"RefundDue":rupees(context.taxmate_draft["tax_computation"]["estimated_refund"]) }},"ScheduleTDS1":{"TotalTDSonSalaries":a["tds"]}}
        if a["other_total"]:data["ScheduleOS"]={"TotOthSrcNoRaceHorse":a["other_total"],"IncChargeable":a["other_total"]}
        payload={"ITR":{form:data}};prov=[]
        fields=[("ScheduleS.TotalGrossSalary","MAP_SALARY_CANONICAL",a["salary"],"salary:aggregate"),("PartB-TI.CapGain.ShortTerm.ShortTerm20Per","MAP_STCG_111A",a["stcg"],"short_term:SECTION_111A"),("PartB-TI.CapGain.LongTerm.LongTerm12_5Per","MAP_LTCG_112A",a["ltcg"],"long_term:SECTION_112A"),("PartB-TI.TotalIncome","MAP_TOTAL_INCOME_CALCULATION",a["total"],None),("PartB_TTI.ComputationOfTaxLiability.GrossTaxLiability","MAP_TAX_LIABILITY_CALCULATION",a["tax"],None),("ScheduleTDS1.TotalTDSonSalaries","MAP_TDS_RECONCILED",a["tds"],"tds:aggregate")]
        for p,r,v,k in fields:prov.append(provenance(base+"."+p,r,v,"calculation" if "CALCULATION" in r else "canonical",k))
        issues=[issue("missing_taxmate_data",base+".PartA_GEN1","SCHEMA_PERSONAL_INFO_REQUIRED","Official personal and filing information is not collected by the current TaxMate profile."),issue("missing_taxmate_data",base+".Verification","SCHEMA_VERIFICATION_REQUIRED","Verification declaration details are not available in TaxMate."),issue("missing_taxmate_data",base+".PartB_TTI.Refund.BankAccountDtls","SCHEMA_BANK_DETAILS_REQUIRED","Official refund bank-account details are not collected by TaxMate.")]
        if cg:issues.append(issue("unsupported_taxmate_feature",base+".ScheduleCGFor23","SCHEMA_CAPITAL_GAIN_SCHEDULE_DETAIL_MISSING","Aggregate canonical STCG/LTCG is mapped to Part B, but transaction-level official Schedule CG fields need manual completion."))
        semantics={"salary":a["salary"],"other_sources":a["other_total"],"stcg":a["stcg"],"ltcg":a["ltcg"],"deductions":a["deduction_total"],"total_income":a["total"],"tax_liability":a["tax"],"tds":a["tds"]}
        return SchemaMappedResult(self.assessment_year,self.form_type,schema_version,self.adapter_version,payload,prov,issues,["filing_form","salary","other_sources","deductions","stcg_111a","ltcg_112a","tax_computation","tds"],semantics)

ADAPTERS={("2026-27","ITR-1"):ITR1AY202627SchemaAdapter(),("2026-27","ITR-2"):ITR2AY202627SchemaAdapter()}
def get_official_schema_adapter(assessment_year,form_type):return ADAPTERS.get((assessment_year,form_type))
