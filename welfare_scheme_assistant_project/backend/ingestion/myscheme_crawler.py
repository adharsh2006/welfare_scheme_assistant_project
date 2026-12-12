import json
import logging
import re
import time
import urllib.robotparser
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional
import requests
from bs4 import BeautifulSoup

from backend.ingestion.document_parser import (
    clean_text,
    compute_content_hash,
    extract_structured_rules,
    html_to_text,
)
from backend.ingestion.schema import UNKNOWN, SchemeRecord

logger = logging.getLogger(__name__)

# Starter curated list; use discover_all_slugs_from_sitemap() for full universal ingestion.
OFFICIAL_MYSCHEME_SLUGS: List[str] = [
    "pm-kisan",
    "pmkmdy",
    "kcc",
    "csss-cus",
    "pmmvy",
    "pmmy",
    "pm-svanidhi",
    "pmv",
    "pmay-u",
    "pmay-g",
    "apy",
    "pmsby",
    "pmuy2",
    "srms",
]


def parse_sitemap_scheme_slugs(xml_text: str) -> List[str]:
    """Extract all unique /schemes/<slug> identifiers from myscheme.gov.in sitemap XML."""
    slugs: List[str] = []
    seen = set()
    try:
        root = ET.fromstring(xml_text)
        for elem in root.iter():
            if elem.tag.endswith("loc") and elem.text:
                url = elem.text.strip()
                m = re.search(r"/schemes/([A-Za-z0-9_-]+)/?$", url)
                if m:
                    slug = m.group(1)
                    if slug not in seen:
                        seen.add(slug)
                        slugs.append(slug)
    except ET.ParseError:
        for m in re.finditer(r"https?://[^<\s]+/schemes/([A-Za-z0-9_-]+)", xml_text):
            slug = m.group(1)
            if slug not in seen:
                seen.add(slug)
                slugs.append(slug)
    return slugs


class MySchemeCrawler:
    def __init__(
        self,
        user_agent: str,
        timeout: int = 15,
        rate_limit_delay: float = 0.5,
        respect_robots: bool = True,
    ):
        self.user_agent = user_agent
        self.timeout = timeout
        self.rate_limit_delay = rate_limit_delay
        self.respect_robots = respect_robots
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": self.user_agent})
        self._rp: Optional[urllib.robotparser.RobotFileParser] = None

    def _can_fetch(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        if self._rp is None:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.session.get(
                    "https://www.myscheme.gov.in/robots.txt", timeout=self.timeout
                )
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                else:
                    return True
            except Exception:
                return True
            self._rp = rp
        return self._rp.can_fetch("*", url)

    def discover_all_slugs_from_sitemap(
        self, sitemap_url: str = "https://www.myscheme.gov.in/sitemap.xml"
    ) -> List[str]:
        """Fetch sitemap.xml (and any nested sitemaps) to discover all official scheme slugs."""
        resp = self.session.get(sitemap_url, timeout=self.timeout)
        resp.raise_for_status()
        slugs = parse_sitemap_scheme_slugs(resp.text)
        if slugs:
            return slugs

        # Handle sitemapindex pointing to child sitemaps
        all_slugs: List[str] = []
        seen = set()
        for m in re.finditer(r"<loc>\s*(https?://[^<\s]+\.xml)\s*</loc>", resp.text):
            child_url = m.group(1)
            try:
                child_resp = self.session.get(child_url, timeout=self.timeout)
                if child_resp.status_code == 200:
                    for s in parse_sitemap_scheme_slugs(child_resp.text):
                        if s not in seen:
                            seen.add(s)
                            all_slugs.append(s)
                time.sleep(self.rate_limit_delay)
            except Exception as e:
                logger.warning("Failed child sitemap %s: %s", child_url, e)
        return all_slugs

    def fetch_scheme_by_slug(self, slug: str) -> Optional[SchemeRecord]:
        url = f"https://www.myscheme.gov.in/schemes/{slug}"
        if not self._can_fetch(url):
            logger.warning("Blocked by robots.txt: %s", url)
            return None

        try:
            resp = self.session.get(url, timeout=self.timeout)
            if resp.status_code != 200:
                logger.info("HTTP %s for %s", resp.status_code, url)
                return None
            return self.parse_myscheme_html(resp.text, url, slug)
        except Exception as e:
            logger.warning("Failed fetching %s: %s", url, e)
            return None

    def parse_myscheme_html(
        self, html: str, source_url: str, slug: str
    ) -> Optional[SchemeRecord]:
        soup = BeautifulSoup(html, "html.parser")
        nd = soup.find("script", id="__NEXT_DATA__")
        if not nd or not nd.string:
            return None

        try:
            data = json.loads(nd.string)
        except json.JSONDecodeError:
            return None

        props = data.get("props", {}).get("pageProps", {})
        scheme_data = props.get("schemeData") or {}
        if not isinstance(scheme_data, dict):
            return None

        en = scheme_data.get("en") or {}
        if not isinstance(en, dict) or not en.get("basicDetails"):
            return None

        basic = en.get("basicDetails", {})
        content = en.get("schemeContent", {})
        eligibility_sec = en.get("eligibilityCriteria", {})
        app_process = en.get("applicationProcess", [])
        docs_req = en.get("documentsRequired", {})

        scheme_name = clean_text(str(basic.get("schemeName") or slug))
        short_name = basic.get("schemeShortTitle")
        level_raw = str(
            basic.get("level", {}).get("label", "")
            if isinstance(basic.get("level"), dict)
            else basic.get("level", "")
        )
        is_state = "state" in level_raw.lower()
        classification = "State" if is_state else "Central"

        state_obj = basic.get("state")
        state_name = None
        if isinstance(state_obj, dict):
            state_name = state_obj.get("label") or state_obj.get("value")
        elif isinstance(state_obj, str) and state_obj.strip():
            state_name = state_obj.strip()
        if classification == "State" and not state_name:
            state_name = (
                "Tamil Nadu" if "tn" in slug or "tamil" in scheme_name.lower() else UNKNOWN
            )

        ministry_obj = basic.get("nodalMinistryName") or basic.get("nodalDepartmentName")
        if isinstance(ministry_obj, dict):
            ministry = ministry_obj.get("label") or UNKNOWN
        elif isinstance(ministry_obj, str) and ministry_obj.strip():
            ministry = ministry_obj.strip()
        else:
            ministry = UNKNOWN

        categories = basic.get("schemeCategory", [])
        if isinstance(categories, list) and categories:
            cat_labels = [
                c.get("label", str(c)) if isinstance(c, dict) else str(c)
                for c in categories
            ]
            scheme_category = ", ".join(cat_labels)
        else:
            scheme_category = UNKNOWN

        brief_desc = clean_text(str(content.get("briefDescription") or ""))
        detailed_desc = html_to_text(content.get("detailedDescription"))
        benefits_text = html_to_text(content.get("benefits"))
        eligibility_text = html_to_text(eligibility_sec.get("eligibilityDescription"))
        exclusions_text = html_to_text(content.get("exclusions"))

        app_steps: List[str] = []
        if isinstance(app_process, list):
            for proc in app_process:
                if isinstance(proc, dict):
                    mode = proc.get("mode", "")
                    proc_txt = html_to_text(proc.get("process"))
                    if proc_txt:
                        app_steps.append(f"[{mode}] {proc_txt}" if mode else proc_txt)
        app_proc_text = "\n".join(app_steps) if app_steps else UNKNOWN

        req_docs: List[str] = []
        if isinstance(docs_req, dict):
            doc_txt = html_to_text(docs_req.get("documents_required"))
            if doc_txt:
                req_docs = [
                    line.strip("-• \t") for line in doc_txt.splitlines() if line.strip()
                ]
        elif isinstance(docs_req, list):
            for d in docs_req:
                txt = html_to_text(d)
                if txt:
                    req_docs.append(txt)

        refs = content.get("references", [])
        app_url = UNKNOWN
        if isinstance(refs, list):
            for ref in refs:
                if isinstance(ref, dict) and ref.get("url"):
                    app_url = str(ref["url"])
                    break

        tags = basic.get("tags", [])
        target_benef = (
            ", ".join(str(t) for t in tags) if isinstance(tags, list) and tags else UNKNOWN
        )

        raw_sections: Dict[str, str] = {}
        if brief_desc:
            raw_sections["Overview"] = brief_desc
        if detailed_desc:
            raw_sections["Detailed Description"] = detailed_desc
        if eligibility_text:
            raw_sections["Eligibility"] = eligibility_text
        if benefits_text:
            raw_sections["Financial Benefits"] = benefits_text
        if exclusions_text:
            raw_sections["Exclusions and Exceptions"] = exclusions_text
        if req_docs:
            raw_sections["Required Documents"] = "\n".join(f"- {d}" for d in req_docs)
        if app_proc_text != UNKNOWN:
            raw_sections["Application Procedure"] = app_proc_text

        rules = extract_structured_rules(eligibility_text=eligibility_text)
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        c_hash = compute_content_hash(json.dumps(raw_sections, sort_keys=True))

        return SchemeRecord(
            scheme_id=f"myscheme-{slug}",
            scheme_name=scheme_name,
            scheme_short_name=short_name,
            scheme_category=scheme_category,
            classification=classification,
            state_name=state_name,
            ministry_or_department=ministry,
            target_beneficiaries=target_benef,
            financial_benefits=benefits_text or UNKNOWN,
            required_documents=req_docs,
            application_procedure=app_proc_text,
            application_url=app_url,
            official_source_url=source_url,
            last_verified_date=today,
            content_hash=c_hash,
            is_verified_official=True,
            is_demo_record=False,
            raw_sections=raw_sections,
            structured_rules=rules,
        )

    def crawl_curated(
        self,
        slugs: Optional[List[str]] = None,
        batch_size: int = 50,
        on_batch: Optional[Callable[[List[SchemeRecord]], None]] = None,
    ) -> Dict[str, Any]:
        slugs = slugs or OFFICIAL_MYSCHEME_SLUGS
        records: List[SchemeRecord] = []
        batch: List[SchemeRecord] = []
        failed: List[Dict[str, str]] = []

        for slug in slugs:
            rec = self.fetch_scheme_by_slug(slug)
            if rec is not None:
                records.append(rec)
                batch.append(rec)
                if on_batch and len(batch) >= batch_size:
                    on_batch(batch)
                    batch = []
            else:
                failed.append(
                    {"slug": slug, "url": f"https://www.myscheme.gov.in/schemes/{slug}"}
                )
            time.sleep(self.rate_limit_delay)

        if on_batch and batch:
            on_batch(batch)

        return {"records": records, "failed": failed}
