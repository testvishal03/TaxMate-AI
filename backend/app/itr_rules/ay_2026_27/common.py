from app.itr_rules.models import EligibilityReason,TriState

RULE_VERSION="AY2026-27.ITR.v1.0.0"
SOURCES=[
 {"title":"Salaried Individuals for AY 2026-27","authority":"Income Tax Department","url":"https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1","verified_at":"2026-08-30"},
 {"title":"File ITR-1 (Sahaj) Online FAQs","authority":"Income Tax Department","url":"https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/ITR1-FAQ?mobile-app=1","verified_at":"2026-08-30"},
 {"title":"File ITR-2 Online","authority":"Income Tax Department","url":"https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/file-itr-2-online","verified_at":"2026-08-30"},
]

def reason(code,message,field=None):return EligibilityReason(code=code,message=message,field=field)
def unknown(profile,field,code,message,output):
    if getattr(profile,field)==TriState.UNKNOWN:output.append(reason(code,message,field));return True
    return False
