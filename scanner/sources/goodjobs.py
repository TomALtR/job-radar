"""Good Jobs (self-hosted, Docker) client: ITviec, TopCV, VietnamWorks, TopDev, ...

Also responsible for making sure Docker Desktop + the containers are up.
"""
from __future__ import annotations

import logging
import os
import subprocess
import time
from pathlib import Path

from ..models import BUCKET_VN, Job, strip_html
from .common import Http, from_epoch, from_iso

log = logging.getLogger("scanner.goodjobs")
ROOT = Path(__file__).resolve().parents[2]
_DOCKER_CANDIDATES = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "DockerDesktop" / "Docker Desktop.exe",  # per-user install
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Docker" / "Docker" / "Docker Desktop.exe",
]
DOCKER_DESKTOP = next((p for p in _DOCKER_CANDIDATES if p.exists()), _DOCKER_CANDIDATES[0])


def _docker_ok() -> bool:
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _healthy(http: Http, base: str) -> bool:
    try:
        http.get(f"{base}/health", retries=0, timeout=5)
        return True
    except Exception:
        return False


def ensure_running(cfg: dict, http: Http) -> None:
    base = cfg["base_url"].rstrip("/")
    if _healthy(http, base):
        return
    if not cfg.get("auto_start_docker", True):
        raise RuntimeError("Good Jobs is not running and auto_start_docker is off")

    deadline = time.time() + cfg.get("startup_timeout_s", 180)
    if not _docker_ok():
        if not DOCKER_DESKTOP.exists():
            raise RuntimeError("Docker Desktop not found")
        log.info("Starting Docker Desktop…")
        subprocess.Popen([str(DOCKER_DESKTOP)], creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        while not _docker_ok():
            if time.time() > deadline:
                raise RuntimeError("Docker Desktop did not start in time")
            time.sleep(5)

    compose = ROOT / cfg.get("compose_file", "goodjobs/docker-compose.yml")
    env_file = compose.parent / ".env"
    env_file.touch(exist_ok=True)
    log.info("docker compose up %s", cfg.get("services"))
    subprocess.run(["docker", "compose", "-f", str(compose), "up", "-d", *cfg.get("services", [])],
                   capture_output=True, timeout=600, check=True)
    while not _healthy(http, base):
        if time.time() > deadline:
            raise RuntimeError("Good Jobs backend did not become healthy in time")
        time.sleep(5)


def goodjobs(cfg: dict, http: Http) -> list[Job]:
    ensure_running(cfg, http)
    base = cfg["base_url"].rstrip("/")
    timeout = cfg.get("request_timeout_s", 240)
    jobs, errors = [], []
    for kw in cfg.get("keywords", ["QA Automation"]):
        try:
            r = http.s.post(f"{base}/scrape", timeout=timeout, json={
                "keyword": kw, "location": cfg.get("location", "Ho Chi Minh City"), "country": "VN",
            })
            r.raise_for_status()
            items = r.json()
        except Exception as e:
            errors.append(f"{kw}: {type(e).__name__}")
            log.warning("goodjobs '%s' failed: %s", kw, e)
            continue
        for j in items:
            src = (j.get("source") or "goodjobs").lower().replace(" ", "")
            jobs.append(Job(
                title=j.get("title", ""), company=j.get("company", ""), url=j.get("link", ""),
                source=src, bucket=BUCKET_VN, location=j.get("location", ""),
                salary=j.get("salary") or "",
                posted_at=from_epoch(j.get("posted_ts")) if j.get("posted_ts") else from_iso(j.get("posted_date")),
                description=strip_html(j.get("description") or "") + " " + " ".join(j.get("skills") or []),
            ))
    if errors and not jobs:
        raise RuntimeError("; ".join(errors))
    return jobs
