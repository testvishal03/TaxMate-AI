import re

SENSITIVE_KEYS={"pan","tan","email","password","password_hash","jwt","access_token","refresh_token","raw_text","file_path","raw_extraction_json"}


def sanitize_text(value: str) -> str:
    value=re.sub(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b","[PAN REMOVED]",value,flags=re.IGNORECASE)
    value=re.sub(r"\b[A-Z]{4}[0-9]{5}[A-Z]\b","[TAN REMOVED]",value,flags=re.IGNORECASE)
    value=re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b","[EMAIL REMOVED]",value)
    value=re.sub(r"\beyJ[A-Za-z0-9_.-]{20,}\b","[TOKEN REMOVED]",value)
    value=re.sub(r"(?:[A-Za-z]:\\|/)(?:[^\s]+[/\\])+[^\s]+","[PATH REMOVED]",value)
    return value[:4000]


def sanitize_ai_context(value):
    if isinstance(value,dict):return {k:sanitize_ai_context(v) for k,v in value.items() if k.lower() not in SENSITIVE_KEYS}
    if isinstance(value,list):return [sanitize_ai_context(x) for x in value]
    if isinstance(value,str):return sanitize_text(value)
    return value
