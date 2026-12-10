"""Tamper-evident decision log: each JSON line carries an HMAC over the previous line's HMAC and its own content.

An edited, inserted, deleted or reordered line breaks the chain at that line. Lines removed from the END cannot be
seen from the file alone: compare the printed head with one noted elsewhere. Whoever holds the key can rewrite it.

    python -m trust.provlog out/bench_link/pia_rx.jsonl --key keys/private/master.key
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
from pathlib import Path

CONTEXT = b"tsyp14-groundlink/v1/provlog"      # the log key is derived, so it never equals a frame key


def _mac(key: bytes, prev: str, record: dict) -> str:
    sub = hmac.new(key, CONTEXT, hashlib.sha256).digest()
    body = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(sub, prev.encode() + body, hashlib.sha256).hexdigest()


def chain(key: bytes, prev: str, record: dict) -> dict:
    """The record to write: itself plus its mac. prev is the mac of the line before ('' for the first)."""
    return {**record, "mac": _mac(key, prev, record)}


def head(path: Path) -> str:
    """mac of the last line, to continue an existing log."""
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    try:
        return json.loads(lines[-1])["mac"] if lines else ""
    except (ValueError, KeyError, TypeError):
        return ""


def verify(path: Path, key: bytes) -> tuple[int, int | None, str]:
    """(good lines, first bad line or None, head of the good part)."""
    prev, n = "", 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, line in enumerate(fh, 1):
            try:
                record = json.loads(line)
                mac = record.pop("mac")
                ok = hmac.compare_digest(mac, _mac(key, prev, record))
            except (ValueError, KeyError, TypeError, AttributeError):
                ok = False
            if not ok:
                return n - 1, n, prev
            prev = mac
    return n, None, prev


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check a tamper-evident decision log")
    ap.add_argument("log")
    ap.add_argument("--key", required=True, help="the link master key file")
    a = ap.parse_args(argv)
    n, bad, h = verify(Path(a.log), Path(a.key).read_bytes())
    if bad:
        print(f"ALTERED: line {bad} does not match the chain ({n} lines before it are intact)")
        return 1
    print(f"intact: {n} lines, head {h}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
