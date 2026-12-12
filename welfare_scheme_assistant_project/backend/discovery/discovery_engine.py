from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from backend.ingestion.knowledge_base import SchemeKnowledgeBase
from backend.ingestion.schema import UNKNOWN, SchemeRecord


EligibilityStatus = Literal[
    "Likely match",
    "Possibly eligible – more information required",
    "Not eligible based on known criteria",
    "Cannot determine – official information incomplete",
]


class UserProfile(BaseModel):
    age: Optional[int] = None
    gender: Optional[str] = None
    state: Optional[str] = "Tamil Nadu"
    rural_urban: Optional[str] = None
    occupation: Optional[str] = None
    student_status: Optional[bool] = None
    annual_family_income_inr: Optional[float] = None
    beneficiary_category: Optional[str] = None
    disability_status: Optional[bool] = None
    free_text_goal: Optional[str] = None


class SchemeMatchResult(BaseModel):
    scheme_id: str
    scheme_name: str
    classification: str
    state_name: Optional[str] = None
    ministry: str
    scheme_category: str
    status: EligibilityStatus
    relevance_score: float
    main_benefit: str
    eligibility_summary: str
    why_it_matches: List[str] = Field(default_factory=list)
    unmet_conditions: List[str] = Field(default_factory=list)
    missing_information: List[str] = Field(default_factory=list)
    required_documents: List[str] = Field(default_factory=list)
    application_process: str
    official_application_url: str
    supporting_official_source: str
    last_verified_date: str


class DiscoveryEngine:
    def __init__(self, kb: Optional[SchemeKnowledgeBase] = None):
        self.kb = kb or SchemeKnowledgeBase()

    def evaluate_scheme(self, rec: SchemeRecord, profile: UserProfile) -> SchemeMatchResult:
        rules = rec.structured_rules or {}
        reasons: List[str] = []
        unmet: List[str] = []
        missing: List[str] = []
        score = 0.0

        # 1. State check for State schemes
        if rec.classification == "State" and rec.state_name:
            if profile.state and profile.state.lower() != rec.state_name.lower():
                unmet.append(f"Restricted to residents of {rec.state_name}")
            elif profile.state:
                reasons.append(f"Applicable in {rec.state_name}")
                score += 1.0
            else:
                missing.append("State of residence")

        # 2. Gender check
        req_gender = rules.get("gender")
        if req_gender:
            if profile.gender:
                if profile.gender.lower() != req_gender.lower():
                    unmet.append(f"Scheme is for {req_gender} applicants")
                else:
                    reasons.append(f"Matches gender requirement ({req_gender})")
                    score += 1.2
            else:
                missing.append("Gender")

        # 3. Age check
        min_age = rules.get("min_age")
        max_age = rules.get("max_age")
        if min_age is not None or max_age is not None:
            if profile.age is not None:
                if min_age is not None and profile.age < min_age:
                    unmet.append(f"Minimum age is {min_age} years (user age: {profile.age})")
                elif max_age is not None and profile.age > max_age:
                    unmet.append(f"Maximum age is {max_age} years (user age: {profile.age})")
                else:
                    reasons.append(f"Age {profile.age} is within eligible range")
                    score += 1.2
            else:
                missing.append("Age")

        # 4. Income check
        max_inc = rules.get("max_annual_income_inr")
        if max_inc is not None:
            if profile.annual_family_income_inr is not None:
                if profile.annual_family_income_inr > max_inc:
                    unmet.append(
                        f"Annual family income exceeds ceiling of Rs. {int(max_inc):,}"
                    )
                else:
                    reasons.append(
                        f"Family income (Rs. {int(profile.annual_family_income_inr):,}) is within ceiling (Rs. {int(max_inc):,})"
                    )
                    score += 1.5
            else:
                missing.append("Annual family income")

        # 5. Rural / Urban check
        req_loc = rules.get("rural_urban")
        if req_loc:
            if profile.rural_urban:
                if profile.rural_urban.lower() != req_loc.lower():
                    unmet.append(f"Restricted to {req_loc} areas")
                else:
                    reasons.append(f"Matches {req_loc} location requirement")
                    score += 0.8
            else:
                missing.append("Rural/Urban location")

        # 6. Occupation / Student / Farmer / MSME / Disability checks
        occ_lower = (profile.occupation or "").lower()
        if rules.get("student_required"):
            is_student = profile.student_status is True or "student" in occ_lower
            if profile.student_status is False and "student" not in occ_lower:
                unmet.append("Requires student enrollment")
            elif is_student:
                reasons.append("Matches student / higher-education beneficiary profile")
                score += 2.0
            else:
                missing.append("Student / enrollment status")

        if rules.get("farmer_required"):
            if "farmer" in occ_lower or "agri" in occ_lower:
                reasons.append("Matches farmer / agriculture occupation")
                score += 2.0
            elif profile.occupation:
                unmet.append("Targeted at farmers / agricultural cultivators")
            else:
                missing.append("Occupation (Farmer status)")

        if rules.get("msme_entrepreneur_required"):
            if any(k in occ_lower for k in ["entrepreneur", "business", "vendor", "artisan", "msme", "self"]):
                reasons.append("Matches micro-enterprise / artisan / vendor profile")
                score += 1.8
            elif profile.occupation:
                unmet.append("Targeted at micro-entrepreneurs, vendors, or artisans")
            else:
                missing.append("Occupation / business activity")

        if rules.get("disability_applicable") and profile.disability_status:
            reasons.append("Includes special provisions/priority for persons with disabilities")
            score += 1.2

        # 7. Free-text goal keyword boost
        if profile.free_text_goal:
            goal_tokens = set(profile.free_text_goal.lower().split())
            scheme_blob = f"{rec.scheme_name} {rec.scheme_category} {rec.target_beneficiaries} {rec.financial_benefits}".lower()
            hits = sum(1 for t in goal_tokens if len(t) > 2 and t in scheme_blob)
            if hits > 0:
                score += 0.6 * hits
                reasons.append(f"Aligns with your stated goal ({profile.free_text_goal})")

        # Determine final status conservatively
        if unmet:
            status: EligibilityStatus = "Not eligible based on known criteria"
        elif rec.income_requirements == UNKNOWN and rec.age_requirements == UNKNOWN and not reasons:
            status = "Cannot determine – official information incomplete"
        elif missing or not reasons:
            status = "Possibly eligible – more information required"
        else:
            status = "Likely match"

        # Central priority bonus in ranking
        if rec.classification == "Central" and not unmet:
            score += 0.5

        elig_summary = rec.raw_sections.get("Eligibility", rec.target_beneficiaries)
        return SchemeMatchResult(
            scheme_id=rec.scheme_id,
            scheme_name=rec.scheme_name,
            classification=rec.classification,
            state_name=rec.state_name,
            ministry=rec.ministry_or_department,
            scheme_category=rec.scheme_category,
            status=status,
            relevance_score=round(score, 2),
            main_benefit=rec.financial_benefits,
            eligibility_summary=elig_summary,
            why_it_matches=reasons,
            unmet_conditions=unmet,
            missing_information=missing,
            required_documents=rec.required_documents,
            application_process=rec.application_procedure,
            official_application_url=rec.application_url,
            supporting_official_source=rec.official_source_url,
            last_verified_date=rec.last_verified_date,
        )

    def discover(
        self, profile: UserProfile, include_ineligible: bool = False
    ) -> Dict[str, List[SchemeMatchResult]]:
        all_recs = self.kb.list_schemes()
        central_matches: List[SchemeMatchResult] = []
        state_matches: List[SchemeMatchResult] = []

        for rec in all_recs:
            res = self.evaluate_scheme(rec, profile)
            if not include_ineligible and res.status == "Not eligible based on known criteria":
                continue
            if rec.classification == "Central":
                central_matches.append(res)
            else:
                state_matches.append(res)

        status_rank = {
            "Likely match": 0,
            "Possibly eligible – more information required": 1,
            "Cannot determine – official information incomplete": 2,
            "Not eligible based on known criteria": 3,
        }
        central_matches.sort(key=lambda x: (status_rank[x.status], -x.relevance_score, x.scheme_name))
        state_matches.sort(key=lambda x: (status_rank[x.status], -x.relevance_score, x.scheme_name))

        return {
            "central_schemes": central_matches,
            "state_schemes": state_matches,
        }
