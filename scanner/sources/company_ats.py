"""Direct company career-page ATS collectors (Greenhouse & Ashby public APIs).

Queries verified public job boards of global security, telecom, networking,
Linux/DevTools, gaming, and remote-first product companies directly.
"""
from __future__ import annotations

import html
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from ..models import BUCKET_REMOTE, BUCKET_VN, Job, strip_html
from .common import Http, from_iso
from .remote import QA_HINTS

log = logging.getLogger("scanner.company_ats")

DEFAULT_GREENHOUSE_BOARDS = [
    "opswat", "cloudflare", "gitlab", "canonical", "datadog", "elastic",
    "twilio", "vonage", "bandwidth", "fastly", "tailscale", "zscaler",
    "okta", "bitwarden", "proton", "mongodb", "cockroachlabs", "saucelabs",
    "stripe", "vercel", "netlify", "wise", "adyen", "coinbase",
    "figma", "airtable", "discord", "roblox", "epicgames", "riotgames",
    "grafanalabs", "mozilla", "sourcegraph91",
]

DEFAULT_ASHBY_BOARDS = [
    "supabase", "linear", "zapier", "posthog", "sentry", "vanta",
    "replit", "elevenlabs", "perplexity", "notion", "snyk",
]

DISPLAY_NAMES = {
    "opswat": "OPSWAT",
    "cloudflare": "Cloudflare",
    "gitlab": "GitLab",
    "canonical": "Canonical",
    "datadog": "Datadog",
    "elastic": "Elastic",
    "twilio": "Twilio",
    "vonage": "Vonage",
    "bandwidth": "Bandwidth",
    "fastly": "Fastly",
    "tailscale": "Tailscale",
    "zscaler": "Zscaler",
    "okta": "Okta",
    "bitwarden": "Bitwarden",
    "proton": "Proton",
    "mongodb": "MongoDB",
    "cockroachlabs": "Cockroach Labs",
    "saucelabs": "Sauce Labs",
    "stripe": "Stripe",
    "vercel": "Vercel",
    "netlify": "Netlify",
    "wise": "Wise",
    "adyen": "Adyen",
    "coinbase": "Coinbase",
    "figma": "Figma",
    "airtable": "Airtable",
    "discord": "Discord",
    "roblox": "Roblox",
    "epicgames": "Epic Games",
    "riotgames": "Riot Games",
    "supabase": "Supabase",
    "linear": "Linear",
    "zapier": "Zapier",
    "posthog": "PostHog",
    "sentry": "Sentry",
    "vanta": "Vanta",
    "replit": "Replit",
    "elevenlabs": "ElevenLabs",
    "perplexity": "Perplexity AI",
    "notion": "Notion",
    "snyk": "Snyk",
    "grafanalabs": "Grafana Labs",
    "mozilla": "Mozilla",
    "sourcegraph91": "Sourcegraph",
}

VN_LOC_RE = re.compile(r"\b(vietnam|viet nam|ho chi minh|hcm|saigon)\b", re.I)
OPEN_REMOTE_RE = re.compile(
    r"\b(anywhere|worldwide|global|apac|asia|southeast asia|vietnam|viet nam)\b", re.I
)
LOCKOUT_REGION_RE = re.compile(
    r"\b(u\.?s\.?a?\.?|united states|amer|americas|north america|canada|latam|latin america|emea|europe|eu|uk|united kingdom|germany|france|spain|poland|netherlands|ireland|brazil|mexico|argentina|colombia|australia|new zealand|india|japan|korea|singapore|dubai|uae|israel|africa|china|hong kong|taiwan|ksa|saudi arabia|mea|sweden|stockholm|romania|bucharest|cluj|belgrade|london|dublin|california|san francisco|palo alto|foster city|new york|austin|seattle|boston|brisbane|canberra|sydney|melbourne|beijing|shanghai|taipei|ca)\b",
    re.I,
)
TITLE_OR_LOC_LOCKOUT_RE = re.compile(
    r"based in (brisbane|new zealand|canberra|sydney|melbourne|london|dublin|usa|us|canada)|-\s*(sweden|brazil|shanghai|south china|latam|mea|canada)\b|\b(mea|ksa)\b",
    re.I,
)


def _title_relevant(title: str) -> bool:
    t = (title or "").lower()
    return any(h in t for h in QA_HINTS) or "pre-sales" in t or "presales" in t


def _classify_location(loc: str, title: str = "", is_remote: bool = False) -> tuple[str, str] | None:
    """Return (bucket, work_mode) if eligible for Vietnam or open remote, else None."""
    loc_str = (loc or "").strip()
    loc_low = loc_str.lower()

    if VN_LOC_RE.search(loc_low):
        wm = "remote" if ("remote" in loc_low or is_remote) else "onsite/hybrid"
        return BUCKET_VN, wm

    if TITLE_OR_LOC_LOCKOUT_RE.search(f"{title} {loc_str}"):
        return None

    remote_signal = is_remote or any(
        w in loc_low for w in ("remote", "anywhere", "worldwide", "global", "apac", "asia", "distributed")
    )
    if not remote_signal:
        return None

    # Avoid false positives like "Remote, AMER", "Remote, EMEA", or Ashby US cities with isRemote=True
    if LOCKOUT_REGION_RE.search(loc_low) and not OPEN_REMOTE_RE.search(loc_low):
        return None

    if is_remote and loc_low and loc_low != "remote" and not OPEN_REMOTE_RE.search(loc_low):
        return None

    return BUCKET_REMOTE, "remote"


def _fetch_greenhouse_board(slug: str, user_agent: str) -> list[Job]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    try:
        r = requests.get(url, headers={"User-Agent": user_agent}, timeout=10)
        if r.status_code != 200:
            return []
        data = r.json()
    except Exception as e:
        log.debug("Greenhouse %s failed: %s", slug, e)
        return []

    out: list[Job] = []
    fallback_comp = DISPLAY_NAMES.get(slug, slug.title())
    for item in data.get("jobs", []):
        title = (item.get("title") or "").strip()
        if not _title_relevant(title):
            continue
        loc = ((item.get("location") or {}).get("name") or "").strip()
        classified = _classify_location(loc, title=title, is_remote=False)
        if not classified:
            continue
        bucket, work_mode = classified
        comp = (item.get("company_name") or fallback_comp).strip()
        raw_content = html.unescape(item.get("content") or "")
        desc = f"[Direct Career Page · {comp}] {strip_html(raw_content)}".strip()
        out.append(Job(
            title=title,
            company=comp,
            url=item.get("absolute_url") or "",
            source="greenhouse",
            bucket=bucket,
            location=loc or "Remote",
            work_mode=work_mode,
            posted_at=from_iso(item.get("updated_at") or item.get("first_published")),
            description=desc,
            geo_restriction="",
        ))
    return out


def _fetch_ashby_board(slug: str, user_agent: str) -> list[Job]:
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
    try:
        r = requests.get(url, headers={"User-Agent": user_agent}, timeout=10)
        if r.status_code != 200:
            return []
        data = r.json()
    except Exception as e:
        log.debug("Ashby %s failed: %s", slug, e)
        return []

    out: list[Job] = []
    comp = DISPLAY_NAMES.get(slug, slug.title())
    for item in data.get("jobs", []):
        title = (item.get("title") or "").strip()
        if not _title_relevant(title):
            continue
        loc_parts = []
        if item.get("location"):
            loc_parts.append(str(item["location"]).strip())
        for sl in item.get("secondaryLocations") or []:
            if isinstance(sl, str) and sl.strip():
                loc_parts.append(sl.strip())
            elif isinstance(sl, dict) and sl.get("location"):
                loc_parts.append(str(sl["location"]).strip())
        loc = ", ".join(dict.fromkeys(loc_parts))
        is_remote = bool(item.get("isRemote"))
        classified = _classify_location(loc, title=title, is_remote=is_remote)
        if not classified:
            continue
        bucket, work_mode = classified
        raw_desc = item.get("descriptionPlain") or strip_html(item.get("descriptionHtml") or "")
        desc = f"[Direct Career Page · {comp}] {raw_desc}".strip()
        out.append(Job(
            title=title,
            company=comp,
            url=item.get("jobUrl") or item.get("applyUrl") or "",
            source="ashby",
            bucket=bucket,
            location=loc or "Remote",
            work_mode=work_mode,
            posted_at=from_iso(item.get("publishedAt")),
            description=desc,
            geo_restriction="",
        ))
    return out


def company_ats_source(cfg: dict, http: Http) -> list[Job]:
    """Fetch open roles directly from Greenhouse & Ashby company career boards."""
    gh_boards = cfg.get("greenhouse", DEFAULT_GREENHOUSE_BOARDS)
    ash_boards = cfg.get("ashby", DEFAULT_ASHBY_BOARDS)
    ua = http.s.headers.get("User-Agent", "Mozilla/5.0")

    jobs: list[Job] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(_fetch_greenhouse_board, slug, ua) for slug in gh_boards]
        futs += [pool.submit(_fetch_ashby_board, slug, ua) for slug in ash_boards]
        for fut in as_completed(futs):
            try:
                jobs.extend(fut.result())
            except Exception as e:
                log.debug("ATS board future error: %s", e)

    return jobs
