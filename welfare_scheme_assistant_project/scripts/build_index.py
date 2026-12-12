import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.chunking.chunker import StructureAwareChunker, save_chunks_jsonl
from backend.config.settings import load_settings
from backend.ingestion.knowledge_base import SchemeKnowledgeBase
from backend.retrieval.hybrid_retriever import HybridRetriever


def build_all_indexes() -> int:
    cfg = load_settings()
    kb = SchemeKnowledgeBase()
    records = kb.list_schemes()
    chunker = StructureAwareChunker(
        max_chunk_chars=cfg["chunking"]["max_chunk_chars"],
        overlap_chars=cfg["chunking"]["overlap_chars"],
        preserve_fields=cfg["chunking"]["preserve_fields"],
    )
    chunks = chunker.chunk_all(records)
    save_chunks_jsonl(chunks)

    retriever = HybridRetriever()
    retriever.build_and_persist(chunks)
    print(f"Indexed {len(chunks)} chunks from {len(records)} schemes.")
    return len(chunks)


if __name__ == "__main__":
    build_all_indexes()
