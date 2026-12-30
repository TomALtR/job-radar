"""Build static 24/7 GitHub Pages / Vercel / Cloudflare Pages site from data/jobs.db."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scanner.company_intel import CompanyIntelAnalyzer
from scanner.cv_doctor import CVDoctor
from scanner.models import Job
from scanner.storage import Store


def main() -> int:
    with open(ROOT / "profile.yaml", "r", encoding="utf-8") as f:
        profile = yaml.safe_load(f) or {}

    cv_doctor = CVDoctor(profile)
    intel_analyzer = CompanyIntelAnalyzer()

    store = Store(ROOT / "data" / "jobs.db")
    store.mark_stale_jobs_as_expired(days_unseen=4)
    purged = store.purge_expired_jobs()
    stats = store.get_stats()
    jobs = store.get_all_jobs(limit=500)

    for j_dict in jobs:
        if not j_dict.get("cv_advice") or j_dict.get("cv_advice") == {}:
            try:
                dummy = Job(
                    title=j_dict.get("title", ""),
                    company=j_dict.get("company", ""),
                    url=j_dict.get("url", ""),
                    source=j_dict.get("source", ""),
                    bucket=j_dict.get("bucket", "vn"),
                    location=j_dict.get("location", ""),
                    work_mode=j_dict.get("work_mode", ""),
                    salary=j_dict.get("salary", ""),
                    description=j_dict.get("description", ""),
                    matched_skills=j_dict.get("matched_skills", []),
                    gaps=j_dict.get("gaps", []),
                    domains=j_dict.get("domains", []),
                    flags=j_dict.get("flags", []),
                    match_pct=j_dict.get("match_pct", 0),
                    level=j_dict.get("level", ""),
                )
                advice = cv_doctor.analyze(dummy)
                store.update_cv_advice(j_dict["id"], advice)
                j_dict["cv_advice"] = advice
            except Exception:
                pass

        if not j_dict.get("company_intel") or j_dict.get("company_intel") == {}:
            try:
                intel = intel_analyzer.analyze(
                    company=j_dict.get("company", ""),
                    title=j_dict.get("title", ""),
                    description=j_dict.get("description", ""),
                    location=j_dict.get("location", ""),
                )
                store.update_company_intel(j_dict["id"], intel)
                j_dict["company_intel"] = intel
            except Exception:
                pass

    store.close()

    env = Environment(
        loader=FileSystemLoader(str(ROOT / "templates")),
        autoescape=select_autoescape(["html", "xml"]),
    )
    tpl = env.get_template("dashboard.html")
    today_str = datetime.now().strftime("%Y-%m-%d")
    html = tpl.render(
        stats=stats,
        jobs_json=json.dumps(jobs, ensure_ascii=False),
        today_str=today_str,
        tunnel_url="",
        lan_url="",
        is_static=True,
    )

    docs_dir = ROOT / "docs"
    docs_dir.mkdir(exist_ok=True)
    out_file = docs_dir / "index.html"
    out_file.write_text(html, encoding="utf-8")
    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")

    active_count = sum(1 for j in jobs if j.get("status") not in ("expired", "skipped", "ghosted"))
    print(f"[OK] Built static site: {out_file}")
    print(f"     Size: {out_file.stat().st_size:,} bytes | Total jobs: {len(jobs)} | Active: {active_count} | Purged expired: {purged}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
