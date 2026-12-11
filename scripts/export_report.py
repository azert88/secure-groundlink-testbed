"""docs/PHASE2_REPORT.md -> docs/PHASE2_REPORT.pdf, in the IEEE two-column style of the Phase 1 report.

Needs markdown-it-py, matplotlib (equations) and Chromium or Chrome.

    python scripts/export_report.py
"""

from __future__ import annotations

import io
import posixpath
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / "docs/PHASE2_REPORT.md", ROOT / "docs/PHASE2_REPORT.pdf"
BASE = "https://github.com/azert88/secure-groundlink-testbed/blob/final/"   # links must work from the PDF
CSS = """
@page { size: Letter; margin: 0.72in 0.67in 0.85in; @bottom-center { content: counter(page); font: 8pt "Times New Roman", serif; } }
body { font: 10pt/11.9pt "Times New Roman", "Nimbus Roman", "Liberation Serif", Times, serif; color: #000; margin: 0;
       columns: 2; column-gap: 0.17in; text-align: justify; hyphens: auto; orphans: 2; widows: 2; }
.title, .wide { column-span: all; text-align: center; hyphens: none; }
.title h1 { font-size: 23pt; line-height: 27pt; font-weight: normal; margin: 4pt 0 13pt; }
.brand { text-indent: 0; text-align: center; margin: 0 0 6pt; line-height: 1; } .brand img { width: 0.62in; height: 0.62in; }
.brand b { font: bold 20pt/1 Arial, "Liberation Sans", sans-serif; letter-spacing: 0.02em; } .brand span { color: #13968A; }
.authors { text-indent: 0; text-align: center; font-size: 11pt; line-height: 14pt; margin: 0 0 20pt; }
p { margin: 0; text-indent: 1em; }
.abstract p { font-size: 9pt; line-height: 10.4pt; } .abstract { margin-bottom: 4pt; }
h2 { font-size: 10pt; font-weight: normal; font-variant: small-caps; text-align: center; margin: 11pt 0 5pt; line-height: 12pt; hyphens: none; }
h3 { font-size: 10pt; font-weight: normal; font-style: italic; text-align: left; margin: 8pt 0 3.5pt; line-height: 12pt; hyphens: none; }
h2, h3 { break-after: avoid; } h2 + h3 { margin-top: 0; }
ul { margin: 3pt 0 4pt; padding-left: 1.9em; } li { margin: 0; } li p { text-indent: 0; }
.tab { break-inside: avoid; margin: 9pt 0 11pt; hyphens: none; }
.tcap { text-align: center; text-indent: 0; font-size: 8pt; line-height: 9.6pt; font-variant: small-caps; margin-bottom: 5pt; }
.tnote { text-align: center; text-indent: 0; font-size: 8pt; line-height: 9.6pt; margin-top: 3pt; }
table { border-collapse: collapse; margin: 0 auto; width: 100%; font-size: 8pt; line-height: 9.4pt; border-top: 0.9pt solid #000; border-bottom: 0.9pt solid #000; }
th, td { padding: 1pt 4pt; text-align: left; vertical-align: top; } th { font-weight: normal; border-bottom: 0.5pt solid #000; padding: 2.5pt 4pt; }
tbody tr:first-child td { padding-top: 3pt; } tbody tr:last-child td { padding-bottom: 3pt; }
.fig, .wide { break-inside: avoid; margin: 9pt 0 11pt; } .fig img { width: 100%; display: block; } .wide img { width: 92%; }
.fcap { text-indent: 0; text-align: justify; font-size: 8pt; line-height: 9.4pt; margin-top: 4pt; }
.eq { display: flex; align-items: center; justify-content: space-between; margin: 6pt 0; text-indent: 0; } .eq::before { content: ""; width: 1.6em; }
.eq svg { height: auto; }
code { font: 8.6pt "Courier New", "Nimbus Mono PS", monospace; hyphens: none; overflow-wrap: anywhere; } td code { font-size: 7.4pt; }
pre { margin: 5pt 0; break-inside: avoid; text-align: left; } pre code { font-size: 8pt; line-height: 9.6pt; }
a { color: inherit; text-decoration: none; }
.refs ol { list-style: none; counter-reset: r; padding: 0; margin: 0; font-size: 8pt; line-height: 9.4pt; text-align: left; }
sub { line-height: 0; font-size: 7pt; }
.refs li { counter-increment: r; padding-left: 2.4em; position: relative; margin-bottom: 1pt; } .refs li::before { content: "[" counter(r) "]"; position: absolute; left: 0; width: 1.9em; text-align: right; }
"""


def equation(tex: str, number: str) -> str:
    """One display equation as inline SVG (matplotlib mathtext, Computer Modern)."""
    with plt.rc_context({"mathtext.fontset": "cm", "svg.fonttype": "path", "svg.hashsalt": number}):
        fig = plt.figure(figsize=(0.1, 0.1))
        fig.text(0, 0, f"${tex}$", fontsize=10)
        buf = io.StringIO()
        fig.savefig(buf, format="svg", bbox_inches="tight", pad_inches=0.02, transparent=True, metadata={"Date": None})
        plt.close(fig)
    svg = buf.getvalue()
    svg = svg[svg.index("<svg"):]
    ids = sorted(set(re.findall(r'id="([^"]+)"', svg)), key=len, reverse=True)     # ids must stay unique in the page
    for i in ids:
        svg = re.sub(rf'(id="|#){re.escape(i)}(?=["\)])', rf"\g<1>eq{number}-{i}", svg)
    return f'<div class="eq">{svg}<span>({number})</span></div>'


def html(markdown: str) -> str:
    markdown = re.sub(r"^\$\$(.+?)\$\$ \((\d+)\)$", lambda m: equation(m.group(1), m.group(2)), markdown, flags=re.M)
    body = MarkdownIt("commonmark", {"typographer": True}).enable(["table", "smartquotes"]).render(markdown)
    body = re.sub(r'href="(?!https?:|#)([^"]+)"', lambda m: f'href="{BASE}{posixpath.normpath("docs/" + m.group(1))}"', body)
    body = re.sub(r'src="(?!https?:)([^"]+)"', lambda m: f'src="{(SRC.parent / m.group(1)).resolve().as_uri()}"', body)
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f"<title>SatSAFE: Authenticating Ground-Link Data, Phase 2 (TSYP14, Track 1)</title><style>{CSS}</style></head>"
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
