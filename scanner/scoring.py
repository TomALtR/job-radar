"""Score each job against profile.yaml (skills, domains, title, level, penalties)."""
from __future__ import annotations

from datetime import datetime
import re

from .company_intel import CompanyIntelAnalyzer
from .filters import term_regex
from .models import BUCKET_FREELANCE, BUCKET_REMOTE, Job

YEARS_RE = re.compile(
    r"(\d{1,2})\s*(?:\+|plus)?\s*(?:[-–~]|to)?\s*(\d{1,2})?\s*\+?\s*(?:years?|yrs?|năm)", re.I)
JUNIOR_RE = re.compile(r"\b(junior|fresher|entry[- ]level|graduate|jr\.?)\b", re.I)
MID_RE = re.compile(r"\b(middle|mid[- ]level|intermediate)\b", re.I)
SENIOR_RE = re.compile(r"\b(senior|sr|sr\.|lead|principal|staff|expert|manager|architect|director)\b", re.I)

TITLE_BONUS = [
    (re.compile(r"automation|sdet|software development engineer in test|devtest", re.I), 5, "Automation/SDET"),
    (re.compile(r"(qa|quality|test|qc)\s*(engineer|analyst)", re.I), 3, "QA Engineer"),
    (re.compile(r"tester|kiểm thử|\bqc\b|\bqa\b", re.I), 1, "Tester"),
]


def min_years(text: str) -> int | None:
    found = []
    for m in YEARS_RE.finditer(text):
        n = int(m.group(1))
        if 0 < n <= 15:
            found.append(n)
    return min(found) if found else None


class Scorer:
    def __init__(self, profile: dict):
        self.skill_groups = []
        for name, grp in (profile.get("skills") or {}).items():
            w = grp.get("weight", 1)
            self.skill_groups.append([(s, term_regex(s), w) for s in grp.get("items", [])])
        dom = profile.get("domains") or {}
        self.domain_w = dom.get("weight", 2)
        self.domains = {k: [term_regex(t) for t in v] for k, v in (dom.get("items") or {}).items()}
        self.growth = [(s, term_regex(s)) for s in profile.get("growth_skills", [])]
        self.penalties = [(term_regex(k), int(v), k) for k, v in (profile.get("penalize_keywords") or {}).items()]
        yp = profile.get("years_penalty") or {}
        self.years_threshold = yp.get("threshold", 5)
        self.years_points = yp.get("points", -15)
        self.geo_points = profile.get("remote_geo_penalty", -8)
        self.full_score = profile.get("score_for_100pct", 25)
        self.ghost_days = profile.get("ghost_job_days_threshold", 14)
        self.ghost_penalty = profile.get("ghost_job_penalty", -8)
        self.ghost_repost_penalty = profile.get("ghost_repost_penalty", -8)
        default_ghost_kws = [
            "future roles", "talent pool", "talent pipeline",
            "always hiring", "continuous recruitment", "tuyển liên tục", "headhunter"
        ]
        self.ghost_keywords = [
            (k, term_regex(k)) for k in (profile.get("ghost_keywords") or default_ghost_kws)
        ]
        self.intel_analyzer = CompanyIntelAnalyzer()

    def score(self, job: Job) -> Job:
        # Step 1: Evaluate company reputation / scandals ("phốt") & JD red flags FIRST
        intel = getattr(job, "company_intel", None)
        if not isinstance(intel, dict) or not intel or "scandal_penalty" not in intel:
            intel = self.intel_analyzer.analyze(
                company=job.company,
                title=job.title,
                description=job.description,
                location=job.location,
            )
            setattr(job, "company_intel", intel)

        text = f"{job.title} \n {job.description}"
        s = 0.0

        # title
        for rx, pts, _ in TITLE_BONUS:
            if rx.search(job.title):
                s += pts
                break

        # skills (each skill counted once, highest weight wins)
        matched: dict[str, int] = {}
        for group in self.skill_groups:
            for name, rx, w in group:
                if name not in matched and rx.search(text):
                    matched[name] = w
        s += sum(matched.values())
        job.matched_skills = sorted(matched, key=lambda k: -matched[k])

        # domains
        job.domains = [d for d, rxs in self.domains.items() if any(r.search(text) for r in rxs)]
        s += self.domain_w * len(job.domains)

        # gaps (not scored, just shown)
        job.gaps = [n for n, rx in self.growth if rx.search(text)]

        # level
        yrs = min_years(text)
        if SENIOR_RE.search(job.title):
            job.level = "Senior"
        elif JUNIOR_RE.search(text):
            job.level = "Junior"
        elif MID_RE.search(text):
            job.level = "Mid"
        elif yrs is not None:
            job.level = "Junior" if yrs <= 2 else ("Mid" if yrs < self.years_threshold else "Senior")
        else:
            job.level = "?"

        if yrs is not None and yrs >= self.years_threshold:
            s += self.years_points
            job.flags.append(f"{yrs}+ yrs required")

        if job.level == "Senior":
            s -= 15
            if "Senior role" not in job.flags:
                job.flags.append("Senior role")
        elif job.level == "Junior" and job.bucket != BUCKET_FREELANCE:
            s += 2  # good fit for 2 yrs experience
        elif job.level == "Mid":
            s += 2

        # penalties
        for rx, pts, label in self.penalties:
            if rx.search(text):
                s += pts
                job.flags.append(label)

        # remote geo
        if job.bucket == BUCKET_REMOTE and job.geo_restriction:
            s += self.geo_points
            job.flags.append(job.geo_restriction)

        # Ghost job / Evergreen / Repost / Previously-Ghosted detection
        if getattr(job, "first_seen", None):
            try:
                fs_dt = datetime.strptime(str(job.first_seen)[:10], "%Y-%m-%d").date()
                days_active = (datetime.now().date() - fs_dt).days
                if days_active >= self.ghost_days:
                    s += self.ghost_penalty
                    ghost_label = f"👻 Ghost Job (>{days_active}d)"
                    if ghost_label not in job.flags:
                        job.flags.append(ghost_label)
            except Exception:
                pass

        repost_cnt = getattr(job, "repost_count", 1) or 1
        if repost_cnt >= 2:
            s += self.ghost_repost_penalty
            repost_label = f"♻️ Reposted ({repost_cnt}x)"
            if repost_label not in job.flags:
                job.flags.append(repost_label)

        header_text = f"{job.title} \n {job.company} \n {job.description[:600]}"
        if any(rx.search(header_text) for _, rx in self.ghost_keywords):
            s -= 6
            ev_label = "⚠️ Evergreen / Agency Pool"
            if ev_label not in job.flags:
                job.flags.append(ev_label)

        ghosted_cnt = getattr(job, "ghosted_count", 0) or 0
        if ghosted_cnt > 0:
            s -= 12
            gh_label = "🚫 Từng bị Ghost"
            if gh_label not in job.flags:
                job.flags.append(gh_label)

        # Apply company reputation / scandal ("phốt") & toxic JD red-flag penalty
        scandal_pen = float(intel.get("scandal_penalty", 0) or 0)
        if scandal_pen != 0:
            s += scandal_pen

        trust_lvl = intel.get("trust_level", "neutral")
        rep_lvl = intel.get("reputation_level", "neutral")
        rep_badge = intel.get("reputation_badge", "")
        if trust_lvl == "danger":
            fl = rep_badge or "🚨 Red Flag / Phốt nặng"
            if fl not in job.flags:
                job.flags.append(fl)
        elif trust_lvl == "warning" and scandal_pen < 0:
            fl = rep_badge or "⚠️ Cảnh báo Phốt / Review"
            if fl not in job.flags:
                job.flags.append(fl)
        elif rep_lvl == "caution" and scandal_pen < 0:
            fl = rep_badge or "🟡 Lưu ý Review Cty"
            if fl not in job.flags:
                job.flags.append(fl)

        job.score = round(s, 1)
        raw_pct = max(0, min(100, round(100 * s / self.full_score)))
        # Hard cap: Senior positions, excessive YOE, or danger/scam/scandal red flags cannot rank high
        if job.level == "Senior" or (yrs is not None and yrs >= self.years_threshold):
            raw_pct = min(raw_pct, 35)
        if trust_lvl == "danger":
            raw_pct = min(raw_pct, 25)
        job.match_pct = raw_pct
        return job
