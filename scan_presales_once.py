"""Read-only one-off scan for Pre-Sales / Implementation / Tech Sales / L2-L3 Support jobs in HCMC."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from scanner.dedupe import dedupe
from scanner.sources.common import Http
from scanner.sources.itviec_direct import scrape_itviec_direct
from scanner.sources.jobspy_src import jobspy_source

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

KEYWORDS = [
    "Presales Engineer",
    "Pre-sales",
    "Sales Engineer",
    "Implementation Engineer",
    "Technical Support Engineer",
    "IT Sales",
]

DROP_SENIOR_TITLE = ("senior", "sr.", "head of", "director", "vp ", "chief", "manager", "principal")


def main() -> None:
    http = Http(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36", timeout=20)
    raw = []

    print("[1/2] Scanning ITViec...")
    try:
        raw.extend(scrape_itviec_direct({"keywords": ["Presales", "Pre-sales", "IT Sales", "Technical Support", "Implementation"]}, http))
    except Exception as e:
        print("ITViec error:", e)

    print("[2/2] Scanning LinkedIn & Indeed VN (past 14 days)...")
    try:
        raw.extend(jobspy_source({
            "sites": ["linkedin", "indeed"],
            "location": "Ho Chi Minh City, Vietnam",
            "indeed_location": "Ho Chi Minh City",
            "country_indeed": "Vietnam",
            "results_per_term": 15,
            "linkedin_remote": False,
            "keywords": KEYWORDS,
        }, http, max_age_days=14))
    except Exception as e:
        print("JobSpy error:", e)

    jobs = dedupe(raw)
    print(f"\nTotal unique raw jobs collected: {len(jobs)}")

    # Filter out obvious non-matching senior manager/director roles and keep relevant titles
    kept = []
    for j in jobs:
        t_low = j.title.lower()
        if any(bad in t_low for bad in DROP_SENIOR_TITLE):
            continue
        if any(k in t_low for k in ("sale", "presale", "pre-sale", "solution", "implement", "support", "business development", "customer success", "deployment", "consultant")):
            kept.append(j)

    out_md = Path(r"d:\job_scanner\reports\presales_leads.md")
    out_md.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Pre-Sales / Implementation / Tech Sales Leads (HCMC)\n\n"]
    for i, j in enumerate(kept, 1):
        lines.append(f"{i}. **{j.title}** — *{j.company}* ({j.source}, {j.location or 'HCMC'}, {j.salary or 'Negotiable'})\n   - {j.url}\n")
    out_md.write_text("".join(lines), encoding="utf-8")

    print(f"Filtered relevant junior/mid leads: {len(kept)} (saved to {out_md})")
    for i, j in enumerate(kept[:25], 1):
        print(f"{i:2d}. [{j.source}] {j.title} @ {j.company} | {j.salary or '-'} | {j.url}")


if __name__ == "__main__":
    main()
