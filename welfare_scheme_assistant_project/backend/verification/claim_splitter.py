import re
from typing import List, Literal
from pydantic import BaseModel, Field


RiskType = Literal[
    "financial_amount",
    "deadline",
    "eligibility",
    "required_documents",
    "application_procedure",
    "general",
]

CRITICAL_RISK_TYPES = {"financial_amount", "deadline", "eligibility"}


class AtomicClaim(BaseModel):
    claim_id: int
    text: str
    risk_type: RiskType
    is_critical: bool
    citation_refs: List[str] = Field(default_factory=list)


def classify_risk_type(sentence: str) -> RiskType:
    s = sentence.lower()
    if any(k in s for k in ["deadline", "last date", "cut-off", "cutoff", "on or before", "valid from"]):
        return "deadline"
    if any(
        k in s
        for k in [
            "eligible",
            "eligibility",
            "income",
            "age",
            "excluded",
            "must be",
            "should be",
            "only for",
            "resident",
        ]
    ):
        return "eligibility"
    if re.search(r"(?:₹|rs\.?|inr)\s*\d+", s) or any(
        k in s for k in ["pension", "subsidy", "scholarship", "loan", "cover", "assistance of", "premium", "stipend", "benefit"]
    ):
        return "financial_amount"
    if any(k in s for k in ["document", "aadhaar", "ration card", "certificate", "passbook", "mark sheet"]):
        return "required_documents"
    if any(k in s for k in ["apply", "portal", "csc", "step", "register", "login", "submit"]):
        return "application_procedure"
    return "general"


def split_into_atomic_claims(answer_text: str) -> List[AtomicClaim]:
    if not answer_text or not answer_text.strip():
        return []

    # Split on newlines or sentence boundaries while preserving Rs. / p.a. / No.
    raw_sentences = re.split(r"(?<=[.!?])(?<!Rs\.)(?<!Dr\.)(?<!No\.)(?<!St\.)\s+(?=[A-Z0-9₹])|\n+", answer_text.strip())
    claims: List[AtomicClaim] = []
    cid = 1

    for sent in raw_sentences:
        cleaned = sent.strip().lstrip("-•* ").strip()
        if len(cleaned) < 12:
            continue
        # Skip pure section headers like "Eligibility:"
        if cleaned.endswith(":") and len(cleaned.split()) <= 4:
            continue
        refs = re.findall(r"\[(S\d+)\]", cleaned)
        risk = classify_risk_type(cleaned)
        claims.append(
            AtomicClaim(
                claim_id=cid,
                text=cleaned,
                risk_type=risk,
                is_critical=risk in CRITICAL_RISK_TYPES,
                citation_refs=refs,
            )
        )
        cid += 1
    return claims
