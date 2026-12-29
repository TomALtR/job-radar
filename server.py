"""Local Web Server for QA Job Radar & CV Doctor Application Review Tracker."""
from __future__ import annotations

import json
import logging
import os
import socket
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_from_directory
import yaml

from scanner.cv_doctor import CVDoctor
from scanner.company_intel import CompanyIntelAnalyzer
from scanner.expired_checker import check_jobs_expiration_batch
from scanner.models import Job
from scanner.storage import Store

ROOT = Path(__file__).resolve().parent

LOGS_DIR = ROOT / "logs"
LOGS_DIR.mkdir(exist_ok=True)
log_file = LOGS_DIR / "server.log"

if sys.stdout is None:
    sys.stdout = open(log_file, "a", encoding="utf-8", buffering=1)
if sys.stderr is None:
    sys.stderr = open(log_file, "a", encoding="utf-8", buffering=1)

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

app = Flask(__name__, template_folder=str(ROOT / "templates"))

# Load config and profile
def get_profile() -> dict:
    with open(ROOT / "profile.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def get_store() -> Store:
    return Store(ROOT / "data" / "jobs.db")

cv_doctor_instance = CVDoctor(get_profile())
company_intel_analyzer = CompanyIntelAnalyzer()

is_scanning = False


def populate_missing_intel(store: Store, jobs: list[dict]):
    """Populates Company Intel on demand for any job missing it."""
    for j_dict in jobs:
        if not j_dict.get("company_intel") or j_dict.get("company_intel") == {}:
            try:
                intel = company_intel_analyzer.analyze(
                    company=j_dict.get("company", ""),
                    title=j_dict.get("title", ""),
                    description=j_dict.get("description", ""),
                    location=j_dict.get("location", "")
                )
                store.update_company_intel(j_dict["id"], intel)
                j_dict["company_intel"] = intel
            except Exception:
                pass


def populate_missing_advice(store: Store, jobs: list[dict]):
    """Populates CV Doctor advice on demand for any job missing it."""
    for j_dict in jobs:
        if not j_dict.get("cv_advice") or j_dict.get("cv_advice") == {}:
            try:
                # Convert dict to Job dataclass for analyzer
                dummy_job = Job(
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
                    level=j_dict.get("level", "")
                )
                advice = cv_doctor_instance.analyze(dummy_job)
                store.update_cv_advice(j_dict["id"], advice)
                j_dict["cv_advice"] = advice
            except Exception as e:
                pass


def get_tunnel_info() -> dict:
    """Reads the latest public Cloudflare Tunnel URL saved by Start_Job_Radar."""
    tunnel_file = LOGS_DIR / "tunnel_url.txt"
    public_url = ""
    if tunnel_file.exists():
        try:
            raw = tunnel_file.read_text(encoding="utf-8").strip()
            if raw.startswith("https://"):
                public_url = raw
        except Exception:
            pass
    lan_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        lan_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass
    port = int(os.environ.get("PORT", 5000))
    return {
        "public_url": public_url,
        "local_url": f"http://127.0.0.1:{port}",
        "lan_url": f"http://{lan_ip}:{port}",
    }


@app.route("/")
def index():
    store = get_store()
    store.mark_stale_jobs_as_expired(days_unseen=4)
    stats = store.get_stats()
    jobs = store.get_all_jobs(limit=500)
    populate_missing_advice(store, jobs)
    populate_missing_intel(store, jobs)
    today_str = datetime.now().strftime("%Y-%m-%d")
    tunnel_info = get_tunnel_info()
    store.close()
    return render_template(
        "dashboard.html",
        stats=stats,
        jobs_json=json.dumps(jobs, ensure_ascii=False),
        today_str=today_str,
        tunnel_url=tunnel_info["public_url"],
        lan_url=tunnel_info["lan_url"],
        is_static=False,
    )


@app.route("/api/tunnel", methods=["GET"])
def api_tunnel():
    return jsonify(get_tunnel_info())


@app.route("/api/jobs/check-expired", methods=["POST"])
def check_expired():
    store = get_store()
    stale_count = store.mark_stale_jobs_as_expired(days_unseen=4)
    active_jobs = store.get_all_jobs(status_filter="active", limit=100)
    expired_results = check_jobs_expiration_batch(active_jobs, max_workers=6)
    for j_id, reason in expired_results.items():
        store.mark_job_as_expired(j_id, reason)
    stats = store.get_stats()
    store.close()
    return jsonify({
        "status": "ok",
        "stale_marked": stale_count,
        "links_expired": len(expired_results),
        "total_marked": stale_count + len(expired_results),
        "stats": stats
    })


@app.route("/api/jobs/purge-expired", methods=["POST"])
def purge_expired():
    store = get_store()
    purged_count = store.purge_expired_jobs()
    stats = store.get_stats()
    store.close()
    return jsonify({
        "status": "ok",
        "purged_count": purged_count,
        "stats": stats
    })


@app.route("/api/jobs", methods=["GET"])
def get_jobs():
    store = get_store()
    status_filter = request.args.get("status")
    bucket_filter = request.args.get("bucket")
    search = request.args.get("search")
    jobs = store.get_all_jobs(status_filter, bucket_filter, search)
    populate_missing_advice(store, jobs)
    populate_missing_intel(store, jobs)
    stats = store.get_stats()
    store.close()
    return jsonify({"jobs": jobs, "stats": stats})


@app.route("/api/jobs/<job_id>", methods=["GET"])
def get_job_detail(job_id: str):
    store = get_store()
    job = store.get_job(job_id)
    if not job:
        store.close()
        return jsonify({"error": "Job not found"}), 404

    if not job.get("cv_advice") or job.get("cv_advice") == {}:
        populate_missing_advice(store, [job])
    if not job.get("company_intel") or job.get("company_intel") == {}:
        populate_missing_intel(store, [job])
    store.close()
    return jsonify(job)


@app.route("/api/jobs/<job_id>/status", methods=["POST"])
def update_status(job_id: str):
    data = request.get_json() or {}
    new_status = data.get("status", "new")
    applied_date = data.get("applied_date", "")

    store = get_store()
    success = store.update_job_status(job_id, new_status, applied_date)
    stats = store.get_stats()
    store.close()

    if not success:
        return jsonify({"error": "Failed to update status"}), 400
    return jsonify({"status": "ok", "new_status": new_status, "stats": stats})


@app.route("/api/jobs/<job_id>/notes", methods=["POST"])
def update_notes(job_id: str):
    data = request.get_json() or {}
    notes = data.get("notes", "")

    store = get_store()
    success = store.update_job_notes(job_id, notes)
    store.close()

    if not success:
        return jsonify({"error": "Failed to update notes"}), 400
    return jsonify({"status": "ok"})


@app.route("/api/jobs/<job_id>/company_notes", methods=["POST"])
def update_company_notes(job_id: str):
    data = request.get_json() or {}
    company_notes = data.get("company_notes", "")

    store = get_store()
    success = store.update_company_notes(job_id, company_notes, sync_same_company=True)
    store.close()

    if not success:
        return jsonify({"error": "Failed to update company notes"}), 400
    return jsonify({"status": "ok", "company_notes": company_notes})


@app.route("/api/stats", methods=["GET"])
def get_stats():
    store = get_store()
    stats = store.get_stats()
    store.close()
    return jsonify(stats)


@app.route("/api/scan", methods=["POST"])
def trigger_scan():
    global is_scanning
    if is_scanning:
        return jsonify({"status": "already_running"}), 429

    def _worker():
        global is_scanning
        is_scanning = True
        try:
            cmd = [sys.executable, str(ROOT / "main.py")]
            subprocess.run(cmd, cwd=str(ROOT), check=True)
        except Exception as e:
            logging.error("Scan failed: %s", e)
        finally:
            is_scanning = False

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    return jsonify({"status": "started"})


@app.route("/api/scan/status", methods=["GET"])
def get_scan_status():
    global is_scanning
    return jsonify({"is_scanning": is_scanning})


@app.route("/reports/<path:filename>")
def serve_report(filename):
    return send_from_directory(ROOT / "reports", filename)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"[+] Starting QA Job Radar & CV Doctor on http://0.0.0.0:{port}")
    app.run(host="0.0.0.0", port=port, debug=False)
