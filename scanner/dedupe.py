"""Deduplicate jobs across sources (exact URL, then fuzzy company+title)."""
from __future__ import annotations

import re

from rapidfuzz import fuzz

from .models import Job, normalize_url

COMPANY_NOISE = re.compile(
    r"\b(co\.?|ltd\.?|llc|inc\.?|jsc|corp(oration)?|company|limited|vietnam|viet nam|việt nam|"
    r"technology|technologies|solutions?|group|pte|công ty|tnhh|cổ phần)\b|[^\w\s]", re.I)
TITLE_NOISE = re.compile(r"\[.*?\]|\(.*?\)|\b(hcm|hcmc|ho chi minh|urgent|hot|gấp|remote)\b|[^\w\s]", re.I)


def norm_company(c: str) -> str:
    return " ".join(COMPANY_NOISE.sub(" ", (c or "").lower()).split())


def norm_title(t: str) -> str:
    return " ".join(TITLE_NOISE.sub(" ", (t or "").lower()).split())


def fingerprint(job: Job) -> str:
    return f"{norm_company(job.company)}|{norm_title(job.title)}"


def _merge(keep: Job, other: Job) -> None:
    if other.source not in keep.all_sources:
        keep.extra_sources.append(other.source)
        keep.extra_urls.append(other.url)
    if len(other.description) > len(keep.description):
        keep.description = other.description
    keep.salary = keep.salary or other.salary
    keep.location = keep.location or other.location
    if other.posted_at and (not keep.posted_at or other.posted_at > keep.posted_at):
        keep.posted_at = other.posted_at


def dedupe(jobs: list[Job], threshold: int = 90) -> list[Job]:
    by_url: dict[str, Job] = {}
    for j in jobs:
        key = normalize_url(j.url)
        if key in by_url:
            _merge(by_url[key], j)
        else:
            by_url[key] = j

    result: list[Job] = []
    buckets: dict[str, list[Job]] = {}
    for j in by_url.values():
        comp = norm_company(j.company)
        title = norm_title(j.title)
        dup = None
        for cand in buckets.get(comp, []) if comp else []:
            if fuzz.token_set_ratio(title, norm_title(cand.title)) >= threshold:
                dup = cand
                break
        if dup:
            _merge(dup, j)
        else:
            result.append(j)
            buckets.setdefault(comp, []).append(j)
    return result
