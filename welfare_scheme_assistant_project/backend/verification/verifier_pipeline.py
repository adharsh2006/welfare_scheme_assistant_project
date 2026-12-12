import time
from typing import Any, Dict, List, Literal, Optional
from urllib.parse import urlparse

from backend.config.settings import load_settings
from backend.verification.claim_splitter import AtomicClaim, split_into_atomic_claims
from backend.verification.entailment_checker import NLIVerifier


DecisionType = Literal["ACCEPT", "REPAIR", "ABSTAIN"]


def is_official_gov_url(url: str) -> bool:
    if not url or url == "UNKNOWN":
        return False
    try:
        host = urlparse(url).netloc.lower()
        return host.endswith(".gov.in") or host.endswith(".nic.in") or host in (
            "maandhan.in",
            "jansamarth.in",
            "www.jansamarth.in",
            "www.cmchistn.com",
        )
    except Exception:
        return False


class ClaimVerificationPipeline:
    def __init__(self, nli_verifier: Optional[NLIVerifier] = None):
        cfg = load_settings()["verification"]
        self.cfg = cfg
        self.nli = nli_verifier or NLIVerifier(
            backend=cfg["nli_backend"],
            entailment_threshold=cfg["entailment_threshold"],
            contradiction_threshold=cfg["contradiction_threshold"],
        )

    def verify_answer(
        self,
        answer_text: str,
        retrieved_evidence: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        claims: List[AtomicClaim] = split_into_atomic_claims(answer_text)

        if not retrieved_evidence or not claims:
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            return {
                "decision": "ABSTAIN",
                "final_answer": self._abstention_message(
                    "Insufficient official evidence was retrieved to verify this answer."
                ),
                "claims": [],
                "early_exit_triggered": False,
                "citation_support_rate": 0.0,
                "verification_latency_ms": latency_ms,
                "csc_referral_url": self.cfg["csc_referral_url"],
                "myscheme_portal_url": self.cfg["myscheme_portal_url"],
            }

        combined_evidence = "\n".join(e["chunk"].text for e in retrieved_evidence)
        verified_claims: List[Dict[str, Any]] = []
        early_exit = False
        has_contradiction = False
        has_neutral_critical = False
        repairable_claims: List[Dict[str, Any]] = []

        for claim in claims:
            # Find best matching evidence chunk for this claim
            best_chunk = None
            best_res = None
            for ev in retrieved_evidence:
                res = self.nli.verify(premise=ev["chunk"].text, hypothesis=claim.text)
                if best_res is None or res["entailment_score"] > best_res["entailment_score"]:
                    best_res = res
                    best_chunk = ev["chunk"]

            # Check combined evidence only if best single chunk was Neutral
            if best_res["label"] == "Neutral":
                comb_res = self.nli.verify(premise=combined_evidence, hypothesis=claim.text)
                if comb_res["label"] == "Entailment":
                    best_res = comb_res

            citation_ok = best_chunk is not None and is_official_gov_url(best_chunk.official_source_url)
            label = best_res["label"]

            claim_record = {
                "claim_id": claim.claim_id,
                "text": claim.text,
                "risk_type": claim.risk_type,
                "is_critical": claim.is_critical,
                "nli_label": label,
                "entailment_score": best_res["entailment_score"],
                "numeric_validation": best_res["numeric_validation"],
                "citation_verified": citation_ok,
                "supporting_source_url": best_chunk.official_source_url if best_chunk else "UNKNOWN",
                "supporting_doc_version": best_chunk.doc_version if best_chunk else "UNKNOWN",
            }
            verified_claims.append(claim_record)

            if label == "Contradiction":
                has_contradiction = True
                if best_chunk is not None:
                    repairable_claims.append(
                        {"claim": claim, "chunk": best_chunk, "reason": "contradiction"}
                    )
                if claim.is_critical and self.cfg["early_exit_on_critical_fail"]:
                    early_exit = True
                    break
            elif label == "Neutral" and claim.is_critical:
                has_neutral_critical = True

        supported_count = sum(1 for c in verified_claims if c["nli_label"] == "Entailment")
        cit_rate = round(
            sum(1 for c in verified_claims if c["citation_verified"]) / max(len(verified_claims), 1),
            4,
        )

        decision: DecisionType
        final_answer = answer_text
        if not has_contradiction and not has_neutral_critical and supported_count > 0:
            decision = "ACCEPT"
        elif has_contradiction and repairable_claims and len(repairable_claims) <= len(claims):
            # Reconstruct accurate answer directly from verified official passages
            decision = "REPAIR"
            repaired_lines = []
            seen = set()
            for rc in verified_claims:
                if rc["nli_label"] == "Entailment":
                    repaired_lines.append(rc["text"])
            for item in repairable_claims:
                ch = item["chunk"]
                if ch.chunk_id not in seen:
                    seen.add(ch.chunk_id)
                    repaired_lines.append(
                        f"Verified official record ({ch.scheme_name}): {ch.text.splitlines()[-1]} [Source: {ch.official_source_url}]"
                    )
            final_answer = "\n".join(repaired_lines)
        else:
            decision = "ABSTAIN"
            final_answer = self._abstention_message(
                "Some critical eligibility, financial, or deadline claims could not be verified against official government sources."
            )

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "decision": decision,
            "final_answer": final_answer,
            "claims": verified_claims,
            "early_exit_triggered": early_exit,
            "citation_support_rate": cit_rate,
            "verification_latency_ms": latency_ms,
            "csc_referral_url": self.cfg["csc_referral_url"],
            "myscheme_portal_url": self.cfg["myscheme_portal_url"],
        }

    def _abstention_message(self, reason: str) -> str:
        return (
            f"ABSTAINED (Verification Guardrail): {reason} "
            f"To avoid providing misleading information, please check the official myScheme portal "
            f"({self.cfg['myscheme_portal_url']}) or visit your nearest Common Service Centre (CSC: {self.cfg['csc_referral_url']})."
        )
