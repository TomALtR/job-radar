"""Remote job boards with free public APIs / feeds."""
from __future__ import annotations

from email.utils import parsedate_to_datetime

import feedparser

from ..models import BUCKET_REMOTE, Job, strip_html
from .common import Http, from_epoch, from_iso, geo_restriction, money

QA_HINTS = (
    "qa", "quality", "test", "sdet", "tester", "automation",
    "technical support", "support engineer", "implementation", "solutions engineer", "customer success",
    "customer support", "product support", "application support", "it support",
    "support specialist", "help desk", "helpdesk", "customer service", "client success",
    "ai trainer", "ai evaluator", "data annotation", "quality analyst", "implementation consultant",
)


def _qa_like(*texts: str) -> bool:
    blob = " ".join(t or "" for t in texts).lower()
    return any(h in blob for h in QA_HINTS)


def remoteok(cfg: dict, http: Http) -> list[Job]:
    data = http.json("https://remoteok.com/api")
    jobs = []
    for j in data[1:]:  # first element is legal notice
        title = j.get("position", "")
        if not _qa_like(title, " ".join(j.get("tags", []))):
            continue
        jobs.append(Job(
            title=title, company=(j.get("company") or "").strip(),
            url=j.get("url") or j.get("apply_url", ""), source="remoteok", bucket=BUCKET_REMOTE,
            location=j.get("location") or "Remote", work_mode="remote",
            salary=money(j.get("salary_min"), j.get("salary_max"), "USD", "yr"),
            posted_at=from_iso(j.get("date")) or from_epoch(j.get("epoch")),
            description=strip_html(j.get("description", "")) + " " + " ".join(j.get("tags", [])),
            geo_restriction=geo_restriction(j.get("location")),
        ))
    return jobs


def remotive(cfg: dict, http: Http) -> list[Job]:
    # Remotive ignores search params on the free API, so pull all and filter locally.
    data = http.json("https://remotive.com/api/remote-jobs")
    jobs = []
    for j in data.get("jobs", []):
        if not _qa_like(j.get("title", ""), j.get("category", "")):
            continue
        jobs.append(Job(
            title=j["title"], company=(j.get("company_name") or "").strip(), url=j["url"],
            source="remotive", bucket=BUCKET_REMOTE,
            location=j.get("candidate_required_location") or "Remote", work_mode="remote",
            salary=j.get("salary") or "", posted_at=from_iso(j.get("publication_date")),
            description=strip_html(j.get("description", "")) + " " + " ".join(j.get("tags", [])),
            geo_restriction=geo_restriction(j.get("candidate_required_location")),
        ))
    return jobs


def jobicy(cfg: dict, http: Http) -> list[Job]:
    jobs, seen = [], set()

    def _add_items(items: list[dict], check_qa: bool) -> None:
        for j in items:
            jid = j.get("id")
            if jid in seen:
                continue
            title = j.get("jobTitle", "")
            inds = j.get("jobIndustry") or []
            if check_qa and not _qa_like(title, " ".join(inds) if isinstance(inds, list) else str(inds)):
                continue
            seen.add(jid)
            jobs.append(Job(
                title=title, company=j.get("companyName", ""), url=j["url"],
                source="jobicy", bucket=BUCKET_REMOTE, location=j.get("jobGeo") or "Remote",
                work_mode="remote",
                salary=money(j.get("annualSalaryMin"), j.get("annualSalaryMax"), j.get("salaryCurrency", "USD"), "yr"),
                posted_at=from_iso(j.get("pubDate")),
                description=strip_html(j.get("jobDescription") or j.get("jobExcerpt", "")),
                geo_restriction=geo_restriction(j.get("jobGeo")),
            ))

    for tag in cfg.get("tags", ["qa automation"]):
        try:
            data = http.json("https://jobicy.com/api/v2/remote-jobs", params={"count": 50, "tag": tag})
            _add_items(data.get("jobs", []), check_qa=False)
        except Exception:
            pass

    for geo in ("anywhere", "apac"):
        try:
            data = http.json("https://jobicy.com/api/v2/remote-jobs", params={"count": 50, "geo": geo})
            _add_items(data.get("jobs", []), check_qa=True)
        except Exception:
            pass

    return jobs


def himalayas(cfg: dict, http: Http) -> list[Job]:
    jobs, seen = [], set()
    for q in cfg.get("queries", ["qa", "qa automation"]):
        param_sets = (
            {"q": q, "country": "VN", "page": 1},
            {"q": q, "worldwide": "true", "page": 1},
        )
        for params in param_sets:
            try:
                data = http.json("https://himalayas.app/jobs/api/search", params=params)
            except Exception:
                continue
            for j in data.get("jobs", []):
                url = j.get("applicationLink") or j.get("guid", "")
                if not url or url in seen:
                    continue
                seen.add(url)
                locs = j.get("locationRestrictions") or []
                loc_str = ", ".join(locs) if locs else "Worldwide"
                geo = "" if not locs else geo_restriction(locs)
                jobs.append(Job(
                    title=j.get("title", ""), company=j.get("companyName", ""), url=url,
                    source="himalayas", bucket=BUCKET_REMOTE,
                    location=loc_str, work_mode="remote",
                    salary=money(j.get("minSalary"), j.get("maxSalary"), j.get("currency") or "USD",
                                 "yr" if j.get("salaryPeriod") == "annual" else ""),
                    posted_at=from_epoch(j.get("pubDate")),
                    description=strip_html(j.get("description") or j.get("excerpt", ""))
                    + " " + " ".join(j.get("seniority") or []),
                    geo_restriction=geo,
                ))
    return jobs


def weworkremotely(cfg: dict, http: Http) -> list[Job]:
    feeds = [
        "https://weworkremotely.com/remote-jobs.rss",
        "https://weworkremotely.com/categories/remote-customer-support-jobs.rss",
        "https://weworkremotely.com/categories/remote-programming-jobs.rss",
        "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
    ]
    jobs = []
    seen_links: set[str] = set()
    for rss_url in feeds:
        try:
            raw = http.get(rss_url).content
            feed = feedparser.parse(raw)
        except Exception:
            continue
        for e in feed.entries:
            link = e.get("link", "")
            if not link or link in seen_links:
                continue
            full_title = e.get("title", "")
            company, _, title = full_title.partition(": ")
            if not title:
                title, company = full_title, ""
            if not _qa_like(title):
                continue
            seen_links.add(link)
            region = e.get("region", "") or ""
            try:
                posted = parsedate_to_datetime(e.get("published")).replace(tzinfo=None)
            except (TypeError, ValueError):
                posted = None
            jobs.append(Job(
                title=title.strip(), company=company.strip(), url=link,
                source="weworkremotely", bucket=BUCKET_REMOTE, location=region or "Remote",
                work_mode="remote", posted_at=posted,
                description=strip_html(e.get("summary", "")),
                geo_restriction=geo_restriction(region),
            ))
    return jobs


def workingnomads(cfg: dict, http: Http) -> list[Job]:
    """Working Nomads public JSON feed of worldwide remote roles."""
    data = http.json("https://www.workingnomads.com/api/exposed_jobs/")
    if not isinstance(data, list):
        return []
    jobs = []
    for j in data:
        title = (j.get("title") or "").strip()
        cat = j.get("category_name") or ""
        tags = j.get("tags") or []
        if not _qa_like(title, cat, " ".join(tags) if isinstance(tags, list) else str(tags)):
            continue
        loc = j.get("location") or "Global Remote"
        jobs.append(Job(
            title=title,
            company=(j.get("company_name") or "WorkingNomads Employer").strip(),
            url=j.get("url") or "",
            source="workingnomads",
            bucket=BUCKET_REMOTE,
            location=loc,
            work_mode="remote",
            posted_at=from_iso(j.get("pub_date")),
            description=strip_html(j.get("description") or "") + " " + " ".join(tags if isinstance(tags, list) else []),
            geo_restriction=geo_restriction(loc),
        ))
    return jobs


def arbeitnow(cfg: dict, http: Http) -> list[Job]:
    """Arbeitnow public JSON job board API (filtering for remote QA/Support roles)."""
    data = http.json("https://www.arbeitnow.com/api/job-board-api")
    items = data.get("data", []) if isinstance(data, dict) else []
    jobs = []
    for j in items:
        if not j.get("remote"):
            continue
        title = (j.get("title") or "").strip()
        tags = j.get("tags") or []
        if not _qa_like(title, " ".join(tags)):
            continue
        loc = j.get("location") or "Remote"
        jobs.append(Job(
            title=title,
            company=(j.get("company_name") or "").strip(),
            url=j.get("url") or "",
            source="arbeitnow",
            bucket=BUCKET_REMOTE,
            location=loc,
            work_mode="remote",
            posted_at=from_epoch(j.get("created_at")),
            description=strip_html(j.get("description") or "") + " " + " ".join(tags),
            geo_restriction=geo_restriction(loc),
        ))
    return jobs
