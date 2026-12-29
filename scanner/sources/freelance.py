"""Freelancer.com public projects API (no auth needed for active project search)."""
from __future__ import annotations

from ..models import BUCKET_FREELANCE, Job, strip_html
from .common import Http, from_epoch, money

API = "https://www.freelancer.com/api/projects/0.1/projects/active/"


def freelancer(cfg: dict, http: Http) -> list[Job]:
    jobs, seen = [], set()
    for q in cfg.get("queries", ["qa testing"]):
        data = http.json(API, params={
            "query": q, "limit": 30, "full_description": "true", "job_details": "true",
            "sort_field": "time_updated",
        })
        for p in data.get("result", {}).get("projects", []):
            if p["id"] in seen:
                continue
            seen.add(p["id"])
            cur = (p.get("currency") or {}).get("code", "")
            budget = p.get("budget") or {}
            skills = [j.get("name", "") for j in (p.get("jobs") or [])]
            pay_mode = "hr" if p.get("type") == "hourly" else "fixed"
            sal_str = money(budget.get("minimum"), budget.get("maximum"), cur, pay_mode)
            jobs.append(Job(
                title=p.get("title", ""), company="Freelancer client",
                url=f"https://www.freelancer.com/projects/{p.get('seo_url', p['id'])}",
                source="freelancer", bucket=BUCKET_FREELANCE, location="Remote (Quick Gig)",
                work_mode="remote",
                salary=sal_str,
                posted_at=from_epoch(p.get("time_submitted")),
                description=(
                    f"[Quick Money · Freelancer {pay_mode.upper()}] "
                    + strip_html(p.get("description") or p.get("preview_description", ""))
                    + " Skills: " + ", ".join(skills)
                ),
            ))
    return jobs
