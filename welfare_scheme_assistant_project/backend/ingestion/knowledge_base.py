import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.config.settings import load_settings, resolve_path
from backend.ingestion.document_parser import (
    compute_content_hash,
    extract_pdf_text,
    extract_structured_rules,
)
from backend.ingestion.schema import UNKNOWN, SchemeRecord


def _normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


class SchemeKnowledgeBase:
    def __init__(self, db_path: Optional[Path] = None, log_path: Optional[Path] = None):
        cfg = load_settings()
        self.db_path = db_path or resolve_path(cfg["paths"]["schemes_db_path"])
        self.log_path = log_path or resolve_path(cfg["paths"]["ingestion_log_path"])
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.records: Dict[str, SchemeRecord] = {}
        self.logs: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        if self.db_path.exists():
            with open(self.db_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.records = {
                item["scheme_id"]: SchemeRecord(**item) for item in raw
            }
        if self.log_path.exists():
            with open(self.log_path, "r", encoding="utf-8") as f:
                self.logs = json.load(f)

    def save(self) -> None:
        data = [rec.model_dump() for rec in self.records.values()]
        with open(self.db_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        with open(self.log_path, "w", encoding="utf-8") as f:
            json.dump(self.logs[-200:], f, indent=2, ensure_ascii=False)

    def upsert_records(self, incoming: List[SchemeRecord]) -> Dict[str, int]:
        added, updated, skipped_dup = 0, 0, 0
        existing_names = {
            _normalize_name(r.scheme_name): r.scheme_id
            for r in self.records.values()
        }

        for rec in incoming:
            norm = _normalize_name(rec.scheme_name)
            target_id = rec.scheme_id
            if target_id not in self.records and norm in existing_names:
                target_id = existing_names[norm]
                rec.scheme_id = target_id

            if target_id in self.records:
                prev = self.records[target_id]
                if prev.content_hash == rec.content_hash and prev.content_hash != "":
                    skipped_dup += 1
                    continue
                try:
                    ver_num = float(prev.doc_version)
                    rec.doc_version = f"{ver_num + 0.1:.1f}"
                except ValueError:
                    rec.doc_version = "1.1"
                self.records[target_id] = rec
                updated += 1
            else:
                self.records[target_id] = rec
                existing_names[norm] = target_id
                added += 1

        self.save()
        return {"added": added, "updated": updated, "unchanged": skipped_dup}

    def add_log(self, event: str, status: str, detail: str) -> None:
        self.logs.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event": event,
                "status": status,
                "detail": detail,
            }
        )
        self.save()

    def ingest_uploaded_pdf(
        self,
        pdf_path: Path,
        scheme_name: str,
        classification: str = "Central",
        state_name: Optional[str] = None,
        ministry: str = UNKNOWN,
        category: str = UNKNOWN,
        source_url: str = UNKNOWN,
    ) -> Tuple[SchemeRecord, Dict[str, int]]:
        text = extract_pdf_text(pdf_path)
        if not text.strip():
            raise ValueError(f"No extractable text found in PDF: {pdf_path.name}")

        slug = re.sub(r"[^a-z0-9]+", "-", scheme_name.lower()).strip("-")
        scheme_id = f"pdf-{slug}"
        rules = extract_structured_rules(eligibility_text=text)
        c_hash = compute_content_hash(text)

        rec = SchemeRecord(
            scheme_id=scheme_id,
            scheme_name=scheme_name,
            scheme_category=category,
            classification="State" if classification == "State" else "Central",
            state_name=state_name if classification == "State" else None,
            ministry_or_department=ministry,
            official_source_url=source_url,
            content_hash=c_hash,
            is_verified_official=source_url != UNKNOWN,
            is_demo_record=False,
            raw_sections={"Uploaded Document": text},
            structured_rules=rules,
        )
        res = self.upsert_records([rec])
        self.add_log("pdf_upload", "success", f"Ingested {pdf_path.name} as {scheme_id}")
        return rec, res

    def list_schemes(
        self,
        classification: Optional[str] = None,
        state_name: Optional[str] = None,
        category: Optional[str] = None,
        ministry: Optional[str] = None,
    ) -> List[SchemeRecord]:
        items = list(self.records.values())
        if classification:
            items = [r for r in items if r.classification.lower() == classification.lower()]
        if state_name:
            items = [
                r
                for r in items
                if r.state_name and r.state_name.lower() == state_name.lower()
            ]
        if category:
            items = [
                r for r in items if category.lower() in r.scheme_category.lower()
            ]
        if ministry:
            items = [
                r
                for r in items
                if ministry.lower() in r.ministry_or_department.lower()
            ]
        # Prioritise Central Government schemes first
        items.sort(key=lambda r: (0 if r.classification == "Central" else 1, r.scheme_name))
        return items

    def get_scheme(self, scheme_id: str) -> Optional[SchemeRecord]:
        return self.records.get(scheme_id)

    def coverage_report(self) -> Dict[str, Any]:
        cfg = load_settings()
        target_categories = cfg["ingestion"]["categories"]
        recs = list(self.records.values())

        central_count = sum(1 for r in recs if r.classification == "Central")
        state_count = sum(1 for r in recs if r.classification == "State")
        verified_count = sum(1 for r in recs if r.is_verified_official and not r.is_demo_record)
        demo_count = sum(1 for r in recs if r.is_demo_record)

        ministry_counts = Counter(
            r.ministry_or_department for r in recs if r.ministry_or_department != UNKNOWN
        )

        cat_counts: Dict[str, int] = {}
        incomplete_categories: List[str] = []
        for cat in target_categories:
            key_word = cat.split(" ")[0].lower()
            cnt = sum(1 for r in recs if key_word in r.scheme_category.lower())
            cat_counts[cat] = cnt
            if cnt == 0:
                incomplete_categories.append(cat)

        last_updated = max((r.last_verified_date for r in recs), default=UNKNOWN)

        return {
            "total_schemes": len(recs),
            "central_schemes": central_count,
            "state_schemes": state_count,
            "verified_official_schemes": verified_count,
            "demo_schemes": demo_count,
            "last_updated": last_updated,
            "ministries_covered": dict(ministry_counts),
            "category_coverage": cat_counts,
            "incomplete_categories": incomplete_categories,
        }
