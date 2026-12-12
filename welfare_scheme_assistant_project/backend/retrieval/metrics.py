import math
from typing import Dict, List, Set


def recall_at_k(retrieved_ids: List[str], relevant_ids: Set[str], k: int) -> float:
    if not relevant_ids:
        return 0.0
    top_k = set(retrieved_ids[:k])
    return len(top_k & relevant_ids) / len(relevant_ids)


def mrr_score(retrieved_ids: List[str], relevant_ids: Set[str]) -> float:
    for rank, doc_id in enumerate(retrieved_ids, start=1):
        if doc_id in relevant_ids:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved_ids: List[str], relevant_ids: Set[str], k: int) -> float:
    if not relevant_ids:
        return 0.0
    dcg = 0.0
    for idx, doc_id in enumerate(retrieved_ids[:k]):
        if doc_id in relevant_ids:
            dcg += 1.0 / math.log2(idx + 2)
    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_hits))
    return dcg / idcg if idcg > 0 else 0.0


def evaluate_retrieval_batch(
    queries_results: List[Dict], k_values: List[int] = [1, 3, 5]
) -> Dict[str, float]:
    """
    Each item in queries_results: {"retrieved_scheme_ids": [...], "relevant_scheme_ids": {...}}
    """
    if not queries_results:
        return {}
    metrics: Dict[str, float] = {}
    n = len(queries_results)

    metrics["MRR"] = round(
        sum(mrr_score(q["retrieved_scheme_ids"], q["relevant_scheme_ids"]) for q in queries_results) / n,
        4,
    )
    for k in k_values:
        metrics[f"Recall@{k}"] = round(
            sum(recall_at_k(q["retrieved_scheme_ids"], q["relevant_scheme_ids"], k) for q in queries_results) / n,
            4,
        )
        metrics[f"nDCG@{k}"] = round(
            sum(ndcg_at_k(q["retrieved_scheme_ids"], q["relevant_scheme_ids"], k) for q in queries_results) / n,
            4,
        )
    return metrics
