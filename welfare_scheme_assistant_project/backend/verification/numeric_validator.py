import re
from typing import Any, Dict, List, Set, Tuple


def _normalize_inr(num_str: str, unit: str) -> float:
    val = float(num_str.replace(",", ""))
    u = (unit or "").lower()
    if u in ("lakh", "lakhs", "lac", "lacs"):
        return val * 100_000.0
    if u in ("crore", "crores", "cr"):
        return val * 10_000_000.0
    return val


def extract_currency_values(text: str) -> Set[float]:
    pattern = re.compile(
        r"(?:₹|rs\.?|inr)\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(lakh|lakhs|lac|lacs|crore|crores|cr)?",
        re.IGNORECASE,
    )
    vals: Set[float] = set()
    for m in pattern.finditer(text or ""):
        vals.add(_normalize_inr(m.group(1), m.group(2) or ""))
    return vals


def extract_percentages(text: str) -> Set[float]:
    vals: Set[float] = set()
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%", text or ""):
        vals.add(float(m.group(1)))
    return vals


def extract_dates(text: str) -> Set[str]:
    dates: Set[str] = set()
    for p in [
        r"\b\d{1,2}\.\d{1,2}\.\d{4}\b",
        r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)(?:\s+\d{4})?\b",
        r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}\b",
    ]:
        for m in re.finditer(p, text or "", re.IGNORECASE):
            dates.add(m.group(0).lower())
    return dates


def extract_age_bounds(text: str) -> Set[Tuple[str, int]]:
    bounds: Set[Tuple[str, int]] = set()
    t = (text or "").lower()
    for m in re.finditer(r"\b(\d{1,2})\s*(?:to|-)\s*(\d{1,2})\s*(?:years|yrs)\b", t):
        bounds.add(("min", int(m.group(1))))
        bounds.add(("max", int(m.group(2))))
    for m in re.finditer(r"(?:minimum|at least|>=?)\s*(\d{1,2})\s*(?:years|yrs)", t):
        bounds.add(("min", int(m.group(1))))
    for m in re.finditer(r"(?:maximum|up to|under|below|<=?)\s*(\d{1,2})\s*(?:years|yrs)", t):
        bounds.add(("max", int(m.group(1))))
    return bounds


def extract_comparators(text: str) -> Set[str]:
    t = (text or "").lower()
    comps: Set[str] = set()
    if any(k in t for k in ["below", "less than", "up to", "not exceed", "under", "<="]):
        comps.add("UPPER_BOUND")
    if any(k in t for k in ["minimum", "at least", "above", "more than", ">="]):
        comps.add("LOWER_BOUND")
    return comps


def validate_claim_numerics(claim_text: str, evidence_text: str) -> Dict[str, Any]:
    """
    Deterministic check ensuring every Rupee value, percentage, date, age bound,
    and comparator in the claim is grounded in the retrieved official evidence.
    """
    issues: List[str] = []

    c_inr = extract_currency_values(claim_text)
    e_inr = extract_currency_values(evidence_text)
    if c_inr:
        unmatched_inr = c_inr - e_inr
        if unmatched_inr:
            issues.append(
                f"Currency mismatch: claim has {sorted(unmatched_inr)}, evidence has {sorted(e_inr)}"
            )

    c_pct = extract_percentages(claim_text)
    e_pct = extract_percentages(evidence_text)
    if c_pct and (c_pct - e_pct):
        issues.append(
            f"Percentage mismatch: claim has {sorted(c_pct - e_pct)}, evidence has {sorted(e_pct)}"
        )

    c_dates = extract_dates(claim_text)
    e_dates = extract_dates(evidence_text)
    if c_dates and (c_dates - e_dates):
        issues.append(
            f"Date mismatch: claim has {sorted(c_dates - e_dates)}, evidence has {sorted(e_dates)}"
        )

    c_ages = extract_age_bounds(claim_text)
    e_ages = extract_age_bounds(evidence_text)
    if c_ages and (c_ages - e_ages):
        issues.append(
            f"Age bound mismatch: claim has {sorted(c_ages - e_ages)}, evidence has {sorted(e_ages)}"
        )

    c_comp = extract_comparators(claim_text)
    e_comp = extract_comparators(evidence_text)
    if "UPPER_BOUND" in c_comp and "LOWER_BOUND" in e_comp and "UPPER_BOUND" not in e_comp:
        issues.append("Comparator direction mismatch: claim says upper bound, evidence says lower bound")
    if "LOWER_BOUND" in c_comp and "UPPER_BOUND" in e_comp and "LOWER_BOUND" not in e_comp:
        issues.append("Comparator direction mismatch: claim says lower bound, evidence says upper bound")

    return {
        "passed": len(issues) == 0,
        "issues": issues,
        "checked_currency": list(c_inr),
        "checked_percentages": list(c_pct),
        "checked_dates": list(c_dates),
    }
