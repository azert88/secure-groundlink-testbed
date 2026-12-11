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
BASE = "https://github.com/azert88/secure-groundlink-testbed/blob/final/"   # links must work from the PDF
CSS = """
@page { size: A4; margin: 14mm 15mm 16mm; @bottom-left { content: "Ground Truth Under Attack · Track 1"; font: 7.5pt sans-serif; color: #8a8a8a; }
        @bottom-right { content: counter(page) " / " counter(pages); font: 7.5pt sans-serif; color: #8a8a8a; } }
* { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font: 9.8pt/1.48 "Liberation Sans", Arial, sans-serif; color: #191919; margin: 0; }
.cover { background: #0b2a4a; color: #fff; border-radius: 8pt; padding: 18pt 22pt 14pt; margin-bottom: 6pt; border-bottom: 5pt solid #257de0; }
.cover p { margin: 0; } .cover h1 { font-size: 27pt; line-height: 1.15; margin: 4pt 0 6pt; }
.kicker { font-size: 8.5pt; letter-spacing: 1.4pt; text-transform: uppercase; color: #9cc4f5; }
.sub { font-size: 12.5pt; color: #e4eefb; } .cover .team { margin-top: 10pt; font-size: 8.8pt; color: #b9cbe0; }
h2 { font-size: 14pt; color: #0b2a4a; border-left: 4.5pt solid #257de0; padding-left: 7pt; margin: 15pt 0 7pt; line-height: 1.25; }
h3 { font-size: 11pt; color: #0b2a4a; margin: 11pt 0 5pt; }
h2, h3 { break-after: avoid; }
p, ul, ol { margin: 0 0 7pt; } li { margin-bottom: 2pt; } ul, ol { padding-left: 17pt; }
blockquote { background: #eaf3fd; border-left: 4.5pt solid #257de0; border-radius: 0 6pt 6pt 0; margin: 8pt 0 10pt; padding: 8pt 13pt; font-size: 10.5pt; }
blockquote p { margin: 0; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 9pt; font-size: 8.7pt; line-height: 1.35; break-inside: avoid; }
th, td { border-bottom: 0.7pt solid #dbe2ea; padding: 4pt 6pt; text-align: left; vertical-align: top; }
th { background: #0b2a4a; color: #fff; font-weight: bold; } tbody tr:nth-child(even) td { background: #f5f8fb; }
tr { break-inside: avoid; }
table.tiles { table-layout: fixed; border-collapse: separate; border-spacing: 6pt 0; width: calc(100% + 12pt); margin: 6pt -6pt 4pt; break-inside: avoid; }
table.tiles td, table.tiles tr:nth-child(even) td { background: #f4f7fb; border: 0; border-top: 3.5pt solid #257de0; border-radius: 5pt; text-align: center; padding: 8pt 6pt 9pt; color: #4a4a4a; }
table.tiles td.weak { border-top-color: #f47230; }
.big { display: block; font-size: 20pt; font-weight: bold; color: #0b2a4a; line-height: 1.2; white-space: nowrap; }
.big + br { display: none; }
.source { font-size: 7.8pt; color: #6a6a6a; }
figure { margin: 8pt 0 11pt; break-inside: avoid; text-align: center; }
figure img { max-width: 100%; max-height: 88mm; }
img.spec { max-height: 74mm; }
table.steps { table-layout: fixed; border-collapse: separate; border-spacing: 6pt 0; width: calc(100% + 12pt); margin: 4pt -6pt 8pt; }
table.steps td, table.steps tr:nth-child(even) td { background: #f4f7fb; border: 0; border-left: 3pt solid #257de0; border-radius: 3pt; padding: 6pt 7pt; }
img.shot { width: 76%; max-height: none; border-radius: 6pt; }
img.arch { max-height: 100mm; }
figcaption { font-size: 8.2pt; color: #555; text-align: left; margin-top: 4pt; }
.break { break-before: page; }
.keep { break-inside: avoid; }
code { font: 7.7pt "DejaVu Sans Mono", monospace; background: #eef1f4; border-radius: 2pt; padding: 0 2pt; overflow-wrap: anywhere; }
th code { background: none; }
pre { background: #0f1c2e; color: #e4eefb; border-radius: 6pt; padding: 9pt 11pt; break-inside: avoid; }
pre code { font-size: 7.8pt; line-height: 1.5; background: none; color: inherit; padding: 0; overflow-wrap: normal; }
a { color: #0b4f8a; text-decoration: none; }
"""


def html(markdown: str) -> str:
    body = MarkdownIt("commonmark").enable("table").render(markdown)
    body = re.sub(r'href="(?!https?:|#)([^"]+)"', lambda m: f'href="{BASE}{posixpath.normpath("docs/" + m.group(1))}"', body)
    body = re.sub(r'src="(?!https?:)([^"]+)"', lambda m: f'src="{(SRC.parent / m.group(1)).resolve().as_uri()}"', body)
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f"<title>Ground Truth Under Attack – Phase 2 report (Track 1)</title><style>{CSS}</style></head>"
            f"<body>{body}</body></html>")


def main() -> int:
    browser = next(filter(None, map(shutil.which, ("chromium", "chromium-browser", "google-chrome-stable", "chrome",
                                                 "C:/Program Files/Google/Chrome/Application/chrome.exe"))), None)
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
