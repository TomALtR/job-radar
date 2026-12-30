"""Main orchestrator for the daily QA job scanner."""
from __future__ import annotations

import argparse
import csv
import logging
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from scanner.cv_doctor import CVDoctor
from scanner.company_intel import CompanyIntelAnalyzer
from scanner.dedupe import dedupe
from scanner.filters import Filters
from scanner.models import Job
from scanner.report import (
    generate_excel_report,
    generate_html_report,
    send_windows_notification,
)
from scanner.scoring import Scorer
from scanner.sources import REGISTRY
from scanner.sources.common import Http
from scanner.storage import Store

ROOT = Path(__file__).resolve().parent
LOGS_DIR = ROOT / "logs"
LOGS_DIR.mkdir(exist_ok=True)

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def setup_logger() -> logging.Logger:
    today_str = datetime.now().strftime("%Y-%m-%d")
    log_file = LOGS_DIR / f"scanner_{today_str}.log"

    logger = logging.getLogger("scanner")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S"
    )

    # Console handler (UTF-8 safe on Windows)
    c_handler = logging.StreamHandler(sys.stdout)
    c_handler.setFormatter(formatter)
    logger.addHandler(c_handler)

    # File handler
    f_handler = logging.FileHandler(log_file, encoding="utf-8")
    f_handler.setFormatter(formatter)
    logger.addHandler(f_handler)

    return logger


def load_yaml(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def clean_old_reports(reports_dir: Path, keep_days: int, logger: logging.Logger) -> None:
    cutoff = datetime.now() - timedelta(days=keep_days)
    if not reports_dir.exists():
        return
    for item in reports_dir.iterdir():
        if item.is_file() and item.name != "latest.html":
            try:
                mtime = datetime.fromtimestamp(item.stat().st_mtime)
                if mtime < cutoff:
                    item.unlink()
                    logger.debug("Purged old report file: %s", item.name)
            except Exception as e:
                logger.warning("Could not purge %s: %s", item.name, e)


def export_csv(jobs: list[Job], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "match_pct", "is_new", "title", "company", "bucket", "work_mode",
        "location", "salary", "level", "matched_skills", "gaps", "domains",
        "sources", "url", "posted_at", "flags"
    ]
    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for j in sorted(jobs, key=lambda x: x.match_pct, reverse=True):
            writer.writerow({
                "match_pct": f"{j.match_pct}%",
                "is_new": "NEW" if j.is_new else "SEEN",
                "title": j.title,
                "company": j.company,
                "bucket": j.bucket,
                "work_mode": j.work_mode,
                "location": j.location,
                "salary": j.salary,
                "level": j.level,
                "matched_skills": ", ".join(j.matched_skills),
                "gaps": ", ".join(j.gaps),
                "domains": ", ".join(j.domains),
                "sources": ", ".join(j.all_sources),
                "url": j.url,
                "posted_at": j.posted_str,
                "flags": ", ".join(j.flags)
            })


def main() -> int:
    parser = argparse.ArgumentParser(description="Daily Job Scanner")
    parser.add_argument("--keywords", default="", help="Optional comma-separated custom search keywords")
    parser.add_argument("--workspace", default="shared", help="Target workspace_id to tag discovered jobs")
    args, _ = parser.parse_known_args()

    raw_kw_str = (args.keywords or os.environ.get("CUSTOM_KEYWORDS", "") or "").strip()
    custom_keywords: list[str] = []
    if raw_kw_str:
        seen_kw: set[str] = set()
        for part in raw_kw_str.split(","):
            kw = part.strip()
            if kw and kw.lower() not in seen_kw:
                seen_kw.add(kw.lower())
                custom_keywords.append(kw)
            if len(custom_keywords) >= 8:
                break

    logger = setup_logger()
    start_time = time.time()
    logger.info("==================================================")
    logger.info("Starting Daily Job Scanner...")
    if custom_keywords:
        logger.info("Custom CV keywords: %s (workspace=%s)", custom_keywords, args.workspace)
    logger.info("==================================================")

    # 1. Load Configurations
    config = load_yaml(ROOT / "config.yaml")
    profile = load_yaml(ROOT / "profile.yaml")

    if custom_keywords:
        # Generic role words would let almost any title through the filter, so only keep distinctive tokens
        stop_words = {
            "and", "for", "the", "with", "from", "into", "senior", "junior", "mid", "lead", "staff",
            "engineer", "engineering", "developer", "development", "specialist", "manager",
            "analyst", "executive", "officer", "associate", "intern", "remote", "software",
        }
        must_match = list(profile.get("title_must_match_any", []) or [])
        must_lower = {str(x).lower() for x in must_match}
        for kw in custom_keywords:
            if kw.lower() not in must_lower:
                must_match.append(kw.lower())
                must_lower.add(kw.lower())
            for tok in re.split(r"[^a-zA-Z0-9+#]+", kw.lower()):
                if len(tok) >= 3 and tok not in stop_words and tok not in must_lower:
                    must_match.append(tok)
                    must_lower.add(tok)
        profile["title_must_match_any"] = must_match

    http_cfg = config.get("http", {})
    http = Http(
        user_agent=http_cfg.get("user_agent", "Mozilla/5.0"),
        timeout=http_cfg.get("timeout_s", 30)
    )

    store_cfg = config.get("storage", {})
    db_path = ROOT / store_cfg.get("db_path", "data/jobs.db")
    store = Store(db_path)

    filters = Filters(profile)
    scorer = Scorer(profile)

    # 2. Collect from all enabled sources
    sources_cfg = config.get("sources", {})
    if custom_keywords:
        def _merge_list(cfg_obj: dict, field: str, items: list[str]) -> None:
            existing = list(cfg_obj.get(field, []) or [])
            seen_l = {str(x).lower() for x in existing}
            for it in items:
                if it.lower() not in seen_l:
                    existing.insert(0, it)
                    seen_l.add(it.lower())
            cfg_obj[field] = existing

        for src_name, field in (
            ("jobspy", "keywords"),
            ("itviec_direct", "keywords"),
            ("vietnamworks_direct", "keywords"),
            ("topdev_direct", "keywords"),
            ("facebook", "keywords"),
            ("himalayas", "queries"),
            ("jobicy", "tags"),
            ("freelancer", "queries"),
        ):
            if src_name in sources_cfg and isinstance(sources_cfg[src_name], dict):
                _merge_list(sources_cfg[src_name], field, custom_keywords)
    all_raw_jobs: list[Job] = []
    health_data: list[dict[str, Any]] = []

    def run_source(name: str, fn, s_cfg: dict):
        s_start = time.time()
        res_jobs = []
        err_msg = ""
        status = "OK"
        try:
            logger.info("--> Collecting from %s...", name)
            res_jobs = fn(s_cfg, http)
            logger.info("[+] %s completed: %d raw jobs found", name, len(res_jobs))
        except Exception as e:
            status = "ERROR"
            err_msg = f"{type(e).__name__}: {str(e)[:120]}"
            logger.warning("✗ %s failed: %s", name, err_msg)

        dur = time.time() - s_start
        return {
            "source": name,
            "status": status,
            "count": len(res_jobs),
            "duration": dur,
            "error": err_msg,
            "jobs": res_jobs
        }

    # Run sources with thread pool (I/O parallelized)
    futures = {}
    with ThreadPoolExecutor(max_workers=6) as executor:
        for name, fn in REGISTRY.items():
            s_cfg = dict(sources_cfg.get(name, {}))
            if s_cfg.get("enabled", False):
                if name == "goodjobs" and (os.environ.get("CI") == "true" or os.environ.get("SKIP_GOODJOBS") == "1"):
                    logger.info("[CI] Skipping local Docker source 'goodjobs'")
                    continue
                if name == "jobspy" and "max_age_days" not in s_cfg:
                    s_cfg["max_age_days"] = profile.get("max_job_age_days", 18)
                fut = executor.submit(run_source, name, fn, s_cfg)
                futures[fut] = name

        for fut in as_completed(futures):
            res = fut.result()
            health_data.append({
                "source": res["source"],
                "status": res["status"],
                "count": res["count"],
                "duration": res["duration"],
                "error": res["error"]
            })
            all_raw_jobs.extend(res["jobs"])

    logger.info("Total raw jobs collected across all sources: %d", len(all_raw_jobs))

    # 3. Deduplicate
    unique_jobs = dedupe(all_raw_jobs)
    logger.info("Unique jobs after deduplication: %d", len(unique_jobs))

    # Drop any job matching purged tombstones
    tombstone_ids = store.get_tombstone_ids()
    tombstone_fps = store.get_tombstone_fps()
    non_tombstoned = [
        j for j in unique_jobs
        if j.id not in tombstone_ids
    ]
    if len(unique_jobs) - len(non_tombstoned) > 0:
        logger.info("Dropped %d jobs matching tombstoned (purged) URLs/IDs", len(unique_jobs) - len(non_tombstoned))

    # 4. Filter
    kept_jobs, drop_stats = filters.apply(non_tombstoned)
    logger.info("Jobs kept after filtering: %d (Dropped reasons: %s)", len(kept_jobs), drop_stats)

    # Pre-mark new/first_seen so Ghost Job detector can check age
    store.mark_new(kept_jobs)

    # 5. Company Intel & Scandal ("Phốt") Filter FIRST, then Score vs Profile
    intel_analyzer = CompanyIntelAnalyzer()
    for j in kept_jobs:
        try:
            intel = intel_analyzer.analyze(
                company=j.company,
                title=j.title,
                description=j.description,
                location=j.location,
            )
            setattr(j, "company_intel", intel)
        except Exception:
            setattr(j, "company_intel", {})

    scored_jobs = [scorer.score(j) for j in kept_jobs]

    # Filter by minimum score if configured
    min_score = profile.get("min_score_to_report", 0)
    final_jobs = [j for j in scored_jobs if j.score >= min_score]
    logger.info("Jobs passing minimum score threshold (>= %s): %d", min_score, len(final_jobs))

    # 6. CV Doctor: Compute advice for qualifying jobs
    cv_doc = CVDoctor(profile)
    for j in final_jobs:
        try:
            adv = cv_doc.analyze(j)
            setattr(j, "cv_advice", adv)
        except Exception:
            setattr(j, "cv_advice", {})

    store.save(final_jobs, cv_doctor=cv_doc, workspace_id=args.workspace or "shared")
    stale_marked = store.mark_stale_jobs_as_expired(days_unseen=7)
    if stale_marked > 0:
        logger.info("[EXPIRED] Marked %d delisted/stale jobs as expired", stale_marked)
    stats = store.get_stats()

    new_jobs_count = sum(1 for j in final_jobs if j.is_new)
    logger.info("[NEW] jobs today: %d / %d", new_jobs_count, len(final_jobs))

    # 7. Generate Reports
    out_cfg = config.get("output", {})
    reports_dir = ROOT / out_cfg.get("reports_dir", "reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    today_str = datetime.now().strftime("%Y-%m-%d")

    excel_file = reports_dir / f"jobs_{today_str}.xlsx"
    csv_file = reports_dir / f"jobs_{today_str}.csv"
    html_file = reports_dir / f"jobs_{today_str}.html"
    latest_html = reports_dir / "latest.html"

    generate_excel_report(
        jobs=final_jobs,
        health_data=health_data,
        output_path=excel_file,
        top_picks_count=out_cfg.get("top_picks", 15)
    )
    logger.info("📊 Excel report written to: %s", excel_file)

    export_csv(final_jobs, csv_file)
    logger.info("📄 CSV report written to: %s", csv_file)

    generate_html_report(
        jobs=final_jobs,
        health_data=health_data,
        output_path=html_file,
        upwork_url=out_cfg.get("upwork_search_url", ""),
        stats=stats
    )
    # Also update latest.html
    generate_html_report(
        jobs=final_jobs,
        health_data=health_data,
        output_path=latest_html,
        upwork_url=out_cfg.get("upwork_search_url", ""),
        stats=stats
    )
    logger.info("🌐 HTML report written to: %s", latest_html)

    # 8. Housekeeping: cleanup old reports
    keep_days = out_cfg.get("keep_days", 60)
    clean_old_reports(reports_dir, keep_days, logger)

    # 9. Store run summary
    elapsed = time.time() - start_time
    health_summary = ", ".join(f"{h['source']}:{h['status']}" for h in health_data)
    store.log_run(len(all_raw_jobs), len(final_jobs), new_jobs_count, health_summary)
    store.close()

    # 10. Windows Toast Notification
    top_match = max((j.match_pct for j in final_jobs), default=0)
    toast_title = "🎯 Job Radar Daily Digest"
    toast_msg = f"{len(final_jobs)} jobs matched ({new_jobs_count} NEW) · Top match: {top_match}%"
    send_windows_notification(
        title=toast_title,
        message=toast_msg,
        on_click_path=latest_html
    )

    logger.info("==================================================")
    logger.info("Scan completed in %.1f seconds. Notification sent!", elapsed)
    logger.info("Open report: %s", latest_html)
    logger.info("==================================================")
    return 0


if __name__ == "__main__":
    sys.exit(main())
