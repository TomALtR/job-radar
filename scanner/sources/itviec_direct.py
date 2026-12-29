"""Direct ITViec scraper using standard requests + BeautifulSoup.

Works with zero Docker or Playwright dependencies.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timedelta

from bs4 import BeautifulSoup

from ..models import BUCKET_VN, Job, strip_html
from .common import Http

log = logging.getLogger("scanner.itviec")


def _parse_relative_date(text: str) -> datetime | None:
    now = datetime.now()
    t = text.lower()
    if "today" in t or "just now" in t or "hour" in t or "minute" in t:
        return now
    m = re.search(r"(\d+)\s*day", t)
    if m:
        return now - timedelta(days=int(m.group(1)))
    m = re.search(r"(\d+)\s*week", t)
    if m:
        return now - timedelta(days=int(m.group(1)) * 7)
    m = re.search(r"(\d+)\s*month", t)
    if m:
        return now - timedelta(days=int(m.group(1)) * 30)
    return None


def _fetch_itviec_detail(http: Http, url: str) -> tuple[str, str, str]:
    """Fetch full JD sections, work_mode, and skills from an ITviec detail page."""
    try:
        time.sleep(0.25)
        resp = http.get(url, timeout=15, retries=1)
        soup = BeautifulSoup(resp.text, "html.parser")
        parts = [
            el.get_text(" ", strip=True)
            for el in soup.select("div.imy-5.paragraph.text-break")
            if el.get_text(strip=True)
        ]
        skills = [
            el.get_text(strip=True)
            for el in soup.select("a.itag, div.imy-2 a[href*='/it-jobs/']")
            if el.get_text(strip=True)
        ]
        body_text = " ".join(parts)
        low_full = soup.get_text(" ", strip=True)[:2500].lower()
        work_mode = "onsite"
        if "remote" in low_full:
            work_mode = "remote"
        elif "hybrid" in low_full:
            work_mode = "hybrid"
        if skills:
            body_text = f"{body_text} Skills: {', '.join(dict.fromkeys(skills))}".strip()
        return strip_html(body_text), work_mode, ""
    except Exception as e:
        log.debug("ITviec detail fetch failed for %s: %s", url, e)
        return "", "onsite", ""


def scrape_itviec_direct(cfg: dict, http: Http) -> list[Job]:
    """Scrape ITViec for HCMC QA / Test jobs directly via server-rendered search."""
    keywords = cfg.get("keywords", ["QA Automation", "Tester", "QC"])
    jobs: list[Job] = []
    seen_urls: set[str] = set()

    for kw in keywords:
        kw_slug = kw.strip().lower().replace(" ", "-")
        url = f"https://itviec.com/it-jobs/{kw_slug}/ho-chi-minh-hcm"
        try:
            resp = http.get(url, timeout=20)
            soup = BeautifulSoup(resp.text, "html.parser")
            cards = soup.select("div.job-card")

            for card in cards:
                title_el = card.select_one("h3 a")
                if not title_el:
                    continue
                title = title_el.get_text(strip=True)
                href = title_el.get("href", "")
                if href.startswith("/"):
                    href = f"https://itviec.com{href}"
                # Clean tracking params from URL
                clean_url = href.split("?")[0] if "?" in href else href

                if clean_url in seen_urls:
                    continue
                seen_urls.add(clean_url)

                # Company name
                company_el = card.select_one("a.logo-employer-card") or card.select_one("a.text-rich-grey")
                company = ""
                if company_el:
                    company = company_el.get("title") or company_el.get_text(strip=True)

                # Salary
                salary_el = card.select_one("div.salary")
                salary_text = ""
                if salary_el:
                    s_raw = salary_el.get_text(strip=True)
                    if "Sign in" not in s_raw:
                        salary_text = s_raw

                # Posted date
                posted_el = card.select_one("span.text-dark-grey")
                posted_dt = _parse_relative_date(posted_el.get_text(strip=True)) if posted_el else None

                # Skill tags
                tag_els = card.select("a.ips-2, a[title]")
                tags = [t.get_text(strip=True) for t in tag_els if t.get_text(strip=True)]

                detail_desc, work_mode, _ = _fetch_itviec_detail(http, clean_url)
                full_desc = detail_desc if len(detail_desc) > 80 else f"ITViec tags: {', '.join(tags)}"

                jobs.append(Job(
                    title=title,
                    company=company or "ITViec Employer",
                    url=clean_url,
                    source="itviec",
                    bucket=BUCKET_VN,
                    location="Ho Chi Minh City",
                    work_mode=work_mode,
                    salary=salary_text,
                    posted_at=posted_dt,
                    description=full_desc,
                ))
        except Exception as e:
            log.warning("ITViec direct scraper error for '%s': %s", kw, e)

    return jobs
