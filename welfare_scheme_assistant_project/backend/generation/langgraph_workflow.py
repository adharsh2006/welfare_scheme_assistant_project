import time
from typing import Any, Dict, List, Optional, TypedDict
from langgraph.graph import END, StateGraph

from backend.generation.llm_client import BaseLLM, create_llm_client
from backend.ingestion.knowledge_base import SchemeKnowledgeBase
from backend.retrieval.hybrid_retriever import HybridRetriever
from backend.translation.translator import BilingualTranslator, detect_language
from backend.verification.verifier_pipeline import ClaimVerificationPipeline


class RAGState(TypedDict, total=False):
    query: str
    target_language: str
    detected_language: str
    classification_filter: Optional[str]
    retrieval_query: str
    translation_info: Dict[str, Any]
    retrieved_evidence: List[Dict[str, Any]]
    raw_answer: str
    verification_result: Dict[str, Any]
    final_answer: str
    tamil_answer: Optional[str]
    span_validation: Dict[str, Any]
    sources: List[Dict[str, Any]]
    start_time: float
    total_latency_ms: float


class WelfareRAGWorkflow:
    def __init__(
        self,
        kb: Optional[SchemeKnowledgeBase] = None,
        retriever: Optional[HybridRetriever] = None,
        llm: Optional[BaseLLM] = None,
        translator: Optional[BilingualTranslator] = None,
        verifier: Optional[ClaimVerificationPipeline] = None,
    ):
        self.kb = kb or SchemeKnowledgeBase()
        self.retriever = retriever or HybridRetriever()
        self.llm = llm or create_llm_client(self.kb)
        self.translator = translator or BilingualTranslator()
        self.verifier = verifier or ClaimVerificationPipeline()
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(RAGState)
        builder.add_node("prepare_query", self._node_prepare_query)
        builder.add_node("retrieve", self._node_retrieve)
        builder.add_node("generate", self._node_generate)
        builder.add_node("verify", self._node_verify)
        builder.add_node("finalize_bilingual", self._node_finalize_bilingual)

        builder.set_entry_point("prepare_query")
        builder.add_edge("prepare_query", "retrieve")
        builder.add_edge("retrieve", "generate")
        builder.add_edge("generate", "verify")
        builder.add_edge("verify", "finalize_bilingual")
        builder.add_edge("finalize_bilingual", END)
        return builder.compile()

    def _node_prepare_query(self, state: RAGState) -> Dict[str, Any]:
        q = state["query"]
        det_lang = detect_language(q)
        target_lang = state.get("target_language") or det_lang
        ret_q, t_info = self.translator.translate_ta_to_en_for_retrieval(q)
        return {
            "detected_language": det_lang,
            "target_language": target_lang,
            "retrieval_query": ret_q,
            "translation_info": t_info,
        }

    def _node_retrieve(self, state: RAGState) -> Dict[str, Any]:
        hits = self.retriever.retrieve(
            query=state["retrieval_query"],
            classification_filter=state.get("classification_filter"),
        )
        sources = []
        seen = set()
        for idx, h in enumerate(hits, start=1):
            ch = h["chunk"]
            if ch.scheme_id not in seen:
                seen.add(ch.scheme_id)
                sources.append(
                    {
                        "slot": f"S{idx}",
                        "scheme_id": ch.scheme_id,
                        "scheme_name": ch.scheme_name,
                        "classification": ch.classification,
                        "state_name": ch.state_name,
                        "ministry": ch.ministry,
                        "official_source_url": ch.official_source_url,
                        "last_verified_date": ch.last_verified_date,
                        "doc_version": ch.doc_version,
                        "rerank_score": h.get("rerank_score", h.get("rrf_score", 0.0)),
                    }
                )
        return {"retrieved_evidence": hits, "sources": sources}

    def _node_generate(self, state: RAGState) -> Dict[str, Any]:
        raw = self.llm.generate(
            query=state["retrieval_query"],
            evidence=state.get("retrieved_evidence", []),
        )
        return {"raw_answer": raw}

    def _node_verify(self, state: RAGState) -> Dict[str, Any]:
        ver = self.verifier.verify_answer(
            answer_text=state.get("raw_answer", ""),
            retrieved_evidence=state.get("retrieved_evidence", []),
        )
        return {
            "verification_result": ver,
            "final_answer": ver["final_answer"],
        }

    def _node_finalize_bilingual(self, state: RAGState) -> Dict[str, Any]:
        en_answer = state["final_answer"]
        ta_answer = None
        span_val = {"is_consistent": True}

        if state.get("target_language") == "ta":
            # Prepend verified official Tamil summaries for matched schemes if available
            tamil_summaries = []
            for src in state.get("sources", [])[:2]:
                rec = self.kb.get_scheme(src["scheme_id"])
                if rec and rec.tamil_summary:
                    tamil_summaries.append(rec.tamil_summary)
            translated, t_meta = self.translator.translate_en_to_ta(en_answer)
            span_val = t_meta["span_validation"]
            if tamil_summaries:
                ta_answer = "\n\n".join(tamil_summaries) + "\n\n" + translated
            else:
                ta_answer = translated

        total_ms = round((time.perf_counter() - state["start_time"]) * 1000, 2)
        return {
            "tamil_answer": ta_answer,
            "span_validation": span_val,
            "total_latency_ms": total_ms,
        }

    def run(
        self,
        query: str,
        target_language: Optional[str] = None,
        classification_filter: Optional[str] = None,
    ) -> RAGState:
        init_state: RAGState = {
            "query": query,
            "target_language": target_language or detect_language(query),
            "classification_filter": classification_filter,
            "start_time": time.perf_counter(),
        }
        return self.graph.invoke(init_state)
