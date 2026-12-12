import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BaseReranker(ABC):
    @abstractmethod
    def rerank(
        self, query: str, candidates: List[Dict[str, Any]], top_n: int = 5
    ) -> List[Dict[str, Any]]:
        pass


class LexicalCrossReranker(BaseReranker):
    """CPU-fast cross-scoring reranker prioritizing exact scheme names, numbers, and Central Govt."""

    def _tokenize(self, text: str) -> set:
        stop = {"what", "is", "the", "and", "or", "for", "to", "in", "of", "a", "an", "under", "who", "are", "how", "much", "do", "can", "i", "my", "with", "on", "by"}
        return set(re.findall(r"[a-z]{2,}|₹?[0-9]+(?:,[0-9]+)*", text.lower())) - stop

    def rerank(
        self, query: str, candidates: List[Dict[str, Any]], top_n: int = 5
    ) -> List[Dict[str, Any]]:
        q_tokens = self._tokenize(query)
        q_lower = query.lower()
        scored: List[Dict[str, Any]] = []

        for item in candidates:
            chunk = item["chunk"]
            c_text = chunk.text.lower()
            c_tokens = self._tokenize(chunk.text)

            overlap = len(q_tokens & c_tokens) / max(len(q_tokens), 1)
            scheme_bonus = 0.35 if chunk.scheme_name.lower() in q_lower else 0.0
            # Short acronym match (e.g. pm-kisan, apy, kcc, pmmy, pmsby)
            acronym_hits = sum(
                1 for t in q_tokens if len(t) >= 3 and t in chunk.scheme_id.lower()
            )
            acronym_bonus = 0.25 * min(acronym_hits, 2)
            # Central scheme priority slight tie-breaker
            central_bonus = 0.05 if chunk.classification == "Central" else 0.0

            if overlap < 0.20 and scheme_bonus == 0.0 and acronym_hits == 0:
                rerank_score = 0.0
            else:
                rrf_score = float(item.get("rrf_score", 0.0))
                rerank_score = round(
                    0.55 * overlap + 0.35 * min(rrf_score * 15.0, 1.0) + scheme_bonus + acronym_bonus + central_bonus,
                    4,
                )
            enriched = dict(item)
            enriched["rerank_score"] = rerank_score
            scored.append(enriched)

        scored.sort(key=lambda x: x["rerank_score"], reverse=True)
        return scored[:top_n]


class BGERerankerV2M3(BaseReranker):
    """BAAI/bge-reranker-v2-m3 cross-encoder reranker for GPU/T4 deployment."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3"):
        self.model_name = model_name
        self._reranker = None

    def _ensure_model(self):
        if self._reranker is None:
            try:
                from FlagEmbedding import FlagReranker
                self._reranker = FlagReranker(self.model_name, use_fp16=True)
            except ImportError as e:
                raise RuntimeError(
                    "FlagEmbedding is required for bge-reranker-v2-m3. "
                    "Use RERANKER_BACKEND=lexical_cross on CPU."
                ) from e

    def rerank(
        self, query: str, candidates: List[Dict[str, Any]], top_n: int = 5
    ) -> List[Dict[str, Any]]:
        if not candidates:
            return []
        self._ensure_model()
        pairs = [[query, c["chunk"].text] for c in candidates]
        scores = self._reranker.compute_score(pairs, normalize=True)
        if isinstance(scores, float):
            scores = [scores]
        out: List[Dict[str, Any]] = []
        for item, sc in zip(candidates, scores):
            enriched = dict(item)
            enriched["rerank_score"] = float(sc)
            out.append(enriched)
        out.sort(key=lambda x: x["rerank_score"], reverse=True)
        return out[:top_n]


def create_reranker(backend: str, model_name: str = "BAAI/bge-reranker-v2-m3") -> BaseReranker:
    if backend == "bge_reranker_v2_m3":
        return BGERerankerV2M3(model_name=model_name)
    return LexicalCrossReranker()
