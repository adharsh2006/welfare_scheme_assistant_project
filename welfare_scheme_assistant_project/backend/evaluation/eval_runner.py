import json
import time
from pathlib import Path
from typing import Any, Dict, List, Set

from backend.chunking.chunker import StructureAwareChunker
from backend.config.settings import resolve_path
from backend.generation.langgraph_workflow import WelfareRAGWorkflow
from backend.ingestion.knowledge_base import SchemeKnowledgeBase
from backend.retrieval.hybrid_retriever import HybridRetriever
from backend.retrieval.metrics import evaluate_retrieval_batch
from backend.verification.verifier_pipeline import ClaimVerificationPipeline


EVAL_QA_DATASET = [
    # Mode A - Known Scheme Queries (English & Tamil)
    {
        "id": "q1",
        "split": "test",
        "scheme_id": "myscheme-pm-kisan",
        "query": "What is PM-KISAN and how much financial benefit do eligible farmers receive?",
        "expected_numbers": [6000.0, 2000.0],
        "should_abstain": False,
    },
    {
        "id": "q2",
        "split": "test",
        "scheme_id": "myscheme-csss-cus",
        "query": "What is the scholarship amount under PM-USP Central Sector Scheme for college students?",
        "expected_numbers": [12000.0, 20000.0],
        "should_abstain": False,
    },
    {
        "id": "q3",
        "split": "test",
        "scheme_id": "myscheme-pmmy",
        "query": "How much loan is available under Pradhan Mantri Mudra Yojana PMMY for micro enterprises?",
        "expected_numbers": [2000000.0],
        "should_abstain": False,
    },
    {
        "id": "q4",
        "split": "test",
        "scheme_id": "myscheme-apy",
        "query": "Who is eligible for Atal Pension Yojana APY and what is the age limit?",
        "expected_numbers": [18, 40, 60],
        "should_abstain": False,
    },
    {
        "id": "q5",
        "split": "test",
        "scheme_id": "myscheme-pmsby",
        "query": "What is the annual premium and accident cover under Pradhan Mantri Suraksha Bima Yojana?",
        "expected_numbers": [20.0, 200000.0],
        "should_abstain": False,
    },
    {
        "id": "q6",
        "split": "test",
        "scheme_id": "myscheme-pmuy2",
        "query": "Who is eligible for Pradhan Mantri Ujjwala Yojana 2.0 LPG connection?",
        "expected_numbers": [1600.0, 18],
        "should_abstain": False,
    },
    {
        "id": "q7",
        "split": "test",
        "scheme_id": "tn-cmchis",
        "query": "What is the income limit for Tamil Nadu CMCHIS health insurance scheme?",
        "expected_numbers": [72000.0],
        "should_abstain": False,
    },
    {
        "id": "q8",
        "split": "test",
        "scheme_id": "tn-pudhumai-penn",
        "query": "புதுமைப் பெண் திட்டம் மாணவிகளுக்கு மாதம் எவ்வளவு உதவித்தொகை வழங்குகிறது?",
        "expected_numbers": [1000.0],
        "should_abstain": False,
    },
    {
        "id": "q9",
        "split": "val",
        "scheme_id": "myscheme-pmmvy",
        "query": "What is the maternity benefit under PMMVY for first and second child?",
        "expected_numbers": [5000.0, 6000.0],
        "should_abstain": False,
    },
    {
        "id": "q10",
        "split": "val",
        "scheme_id": "myscheme-pmay-u",
        "query": "What are the EWS and LIG annual income limits under PMAY-U housing scheme?",
        "expected_numbers": [300000.0, 600000.0],
        "should_abstain": False,
    },
    # Unanswerable / Out-of-KB queries (should abstain)
    {
        "id": "q11_abstain",
        "split": "test",
        "scheme_id": "NONE",
        "query": "What is the exact deadline and ₹50,000 bonus under the SpaceX Mars Citizen Grant 2026?",
        "expected_numbers": [],
        "should_abstain": True,
    },
]

# Claim-level NLI & Numeric Verification benchmark (Entailment vs Contradiction/Hallucination)
CLAIM_VERIFICATION_BENCHMARK = [
    {
        "scheme_id": "myscheme-pm-kisan",
        "claim": "PM-KISAN provides Rs. 6,000 per annum per family in three installments of Rs. 2,000 each.",
        "gold_label": "Entailment",
    },
    {
        "scheme_id": "myscheme-pm-kisan",
        "claim": "PM-KISAN provides Rs. 12,000 per annum to all farmers.",
        "gold_label": "Contradiction",  # Hallucinated amount
    },
    {
        "scheme_id": "myscheme-apy",
        "claim": "Atal Pension Yojana is open to savings account holders aged 18 to 40 years who are not income tax-payers.",
        "gold_label": "Entailment",
    },
    {
        "scheme_id": "myscheme-apy",
        "claim": "Atal Pension Yojana is open to applicants aged 25 to 65 years.",
        "gold_label": "Contradiction",  # Hallucinated age range
    },
    {
        "scheme_id": "tn-cmchis",
        "claim": "Annual household income must not exceed Rs. 72,000 for CMCHIS.",
        "gold_label": "Entailment",
    },
    {
        "scheme_id": "tn-cmchis",
        "claim": "Annual household income must be above Rs. 72,000 for CMCHIS.",
        "gold_label": "Contradiction",  # Comparator direction flip
    },
    {
        "scheme_id": "myscheme-pmsby",
        "claim": "PMSBY offers Rs. 2 lakh accidental death cover at Rs. 20 per annum premium.",
        "gold_label": "Entailment",
    },
    {
        "scheme_id": "myscheme-pmsby",
        "claim": "PMSBY offers Rs. 5 lakh accidental cover at Rs. 500 per annum premium.",
        "gold_label": "Contradiction",  # Hallucinated amounts
    },
]


def run_full_evaluation() -> Dict[str, Any]:
    kb = SchemeKnowledgeBase()
    retriever = HybridRetriever()
    retriever.ensure_loaded()
    workflow = WelfareRAGWorkflow(kb=kb, retriever=retriever)
    verifier = ClaimVerificationPipeline()

    # 1. Compare Retrieval Modes: Vanilla RAG (dense), Reranker-only (dense+rerank), Proposed Hybrid+Rerank
    mode_configs = [
        ("Vanilla RAG (Dense FAISS)", "dense", False),
        ("Reranker-Only RAG (Dense + Cross-Rerank)", "dense", True),
        ("Proposed Hybrid RAG (FAISS + BM25 + RRF + Rerank)", "hybrid", True),
    ]

    retrieval_comparison: Dict[str, Any] = {}
    answerable = [q for q in EVAL_QA_DATASET if not q["should_abstain"]]

    for label, mode, use_rerank in mode_configs:
        batch_res = []
        latencies = []
        for item in answerable:
            ret_q, _ = workflow.translator.translate_ta_to_en_for_retrieval(item["query"])
            t0 = time.perf_counter()
            hits = retriever.retrieve(ret_q, mode=mode, use_reranker=use_rerank, reranker_top_n=5)
            latencies.append((time.perf_counter() - t0) * 1000)
            retrieved_ids = []
            for h in hits:
                sid = h["chunk"].scheme_id
                if sid not in retrieved_ids:
                    retrieved_ids.append(sid)
            batch_res.append(
                {
                    "retrieved_scheme_ids": retrieved_ids,
                    "relevant_scheme_ids": {item["scheme_id"]},
                }
            )
        m = evaluate_retrieval_batch(batch_res, k_values=[1, 3, 5])
        m["avg_retrieval_latency_ms"] = round(sum(latencies) / len(latencies), 2)
        retrieval_comparison[label] = m

    # 2. End-to-End Proposed System Evaluation (including Abstention & Latency)
    e2e_latencies = []
    citation_rates = []
    abstain_tp, abstain_fp, abstain_fn = 0, 0, 0
    for item in EVAL_QA_DATASET:
        state = workflow.run(item["query"])
        e2e_latencies.append(state["total_latency_ms"])
        ver = state["verification_result"]
        citation_rates.append(ver["citation_support_rate"])
        abstained = ver["decision"] == "ABSTAIN"
        if item["should_abstain"] and abstained:
            abstain_tp += 1
        elif not item["should_abstain"] and abstained:
            abstain_fp += 1
        elif item["should_abstain"] and not abstained:
            abstain_fn += 1

    abstention_precision = (
        round(abstain_tp / (abstain_tp + abstain_fp), 4)
        if (abstain_tp + abstain_fp) > 0
        else 1.0
    )

    # 3. Claim-Level Verification F1 & Numerical Correctness
    tp, fp, fn, tn = 0, 0, 0, 0
    for case in CLAIM_VERIFICATION_BENCHMARK:
        rec = kb.get_scheme(case["scheme_id"])
        evidence_text = "\n".join(rec.raw_sections.values()) if rec else ""
        res = verifier.nli.verify(premise=evidence_text, hypothesis=case["claim"])
        pred_is_contradiction = res["label"] == "Contradiction"
        gold_is_contradiction = case["gold_label"] == "Contradiction"
        if gold_is_contradiction and pred_is_contradiction:
            tp += 1
        elif not gold_is_contradiction and pred_is_contradiction:
            fp += 1
        elif gold_is_contradiction and not pred_is_contradiction:
            fn += 1
        else:
            tn += 1

    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec_val = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    ver_f1 = round(2 * prec * rec_val / (prec + rec_val), 4) if (prec + rec_val) > 0 else 0.0

    # 4. Chunking Configuration Comparison
    records = kb.list_schemes()
    chunk_configs = {}
    for max_c, ov in [(500, 80), (900, 120), (1400, 150)]:
        ch = StructureAwareChunker(max_chunk_chars=max_c, overlap_chars=ov)
        chs = ch.chunk_all(records)
        chunk_configs[f"max_{max_c}_overlap_{ov}"] = {
            "total_chunks": len(chs),
            "avg_chunk_chars": round(sum(len(c.text) for c in chs) / max(len(chs), 1), 1),
        }

    report = {
        "knowledge_base_schemes": len(records),
        "eval_queries_count": len(EVAL_QA_DATASET),
        "claim_benchmark_count": len(CLAIM_VERIFICATION_BENCHMARK),
        "retrieval_comparison": retrieval_comparison,
        "end_to_end_proposed": {
            "avg_latency_ms": round(sum(e2e_latencies) / len(e2e_latencies), 2),
            "avg_citation_support_rate": round(sum(citation_rates) / len(citation_rates), 4),
            "abstention_precision": abstention_precision,
            "claim_verification_f1": ver_f1,
            "claim_verification_confusion": {"TP": tp, "FP": fp, "FN": fn, "TN": tn},
        },
        "chunking_comparison": chunk_configs,
    }

    out_path = resolve_path("data/eval/eval_report.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    return report
