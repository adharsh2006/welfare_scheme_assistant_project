import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.chunking.chunker import StructureAwareChunker, save_chunks_jsonl
from backend.config.settings import load_settings, resolve_path
from backend.discovery.discovery_engine import DiscoveryEngine, UserProfile
from backend.generation.langgraph_workflow import WelfareRAGWorkflow
from backend.ingestion.knowledge_base import SchemeKnowledgeBase
from backend.retrieval.hybrid_retriever import HybridRetriever
from backend.speech.speech_engine import SpeechEngine


app = FastAPI(
    title="Hallucination-Aware Bilingual Welfare Scheme Assistant API",
    version="1.0.0",
    description="Central-first Indian Government Welfare Scheme Discovery & Claim-Verified Bilingual RAG API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

cfg = load_settings()
kb = SchemeKnowledgeBase()
retriever = HybridRetriever()
retriever.ensure_loaded()
workflow = WelfareRAGWorkflow(kb=kb, retriever=retriever)
discovery_engine = DiscoveryEngine(kb=kb)
speech_engine = SpeechEngine()


class AskRequest(BaseModel):
    query: str
    target_language: Optional[str] = "en"  # "en" or "ta"
    classification_filter: Optional[str] = None  # "Central", "State", or None


class TTSRequest(BaseModel):
    text: str
    language: str = "ta"


@app.get("/health")
def health():
    return {
        "status": "ok",
        "index_loaded": retriever.ensure_loaded(),
        "total_schemes": len(kb.records),
        "total_chunks": len(retriever.chunks),
    }


@app.get("/stats")
def get_stats():
    cov = kb.coverage_report()
    cov["total_indexed_chunks"] = len(retriever.chunks)
    cov["speech"] = speech_engine.status()
    return cov


@app.post("/ask")
def ask_scheme_question(req: AskRequest):
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")
    state = workflow.run(
        query=req.query.strip(),
        target_language=req.target_language,
        classification_filter=req.classification_filter,
    )
    ver = state.get("verification_result", {})
    return {
        "query": req.query,
        "detected_language": state.get("detected_language"),
        "target_language": state.get("target_language"),
        "answer_en": state.get("final_answer"),
        "answer_ta": state.get("tamil_answer"),
        "verification": {
            "decision": ver.get("decision"),
            "early_exit_triggered": ver.get("early_exit_triggered"),
            "citation_support_rate": ver.get("citation_support_rate"),
            "verification_latency_ms": ver.get("verification_latency_ms"),
            "claims": ver.get("claims", []),
            "csc_referral_url": ver.get("csc_referral_url"),
            "myscheme_portal_url": ver.get("myscheme_portal_url"),
        },
        "span_validation": state.get("span_validation"),
        "sources": state.get("sources", []),
        "total_latency_ms": state.get("total_latency_ms"),
    }


@app.post("/discover")
def discover_schemes(profile: UserProfile, include_ineligible: bool = False):
    results = discovery_engine.discover(profile, include_ineligible=include_ineligible)
    return {
        "profile": profile.model_dump(),
        "central_count": len(results["central_schemes"]),
        "state_count": len(results["state_schemes"]),
        "central_schemes": [r.model_dump() for r in results["central_schemes"]],
        "state_schemes": [r.model_dump() for r in results["state_schemes"]],
    }


@app.get("/schemes")
def list_schemes(
    classification: Optional[str] = None,
    state_name: Optional[str] = None,
    category: Optional[str] = None,
    ministry: Optional[str] = None,
    search: Optional[str] = None,
):
    items = kb.list_schemes(
        classification=classification,
        state_name=state_name,
        category=category,
        ministry=ministry,
    )
    if search:
        q = search.lower()
        items = [
            r
            for r in items
            if q in r.scheme_name.lower()
            or q in r.scheme_category.lower()
            or q in r.target_beneficiaries.lower()
            or q in (r.scheme_short_name or "").lower()
        ]
    return {
        "count": len(items),
        "schemes": [r.to_display_dict() for r in items],
    }


@app.get("/schemes/{scheme_id}")
def get_scheme_detail(scheme_id: str):
    rec = kb.get_scheme(scheme_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Scheme '{scheme_id}' not found.")
    return rec.to_display_dict()


@app.post("/admin/upload-pdf")
async def upload_scheme_pdf(
    file: UploadFile = File(...),
    scheme_name: str = Form(...),
    classification: str = Form("Central"),
    state_name: Optional[str] = Form(None),
    ministry: str = Form("UNKNOWN"),
    category: str = Form("UNKNOWN"),
    source_url: str = Form("UNKNOWN"),
):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    uploads_dir = resolve_path(cfg["paths"]["uploads_dir"])
    uploads_dir.mkdir(parents=True, exist_ok=True)
    dest = uploads_dir / file.filename
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)

    try:
        rec, upsert_res = kb.ingest_uploaded_pdf(
            pdf_path=dest,
            scheme_name=scheme_name,
            classification=classification,
            state_name=state_name,
            ministry=ministry,
            category=category,
            source_url=source_url,
        )
        # Rebuild index
        reindex_knowledge_base()
        return {
            "status": "ingested",
            "scheme_id": rec.scheme_id,
            "upsert": upsert_res,
        }
    except Exception as e:
        kb.add_log("pdf_upload", "failed", f"{file.filename}: {e}")
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/admin/reindex")
def reindex_knowledge_base():
    kb.load()
    records = kb.list_schemes()
    chunker = StructureAwareChunker(
        max_chunk_chars=cfg["chunking"]["max_chunk_chars"],
        overlap_chars=cfg["chunking"]["overlap_chars"],
        preserve_fields=cfg["chunking"]["preserve_fields"],
    )
    chunks = chunker.chunk_all(records)
    save_chunks_jsonl(chunks)
    retriever.build_and_persist(chunks)
    kb.add_log("reindex", "success", f"Rebuilt FAISS & BM25 for {len(chunks)} chunks across {len(records)} schemes.")
    return {"status": "reindexed", "schemes": len(records), "chunks": len(chunks)}


@app.get("/admin/logs")
def get_admin_logs():
    return {"logs": kb.logs[::-1]}


@app.post("/speech/stt")
async def speech_to_text(file: UploadFile = File(...), language: Optional[str] = Form(None)):
    uploads_dir = resolve_path(cfg["paths"]["uploads_dir"])
    uploads_dir.mkdir(parents=True, exist_ok=True)
    dest = uploads_dir / file.filename
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return speech_engine.transcribe_audio(dest, language=language)


@app.post("/speech/tts")
def text_to_speech(req: TTSRequest):
    return speech_engine.synthesize_speech(req.text, language=req.language)
