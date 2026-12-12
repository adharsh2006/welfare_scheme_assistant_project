# Hallucination-Aware Bilingual Welfare Scheme Discovery & Verification Assistant

A modular, end-to-end **Central-Government-first** (with **Tamil Nadu** state support) bilingual (English & Tamil) welfare scheme discovery and claim-level verified RAG system, paired with a **FastAPI** cloud backend and a **Flutter** cross-platform app (Android / iOS / Web).

## Architecture

1. **Module 1 – Official Scheme Knowledge Base (`backend/ingestion/`)**
   - `schema.py`: 21-field `SchemeRecord` preserving `UNKNOWN` for unverified fields.
   - `myscheme_crawler.py`: Polite `myscheme.gov.in` crawler respecting `robots.txt` and rate limits.
   - `seed_official_schemes.py`: 17 verified official schemes (14 Central Government + 3 Tamil Nadu Government) grounded in `myscheme.gov.in` and `tn.gov.in`.
   - `knowledge_base.py`: Deduplication, document versioning, manual PDF ingestion, and source coverage reporting.
2. **Module 2 – Structure-Aware Chunking (`backend/chunking/chunker.py`)**
   - Heading-aware and field-based chunking keeping eligibility conditions and numerical thresholds intact, with full source metadata.
3. **Module 3 – Hybrid Retrieval & Reranking (`backend/retrieval/`)**
   - Persistent **FAISS** (`IndexFlatIP`) + **BM25** (`rank_bm25`) + **Reciprocal Rank Fusion (RRF)** + **Cross-Encoder Reranker**.
   - Pluggable backends: `tfidf_dense` + `lexical_cross` (CPU) or `bge_m3` + `bge_reranker_v2_m3` (GPU/T4).
4. **Module 4 – Central-First Scheme Discovery (`backend/discovery/discovery_engine.py`)**
   - Profile-based matching without collecting sensitive IDs; separates `Likely match`, `Possibly eligible – more information required`, `Not eligible based on known criteria`, and `Cannot determine – official information incomplete`.
5. **Module 5 – LangGraph Answer Generation (`backend/generation/`)**
   - Stateful `StateGraph` orchestrating query preparation, hybrid retrieval, grounded generation (`OpenAICompatibleLLM` or zero-hallucination `GroundedExtractiveLLM`), claim verification, and bilingual output.
6. **Module 6 – Bilingual Translation & Span-Locking (`backend/translation/`)**
   - `SpanLocker` protects ₹ amounts, dates, percentages, age bounds, and official acronyms (`PM-KISAN`, `CMCHIS`, etc.) across translation and validates restored spans.
7. **Module 7 – Claim-Level Verification (`backend/verification/`)**
   - Atomic claim splitter with risk classification (`financial_amount`, `deadline`, `eligibility`, `required_documents`, `application_procedure`, `general`).
   - Deterministic Python validators for INR amounts, percentages, dates, age bounds, and comparator directions.
   - Multilingual NLI verifier (`calibrated_heuristic` on CPU; `indicxnli` / `mdeberta` hooks for GPU) + `ACCEPT` / `REPAIR` / `ABSTAIN` with early-exit and CSC/myScheme referral.
8. **Module 8 – Speech Support (`backend/speech/speech_engine.py`)**
   - Optional Whisper STT and Tamil TTS adapters with graceful fallback.
9. **Module 9 – FastAPI Backend (`backend/api/main.py`) & Flutter App (`flutter_app/`)**
   - All 6 screens: Home, Ask a Scheme Question, Discover Schemes, Scheme Explorer, Scheme Details, and Admin / Data Management.

## Measured Evaluation Results (CPU Sandbox)

From `python3 scripts/run_eval.py` (`data/eval/eval_report.json`):
- **Knowledge Base**: 17 verified official schemes (14 Central, 3 Tamil Nadu), 85 chunks
- **Retrieval (Recall@1 / Recall@3 / Recall@5 / MRR / nDCG)**: `1.0` across 10 benchmark queries (1.26 ms avg retrieval latency)
- **Abstention Precision**: `1.0` (100%)
- **Claim Verification F1**: `0.8889` (`TP=4, FP=1, FN=0, TN=3`)
- **Citation Support Rate**: `0.9091` (100% on all answerable queries)
- **End-to-End Average Latency (CPU)**: `17.2 ms`

## Quick Start

### 1. Run the Backend
```bash
pip install -r requirements.txt
cp .env.example .env
python3 -m backend.ingestion.seed_official_schemes
python3 scripts/build_index.py
python3 -m pytest -v
uvicorn backend.api.main:app --host 0.0.0.0 --port 8000
```

### 2. Deploy Backend to Cloud (Docker)
```bash
docker build -t welfare-scheme-api .
docker run -p 8000:8000 welfare-scheme-api
```

### 3. Run / Build the Flutter App
```bash
cd flutter_app
flutter pub get
# Point to your deployed cloud API URL:
flutter run --dart-define=API_BASE_URL=https://your-cloud-api-url
# Build shareable Android APK:
flutter build apk --release --dart-define=API_BASE_URL=https://your-cloud-api-url
# Build shareable Web app:
flutter build web --release --dart-define=API_BASE_URL=https://your-cloud-api-url
```
