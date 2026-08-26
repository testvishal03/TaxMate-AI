import re


def normalize_organization_name(value: str | None) -> str | None:
    if not value: return None
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9& ]", " ", value.upper())).strip()


def organizations_match(name_a: str | None, id_a: str | None, name_b: str | None, id_b: str | None) -> bool | None:
    if id_a and id_b: return id_a.upper() == id_b.upper()
    a,b=normalize_organization_name(name_a),normalize_organization_name(name_b)
    return a == b if a and b else None

