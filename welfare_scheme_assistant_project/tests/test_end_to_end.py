from fastapi.testclient import TestClient

from backend.api.main import app
from backend.chunking.chunker import StructureAwareChunker
from backend.discovery.discovery_engine import DiscoveryEngine, UserProfile
from backend.generation.langgraph_workflow import WelfareRAGWorkflow
from backend.ingestion.knowledge_base import SchemeKnowledgeBase
from backend.retrieval.hybrid_retriever import HybridRetriever
from backend.translation.span_locker import SpanLocker
from backend.translation.translator import BilingualTranslator, detect_language
from backend.verification.claim_splitter import split_into_atomic_claims
from backend.verification.numeric_validator import validate_claim_numerics
from backend.verification.verifier_pipeline import ClaimVerificationPipeline


client = TestClient(app)


def test_knowledge_base_central_priority():
    kb = SchemeKnowledgeBase()
    cov = kb.coverage_report()
    assert cov["total_schemes"] >= 17
    assert cov["central_schemes"] >= 14
    assert cov["state_schemes"] >= 3
    schemes = kb.list_schemes()
    # Central schemes should be listed before State schemes
    first_state_idx = next(
        i for i, s in enumerate(schemes) if s.classification == "State"
    )
    assert all(s.classification == "Central" for s in schemes[:first_state_idx])


def test_structure_aware_chunking_metadata():
    kb = SchemeKnowledgeBase()
    pmk = kb.get_scheme("myscheme-pm-kisan")
    assert pmk is not None
    chunker = StructureAwareChunker(max_chunk_chars=900, overlap_chars=120)
    chunks = chunker.chunk_scheme(pmk)
    assert len(chunks) >= 4
    for ch in chunks:
        assert ch.scheme_id == "myscheme-pm-kisan"
        assert ch.classification == "Central"
        assert ch.official_source_url == "https://www.myscheme.gov.in/schemes/pm-kisan"


def test_persistent_hybrid_retrieval():
    retriever = HybridRetriever()
    assert retriever.ensure_loaded() is True
    hits = retriever.retrieve("PM-KISAN 6000 farmer benefit", mode="hybrid", use_reranker=True)
    assert len(hits) >= 1
    assert hits[0]["chunk"].scheme_id == "myscheme-pm-kisan"


def test_scheme_discovery_student_tn():
    engine = DiscoveryEngine()
    profile = UserProfile(
        age=21,
        gender="Female",
        state="Tamil Nadu",
        occupation="Student",
        student_status=True,
        annual_family_income_inr=150000,
    )
    res = engine.discover(profile)
    central_ids = {r.scheme_id for r in res["central_schemes"]}
    state_ids = {r.scheme_id for r in res["state_schemes"]}
    assert "myscheme-csss-cus" in central_ids
    assert "tn-pudhumai-penn" in state_ids


def test_span_locking_and_bilingual():
    locker = SpanLocker()
    text = "PM-KISAN provides ₹6,000 per annum at 50% and age 18 to 40 years."
    locked, mapping = locker.lock(text)
    assert "₹6,000" not in locked
    restored = locker.unlock(locked, mapping)
    val = locker.validate_restored(restored, mapping)
    assert val["is_consistent"] is True
    assert detect_language("புதுமைப் பெண் திட்டம்") == "ta"

    tr = BilingualTranslator()
    en_q, _ = tr.translate_ta_to_en_for_retrieval("விவசாயி PM-KISAN தகுதி")
    assert "farmer" in en_q.lower()
    assert "PM-KISAN" in en_q


def test_numeric_validator_and_claim_verification():
    ev = "PM-KISAN provides Rs. 6,000 per annum in three installments of Rs. 2,000 each."
    ok = validate_claim_numerics("Farmers receive Rs. 6,000 per annum.", ev)
    bad = validate_claim_numerics("Farmers receive Rs. 15,000 per annum.", ev)
    assert ok["passed"] is True
    assert bad["passed"] is False

    claims = split_into_atomic_claims(
        "Applicants with income below Rs. 2 lakh are eligible. The scheme provides Rs. 15,000. Deadline is 31 March."
    )
    assert len(claims) == 3
    assert claims[0].risk_type == "eligibility"
    assert claims[1].risk_type == "financial_amount"
    assert claims[2].risk_type == "deadline"


def test_verification_repair_and_abstain():
    retriever = HybridRetriever()
    retriever.ensure_loaded()
    hits = retriever.retrieve("PM-KISAN Rs. 6000 farmer")
    verifier = ClaimVerificationPipeline()

    # Hallucinated claim should trigger REPAIR or ABSTAIN with early exit
    res = verifier.verify_answer("PM-KISAN provides Rs. 50,000 per year to farmers.", hits)
    assert res["decision"] in ("REPAIR", "ABSTAIN")
    assert res["early_exit_triggered"] is True

    # Empty evidence should ABSTAIN
    abs_res = verifier.verify_answer("Some claim.", [])
    assert abs_res["decision"] == "ABSTAIN"
    assert "myscheme.gov.in" in abs_res["final_answer"]


def test_langgraph_workflow_bilingual_and_abstention():
    wf = WelfareRAGWorkflow()
    en_res = wf.run("What is PM-KISAN and how much benefit does it give?", target_language="en")
    assert en_res["verification_result"]["decision"] == "ACCEPT"
    assert len(en_res["sources"]) >= 1

    ta_res = wf.run("புதுமைப் பெண் திட்டம் உதவித்தொகை", target_language="ta")
    assert ta_res["tamil_answer"] is not None
    assert "புதுமைப் பெண்" in ta_res["tamil_answer"]

    unk_res = wf.run("What is the SpaceX Mars Citizen Grant 2026 deadline?", target_language="en")
    assert unk_res["verification_result"]["decision"] == "ABSTAIN"


def test_fastapi_endpoints():
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["index_loaded"] is True

    r_stats = client.get("/stats")
    assert r_stats.status_code == 200
    assert r_stats.json()["central_schemes"] >= 14

    r_ask = client.post("/ask", json={"query": "Tell me about Atal Pension Yojana", "target_language": "en"})
    assert r_ask.status_code == 200
    assert r_ask.json()["verification"]["decision"] == "ACCEPT"

    r_disc = client.post("/discover", json={"age": 21, "state": "Tamil Nadu", "student_status": True})
    assert r_disc.status_code == 200
    assert r_disc.json()["central_count"] >= 1

    r_list = client.get("/schemes?classification=Central")
    assert r_list.status_code == 200
    assert r_list.json()["count"] >= 14

    r_detail = client.get("/schemes/myscheme-pm-kisan")
    assert r_detail.status_code == 200
    assert r_detail.json()["scheme_short_name"] == "PM-KISAN"


def test_sitemap_slug_discovery_parser():
    from backend.ingestion.myscheme_crawler import parse_sitemap_scheme_slugs
    xml = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://www.myscheme.gov.in/schemes/pm-kisan</loc></url>
      <url><loc>https://www.myscheme.gov.in/schemes/ab-pmjay</loc></url>
      <url><loc>https://www.myscheme.gov.in/about</loc></url>
    </urlset>"""
    slugs = parse_sitemap_scheme_slugs(xml)
    assert slugs == ["pm-kisan", "ab-pmjay"]
