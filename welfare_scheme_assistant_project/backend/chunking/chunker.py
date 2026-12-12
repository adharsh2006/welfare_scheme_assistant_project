import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

from backend.config.settings import load_settings, resolve_path
from backend.ingestion.schema import SchemeRecord


class SchemeChunk(BaseModel):
    chunk_id: str
    scheme_id: str
    scheme_name: str
    classification: str
    state_name: Optional[str] = None
    ministry: str
    category: str
    section: str
    official_source_url: str
    doc_version: str
    last_verified_date: str
    text: str


class StructureAwareChunker:
    def __init__(
        self,
        max_chunk_chars: int = 900,
        overlap_chars: int = 120,
        preserve_fields: bool = True,
    ):
        self.max_chunk_chars = max_chunk_chars
        self.overlap_chars = overlap_chars
        self.preserve_fields = preserve_fields

    def _split_preserving_sentences(self, text: str) -> List[str]:
        """Split long section text along sentence/newline boundaries without cutting numbers/thresholds."""
        if len(text) <= self.max_chunk_chars:
            return [text]

        # Split by newline or sentence boundary (avoiding splitting decimals like 2.5 or Rs. 6000)
        units = re.split(r"(?<=[.!?])(?<!Rs\.)(?<!Dr\.)(?<!No\.)(?<!St\.)\s+(?=[A-Z0-9₹])|\n+", text)
        units = [u.strip() for u in units if u and u.strip()]

        chunks: List[str] = []
        current = ""
        for u in units:
            if not current:
                current = u
            elif len(current) + 1 + len(u) <= self.max_chunk_chars:
                current = f"{current} {u}"
            else:
                chunks.append(current)
                overlap = current[-self.overlap_chars :] if self.overlap_chars > 0 else ""
                # Snap overlap to word boundary
                if overlap and " " in overlap:
                    overlap = overlap[overlap.find(" ") + 1 :]
                current = f"{overlap} {u}".strip() if overlap else u
        if current:
            chunks.append(current)
        return chunks

    def chunk_scheme(self, rec: SchemeRecord) -> List[SchemeChunk]:
        chunks: List[SchemeChunk] = []
        sections = rec.raw_sections or {"Overview": rec.scheme_name}
        level_label = (
            f"State ({rec.state_name})"
            if rec.classification == "State" and rec.state_name
            else rec.classification
        )

        for sec_name, sec_text in sections.items():
            if not sec_text or not sec_text.strip():
                continue
            parts = self._split_preserving_sentences(sec_text.strip())
            for idx, part in enumerate(parts):
                header = f"[{rec.scheme_name} | {level_label} | {sec_name}]"
                full_text = f"{header}\n{part}"
                sec_slug = re.sub(r"[^a-z0-9]+", "_", sec_name.lower()).strip("_")
                chunk_id = f"{rec.scheme_id}__{sec_slug}__{idx}"
                chunks.append(
                    SchemeChunk(
                        chunk_id=chunk_id,
                        scheme_id=rec.scheme_id,
                        scheme_name=rec.scheme_name,
                        classification=rec.classification,
                        state_name=rec.state_name,
                        ministry=rec.ministry_or_department,
                        category=rec.scheme_category,
                        section=sec_name,
                        official_source_url=rec.official_source_url,
                        doc_version=rec.doc_version,
                        last_verified_date=rec.last_verified_date,
                        text=full_text,
                    )
                )
        return chunks

    def chunk_all(self, records: List[SchemeRecord]) -> List[SchemeChunk]:
        all_chunks: List[SchemeChunk] = []
        for rec in records:
            all_chunks.extend(self.chunk_scheme(rec))
        return all_chunks


def save_chunks_jsonl(chunks: List[SchemeChunk], path: Optional[Path] = None) -> Path:
    cfg = load_settings()
    out_path = path or resolve_path(cfg["paths"]["chunks_path"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for ch in chunks:
            f.write(ch.model_dump_json() + "\n")
    return out_path


def load_chunks_jsonl(path: Optional[Path] = None) -> List[SchemeChunk]:
    cfg = load_settings()
    in_path = path or resolve_path(cfg["paths"]["chunks_path"])
    if not in_path.exists():
        return []
    chunks: List[SchemeChunk] = []
    with open(in_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                chunks.append(SchemeChunk(**json.loads(line)))
    return chunks
