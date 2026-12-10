"""docs/PHASE2_REPORT.md -> docs/PHASE2_REPORT.pdf. Needs markdown-it-py and Chromium or Chrome.

    python scripts/export_report.py
"""

from __future__ import annotations

import posixpath
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / "docs/PHASE2_REPORT.md", ROOT / "docs/PHASE2_REPORT.pdf"
BASE = "https://github.com/azert88/secure-groundlink-testbed/blob/security-hardening/"   # links must work from the PDF
CSS = """
@page { size: A4; margin: 16mm 15mm 18mm; @bottom-center { content: counter(page) " / " counter(pages); font: 8pt sans-serif; color: #666; } }
body { font: 10pt/1.45 "Liberation Sans", Arial, sans-serif; color: #161616; margin: 0; }
h1 { font-size: 18pt; line-height: 1.2; margin: 0 0 6pt; color: #0b2a4a; }
h2 { font-size: 13pt; color: #0b2a4a; border-bottom: 1px solid #b9c6d4; padding-bottom: 2pt; margin: 15pt 0 7pt; }
h3 { font-size: 11pt; color: #0b2a4a; margin: 11pt 0 5pt; }
h2, h3 { break-after: avoid; }
p, ul, ol { margin: 0 0 7pt; } li { margin-bottom: 2pt; } ul, ol { padding-left: 17pt; }
table { border-collapse: collapse; width: calc(100% - 2px); margin: 3pt 0 9pt; font-size: 8.8pt; line-height: 1.35; }
th, td { border: 1px solid #c4ced9; padding: 3pt 5pt; text-align: left; vertical-align: top; }
th { background: #e9eff5; } tr { break-inside: avoid; }
code { font: 7.8pt "DejaVu Sans Mono", monospace; background: #f1f3f5; padding: 0 2pt; overflow-wrap: anywhere; }
pre { background: #f6f8fa; border: 1px solid #d5dce3; padding: 7pt; break-inside: avoid; }
pre code { font-size: 7.6pt; line-height: 1.25; background: none; padding: 0; overflow-wrap: normal; }
a { color: #0b4f8a; text-decoration: none; }
"""


def html(markdown: str) -> str:
    body = MarkdownIt("commonmark").enable("table").render(markdown)
    body = re.sub(r'href="(?!https?:|#)([^"]+)"', lambda m: f'href="{BASE}{posixpath.normpath("docs/" + m.group(1))}"', body)
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f"<title>Ground Truth Under Attack – Phase 2 report (Track 1)</title><style>{CSS}</style></head>"
            f"<body>{body}</body></html>")


def main() -> int:
    browser = next(filter(None, map(shutil.which, ("chromium", "chromium-browser", "google-chrome-stable", "chrome"))), None)
    if browser is None:
        raise SystemExit("Chromium or Chrome not found")
    with tempfile.TemporaryDirectory() as d:
        page = Path(d) / "report.html"
        page.write_text(html(SRC.read_text(encoding="utf-8")), encoding="utf-8")
        subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={OUT}", page.as_uri()], check=True, capture_output=True)
    print(f"written {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
