"""Interactive standalone HTML report generator with CV Doctor and application tracker."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from jinja2 import Template

from ..models import BUCKET_FREELANCE, BUCKET_REMOTE, BUCKET_VN, Job

TEMPLATE_PATH = Path(__file__).resolve().parent.parent.parent / "templates" / "dashboard.html"


def generate_html_report(
    jobs: list[Job],
    health_data: list[dict[str, Any]],
    output_path: str | Path,
    upwork_url: str = "https://www.upwork.com/nx/search/jobs/?q=qa%20automation&sort=recency",
    stats: dict[str, int] | None = None
) -> Path:
    def get_attr(obj, attr, default=None):
        if isinstance(obj, dict):
            return obj.get(attr, default)
        return getattr(obj, attr, default)

    sorted_jobs = sorted(jobs, key=lambda j: get_attr(j, "match_pct", 0) or 0, reverse=True)
    today_str = datetime.now().strftime("%Y-%m-%d")

    # Serialize jobs into dicts including cv_advice
    jobs_dicts = []
    for j in sorted_jobs:
        d = {
            "id": get_attr(j, "id", ""),
            "title": get_attr(j, "title", ""),
            "company": get_attr(j, "company", ""),
            "url": get_attr(j, "url", ""),
            "source": get_attr(j, "source", ""),
            "bucket": get_attr(j, "bucket", "vn"),
            "location": get_attr(j, "location", ""),
            "work_mode": get_attr(j, "work_mode", ""),
            "salary": get_attr(j, "salary", ""),
            "level": get_attr(j, "level", ""),
            "match_pct": get_attr(j, "match_pct", 0),
            "matched_skills": get_attr(j, "matched_skills", []),
            "gaps": get_attr(j, "gaps", []),
            "domains": get_attr(j, "domains", []),
            "flags": get_attr(j, "flags", []),
            "status": get_attr(j, "status", "new") or "new",
            "applied_date": get_attr(j, "applied_date", "") or "",
            "notes": get_attr(j, "notes", "") or "",
            "company_notes": get_attr(j, "company_notes", "") or "",
            "company_intel": get_attr(j, "company_intel", {}) or {},
            "cv_advice": get_attr(j, "cv_advice", {}) or {},
            "first_seen": get_attr(j, "first_seen", today_str) or today_str,
            "is_new": get_attr(j, "is_new", False),
            "needs_follow_up": False
        }
        jobs_dicts.append(d)

    # Compute default stats if not provided
    if not stats:
        stats = {
            "total": len(sorted_jobs),
            "new": sum(1 for j in sorted_jobs if j.is_new),
            "shortlisted": sum(1 for j in sorted_jobs if getattr(j, "status", "") == "shortlisted"),
            "applied": sum(1 for j in sorted_jobs if getattr(j, "status", "") == "applied"),
            "interview": sum(1 for j in sorted_jobs if getattr(j, "status", "") == "interview"),
            "offer": sum(1 for j in sorted_jobs if getattr(j, "status", "") == "offer"),
            "skipped": sum(1 for j in sorted_jobs if getattr(j, "status", "") == "skipped"),
            "expired": sum(1 for j in sorted_jobs if getattr(j, "status", "") == "expired"),
            "ghosted": sum(1 for j in sorted_jobs if getattr(j, "status", "") == "ghosted"),
            "needs_follow_up": 0
        }

    template_str = TEMPLATE_PATH.read_text(encoding="utf-8")
    template = Template(template_str)

    html_content = template.render(
        jobs_json=json.dumps(jobs_dicts, ensure_ascii=False),
        stats=stats,
        today_str=today_str,
        upwork_url=upwork_url,
        health=health_data
    )

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(html_content, encoding="utf-8")
    return out_file
