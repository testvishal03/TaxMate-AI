from typing import Protocol

class ITRDraftMapper(Protocol):
    form_type:str
    def map(self,summary:dict,profile:dict)->dict:...

class BaseDraftMapper:
    form_type=""
    def map(self,summary,profile):
        return {"format":"TaxMateITRDraft","format_status":"internal_draft","portal_submission_ready":False,
            "assessment_year":summary["assessment_year"],"financial_year":summary["financial_year"],"form":self.form_type,
            "personal_context":{"residential_status":profile["residential_status"],"age_category":profile["age_category"],"number_of_employers":profile["number_of_employers"]},
            "income":{"salary":summary["salary"],"house_property":summary["house_property"],"other_sources":summary["other_sources"]},
            "capital_gains":summary["capital_gains"],"deductions":summary["deductions"],"tax_computation":summary["tax_computation"],"taxes_paid":summary["taxes_paid"],
            "review":{"warnings":summary["warnings"],"blocking_items":summary["blocking_items"]},
            "disclaimer":"TaxMate preparation draft only. Not submitted and not guaranteed to be directly importable into the Income Tax portal."}

class ITR1DraftMapper(BaseDraftMapper):form_type="ITR-1"
class ITR2DraftMapper(BaseDraftMapper):form_type="ITR-2"

MAPPERS={"ITR-1":ITR1DraftMapper(),"ITR-2":ITR2DraftMapper()}
def get_draft_mapper(form_type):return MAPPERS.get(form_type)
