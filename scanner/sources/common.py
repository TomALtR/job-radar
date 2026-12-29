"""Shared helpers for source collectors."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

import requests

log = logging.getLogger("scanner.sources")

# Locations a Vietnam-based remote worker can usually apply from
OPEN_GEO_WORDS = (
    "anywhere", "worldwide", "global", "remote", "apac", "asia", "vietnam",
    "viet nam", "southeast asia", "sea", "emea & apac", "international",
    "utc+7", "gmt+7", "utc+8", "all regions",
)


class Http:
    """Thin requests wrapper with a shared session, UA and retry."""

    def __init__(self, user_agent: str, timeout: int = 30):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": user_agent, "Accept": "application/json, */*"})
        self.timeout = timeout

    def get(self, url: str, params: dict | None = None, retries: int = 2, **kw) -> requests.Response:
        last: Exception | None = None
        for attempt in range(retries + 1):
            try:
                r = self.s.get(url, params=params, timeout=kw.pop("timeout", self.timeout), **kw)
                if r.status_code in (429, 502, 503) and attempt < retries:
                    time.sleep(2 * (attempt + 1))
                    continue
                r.raise_for_status()
                return r
            except requests.RequestException as e:
                last = e
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
        raise last  # type: ignore[misc]

    def json(self, url: str, params: dict | None = None, **kw) -> Any:
        return self.get(url, params=params, **kw).json()


def geo_restriction(locations: list[str] | str | None) -> str:
    """Return '' if a remote job is open to Vietnam, else a short restriction label."""
    if not locations:
        return ""
    if isinstance(locations, str):
        locations = [locations]
    joined = ", ".join(l.strip() for l in locations if l and l.strip())
    if not joined:
        return ""
    low = joined.lower()
    if any(w in low for w in OPEN_GEO_WORDS):
        return ""
    return f"{joined[:60]} only"


def from_epoch(ts: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError, OSError):
        return None


def from_iso(s: Any) -> datetime | None:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
    except ValueError:
        return None


def money(lo: Any, hi: Any, cur: str = "USD", period: str = "") -> str:
    def f(v):
        try:
            v = float(v)
            return f"{v:,.0f}" if v else ""
        except (TypeError, ValueError):
            return ""
    lo_s, hi_s = f(lo), f(hi)
    if not lo_s and not hi_s:
        return ""
    rng = f"{lo_s}–{hi_s}" if lo_s and hi_s and lo_s != hi_s else (lo_s or hi_s)
    return f"{rng} {cur or ''}{('/' + period) if period else ''}".strip()
