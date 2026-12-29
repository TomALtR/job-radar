"""Facebook Public Groups & Search Index Collector for QA/QC/Tester Jobs.

Scrapes public recruitment posts from Facebook tech communities via search indexing
and direct SSR permalink extraction with zero account requirement and zero ban risk.
"""
from __future__ import annotations

import logging
import re
import urllib.parse
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

try:
    from curl_cffi import requests as curl_requests
except ImportError:
    import requests as curl_requests  # type: ignore

from ..models import BUCKET_REMOTE, BUCKET_VN, Job, strip_html
from .common import Http

log = logging.getLogger("scanner.facebook")

DEFAULT_QUERIES = [
    'site:facebook.com ("tuyển QA" OR "tuyển Tester" OR "tuyển QC" OR "tuyển dụng QA" OR "tuyển dụng Tester") ("HCM" OR "Hồ Chí Minh" OR "Remote")',
    'site:facebook.com/groups ("tuyển dụng" OR "hiring") ("QA Automation" OR "Tester" OR "SDET") ("HCM" OR "Remote")',
    'site:facebook.com ("Automation Tester" OR "QA Engineer" OR "QC Tester") ("tuyển dụng" OR "hiring") ("TP.HCM" OR "HCM" OR "Remote")',
]

TARGET_PUBLIC_GROUPS = [
    "https://www.facebook.com/groups/congdongtestervietnam/",
    "https://www.facebook.com/groups/tester.jobs/",
    "https://www.facebook.com/groups/353150583011085/",
    "https://www.facebook.com/groups/testingtester/",
    "https://www.facebook.com/groups/testerclub/",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}


def _clean_text(s: str) -> str:
    if not s:
        return ""
    return re.sub(r"\s+", " ", s).strip()


def _clean_markdown(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r"[\#\*\_\`\~]+", " ", s)
    s = re.sub(r"^[\|\:\-\s]+|[\|\:\-\s]+$", "", s)
    return _clean_text(s)


def _parse_fb_post_content(text: str, permalink: str, raw_title: str = "") -> dict[str, str]:
    """Extracts job attributes (title, company, salary, location, work_mode) from FB text."""
    lines = [l.strip() for l in text.strip().split("\n") if l.strip()]

    title = ""
    company = ""

    # 1. Parse Title & Company from headline structures
    for line in lines[:5]:
        clean_l = re.sub(r"[🚀📢🔹✨🎯💼🔥✅📌]+", "", line).strip()
        clean_l = _clean_markdown(clean_l)
        m = re.search(r"(.*?)(?:tuyển dụng|hiring|cần tuyển|tuyển)(.*)", clean_l, re.I)
        if m:
            before = m.group(1).strip()
            after = m.group(2).strip()

            # Company before keyword
            before = re.sub(r"^[\[\(].*?[\]\)]\s*", "", before).strip()
            before = re.sub(
                r"(?i)^(công ty công nghệ|công ty tnhh|công ty cổ phần|công ty cp|công ty|cty)\s*",
                "",
                before,
            ).strip()
            if before and len(before) > 1 and not re.search(r"(?i)(gấp|hcm|hn|hà nội|đà nẵng|onsite|remote)", before):
                company = _clean_markdown(before)

            # Title after keyword
            after = re.sub(r"^[\|\:\-\s]+", "", after).strip()
            after = re.sub(r"^[\[\(].*?[\]\)]\s*", "", after).strip()
            if after and len(after) > 2:
                title_candidate = re.split(r"[\|\;\–\-]|\s{2,}", after)[0].strip()
                if any(k in title_candidate.lower() for k in ["qa", "qc", "tester", "sdet", "kiểm thử", "engineer"]):
                    title = _clean_markdown(title_candidate)
                elif not title:
                    title = _clean_markdown(title_candidate)

    # Fallback title from raw_title or earlier lines
    if not title:
        for line in lines[:5]:
            if any(k in line.lower() for k in ["qa", "qc", "tester", "sdet", "kiểm thử"]):
                title = _clean_markdown(re.sub(r"[🚀📢🔹✨🎯💼🔥\[\]\(\)]+", "", line))
                break

    if not title and raw_title:
        # e.g., "TUYỂN TESTER SENIOR ONSITE TẠI HCM"
        clean_raw = re.sub(r"(?i)(?:facebook|tester|qa/qc|it jobs vietnam|groups|\-|\#|\|)", " ", raw_title)
        title = _clean_markdown(clean_raw)

    title = _clean_markdown(title) or "QA / QC Engineer"

    # Clean company of timestamps, prefixes, and noise
    if company:
        company = re.sub(r"(?i)\b(?:\d+\s*(?:hours?|days?|weeks?|mins?|giờ|ngày)\s*ago|\d+\s*(?:giờ|ngày)\s*trước)\s*[\·\-\:]*", " ", company)
        company = re.sub(r"(?i)\b(?:posts? from other groups?|we're|chúng tôi|bạn|nhóm|group)\b", " ", company)
        company = _clean_markdown(company)

    # Fallback company
    if not company or len(company) < 2 or company.lower() in ["nhóm này để", "tester việt nam", "we're"]:
        comp_match = re.search(r"(?i)(?:công ty|company|cty|doanh nghiệp)\s+([A-Z0-9\.\s\&]{2,30})", text)
        if comp_match:
            company = _clean_markdown(comp_match.group(1))
    if not company or len(company) < 2 or company.lower() in ["nhóm này để", "tester việt nam", "we're"]:
        # Try checking for capitalized tech brands
        brand_match = re.search(r"\b([A-Z][A-Za-z0-9]{2,20}(?:\s+[A-Z][A-Za-z0-9]{2,20})?)\s+(?:tuyển dụng|hiring|cần tuyển)", text, re.I)
        if brand_match:
            company = _clean_markdown(brand_match.group(1))
        else:
            company = "Doanh nghiệp trên Facebook"

    # Location & Work Mode
    location = "TP.HCM"
    work_mode = "onsite"
    text_lower = text.lower()

    if any(k in text_lower for k in ["remote", "làm tại nhà", "work from home", "wfh", "100% remote"]):
        location = "Remote"
        work_mode = "remote"
    elif any(k in text_lower for k in ["hybrid", "linh hoạt"]):
        location = "TP.HCM"
        work_mode = "hybrid"
    elif any(k in text_lower for k in ["hà nội", "hn"]):
        location = "Hà Nội"
    elif any(k in text_lower for k in ["đà nẵng", "dn"]):
        location = "Đà Nẵng"
    else:
        location = "TP.HCM"

    # Salary
    salary = "Thỏa thuận"
    sal_match = re.search(
        r"(?i)(?:lương|thu nhập|salary|mức lương|up to|upto|offer|từ)\s*[\:\-\*~]*\s*([0-9\.\,\-\s~]+(?:\s*triệu|\s*tr|\s*m|\s*k|\s*vnd|\s*usd)?(?:\s*gross|\s*net)?)",
        text,
    )
    if sal_match:
        val = _clean_markdown(sal_match.group(0))
        if any(char.isdigit() for char in val):
            salary = val

    return {
        "title": title[:80],
        "company": company[:50],
        "location": location,
        "work_mode": work_mode,
        "salary": salary,
        "description": text.strip(),
    }


def _fetch_permalink_og(url: str) -> tuple[str, str]:
    """Fetches Facebook permalink to extract og:title and og:description without login."""
    try:
        r = curl_requests.get(url, headers=HEADERS, impersonate="chrome120", timeout=10)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            og_title = soup.find("meta", property="og:title")
            og_desc = soup.find("meta", property="og:description")
            title = og_title.get("content", "") if og_title else ""
            desc = og_desc.get("content", "") if og_desc else ""
            return _clean_text(title), desc.strip()
    except Exception as e:
        log.debug("Failed to fetch FB permalink %s: %e", url, e)
    return "", ""


def _search_index(queries: list[str]) -> list[dict[str, str]]:
    """Discovers Facebook recruitment permalinks via public search index."""
    found: list[dict[str, str]] = []
    seen: set[str] = set()

    for q in queries:
        url = f"https://search.yahoo.com/search?p={urllib.parse.quote(q)}"
        try:
            r = curl_requests.get(url, headers=HEADERS, impersonate="chrome120", timeout=12)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            for item in soup.find_all("div", class_="algo"):
                a = item.find("a")
                snippet_el = item.find("div", class_="compText")
                if not a:
                    continue
                raw_href = a.get("href", "")
                m = re.search(r"/RU=([^/&]+)", raw_href)
                target_url = urllib.parse.unquote(m.group(1)) if m else raw_href
                if "facebook.com" not in target_url:
                    continue
                # Clean URL tracking
                clean_url = target_url.split("?")[0].rstrip("/")
                if clean_url in seen:
                    continue
                seen.add(clean_url)

                title_text = a.get_text(strip=True)
                snip_text = snippet_el.get_text(strip=True) if snippet_el else ""
                found.append({
                    "url": clean_url,
                    "title_raw": title_text,
                    "snippet": snip_text,
                })
        except Exception as e:
            log.warning("Search query error [%s]: %s", q[:40], e)

    return found


def _scrape_public_groups(groups: list[str]) -> list[dict[str, str]]:
    """Extracts raw recruitment posts from public groups' initial SSR stream."""
    extracted: list[dict[str, str]] = []
    seen: set[str] = set()

    for g_url in groups:
        try:
            r = curl_requests.get(g_url, headers=HEADERS, impersonate="chrome120", timeout=12)
            if r.status_code != 200:
                continue
            scripts = re.findall(r'<script type="application/json"[^>]*>(.*?)</script>', r.text, re.DOTALL)
            for sc in scripts:
                if any(k in sc.lower() for k in ["tester", "qa", "qc", "automation", "kiểm thử", "tuyển"]):
                    matches = re.findall(r'"text":\s*"([^"]{50,})"', sc)
                    for m in matches:
                        if any(k in m.lower() for k in ["tuyển", "hiring", "lương", "salary", "cv", "kinh nghiệm"]):
                            try:
                                dec = m.encode("utf-8").decode("unicode_escape", errors="ignore")
                                dec = dec.replace(r"\/", "/")
                                if dec not in seen:
                                    seen.add(dec)
                                    extracted.append({
                                        "url": g_url,
                                        "title_raw": "",
                                        "snippet": dec,
                                    })
                            except Exception:
                                pass
        except Exception as e:
            log.debug("Error scraping public group %s: %s", g_url, e)

    return extracted


def facebook_source(cfg: dict, http: Http) -> list[Job]:
    """Collects QA / QC / Tester recruitment jobs from Facebook communities."""
    enabled = cfg.get("enabled", True)
    if not enabled:
        return []

    queries = cfg.get("queries", DEFAULT_QUERIES)
    groups = cfg.get("groups", TARGET_PUBLIC_GROUPS)

    log.info("Starting Facebook recruitment scan (Search Index + Public Groups)...")
    items = _search_index(queries)
    group_posts = _scrape_public_groups(groups)
    all_raw = items + group_posts

    log.info("Found %d candidate Facebook postings. Deep parsing...", len(all_raw))
    jobs: list[Job] = []
    seen_urls: set[str] = set()

    for it in all_raw:
        url = it["url"]
        title_raw = it.get("title_raw", "")
        snip = it.get("snippet", "")

        # If it's a specific post permalink, fetch full og metadata
        full_text = snip
        if "permalink" in url or "/posts/" in url:
            og_t, og_d = _fetch_permalink_og(url)
            if og_d and len(og_d) > len(snip):
                full_text = og_d
            if og_t:
                title_raw = og_t

        if not full_text or len(full_text) < 40:
            continue

        # Skip irrelevant garment/factory QC or spam clips
        low_txt = full_text.lower()
        if any(w in low_txt for w in ["dệt may", "may mặc", "giày da", "quần áo", "phim sex", "cliphot", "xem clip"]):
            continue

        # Skip job seekers / pass CV posts
        if any(w in low_txt for w in [
            "cần tìm job", "tìm việc", "xin việc", "cần tìm việc", "em là fresher cần tìm",
            "tìm công việc", "tìm mentor", "pass việc", "em cần tìm", "mình cần tìm", "mình đang tìm việc"
        ]):
            continue

        # Skip course sales / training center ads
        if any(w in low_txt for w in ["học phí", "khóa đào tạo tester", "khóa học tester", "khóa học automation", "ưu đãi học phí"]):
            continue

        # Must mention testing/QA keywords
        if not any(k in low_txt for k in ["tester", "qa", "qc", "kiểm thử", "sdet", "automation", "manual"]):
            continue

        # If it's a generic group root page, ensure it is an actual hiring announcement
        if "permalink" not in url and "/posts/" not in url:
            if not any(k in low_txt for k in ["tuyển dụng", "tuyển gấp", "cần tuyển", "hiring", "gửi cv", "apply"]):
                continue

        parsed = _parse_fb_post_content(full_text, url, title_raw)
        bucket = BUCKET_REMOTE if parsed["work_mode"] == "remote" else BUCKET_VN

        # Deduplication
        job_key = f"{parsed['company']}::{parsed['title']}"
        if job_key in seen_urls:
            continue
        seen_urls.add(job_key)

        job = Job(
            title=f"[FB] {parsed['title']}",
            company=parsed["company"],
            url=url,
            source="facebook",
            bucket=bucket,
            location=parsed["location"],
            work_mode=parsed["work_mode"],
            salary=parsed["salary"],
            posted_at=datetime.now(),
            description=parsed["description"],
            geo_restriction="",
        )
        jobs.append(job)

    log.info("Collected %d qualified QA jobs from Facebook", len(jobs))
    return jobs
