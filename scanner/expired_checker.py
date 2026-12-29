"""Expired job detection and link health checker."""
from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

try:
    from curl_cffi import requests as curl_requests
except ImportError:
    import requests as curl_requests  # type: ignore

log = logging.getLogger("scanner.expired")

EXPIRED_PHRASES = [
    r"việc\s*làm\s*(?:này\s*)?đã\s*hết\s*hạn",
    r"tin\s*tuyển\s*dụng\s*đã\s*hết\s*hạn",
    r"hết\s*hạn\s*nộp\s*hồ\s*sơ",
    r"ngừng\s*nhận\s*hồ\s*sơ",
    r"tạm\s*dừng\s*tuyển\s*dụng",
    r"đã\s*tuyển\s*đủ",
    r"no\s*longer\s*accepting\s*applications",
    r"this\s*job\s*(?:is\s*)?(?:closed|expired|no\s*longer\s*available)",
    r"job\s*posting\s*(?:has\s*)?expired",
    r"position\s*has\s*been\s*filled",
    r"nội\s*dung\s*này\s*hiện\s*không\s*khả\s*dụng",
    r"this\s*content\s*isn['’]t\s*available",
]

EXPIRED_RE = re.compile("|".join(EXPIRED_PHRASES), re.I)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}


def check_single_url_status(url: str, timeout: int = 6) -> tuple[bool, str]:
    """Checks if a job URL is 404, dead, or contains expired text.

    Returns:
        (is_expired: bool, reason: str)
    """
    if not url or not url.startswith("http"):
        return False, ""

    try:
        r = curl_requests.get(url, headers=HEADERS, impersonate="chrome120", timeout=timeout, allow_redirects=True)
        # 1. HTTP Status Check
        if r.status_code in (404, 410):
            return True, f"HTTP {r.status_code} (Trang không tồn tại)"

        # 2. Redirected to generic listing / company directory
        final_url = str(r.url).lower()
        if "itviec.com" in url and "/it-jobs/" in url and "/it-jobs/" not in final_url:
            return True, "Chuyển hướng trang chủ ITviec (Tin đã gỡ)"
        if "vietnamworks.com" in url and "danh-sach-cong-ty" in final_url:
            return True, "Chuyển hướng danh sách công ty (Tin đã đóng)"

        # 3. Text Phrase Check
        text = r.text[:80000]  # scan first 80KB
        m = EXPIRED_RE.search(text)
        if m:
            hit = m.group(0)
            return True, f"Phát hiện thông báo hết hạn: '{hit}'"

    except Exception as e:
        log.debug("Error checking URL %s: %s", url, e)

    return False, ""


def check_jobs_expiration_batch(jobs: list[dict[str, Any]], max_workers: int = 6) -> dict[str, str]:
    """Batch checks job URLs for expiration signals.

    Returns:
        mapping: {job_id: expired_reason}
    """
    results: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_id = {
            executor.submit(check_single_url_status, j.get("url", "")): j["id"]
            for j in jobs
            if j.get("url") and j.get("status") not in ("skipped", "expired")
        }
        for fut in as_completed(future_to_id):
            job_id = future_to_id[fut]
            try:
                is_expired, reason = fut.result()
                if is_expired:
                    results[job_id] = reason
            except Exception:
                pass

    return results
