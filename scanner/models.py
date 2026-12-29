"""Core data model shared by every source and pipeline stage."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

BUCKET_VN = "vn"
BUCKET_REMOTE = "remote"
BUCKET_FREELANCE = "freelance"


def normalize_url(url: str) -> str:
    """Strip query/fragment and trailing slash so the same job hashes equally."""
    if not url:
        return ""
    parts = urlsplit(url.strip())
    keep_query = parts.query if "indeed.com" in parts.netloc or "jl=" in parts.query else ""
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), keep_query, ""))


def strip_html(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;|&#160;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class Job:
    title: str
    company: str
    url: str
    source: str
    bucket: str
    location: str = ""
    work_mode: str = ""            # onsite | hybrid | remote
    salary: str = ""
    posted_at: Optional[datetime] = None
    description: str = ""
    geo_restriction: str = ""      # e.g. "USA only" for remote jobs

    # filled by the pipeline
    extra_sources: list[str] = field(default_factory=list)
    extra_urls: list[str] = field(default_factory=list)
    score: float = 0.0
    match_pct: int = 0
    matched_skills: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    level: str = ""
    flags: list[str] = field(default_factory=list)
    is_new: bool = True
    first_seen: Optional[str] = None

    @property
    def id(self) -> str:
        return hashlib.sha1(normalize_url(self.url).encode()).hexdigest()[:16]

    @property
    def all_sources(self) -> list[str]:
        return [self.source] + [s for s in self.extra_sources if s != self.source]

    @property
    def posted_str(self) -> str:
        return self.posted_at.strftime("%Y-%m-%d") if self.posted_at else ""
