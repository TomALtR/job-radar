"""Direct Vietnam IT job board APIs (TopDev & VietnamWorks) without Docker."""
from __future__ import annotations

import logging
from datetime import datetime

from ..models import BUCKET_VN, Job, strip_html
from .common import Http, from_iso

log = logging.getLogger("scanner.vn_direct")


def _parse_topdev_dt(pub: dict | None) -> datetime | None:
    if not isinstance(pub, dict):
        return None
    raw = pub.get("datetime") or ""
    for fmt in ("%H:%M:%S %d-%m-%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(raw.strip(), fmt)
        except ValueError:
            pass
    d = pub.get("date") or ""
    try:
        return datetime.strptime(d.strip(), "%d-%m-%Y")
    except ValueError:
        return None


def topdev_direct(cfg: dict, http: Http) -> list[Job]:
    """Fetch QA/Tester/Support roles directly from TopDev public JSON API."""
    keywords = cfg.get("keywords", ["QA Automation", "Tester", "QC", "SDET", "Technical Support"])
    jobs: list[Job] = []
    seen: set[str] = set()
    fields = "id,title,company,slug,salary,addresses,skills_arr,job_types_str,published,detail_url,content"

    for kw in keywords:
        try:
            data = http.json(
                "https://api.topdev.vn/td/v2/jobs",
                params={"fields[job]": fields, "keyword": kw, "page": 1, "limit": 20, "locale": "vi_VN"},
            )
            for item in data.get("data", []):
                url = item.get("detail_url") or ""
                if not url or url in seen:
                    continue
                seen.add(url)
                comp_obj = item.get("company") or {}
                company = (comp_obj.get("display_name") or "").strip()
                addr_obj = item.get("addresses") or {}
                loc = addr_obj.get("full_addresses") or addr_obj.get("short_addresses") or ""
                if isinstance(loc, list):
                    loc = ", ".join(str(x) for x in loc if x)
                sal_obj = item.get("salary") or {}
                salary = ""
                if isinstance(sal_obj, dict):
                    salary = sal_obj.get("value") or ""
                elif isinstance(sal_obj, str):
                    salary = sal_obj
                if salary and ("thương lượng" in salary.lower() or "negotiable" in salary.lower()):
                    salary = ""
                skills = item.get("skills_arr") or []
                jtypes = item.get("job_types_str") or ""
                work_mode = "remote" if "remote" in jtypes.lower() else ("hybrid" if "hybrid" in jtypes.lower() else "onsite")
                desc = strip_html(item.get("content") or "")
                if skills:
                    desc = f"{desc} Skills: {', '.join(str(s) for s in skills)}".strip()
                jobs.append(Job(
                    title=(item.get("title") or "").strip(),
                    company=company,
                    url=url,
                    source="topdev",
                    bucket=BUCKET_VN,
                    location=str(loc) or "Ho Chi Minh City",
                    work_mode=work_mode,
                    salary=str(salary),
                    posted_at=_parse_topdev_dt(item.get("published")),
                    description=desc,
                ))
        except Exception as e:
            log.warning("topdev '%s' failed: %s", kw, e)
    return jobs


def vietnamworks_direct(cfg: dict, http: Http) -> list[Job]:
    """Fetch HCMC IT QA/Tester/Support jobs directly from VietnamWorks search API."""
    keywords = cfg.get("keywords", ["QA Automation", "QA Engineer", "Tester", "QC Engineer", "SDET", "Technical Support"])
    jobs: list[Job] = []
    seen: set[str] = set()
    api_url = "https://ms.vietnamworks.com/job-search/v1.0/search"

    for kw in keywords:
        try:
            r = http.s.post(
                api_url,
                json={
                    "query": kw,
                    "hitsPerPage": 25,
                    "page": 0,
                    "filter": [{"field": "workingLocations.cityId", "value": "29"}],  # 29 = Ho Chi Minh
                },
                timeout=http.timeout,
            )
            r.raise_for_status()
            data = r.json()
            for item in data.get("data", []):
                url = item.get("jobUrl") or ""
                if not url or url in seen:
                    continue
                seen.add(url)
                locs = item.get("workingLocations") or []
                loc_str = ", ".join(str(l.get("cityNameVI") or l.get("cityName") or "") for l in locs if isinstance(l, dict)) or "Hồ Chí Minh"
                skills = [s.get("skillName", "") for s in (item.get("skills") or []) if isinstance(s, dict) and s.get("skillName")]
                inds = [i.get("industryV3Name", "") for i in (item.get("industriesV3") or []) if isinstance(i, dict)]
                desc_html = f"{item.get('jobDescription') or ''} {item.get('jobRequirement') or ''}"
                desc = strip_html(desc_html)
                if skills:
                    desc = f"{desc} Skills: {', '.join(skills)}"
                if inds:
                    desc = f"{desc} Industry: {', '.join(inds)}"
                sal = (item.get("prettySalary") or "").strip()
                if "thương lượng" in sal.lower() or "negotiable" in sal.lower():
                    sal = ""
                work_mode = "remote" if "remote" in desc.lower() else ("hybrid" if "hybrid" in desc.lower() else "onsite")
                jobs.append(Job(
                    title=(item.get("jobTitle") or "").strip(),
                    company=(item.get("companyName") or "").strip(),
                    url=url,
                    source="vietnamworks",
                    bucket=BUCKET_VN,
                    location=loc_str,
                    work_mode=work_mode,
                    salary=sal,
                    posted_at=from_iso(item.get("approvedOn") or item.get("createdOn")),
                    description=desc.strip(),
                ))
        except Exception as e:
            log.warning("vietnamworks '%s' failed: %s", kw, e)
    return jobs
