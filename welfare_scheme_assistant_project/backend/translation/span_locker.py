import re
from typing import Dict, List, Tuple


# Patterns ordered from most specific to general so longer spans lock first
SPAN_PATTERNS = [
    # Currency expressions
    r"(?:₹|Rs\.?|INR)\s*\d+(?:,\d+)*(?:\.\d+)?(?:\s*(?:lakh|lakhs|lac|lacs|crore|cr|per annum|p\.a\.|per month|/month|/year))?",
    # Percentages
    r"\b\d+(?:\.\d+)?\s*%",
    # Dates (e.g., 01.08.2019, 1st June, March 24, 2020)
    r"\b\d{1,2}\.\d{1,2}\.\d{4}\b",
    r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)(?:\s+\d{4})?\b",
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}\b",
    # Age / numeric ranges with units
    r"\b\d{1,2}\s*(?:to|-)\s*\d{1,2}\s*(?:years|yrs)\b",
    # Official scheme acronyms & terminology
    r"\b(?:PM-KISAN|PM-KMY|PM-JAY|AB-PMJAY|PM-USP|PMMVY|PMMY|PM-SVANidhi|PMAY-U|PMAY-G|PMSBY|PMJJBY|PMUY|APY|KCC|SRMS|CMCHIS|MGNREGA|SECC\s*2011|NSP|CSC|DBT|EWS|LIG|MIG-1|MIG-2|BPL|AAY|OTR)\b",
]


class SpanLocker:
    def __init__(self):
        self.combined_regex = re.compile("|".join(f"({p})" for p in SPAN_PATTERNS))

    def lock(self, text: str) -> Tuple[str, Dict[str, str]]:
        mapping: Dict[str, str] = {}
        counter = 0

        def _replacer(match: re.Match) -> str:
            nonlocal counter
            token = f"__LOCK_{counter}__"
            mapping[token] = match.group(0)
            counter += 1
            return token

        locked_text = self.combined_regex.sub(_replacer, text)
        return locked_text, mapping

    def unlock(self, translated_text: str, mapping: Dict[str, str]) -> str:
        out = translated_text
        for token, original in mapping.items():
            out = out.replace(token, original)
        return out

    def validate_restored(
        self, restored_text: str, mapping: Dict[str, str]
    ) -> Dict[str, object]:
        missing_spans: List[str] = []
        for original in mapping.values():
            if original not in restored_text:
                missing_spans.append(original)
        return {
            "total_locked": len(mapping),
            "restored_count": len(mapping) - len(missing_spans),
            "missing_spans": missing_spans,
            "is_consistent": len(missing_spans) == 0,
        }
