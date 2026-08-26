import re


def mask_pan(value: str | None) -> str | None:
    if not value:
        return None
    compact = re.sub(r"\s+", "", value.upper())
    return f"XXXXX{compact[-5:]}" if len(compact) >= 5 else "XXXXX"


def mask_tan(value: str | None) -> str | None:
    if not value:
        return None
    compact = re.sub(r"\s+", "", value.upper())
    return f"XXXXXX{compact[-4:]}" if len(compact) >= 4 else "XXXXXX"

