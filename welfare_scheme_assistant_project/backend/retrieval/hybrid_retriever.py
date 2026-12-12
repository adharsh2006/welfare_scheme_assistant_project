import json
import pickle
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from backend.chunking.chunker import SchemeChunk
from backend.config.settings import load_settings, resolve_path
from backend.retrieval.embedder import BaseEmbedder, create_embedder
from backend.retrieval.reranker import BaseReranker, create_reranker


def _bm25_tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9₹]+", text.lower())


class HybridRetriever:
    def __init__(
        self,
        index_dir: Optional[Path] = None,
        embedder: Optional[BaseEmbedder] = None,
        reranker: Optional[BaseReranker] = None,
    ):
        cfg = load_settings()
        self.cfg = cfg["retrieval"]
        self.index_dir = index_dir or resolve_path(cfg["paths"]["index_dir"])
        self.index_dir.mkdir(parents=True, exist_ok=True)

        self.embedder: BaseEmbedder = embedder or create_embedder(
            self.cfg["embedder_backend"], self.cfg["bge_m3_model"]
        )
        self.reranker: BaseReranker = reranker or create_reranker(
            self.cfg["reranker_backend"], self.cfg["bge_reranker_model"]
        )

        self.chunks: List[SchemeChunk] = []
        self.faiss_index: Optional[faiss.Index] = None
        self.bm25: Optional[BM25Okapi] = None

        self._faiss_path = self.index_dir / "faiss.index"
        self._bm25_path = self.index_dir / "bm25.pkl"
        self._embedder_path = self.index_dir / "embedder.pkl"
        self._chunks_path = self.index_dir / "indexed_chunks.jsonl"

    def build_and_persist(self, chunks: List[SchemeChunk]) -> None:
        if not chunks:
            raise ValueError("Cannot build index from empty chunk list.")
        self.chunks = chunks
        texts = [c.text for c in chunks]

        # 1. Dense embeddings + FAISS IndexFlatIP (cosine similarity on L2-normalized vectors)
        self.embedder.fit(texts)
        embeddings = self.embedder.encode(texts)
        dim = embeddings.shape[1]
        index = faiss.IndexFlatIP(dim)
        index.add(embeddings)
        self.faiss_index = index

        # 2. BM25 index
        tokenized_corpus = [_bm25_tokenize(t) for t in texts]
        self.bm25 = BM25Okapi(tokenized_corpus)

        # 3. Persist to disk
        faiss.write_index(self.faiss_index, str(self._faiss_path))
        with open(self._bm25_path, "wb") as f:
            pickle.dump(self.bm25, f)
        self.embedder.save(self._embedder_path)
        with open(self._chunks_path, "w", encoding="utf-8") as f:
            for ch in self.chunks:
                f.write(ch.model_dump_json() + "\n")

    def load(self) -> bool:
        if not (
            self._faiss_path.exists()
            and self._bm25_path.exists()
            and self._chunks_path.exists()
        ):
            return False
        self.faiss_index = faiss.read_index(str(self._faiss_path))
        with open(self._bm25_path, "rb") as f:
            self.bm25 = pickle.load(f)
        self.embedder.load(self._embedder_path)
        loaded: List[SchemeChunk] = []
        with open(self._chunks_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    loaded.append(SchemeChunk(**json.loads(line)))
        self.chunks = loaded
        return len(self.chunks) > 0

    def ensure_loaded(self) -> bool:
        if self.faiss_index is not None and self.bm25 is not None and self.chunks:
            return True
        return self.load()

    def dense_search(self, query: str, top_k: int) -> List[Dict[str, Any]]:
        if not self.ensure_loaded():
            return []
        q_vec = self.embedder.encode([query])
        k = min(top_k, len(self.chunks))
        scores, indices = self.faiss_index.search(q_vec, k)
        results: List[Dict[str, Any]] = []
        for idx, score in zip(indices[0], scores[0]):
            if idx < 0 or idx >= len(self.chunks):
                continue
            results.append(
                {
                    "idx": int(idx),
                    "chunk": self.chunks[idx],
                    "dense_score": float(score),
                }
            )
        return results

    def bm25_search(self, query: str, top_k: int) -> List[Dict[str, Any]]:
        if not self.ensure_loaded():
            return []
        q_tokens = _bm25_tokenize(query)
        scores = self.bm25.get_scores(q_tokens)
        top_indices = np.argsort(scores)[::-1][:top_k]
        results: List[Dict[str, Any]] = []
        for idx in top_indices:
            sc = float(scores[idx])
            if sc <= 0:
                continue
            results.append(
                {
                    "idx": int(idx),
                    "chunk": self.chunks[int(idx)],
                    "bm25_score": sc,
                }
            )
        return results

    def retrieve(
        self,
        query: str,
        classification_filter: Optional[str] = None,
        dense_top_k: Optional[int] = None,
        bm25_top_k: Optional[int] = None,
        fusion_top_k: Optional[int] = None,
        reranker_top_n: Optional[int] = None,
        use_reranker: bool = True,
        mode: str = "hybrid",  # "dense", "bm25", or "hybrid"
    ) -> List[Dict[str, Any]]:
        if not self.ensure_loaded():
            return []

        d_k = dense_top_k or self.cfg["dense_top_k"]
        b_k = bm25_top_k or self.cfg["bm25_top_k"]
        f_k = fusion_top_k or self.cfg["fusion_top_k"]
        r_n = reranker_top_n or self.cfg["reranker_top_n"]
        rrf_k = self.cfg["rrf_k"]
        min_sim = self.cfg["min_similarity_threshold"]

        dense_hits = self.dense_search(query, d_k) if mode in ("dense", "hybrid") else []
        bm25_hits = self.bm25_search(query, b_k) if mode in ("bm25", "hybrid") else []

        fused: Dict[int, Dict[str, Any]] = {}
        for rank, item in enumerate(dense_hits, start=1):
            idx = item["idx"]
            fused.setdefault(
                idx,
                {
                    "idx": idx,
                    "chunk": item["chunk"],
                    "dense_score": item["dense_score"],
                    "bm25_score": 0.0,
                    "rrf_score": 0.0,
                },
            )
            fused[idx]["rrf_score"] += 1.0 / (rrf_k + rank)

        for rank, item in enumerate(bm25_hits, start=1):
            idx = item["idx"]
            if idx not in fused:
                fused[idx] = {
                    "idx": idx,
                    "chunk": item["chunk"],
                    "dense_score": 0.0,
                    "bm25_score": item["bm25_score"],
                    "rrf_score": 0.0,
                }
            else:
                fused[idx]["bm25_score"] = item["bm25_score"]
            fused[idx]["rrf_score"] += 1.0 / (rrf_k + rank)

        candidates = list(fused.values())
        if classification_filter:
            candidates = [
                c
                for c in candidates
                if c["chunk"].classification.lower() == classification_filter.lower()
            ]

        candidates.sort(key=lambda x: x["rrf_score"], reverse=True)
        candidates = candidates[:f_k]

        if use_reranker and candidates:
            reranked = self.reranker.rerank(query, candidates, top_n=r_n)
            return [c for c in reranked if c.get("rerank_score", 0.0) >= min_sim]

        return candidates[:r_n]
