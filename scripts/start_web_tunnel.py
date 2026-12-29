"""Standalone launcher for QA Job Radar Dashboard + Cloudflare Quick Tunnel.
Runs completely independently of Antigravity / IDE sessions.
"""
from __future__ import annotations

import argparse
import os
import re
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = ROOT / "logs"
LOGS_DIR.mkdir(exist_ok=True)

VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
VENV_PYTHONW = ROOT / ".venv" / "Scripts" / "pythonw.exe"
SERVER_SCRIPT = ROOT / "server.py"
CLOUDFLARED = ROOT / "cloudflared.exe"
TUNNEL_LOG = LOGS_DIR / "cloudflared.log"
TUNNEL_URL_FILE = LOGS_DIR / "tunnel_url.txt"
SERVER_LOG = LOGS_DIR / "server.log"

PORT = int(os.environ.get("PORT", 5000))
LOCAL_URL = f"http://127.0.0.1:{PORT}"

DETACHED_FLAGS = (
    getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
    | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
)


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def is_url_alive(url: str, timeout: float = 5.0) -> bool:
    try:
        r = requests.get(url, timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False


def doh_resolved(host: str) -> bool:
    try:
        r = requests.get(
            "https://cloudflare-dns.com/dns-query",
            params={"name": host, "type": "A"},
            headers={"Accept": "application/dns-json"},
            timeout=6,
        )
        return r.status_code == 200 and r.json().get("Status") == 0
    except Exception:
        return False


def ensure_server() -> bool:
    if is_url_alive(LOCAL_URL, timeout=2.5):
        print(f"[OK] Dashboard server already running at {LOCAL_URL}")
        return True

    py_exe = VENV_PYTHONW if VENV_PYTHONW.exists() else VENV_PYTHON
    if not py_exe.exists():
        print(f"[ERR] Python venv not found: {VENV_PYTHON}")
        return False

    print("[..] Starting QA Job Radar Dashboard server in background...")
    with open(SERVER_LOG, "a", encoding="utf-8") as logf:
        subprocess.Popen(
            [str(py_exe), str(SERVER_SCRIPT)],
            cwd=str(ROOT),
            stdout=logf,
            stderr=logf,
            stdin=subprocess.DEVNULL,
            creationflags=DETACHED_FLAGS,
            close_fds=True,
        )

    for _ in range(25):
        if is_url_alive(LOCAL_URL, timeout=2.0):
            print(f"[OK] Dashboard server ready at {LOCAL_URL}")
            return True
        time.sleep(0.5)

    print("[ERR] Dashboard server failed to respond on port 5000. Check logs\\server.log")
    return False


def kill_existing_cloudflared() -> None:
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "cloudflared.exe"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except Exception:
        pass


def ensure_tunnel(force_restart: bool = False) -> str:
    if not CLOUDFLARED.exists():
        print(f"[WARN] cloudflared.exe not found at {CLOUDFLARED}; skipping public tunnel.")
        return ""

    if not force_restart and TUNNEL_URL_FILE.exists():
        saved = TUNNEL_URL_FILE.read_text(encoding="utf-8").strip()
        if saved.startswith("https://") and is_url_alive(saved, timeout=5.0):
            print(f"[OK] Existing Cloudflare Tunnel is live: {saved}")
            return saved

    kill_existing_cloudflared()
    time.sleep(0.5)

    if TUNNEL_LOG.exists():
        try:
            TUNNEL_LOG.unlink()
        except Exception:
            pass

    print("[..] Starting Cloudflare Quick Tunnel in background...")
    logf = open(TUNNEL_LOG, "w", encoding="utf-8")
    subprocess.Popen(
        [str(CLOUDFLARED), "tunnel", "--url", LOCAL_URL],
        cwd=str(ROOT),
        stdout=logf,
        stderr=logf,
        stdin=subprocess.DEVNULL,
        creationflags=DETACHED_FLAGS,
        close_fds=True,
    )

    url = ""
    for _ in range(25):
        if TUNNEL_LOG.exists():
            txt = TUNNEL_LOG.read_text(encoding="utf-8", errors="ignore")
            if "status 429" in txt or "provisioning failed" in txt:
                print("[WARN] Cloudflare quick tunnel rate-limited (429). Try again in a few minutes.")
                return ""
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", txt)
            if m:
                url = m.group(0)
                break
        time.sleep(1.0)

    if not url:
        print("[WARN] Timed out waiting for Cloudflare Tunnel URL. Check logs\\cloudflared.log")
        return ""

    host = url.replace("https://", "")
    for _ in range(10):
        if doh_resolved(host) and is_url_alive(url, timeout=6.0):
            break
        time.sleep(1.5)

    TUNNEL_URL_FILE.write_text(url + "\n", encoding="utf-8")
    print(f"[OK] Public Cloudflare Tunnel ready: {url}")
    return url


def copy_to_clipboard(text: str) -> bool:
    if not text:
        return False
    try:
        p = subprocess.Popen(["clip"], stdin=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        p.communicate(input=text.encode("utf-8"))
        return p.returncode == 0
    except Exception:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Start QA Job Radar web server + Cloudflare tunnel.")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically.")
    parser.add_argument("--no-tunnel", action="store_true", help="Only start local server without Cloudflare tunnel.")
    parser.add_argument("--restart-tunnel", action="store_true", help="Force a fresh Cloudflare quick tunnel.")
    args = parser.parse_args()

    if not ensure_server():
        return 1

    public_url = ""
    if not args.no_tunnel:
        public_url = ensure_tunnel(force_restart=args.restart_tunnel)

    lan_url = f"http://{get_lan_ip()}:{PORT}"

    print("\n========================================================")
    print("  QA JOB RADAR & CV DOCTOR — STANDALONE MODE (NO AGY)")
    print("========================================================")
    print(f"  PC (Local)   : {LOCAL_URL}")
    print(f"  Wi-Fi (LAN)  : {lan_url}")
    if public_url:
        copied = copy_to_clipboard(public_url)
        note = "  (da copy vao Clipboard!)" if copied else ""
        print(f"  Public (4G)  : {public_url}{note}")
    else:
        print("  Public (4G)  : [chua tao duoc - dung Local/LAN hoac chay lai sau]")
    print("========================================================")
    print("  Cac tien trinh chay ngam doc lap — ban co the dong cua so nay.")

    if not args.no_browser:
        webbrowser.open(LOCAL_URL)

    return 0


if __name__ == "__main__":
    sys.exit(main())
