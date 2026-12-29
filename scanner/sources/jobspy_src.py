"""JobSpy wrapper: LinkedIn, Indeed Vietnam, Glassdoor Vietnam (+ LinkedIn remote)."""
from __future__ import annotations

import logging
import math
from datetime import date, datetime

from ..models import BUCKET_REMOTE, BUCKET_VN, Job
from .common import Http, geo_restriction, money

log = logging.getLogger("scanner.jobspy")


def _clean(v):
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    return v


def _to_dt(v) -> datetime | None:
    v = _clean(v)
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    return None


def _rows_to_jobs(df, bucket: str) -> list[Job]:
    jobs = []
    for r in df.to_dict("records"):
        r = {k: _clean(v) for k, v in r.items()}
        is_remote = bool(r.get("is_remote")) or bucket == BUCKET_REMOTE
        loc_val = r.get("location") or ("Remote" if is_remote else "")
        geo = geo_restriction(loc_val) if bucket == BUCKET_REMOTE else ""
        jobs.append(Job(
            title=r.get("title") or "", company=r.get("company") or "",
            url=r.get("job_url") or r.get("job_url_direct") or "",
            source=r.get("site") or "jobspy", bucket=bucket,
            location=loc_val,
            work_mode="remote" if is_remote else "onsite/hybrid",
            salary=money(r.get("min_amount"), r.get("max_amount"), r.get("currency") or "",
                         {"yearly": "yr", "monthly": "mo", "hourly": "hr"}.get(r.get("interval") or "", "")),
            posted_at=_to_dt(r.get("date_posted")),
            description=(r.get("description") or "") + " " + (r.get("job_level") or ""),
            geo_restriction=geo,
        ))
    return jobs


def jobspy_source(cfg: dict, http: Http, max_age_days: int = 18) -> list[Job]:
    from jobspy import scrape_jobs  # heavy import, keep lazy

    max_age_days = int(cfg.get("max_age_days", max_age_days))
    hours = max(24, max_age_days * 24)
    sites = cfg.get("sites", ["linkedin", "indeed"])
    n = cfg.get("results_per_term", 25)
    out: list[Job] = []
    errors: list[str] = []

    for term in cfg.get("keywords", ["QA Automation"]):
        for site in sites:
            log.info("JobSpy scraping %s for '%s'...", site, term)
            kw = dict(site_name=[site], search_term=term, results_wanted=n, hours_old=hours, verbose=0)
            if site == "linkedin":
                kw.update(location=cfg.get("location", "Ho Chi Minh City, Vietnam"), fetch_description=True)
            else:
                kw.update(location=cfg.get("indeed_location", "Ho Chi Minh City"),
                          country_indeed=cfg.get("country_indeed", "Vietnam"))
            try:
                df = scrape_jobs(**kw)
                scraped = _rows_to_jobs(df, BUCKET_VN)
                log.info("JobSpy fetched %d jobs from %s for '%s'", len(scraped), site, term)
                out += scraped
            except Exception as e:  # one site/term failing shouldn't kill the rest
                errors.append(f"{site}/{term}: {type(e).__name__}")
                log.warning("jobspy %s '%s' failed: %s", site, term, e)

    if cfg.get("linkedin_remote", True):
        for term in cfg.get("keywords", [])[:3]:
            log.info("JobSpy scraping LinkedIn Worldwide Remote for '%s'...", term)
            try:
                df = scrape_jobs(site_name=["linkedin"], search_term=term, location="Worldwide",
                                 is_remote=True, results_wanted=n, hours_old=hours, verbose=0,
                                 fetch_description=True)
                scraped = _rows_to_jobs(df, BUCKET_REMOTE)
                log.info("JobSpy fetched %d remote jobs from LinkedIn for '%s'", len(scraped), term)
                out += scraped
            except Exception as e:
                errors.append(f"linkedin-remote/{term}: {type(e).__name__}")

    if errors and not out:
        raise RuntimeError("; ".join(errors[:5]))
    return out
