"""Hard filters: title relevance, seniority, age, location, and years of experience."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from .company_intel import GAMBLING_RE
from .models import BUCKET_FREELANCE, BUCKET_REMOTE, BUCKET_VN, Job
from .sources.common import geo_restriction

QUICK_GIG_TITLE_RE = re.compile(
    r"\b(qa|qc|quality|test|tester|testers|testing|sdet|selenium|playwright|cypress|appium|python|automation|automated|scrape|scraper|scrapers|scraping|crawler|bug|bugs|script|scripts|excel|vba|annotation|evaluator|ai\s*trainer|lqa|bot)\b",
    re.I,
)
US_CITIZEN_RE = re.compile(
    r"\b(american citizens?\s*only|u\.?s\.?\s*citizens?\s*only|us\s*only|usa\s*only|united states only)\b",
    re.I,
)
NON_IT_QA_RE = re.compile(
    r"(mảng cơ khí|cơ khí|may mặc|ba ?lô|túi xách|bao bì|vi sinh|kim loại nặng|puckering|golf ball|civil engineering|garment|textile|formwork|rebar|bản vẽ kỹ thuật|check sheet kiểm tra)",
    re.I,
)
IT_CONTEXT_RE = re.compile(
    r"\b(software|phần mềm|web|mobile|app|api|sql|python|selenium|playwright|cypress|jira|postman|linux|network|firmware|iot|sdn|cloud|automation|sdet|game)\b",
    re.I,
)

OTHER_VN_CITIES = (
    "hà nội", "ha noi", "hanoi", "đà nẵng", "da nang", "danang", "hải phòng", "hai phong",
    "cần thơ", "can tho", "bắc ninh", "bac ninh", "huế", "hue city", "nha trang", "quy nhơn",
    "bình dương", "binh duong", "đồng nai", "dong nai", "vũng tàu", "vung tau",
)
HCM_WORDS = ("hồ chí minh", "ho chi minh", "hcm", "sài gòn", "saigon", "sai gon", "tp.hcm", "tphcm")

YEARS_RE = re.compile(
    r"(\d{1,2})\s*(?:\+|plus)?\s*(?:[-–~]|to)?\s*(\d{1,2})?\s*\+?\s*(?:years?|yrs?|năm)", re.I
)


def term_regex(term: str) -> re.Pattern:
    """Accurately match tokens with boundary handling (e.g. 'sr', 'sr.', 'qa')."""
    clean = term.lower().strip()
    if clean in ("sr", "sr."):
        return re.compile(r"\b(sr|sr\.)\b", re.I)
    t = re.escape(clean)
    if len(clean) <= 4:
        return re.compile(rf"(?<![\w]){t}(?![\w])", re.I)
    return re.compile(rf"(?<![\w]){t}", re.I)


class Filters:
    def __init__(self, profile: dict):
        self.must = [term_regex(t) for t in profile.get("title_must_match_any", [])]
        self.exclude = [term_regex(t) for t in profile.get("exclude_title_keywords", [])]
        self.max_age = timedelta(days=profile.get("max_job_age_days", 3))
        self.max_years = profile.get("max_years_experience", 4)
        self.hcm_aliases = tuple(a.lower() for a in profile.get("locations", {}).get("vietnam", [])) + HCM_WORDS
        self.blacklist_companies = [c.lower().strip() for c in profile.get("blacklist_companies", []) if c and c.strip()]

    def _extract_min_years(self, text: str) -> int | None:
        found = []
        for m in YEARS_RE.finditer(text):
            n = int(m.group(1))
            if 0 < n <= 15:
                found.append(n)
        return min(found) if found else None

    def reason_to_drop(self, job: Job, now: datetime) -> str | None:
        title = job.title or ""
        if not title.strip() or not job.url:
            return "missing title/url"

        # Check blacklisted companies
        comp_lower = (job.company or "").lower().strip()
        if self.blacklist_companies and any(b in comp_lower for b in self.blacklist_companies):
            return "blacklisted company"

        # Must be QA / Testing (or matching quick-gig automation/Python/testing title for Freelance gigs)
        if job.bucket == BUCKET_FREELANCE:
            if not QUICK_GIG_TITLE_RE.search(title):
                return "freelance gig unrelated"
            if US_CITIZEN_RE.search(f"{title} \n {job.location or ''} \n {(job.description or '')[:500]}"):
                return "foreign citizen/geo restriction"
        elif self.must and not any(p.search(title) for p in self.must):
            return "title not QA"

        # Title exclusion (Senior, Lead, Expert, Manager, etc.)
        hit = next((p.pattern for p in self.exclude if p.search(title)), None)
        if hit:
            return "seniority/intern"

        # Check explicit years of experience in title & description (Hard drop >= 5 years)
        full_text = f"{title} \n {job.description or ''}"
        if NON_IT_QA_RE.search(full_text) and not IT_CONTEXT_RE.search(full_text):
            return "non-IT QA (manufacturing/garment/civil)"
        min_y = self._extract_min_years(full_text)
        if min_y is not None and min_y > self.max_years:
            return f"excessive YOE ({min_y}+ yrs required)"

        # Hard drop: Gambling / iGaming / Casino / Game bài cờ bạc
        if GAMBLING_RE.search(full_text):
            return "gambling/igaming detected"

        # Check posted date recency (direct ATS boards only list active open requisitions -> allow 180d)
        age_limit = timedelta(days=180) if job.source in ("greenhouse", "ashby") else self.max_age
        if job.posted_at and now - job.posted_at > age_limit:
            return "too old"

        # Location check for Vietnam bucket
        if job.bucket == BUCKET_VN and not self._hcm_ok(job.location):
            return "not HCMC"

        # Check geo-restriction for remote bucket (drop jobs restricted to a foreign country)
        if job.bucket == BUCKET_REMOTE:
            geo = getattr(job, "geo_restriction", "") or geo_restriction(job.location)
            if geo:
                return f"foreign location restriction ({geo})"

        return None

    def _hcm_ok(self, location: str) -> bool:
        loc = (location or "").lower()
        if not loc or any(a in loc for a in self.hcm_aliases) or "remote" in loc:
            return True
        return not any(c in loc for c in OTHER_VN_CITIES)

    def apply(self, jobs: list[Job], now: datetime | None = None) -> tuple[list[Job], dict[str, int]]:
        now = now or datetime.now()
        kept, dropped = [], {}
        for j in jobs:
            r = self.reason_to_drop(j, now)
            if r:
                dropped[r] = dropped.get(r, 0) + 1
            else:
                kept.append(j)
        return kept, dropped
