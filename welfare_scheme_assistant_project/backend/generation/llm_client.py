import os
from abc import ABC, abstractmethod
from typing import Any, Dict, List
import requests

from backend.ingestion.knowledge_base import SchemeKnowledgeBase
from backend.ingestion.schema import UNKNOWN


GROUNDING_SYSTEM_PROMPT = """You are a trustworthy Indian Government Welfare Scheme Assistant.
Follow these strict rules:
1. Answer ONLY from the retrieved official evidence below.
2. Do NOT invent missing eligibility requirements.
3. Do NOT assume an application deadline; if not stated, say UNKNOWN.
4. Preserve all numerical values, Rupee amounts, percentages, and dates verbatim.
5. Attach citation slots [S1], [S2], etc. to every important claim.
6. Clearly state UNKNOWN information rather than guessing.
7. Clearly distinguish Central Government schemes from State (e.g., Tamil Nadu) schemes.
8. Do NOT provide unsupported eligibility guarantees."""


class BaseLLM(ABC):
    @abstractmethod
    def generate(self, query: str, evidence: List[Dict[str, Any]]) -> str:
        pass


class OpenAICompatibleLLM(BaseLLM):
    def __init__(self, base_url: str, api_key: str, model_name: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model_name

    def generate(self, query: str, evidence: List[Dict[str, Any]]) -> str:
        context_blocks = []
        for idx, item in enumerate(evidence, start=1):
            ch = item["chunk"]
            context_blocks.append(
                f"[S{idx}] ({ch.classification} | {ch.scheme_name} | {ch.section} | {ch.official_source_url})\n{ch.text}"
            )
        user_msg = (
            f"Question: {query}\n\nRetrieved Official Evidence:\n"
            + "\n\n".join(context_blocks)
        )
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": GROUNDING_SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                "temperature": 0.1,
            },
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


class GroundedExtractiveLLM(BaseLLM):
    """
    Zero-hallucination CPU fallback generator that constructs structured,
    citation-slotted answers strictly from retrieved chunks and verified records.
    """

    def __init__(self, kb: SchemeKnowledgeBase = None):
        self.kb = kb or SchemeKnowledgeBase()

    def generate(self, query: str, evidence: List[Dict[str, Any]]) -> str:
        if not evidence:
            return ""

        # Group top evidence by scheme_id preserving order
        seen_schemes: Dict[str, List[Dict[str, Any]]] = {}
        for idx, item in enumerate(evidence, start=1):
            sid = item["chunk"].scheme_id
            item_copy = dict(item)
            item_copy["slot"] = f"S{idx}"
            seen_schemes.setdefault(sid, []).append(item_copy)

        lines: List[str] = []
        for sid, items in seen_schemes.items():
            rec = self.kb.get_scheme(sid)
            ch0 = items[0]["chunk"]
            level_label = (
                f"{ch0.classification} Government Scheme ({ch0.state_name})"
                if ch0.classification == "State" and ch0.state_name
                else f"{ch0.classification} Government Scheme"
            )
            slots = " ".join(f"[{it['slot']}]" for it in items)
            lines.append(f"{ch0.scheme_name} is a {level_label} under {ch0.ministry} {slots}.")

            for it in items:
                body = it["chunk"].text.split("\n", 1)[-1].strip()
                lines.append(f"{it['chunk'].section}: {body} [{it['slot']}].")
            lines.append(
                f"Official Source: {ch0.official_source_url} (Last verified: {ch0.last_verified_date}) [{items[0]['slot']}]."
            )

        return "\n".join(lines)


def create_llm_client(kb: SchemeKnowledgeBase = None) -> BaseLLM:
    provider = os.getenv("LLM_PROVIDER", "extractive").lower()
    api_key = os.getenv("LLM_API_KEY", "")
    base_url = os.getenv("LLM_BASE_URL", "")
    model_name = os.getenv("LLM_MODEL_NAME", "Qwen/Qwen2.5-7B-Instruct")
    if provider == "openai_compatible" and api_key and base_url:
        return OpenAICompatibleLLM(base_url=base_url, api_key=api_key, model_name=model_name)
    return GroundedExtractiveLLM(kb=kb)
