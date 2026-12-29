"""SQLite history and application tracker database."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from .dedupe import fingerprint, norm_company, norm_title
from .models import Job

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id              TEXT PRIMARY KEY,
    fp              TEXT,
    title           TEXT,
    company         TEXT,
    url             TEXT,
    source          TEXT,
    bucket          TEXT,
    location        TEXT DEFAULT '',
    work_mode       TEXT DEFAULT '',
    salary          TEXT DEFAULT '',
    level           TEXT DEFAULT '',
    match_pct       INTEGER DEFAULT 0,
    matched_skills  TEXT DEFAULT '[]',
    gaps            TEXT DEFAULT '[]',
    domains         TEXT DEFAULT '[]',
    flags           TEXT DEFAULT '[]',
    description     TEXT DEFAULT '',
    cv_advice       TEXT DEFAULT '{}',
    company_intel   TEXT DEFAULT '{}',
    company_notes   TEXT DEFAULT '',
    first_seen      TEXT,
    last_seen       TEXT,
    status          TEXT DEFAULT 'new',
    applied_date    TEXT DEFAULT '',
    notes           TEXT DEFAULT '',
    updated_at      TEXT DEFAULT '',
    is_link_dead    INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_jobs_fp ON jobs(fp);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE TABLE IF NOT EXISTS tombstones (
    id          TEXT PRIMARY KEY,
    fp          TEXT,
    url         TEXT,
    created_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_tombstones_fp ON tombstones(fp);
CREATE TABLE IF NOT EXISTS runs (
    run_at TEXT, total_raw INTEGER, kept INTEGER, new INTEGER, health TEXT
);
CREATE TABLE IF NOT EXISTS repost_history (
    fp              TEXT PRIMARY KEY,
    company_norm    TEXT,
    title_norm      TEXT,
    first_ever_seen TEXT,
    last_seen       TEXT,
    seen_count      INTEGER DEFAULT 1,
    ghosted_count   INTEGER DEFAULT 0
);
"""


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=30.0, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode = WAL;")
        self.db.execute("PRAGMA busy_timeout = 30000;")
        self._init_db()

    def _init_db(self) -> None:
        self.db.executescript(SCHEMA)
        # Migrate existing schema if any column is missing
        cur = self.db.cursor()
        existing_cols = {row["name"] for row in cur.execute("PRAGMA table_info(jobs)").fetchall()}
        cols_to_add = {
            "location": "TEXT DEFAULT ''",
            "work_mode": "TEXT DEFAULT ''",
            "salary": "TEXT DEFAULT ''",
            "level": "TEXT DEFAULT ''",
            "matched_skills": "TEXT DEFAULT '[]'",
            "gaps": "TEXT DEFAULT '[]'",
            "domains": "TEXT DEFAULT '[]'",
            "flags": "TEXT DEFAULT '[]'",
            "description": "TEXT DEFAULT ''",
            "cv_advice": "TEXT DEFAULT '{}'",
            "company_intel": "TEXT DEFAULT '{}'",
            "company_notes": "TEXT DEFAULT ''",
            "applied_date": "TEXT DEFAULT ''",
            "notes": "TEXT DEFAULT ''",
            "updated_at": "TEXT DEFAULT ''",
            "is_link_dead": "INTEGER DEFAULT 0",
        }
        for col, col_type in cols_to_add.items():
            if col not in existing_cols:
                try:
                    self.db.execute(f"ALTER TABLE jobs ADD COLUMN {col} {col_type}")
                except Exception:
                    pass
        # Backfill repost_history from any existing jobs if not present yet
        self.db.execute("""
            INSERT OR IGNORE INTO repost_history (fp, company_norm, title_norm, first_ever_seen, last_seen, seen_count, ghosted_count)
            SELECT fp, lower(company), lower(title), substr(min(first_seen), 1, 10), substr(max(last_seen), 1, 10), count(*),
                   sum(CASE WHEN status='ghosted' THEN 1 ELSE 0 END)
            FROM jobs
            WHERE fp IS NOT NULL AND fp != ''
            GROUP BY fp
        """)
        self.db.commit()

    def mark_new(self, jobs: list[Job]) -> None:
        cur = self.db.cursor()
        today_str = datetime.now().strftime("%Y-%m-%d")
        for j in jobs:
            fp = fingerprint(j)
            row = cur.execute(
                "SELECT id, first_seen, last_seen, status, notes, applied_date FROM jobs WHERE id=? OR fp=? ORDER BY first_seen LIMIT 1",
                (j.id, fp)
            ).fetchone()
            hist = cur.execute(
                "SELECT first_ever_seen, last_seen, seen_count, ghosted_count FROM repost_history WHERE fp=?",
                (fp,)
            ).fetchone()

            if row:
                j.is_new = False
                j.first_seen = row["first_seen"]
                if row["status"]:
                    setattr(j, "status", row["status"])
                if row["notes"]:
                    setattr(j, "notes", row["notes"])
                if row["applied_date"]:
                    setattr(j, "applied_date", row["applied_date"])
            else:
                j.is_new = True
                j.first_seen = today_str

            repost_count = 1
            ghosted_count = 0
            if hist:
                if hist["first_ever_seen"] and hist["first_ever_seen"] < (j.first_seen or today_str):
                    j.first_seen = hist["first_ever_seen"]
                repost_count = hist["seen_count"] or 1
                ghosted_count = hist["ghosted_count"] or 0
                # If this is a new job ID/URL for an already-seen fingerprint (repost!), or returned after being unseen >= 3 days
                is_new_id_repost = (row is None) or (row["id"] != j.id)
                if is_new_id_repost and hist["last_seen"] != today_str:
                    repost_count += 1
            setattr(j, "repost_count", repost_count)
            setattr(j, "ghosted_count", ghosted_count)

    def save(self, jobs: list[Job], cv_doctor=None) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = self.db.cursor()

        for j in jobs:
            advice_json = "{}"
            if cv_doctor:
                try:
                    advice_data = cv_doctor.analyze(j)
                    advice_json = json.dumps(advice_data, ensure_ascii=False)
                    setattr(j, "cv_advice", advice_data)
                except Exception:
                    pass

            fp = fingerprint(j)
            first_seen = j.first_seen or now[:10]
            status = getattr(j, "status", "new") or "new"
            notes = getattr(j, "notes", "") or ""
            applied_date = getattr(j, "applied_date", "") or ""

            intel_dict = getattr(j, "company_intel", {}) or {}
            intel_json = json.dumps(intel_dict, ensure_ascii=False) if intel_dict else "{}"
            comp_notes = getattr(j, "company_notes", "") or ""

            cur.execute("""
                INSERT INTO jobs (
                    id, fp, title, company, url, source, bucket,
                    location, work_mode, salary, level, match_pct,
                    matched_skills, gaps, domains, flags, description,
                    cv_advice, company_intel, company_notes, first_seen, last_seen, status, applied_date, notes, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    last_seen = excluded.last_seen,
                    match_pct = excluded.match_pct,
                    location = CASE WHEN excluded.location != '' THEN excluded.location ELSE jobs.location END,
                    salary = CASE WHEN excluded.salary != '' THEN excluded.salary ELSE jobs.salary END,
                    level = CASE WHEN excluded.level != '' THEN excluded.level ELSE jobs.level END,
                    matched_skills = excluded.matched_skills,
                    gaps = excluded.gaps,
                    domains = excluded.domains,
                    flags = excluded.flags,
                    description = CASE WHEN excluded.description != '' THEN excluded.description ELSE jobs.description END,
                    cv_advice = CASE WHEN excluded.cv_advice != '{}' THEN excluded.cv_advice ELSE jobs.cv_advice END,
                    company_intel = CASE WHEN excluded.company_intel != '{}' THEN excluded.company_intel ELSE jobs.company_intel END
            """, (
                j.id, fp, j.title, j.company, j.url, j.source, j.bucket,
                j.location, j.work_mode, j.salary, j.level, j.match_pct,
                json.dumps(j.matched_skills, ensure_ascii=False),
                json.dumps(j.gaps, ensure_ascii=False),
                json.dumps(j.domains, ensure_ascii=False),
                json.dumps(j.flags, ensure_ascii=False),
                j.description,
                advice_json,
                intel_json,
                comp_notes,
                first_seen, now, status, applied_date, notes, now
            ))
            repost_cnt = getattr(j, "repost_count", 1) or 1
            cur.execute("""
                INSERT INTO repost_history (fp, company_norm, title_norm, first_ever_seen, last_seen, seen_count, ghosted_count)
                VALUES (?, ?, ?, ?, ?, ?, 0)
                ON CONFLICT(fp) DO UPDATE SET
                    last_seen = excluded.last_seen,
                    seen_count = MAX(repost_history.seen_count, excluded.seen_count)
            """, (fp, norm_company(j.company), norm_title(j.title), first_seen[:10], now[:10], repost_cnt))
        self.db.commit()

    def update_job_status(self, job_id: str, status: str, applied_date: str = "") -> bool:
        """Update triage status (new, shortlisted, applied, interview, offer, rejected, skipped, expired, ghosted)."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = self.db.cursor()
        if status == "applied" and not applied_date:
            applied_date = datetime.now().strftime("%Y-%m-%d")

        cur.execute(
            "UPDATE jobs SET status=?, applied_date=CASE WHEN ? != '' THEN ? ELSE applied_date END, updated_at=? WHERE id=?",
            (status, applied_date, applied_date, now, job_id)
        )
        updated = cur.rowcount > 0
        if updated and status == "ghosted":
            row = cur.execute("SELECT fp FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row and row["fp"]:
                cur.execute(
                    "UPDATE repost_history SET ghosted_count = COALESCE(ghosted_count, 0) + 1 WHERE fp=?",
                    (row["fp"],)
                )
        self.db.commit()
        return updated

    def mark_stale_jobs_as_expired(self, days_unseen: int = 4, shortlist_days_unseen: int = 14) -> int:
        """Mark unacted jobs (or old unseen shortlisted jobs) not seen in recent scans as expired."""
        cutoff = (datetime.now() - timedelta(days=days_unseen)).strftime("%Y-%m-%d %H:%M")
        shortlist_cutoff = (datetime.now() - timedelta(days=shortlist_days_unseen)).strftime("%Y-%m-%d %H:%M")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = self.db.cursor()
        cur.execute(
            """
            UPDATE jobs SET status='expired', is_link_dead=1, updated_at=?
            WHERE ((status='new' OR status='' OR status IS NULL) AND last_seen <= ?)
               OR (status='shortlisted' AND last_seen <= ?)
            """,
            (now_str, cutoff, shortlist_cutoff)
        )
        self.db.commit()
        return cur.rowcount

    def mark_job_as_expired(self, job_id: str, reason: str = "") -> bool:
        """Mark a specific job as expired, but protect shortlisted/applied jobs with a dead link warning."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = self.db.cursor()
        row = cur.execute("SELECT status, flags FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            return False
        status = row["status"] or "new"
        flags = json.loads(row["flags"] or "[]")

        # PROTECT IN-PROGRESS APPLICATIONS (applied/interview/offer): flag dead link instead of hiding them;
        # SHORTLISTED jobs whose link died ARE moved to expired so the shortlist stays clean!
        if status in ("applied", "interview", "offer"):
            warning_flag = "⚠️ Link gốc đã đóng"
            if warning_flag not in flags:
                flags.append(warning_flag)
            cur.execute(
                "UPDATE jobs SET is_link_dead=1, flags=?, updated_at=? WHERE id=?",
                (json.dumps(flags, ensure_ascii=False), now_str, job_id)
            )
            self.db.commit()
            return True
        else:
            cur.execute(
                "UPDATE jobs SET status='expired', is_link_dead=1, updated_at=? WHERE id=?",
                (now_str, job_id)
            )
            self.db.commit()
            return cur.rowcount > 0

    def get_tombstone_ids(self) -> set[str]:
        """Set of job IDs that were purged and must not be re-scraped."""
        cur = self.db.cursor()
        rows = cur.execute("SELECT id FROM tombstones").fetchall()
        return {r[0] for r in rows}

    def get_tombstone_fps(self) -> set[str]:
        """Set of job fingerprints that were purged and must not be re-scraped."""
        cur = self.db.cursor()
        rows = cur.execute("SELECT fp FROM tombstones WHERE fp IS NOT NULL AND fp != ''").fetchall()
        return {r[0] for r in rows}

    def purge_expired_jobs(self) -> int:
        """Purge all status='expired' jobs: saves only id/fp/url into tombstones and deletes full rows from jobs table."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = self.db.cursor()
        rows = cur.execute("SELECT id, fp, url FROM jobs WHERE status='expired'").fetchall()
        if not rows:
            return 0
        cur.executemany(
            "INSERT OR IGNORE INTO tombstones (id, fp, url, created_at) VALUES (?, ?, ?, ?)",
            [(r["id"], r["fp"], r["url"], now_str) for r in rows]
        )
        cur.execute("DELETE FROM jobs WHERE status='expired'")
        self.db.commit()
        try:
            self.db.execute("VACUUM;")
        except Exception:
            pass
        return len(rows)

    def update_job_notes(self, job_id: str, notes: str) -> bool:
        """Update user notes for a job."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = self.db.cursor()
        cur.execute("UPDATE jobs SET notes=?, updated_at=? WHERE id=?", (notes, now, job_id))
        self.db.commit()
        return cur.rowcount > 0

    def update_company_notes(self, job_id: str, company_notes: str, sync_same_company: bool = True) -> bool:
        """Update user research notes for a company."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = self.db.cursor()
        if sync_same_company:
            # Look up company name
            row = cur.execute("SELECT company FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row and row["company"]:
                cur.execute("UPDATE jobs SET company_notes=?, updated_at=? WHERE company=?",
                            (company_notes, now, row["company"]))
                self.db.commit()
                return True
        cur.execute("UPDATE jobs SET company_notes=?, updated_at=? WHERE id=?",
                    (company_notes, now, job_id))
        self.db.commit()
        return cur.rowcount > 0

    def update_company_intel(self, job_id: str, intel: dict) -> bool:
        """Cache company intel analysis."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = self.db.cursor()
        cur.execute("UPDATE jobs SET company_intel=?, updated_at=? WHERE id=?",
                    (json.dumps(intel, ensure_ascii=False), now, job_id))
        self.db.commit()
        return cur.rowcount > 0

    def update_cv_advice(self, job_id: str, advice_dict: dict[str, Any]) -> bool:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = self.db.cursor()
        cur.execute("UPDATE jobs SET cv_advice=?, updated_at=? WHERE id=?",
                    (json.dumps(advice_dict, ensure_ascii=False), now, job_id))
        self.db.commit()
        return cur.rowcount > 0

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def get_all_jobs(self,
                     status_filter: Optional[str] = None,
                     bucket_filter: Optional[str] = None,
                     search: Optional[str] = None,
                     limit: int = 500) -> list[dict[str, Any]]:
        query = "SELECT * FROM jobs WHERE 1=1"
        params: list[Any] = []

        if status_filter and status_filter != "all":
            if status_filter == "new":
                query += " AND (status='new' OR status='' OR status IS NULL)"
            elif status_filter == "active":
                query += " AND status NOT IN ('skipped', 'rejected', 'ghosted')"
            else:
                query += " AND status=?"
                params.append(status_filter)

        if bucket_filter and bucket_filter != "all":
            query += " AND bucket=?"
            params.append(bucket_filter)

        if search:
            query += " AND (title LIKE ? OR company LIKE ? OR matched_skills LIKE ? OR notes LIKE ?)"
            s_param = f"%{search}%"
            params.extend([s_param, s_param, s_param, s_param])

        query += " ORDER BY match_pct DESC, first_seen DESC LIMIT ?"
        params.append(limit)

        rows = self.db.execute(query, params).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_stats(self) -> dict[str, int]:
        cur = self.db.cursor()
        total = cur.execute("SELECT count(*) FROM jobs").fetchone()[0]
        new_cnt = cur.execute("SELECT count(*) FROM jobs WHERE (status='new' OR status='' OR status IS NULL)").fetchone()[0]
        shortlisted = cur.execute("SELECT count(*) FROM jobs WHERE status='shortlisted'").fetchone()[0]
        applied = cur.execute("SELECT count(*) FROM jobs WHERE status='applied'").fetchone()[0]
        interview = cur.execute("SELECT count(*) FROM jobs WHERE status='interview'").fetchone()[0]
        offer = cur.execute("SELECT count(*) FROM jobs WHERE status='offer'").fetchone()[0]
        skipped = cur.execute("SELECT count(*) FROM jobs WHERE status='skipped'").fetchone()[0]
        expired = cur.execute("SELECT count(*) FROM jobs WHERE status='expired'").fetchone()[0]
        ghosted = cur.execute("SELECT count(*) FROM jobs WHERE status='ghosted'").fetchone()[0]

        # Check follow-ups (>7 days since applied)
        cur_date = datetime.now().date()
        follow_up_cnt = 0
        applied_rows = cur.execute("SELECT applied_date FROM jobs WHERE status='applied' AND applied_date != ''").fetchall()
        for r in applied_rows:
            try:
                ad = datetime.strptime(r["applied_date"], "%Y-%m-%d").date()
                if (cur_date - ad).days >= 7:
                    follow_up_cnt += 1
            except Exception:
                pass

        return {
            "total": total,
            "new": new_cnt,
            "shortlisted": shortlisted,
            "applied": applied,
            "interview": interview,
            "offer": offer,
            "skipped": skipped,
            "expired": expired,
            "ghosted": ghosted,
            "needs_follow_up": follow_up_cnt
        }

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for key in ["matched_skills", "gaps", "domains", "flags"]:
            if d.get(key):
                try:
                    d[key] = json.loads(d[key])
                except Exception:
                    d[key] = []
            else:
                d[key] = []

        if d.get("cv_advice"):
            try:
                d["cv_advice"] = json.loads(d["cv_advice"])
            except Exception:
                d["cv_advice"] = {}
        else:
            d["cv_advice"] = {}

        if d.get("company_intel"):
            try:
                d["company_intel"] = json.loads(d["company_intel"])
            except Exception:
                d["company_intel"] = {}
        else:
            d["company_intel"] = {}

        if "company_notes" not in d or d["company_notes"] is None:
            d["company_notes"] = ""

        # Compute days since applied
        d["days_since_applied"] = None
        d["needs_follow_up"] = False
        if d.get("status") == "applied" and d.get("applied_date"):
            try:
                ad = datetime.strptime(d["applied_date"][:10], "%Y-%m-%d").date()
                days = (datetime.now().date() - ad).days
                d["days_since_applied"] = days
                if days >= 7:
                    d["needs_follow_up"] = True
            except Exception:
                pass

        # Compute days unseen & expiration flag
        d["days_unseen"] = 0
        d["is_expired"] = (d.get("status") == "expired")
        d["is_link_dead"] = bool(d.get("is_link_dead", 0))
        if d.get("last_seen"):
            try:
                ls_date = datetime.strptime(d["last_seen"][:10], "%Y-%m-%d").date()
                d["days_unseen"] = (datetime.now().date() - ls_date).days
                if d["days_unseen"] >= 4 and d.get("status") in ("new", "", None):
                    d["is_expired"] = True
            except Exception:
                pass

        return d

    def log_run(self, total_raw: int, kept: int, new: int, health: str) -> None:
        self.db.execute("INSERT INTO runs VALUES (?,?,?,?,?)",
                        (datetime.now().isoformat(timespec="seconds"), total_raw, kept, new, health))
        self.db.commit()

    def close(self) -> None:
        self.db.close()
