import re
from pathlib import Path
import fitz


def extract_pdf_text(file_path: str | Path) -> tuple[str, list[str]]:
    pages: list[str] = []
    with fitz.open(str(file_path)) as pdf:
        pages = [page.get_text("text") for page in pdf]
    return "\n".join(pages), pages


def marker_confidence(text: str, markers: tuple[str, ...]) -> float:
    lowered = text.lower()
    return round(sum(marker.lower() in lowered for marker in markers) / len(markers), 2)


def labeled(text: str, label: str, value: str = r"[^\n\r]{2,150}") -> str | None:
    match = re.search(rf"(?:{label})\s*[:\-]?\s*({value})", text, re.I)
    return match.group(1).strip() if match else None

