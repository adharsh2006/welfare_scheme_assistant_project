import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup
from pypdf import PdfReader


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def html_to_text(html_or_nodes: Any) -> str:
    if not html_or_nodes:
        return ""
    if isinstance(html_or_nodes, str):
        soup = BeautifulSoup(html_or_nodes, "html.parser")
        return clean_text(soup.get_text(separator="\n"))
    if isinstance(html_or_nodes, list):
        parts: List[str] = []
        for item in html_or_nodes:
            if isinstance(item, dict):
                if "text" in item:
                    parts.append(str(item["text"]))
                if "children" in item:
                    parts.append(html_to_text(item["children"]))
            elif isinstance(item, str):
                parts.append(item)
        return clean_text(" ".join(p for p in parts if p))
    if isinstance(html_or_nodes, dict):
        return html_to_text([html_or_nodes])
    return clean_text(str(html_or_nodes))


def extract_pdf_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    pages: List[str] = []
    for idx, page in enumerate(reader.pages):
        txt = page.extract_text() or ""
        if txt.strip():
            pages.append(f"[Page {idx + 1}]\n{clean_text(txt)}")
    return "\n\n".join(pages)


def compute_content_hash(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def parse_inr_amount(text: str) -> Optional[float]:
    """Parse Indian Rupee expressions like '2.5 lakh', '₹3,00,000', '1.5 crore' into numeric INR."""
    if not text:
        return None
    t = text.lower().replace(",", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(crore|cr|lakh|lac|lakhs|lacs)?", t)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2) or ""
    if unit in ("lakh", "lac", "lakhs", "lacs"):
        return val * 100_000.0
    if unit in ("crore", "cr"):
        return val * 10_000_000.0
    return val


def extract_structured_rules(
    eligibility_text: str,
    income_text: str = "",
    age_text: str = "",
    gender_text: str = "",
    caste_text: str = "",
    occupation_text: str = "",
    rural_urban_text: str = "",
) -> Dict[str, Any]:
    """Extract deterministic eligibility rule constraints from official scheme text."""
    combined = " ".join(
        [
            eligibility_text or "",
            income_text or "",
            age_text or "",
            gender_text or "",
            caste_text or "",
            occupation_text or "",
            rural_urban_text or "",
        ]
    ).lower()

    rules: Dict[str, Any] = {
        "min_age": None,
        "max_age": None,
        "max_annual_income_inr": None,
        "gender": None,
        "rural_urban": None,
        "student_required": False,
        "farmer_required": False,
        "msme_entrepreneur_required": False,
        "disability_applicable": False,
        "caste_categories": [],
        "bpl_or_ews": False,
    }

    # Age extraction
    age_range = re.search(
        r"(?:age(?:d)?\s*(?:between|from)?\s*)(\d{1,2})\s*(?:to|-|and)\s*(\d{1,2})\s*(?:years|yrs)?",
        combined,
    )
    if age_range:
        rules["min_age"] = int(age_range.group(1))
        rules["max_age"] = int(age_range.group(2))
    else:
        min_m = re.search(r"(?:minimum age|at least|above|>=?)\s*(\d{1,2})\s*(?:years|yrs)", combined)
        max_m = re.search(r"(?:maximum age|up to|below|<=?)\s*(\d{1,2})\s*(?:years|yrs)", combined)
        if min_m:
            rules["min_age"] = int(min_m.group(1))
        if max_m:
            rules["max_age"] = int(max_m.group(1))

    # Income threshold extraction
    inc_m = re.search(
        r"(?:income|annual income|family income)[^.\n]{0,60}?(?:below|not exceed|less than|up to|<=?|under|max(?:imum)?)\s*(?:rs\.?|inr|₹)?\s*(\d+(?:,\d+)*(?:\.\d+)?\s*(?:lakh|lac|lakhs|lacs|crore)?)",
        combined,
    )
    if inc_m:
        rules["max_annual_income_inr"] = parse_inr_amount(inc_m.group(1))

    # Gender
    if re.search(r"\b(women only|girl child|female applicants|exclusively for women|pregnant women|widow)\b", combined):
        rules["gender"] = "Female"
    elif "transgender" in combined:
        rules["gender"] = "Transgender"

    # Rural/Urban
    if "rural" in combined and "urban" not in combined:
        rules["rural_urban"] = "Rural"
    elif "urban" in combined and "rural" not in combined:
        rules["rural_urban"] = "Urban"

    # Occupation / Beneficiary flags
    if any(k in combined for k in ["student", "scholarship", "matric", "college", "university", "pursuing"]):
        rules["student_required"] = True
    if any(k in combined for k in ["farmer", "cultivator", "landholding", "kisan", "agriculture"]):
        rules["farmer_required"] = True
    if any(k in combined for k in ["msme", "entrepreneur", "micro enterprise", "small business", "mudra", "artisan", "vendor"]):
        rules["msme_entrepreneur_required"] = True
    if any(k in combined for k in ["disability", "divyang", "pwbd", "person with disability", "differently abled"]):
        rules["disability_applicable"] = True
    if any(k in combined for k in ["bpl", "below poverty line", "ews", "economically weaker", "secc", "antyodaya"]):
        rules["bpl_or_ews"] = True

    for cat in ["SC", "ST", "OBC", "BC", "MBC", "EWS", "Minority"]:
        if re.search(rf"\b{cat.lower()}\b", combined):
            rules["caste_categories"].append(cat)

    return rules
