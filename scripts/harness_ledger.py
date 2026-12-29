#!/usr/bin/env python3
"""Deterministic CLI helper for Harness2 experience ledgers (harness_ledger.md).

Enforces Harness2 invariants mechanically:
- Valid edit verdicts: helped | hurt | no observed effect | confounded
- Anti-poisoning guard: refuses durable lessons backed only by confounded evidence
- Clean lint/search/stats across markdown <edits> and <experience> blocks
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

VALID_VERDICTS = ("helped", "hurt", "no observed effect", "confounded")
VALID_CONFIDENCE = ("high", "medium", "low")

BLOCK_RE = re.compile(r"<(edits|experience)>(.*?)</\1>", re.S | re.I)


def _ensure_ledger(path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# Harness² Experience Ledger\n\n"
        "Machine-checked log of harness component edits (`<edits>`) and durable, "
        "non-confounded lessons (`<experience>`).\n\n"
    )
    path.write_text(header, encoding="utf-8")


def _parse_kv_lines(body: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for line in body.splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        k, _, v = line.partition(":")
        data[k.strip().lower()] = v.strip()
    return data


def _parse_blocks(text: str) -> list[tuple[str, dict[str, str]]]:
    blocks: list[tuple[str, dict[str, str]]] = []
    for m in BLOCK_RE.finditer(text):
        kind = m.group(1).lower()
        blocks.append((kind, _parse_kv_lines(m.group(2))))
    return blocks


def cmd_add_edit(args: argparse.Namespace) -> int:
    ledger = Path(args.ledger)
    _ensure_ledger(ledger)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    block = (
        f"## Edit [{ts}] — {args.component}\n"
        "<edits>\n"
        f"timestamp: {ts}\n"
        f"component: {args.component}\n"
        f"change: {args.change}\n"
        f"observed: {args.observed}\n"
        f"verdict: {args.verdict}\n"
        "</edits>\n\n"
    )
    with ledger.open("a", encoding="utf-8") as f:
        f.write(block)
    print(f"Added <edits> entry ({args.verdict}) to {ledger}")
    return 0


def cmd_add_lesson(args: argparse.Namespace) -> int:
    if args.verdict_basis == "confounded":
        print(
            "REJECTED: Harness2 forbids adding a durable lesson from confounded evidence. "
            "Record only <edits> (verdict: confounded) or isolate one change first.",
            file=sys.stderr,
        )
        return 2
    ev_low = args.evidence.strip().lower()
    if ev_low in ("confounded", "none", "n/a", "guess") or (
        "confounded" in ev_low and "non-confounded" not in ev_low and "helped" not in ev_low and "hurt" not in ev_low
    ):
        print(
            "REJECTED: Evidence cites only confounded/unverified observations. "
            "Narrow to a concrete non-confounded execution contrast.",
            file=sys.stderr,
        )
        return 2

    ledger = Path(args.ledger)
    _ensure_ledger(ledger)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    block = (
        f"## Lesson [{ts}] — {args.confidence}\n"
        "<experience>\n"
        f"timestamp: {ts}\n"
        f"cue: {args.cue}\n"
        f"lesson: {args.lesson}\n"
        f"evidence: {args.evidence}\n"
        f"confidence: {args.confidence}\n"
        "</experience>\n\n"
    )
    with ledger.open("a", encoding="utf-8") as f:
        f.write(block)
    print(f"Added <experience> lesson to {ledger}")
    return 0


def cmd_lint(args: argparse.Namespace) -> int:
    ledger = Path(args.ledger)
    if not ledger.exists():
        print(f"ERROR: Ledger not found: {ledger}", file=sys.stderr)
        return 1
    text = ledger.read_text(encoding="utf-8")
    blocks = _parse_blocks(text)
    if not blocks:
        print(f"ERROR: No <edits> or <experience> blocks found in {ledger}", file=sys.stderr)
        return 1

    errors: list[str] = []
    edits_cnt = 0
    exp_cnt = 0
    for idx, (kind, kv) in enumerate(blocks, 1):
        if kind == "edits":
            edits_cnt += 1
            for req in ("component", "change", "observed", "verdict"):
                if not kv.get(req):
                    errors.append(f"Block #{idx} <edits> missing required field '{req}'")
            v = kv.get("verdict", "").lower()
            if v and v not in VALID_VERDICTS:
                errors.append(f"Block #{idx} <edits> invalid verdict '{v}' (expected {VALID_VERDICTS})")
        elif kind == "experience":
            exp_cnt += 1
            for req in ("cue", "lesson", "evidence", "confidence"):
                if not kv.get(req):
                    errors.append(f"Block #{idx} <experience> missing required field '{req}'")
            ev = kv.get("evidence", "").lower()
            if "confounded" in ev and "non-confounded" not in ev and "helped" not in ev and "hurt" not in ev:
                errors.append(f"Block #{idx} <experience> appears to rest on confounded evidence")
            conf = kv.get("confidence", "").lower().split()[0].strip(",.;()")
            if conf and conf not in VALID_CONFIDENCE:
                errors.append(f"Block #{idx} <experience> invalid confidence '{kv.get('confidence')}'")

    if errors:
        for e in errors:
            print(f"LINT ERROR: {e}", file=sys.stderr)
        return 1
    print(f"LINT OK: {ledger} ({edits_cnt} edits, {exp_cnt} lessons)")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    ledger = Path(args.ledger)
    if not ledger.exists():
        print(f"ERROR: Ledger not found: {ledger}", file=sys.stderr)
        return 1
    blocks = _parse_blocks(ledger.read_text(encoding="utf-8"))
    verdicts = Counter(kv.get("verdict", "unknown").lower() for k, kv in blocks if k == "edits")
    lessons = sum(1 for k, _ in blocks if k == "experience")
    print(f"Ledger: {ledger}")
    print(f"  Total <edits>: {sum(verdicts.values())} {dict(verdicts)}")
    print(f"  Total <experience> lessons: {lessons}")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    ledger = Path(args.ledger)
    if not ledger.exists():
        print(f"ERROR: Ledger not found: {ledger}", file=sys.stderr)
        return 1
    q = args.query.lower()
    blocks = _parse_blocks(ledger.read_text(encoding="utf-8"))
    hits = 0
    for kind, kv in blocks:
        blob = " ".join(f"{k}:{v}" for k, v in kv.items()).lower()
        if q in blob:
            hits += 1
            print(f"[{kind}]")
            for k, v in kv.items():
                print(f"  {k}: {v}")
    print(f"Matches: {hits}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Harness2 Experience Ledger CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_edit = sub.add_parser("add-edit", help="Append an <edits> observation")
    p_edit.add_argument("--ledger", required=True)
    p_edit.add_argument("--component", required=True)
    p_edit.add_argument("--change", required=True)
    p_edit.add_argument("--observed", required=True)
    p_edit.add_argument("--verdict", required=True, choices=VALID_VERDICTS)
    p_edit.set_defaults(func=cmd_add_edit)

    p_les = sub.add_parser("add-lesson", help="Append a durable <experience> lesson")
    p_les.add_argument("--ledger", required=True)
    p_les.add_argument("--cue", required=True)
    p_les.add_argument("--lesson", required=True)
    p_les.add_argument("--evidence", required=True)
    p_les.add_argument("--confidence", required=True, choices=VALID_CONFIDENCE)
    p_les.add_argument("--verdict-basis", default="helped", choices=("helped", "hurt", "confounded"))
    p_les.set_defaults(func=cmd_add_lesson)

    p_lint = sub.add_parser("lint", help="Validate ledger schema and anti-confounding invariants")
    p_lint.add_argument("--ledger", required=True)
    p_lint.set_defaults(func=cmd_lint)

    p_stats = sub.add_parser("stats", help="Print edit and lesson counts")
    p_stats.add_argument("--ledger", required=True)
    p_stats.set_defaults(func=cmd_stats)

    p_search = sub.add_parser("search", help="Search ledger blocks by keyword")
    p_search.add_argument("--ledger", required=True)
    p_search.add_argument("--query", required=True)
    p_search.set_defaults(func=cmd_search)

    return p


def main() -> int:
    args = build_parser().parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
