import os
import re
from typing import Dict, Optional, Tuple

from backend.translation.span_locker import SpanLocker


TAMIL_QUERY_GLOSSARY: Dict[str, str] = {
    "விவசாயி": "farmer",
    "விவசாய": "agriculture",
    "மாணவர்": "student",
    "கல்வி": "education",
    "உதவித்தொகை": "scholarship",
    "மருத்துவம்": "healthcare",
    "காப்பீடு": "insurance",
    "வீடு": "housing",
    "கடன்": "loan",
    "ஓய்வூதியம்": "pension",
    "பெண்கள்": "women",
    "தகுதி": "eligibility",
    "ஆவணங்கள்": "documents",
    "நன்மைகள்": "benefits",
    "விண்ணப்பம்": "application",
    "வருமானம்": "income",
    "வயது": "age",
    "தமிழ்நாடு": "Tamil Nadu",
    "மத்திய அரசு": "Central Government",
    "திட்டம்": "scheme",
    "புதுமைப் பெண்": "Pudhumai Penn",
    "தமிழ் புதல்வன்": "Tamil Pudhalvan",
    "முத்ரா": "Mudra PMMY",
    "கிசான்": "PM-KISAN",
    "ஆவாஸ்": "PMAY housing",
    "உஜ்வாலா": "PMUY Ujjwala",
}

EN_TO_TA_LABELS: Dict[str, str] = {
    "Central Government Scheme": "மத்திய அரசு திட்டம்",
    "State Government Scheme": "மாநில அரசு திட்டம்",
    "Eligibility": "தகுதி வரம்புகள்",
    "Financial Benefits": "நிதி நன்மைகள்",
    "Required Documents": "தேவையான ஆவணங்கள்",
    "Application Procedure": "விண்ணப்பிக்கும் முறை",
    "Official Source": "அதிகாரப்பூர்வ ஆதாரம்",
    "Last Verified": "கடைசியாக சரிபார்க்கப்பட்டது",
    "UNKNOWN": "தெரியவில்லை (அதிகாரப்பூர்வ தரவு இல்லை)",
}


def detect_language(text: str) -> str:
    if re.search(r"[\u0B80-\u0BFF]", text or ""):
        return "ta"
    return "en"


class BilingualTranslator:
    def __init__(self, backend: Optional[str] = None):
        self.backend = backend or os.getenv("TRANSLATION_BACKEND", "dictionary_fallback")
        self.locker = SpanLocker()
        self._indic_model = None

    def translate_ta_to_en_for_retrieval(self, query: str) -> Tuple[str, Dict]:
        if detect_language(query) == "en":
            return query, {"translated": False, "span_validation": {"is_consistent": True}}

        locked, mapping = self.locker.lock(query)
        if self.backend == "indictrans2":
            en_text = self._run_indictrans2(locked, src="tam_Taml", tgt="eng_Latn")
        else:
            # Glossary-assisted Tamil -> English keyword expansion for hybrid retrieval
            en_parts = []
            for ta_word, en_word in TAMIL_QUERY_GLOSSARY.items():
                if ta_word in locked:
                    en_parts.append(en_word)
            # Keep any English/numeric tokens already in query
            ascii_tokens = re.findall(r"[A-Za-z0-9₹._/-]+", locked)
            en_text = " ".join(en_parts + ascii_tokens).strip() or locked

        restored = self.locker.unlock(en_text, mapping)
        val = self.locker.validate_restored(restored, mapping)
        return restored, {"translated": True, "span_validation": val}

    def translate_en_to_ta(self, text: str) -> Tuple[str, Dict]:
        locked, mapping = self.locker.lock(text)
        if self.backend == "indictrans2":
            ta_text = self._run_indictrans2(locked, src="eng_Latn", tgt="tam_Taml")
        else:
            ta_text = locked
            for en_phrase, ta_phrase in EN_TO_TA_LABELS.items():
                ta_text = ta_text.replace(en_phrase, ta_phrase)

        restored = self.locker.unlock(ta_text, mapping)
        val = self.locker.validate_restored(restored, mapping)
        return restored, {"translated": True, "span_validation": val}

    def _run_indictrans2(self, text: str, src: str, tgt: str) -> str:
        raise RuntimeError(
            "IndicTrans2 weights are not loaded in CPU mode. "
            "Set TRANSLATION_BACKEND=dictionary_fallback for CPU or install IndicTransToolkit on GPU."
        )
