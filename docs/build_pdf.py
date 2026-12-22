# -*- coding: utf-8 -*-
"""Build the Arabic case study PDF from CASE_STUDY_AR.md.

    python docs/build_pdf.py

Needs only Python and an installed Chrome or Edge. It understands the small part
of Markdown the case study uses: headings, tables, lists, quotes, images, bold,
italics and code.
"""
import html
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "CASE_STUDY_AR.md"
TARGET = HERE / "Sevens-Odoo-Case-Study-AR.pdf"
BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/google-chrome", "/usr/bin/chromium",
]
QUESTION = "ما السيارات التي يجب شراؤها، وبأي سعر تُباع، وأيها يُباع أولًا؟"
NOTE = ("بيانات المبيعات والتكاليف والعملاء في هذه الدراسة اصطناعية بالكامل. "
        "أسعار السوق من إعلانات سيارات سعودية حقيقية منشورة على Kaggle.")

STYLE = """
@page { size: A4; margin: 18mm 17mm 20mm;
        @bottom-center { content: counter(page); font: 9pt "Segoe UI"; color: #7a8194; } }
@page :first { @bottom-center { content: ""; } }
* { box-sizing: border-box; }
body { font: 10.5pt/1.85 "Segoe UI", Tahoma, sans-serif; color: #1c2333; margin: 0; }
h1, h2, h3 { color: #16244a; line-height: 1.4; break-after: avoid; }
h2 { font-size: 16pt; border-bottom: 2px solid #dfe4ec; padding-bottom: 6px; margin: 26px 0 12px; }
h3 { font-size: 12.5pt; color: #2b3f6c; margin: 20px 0 8px; }
p { margin: 8px 0; }
p:has(+ table), p:has(+ ul), p:has(+ ol) { break-after: avoid; }
li { margin: 5px 0; break-inside: avoid; }
ul, ol { padding-inline-start: 22px; margin: 8px 0; }
table { break-inside: avoid; width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 9.5pt; }
tr { break-inside: avoid; }
thead { break-after: avoid; }
th { background: #16244a; color: #fff; font-weight: 600; text-align: start; padding: 7px 10px; }
td { border-bottom: 1px solid #dfe4ec; padding: 6px 10px; }
tbody tr:nth-child(even) { background: #f6f7fb; }
code { font: 9pt Consolas, monospace; background: #f1f2f7; padding: 1px 5px; border-radius: 3px;
       direction: ltr; unicode-bidi: isolate; }
bdi { unicode-bidi: isolate; }
i { font-style: normal; color: #2b6b3f; }   /* Arabic has no italics */
blockquote { margin: 12px 0; padding: 8px 14px; background: #fff7e8; border-inline-start: 4px solid #e8a33d;
             break-inside: avoid; }
figure { margin: 14px 0; break-inside: avoid; text-align: center; }
figure img { max-width: 100%; max-height: 105mm; border: 1px solid #dfe4ec; border-radius: 6px; }
figcaption { font-size: 9pt; color: #5b6478; margin-top: 4px; }
.cover { height: 250mm; display: flex; flex-direction: column; justify-content: center; break-after: page; }
.cover .bar { width: 75mm; height: 5px; background: #16244a; margin-bottom: 26px; }
.cover h1 { font-size: 26pt; margin: 0 0 14px; }
.cover .question { font-size: 14pt; color: #2b3f6c; margin: 0 0 26px; }
.cover p { color: #5b6478; margin: 3px 0; }
.cover .note { margin-top: 60mm; font-size: 9pt; }
"""


def inline(text):
    text = html.escape(text, quote=False)
    codes = []
    text = re.sub(r"`([^`]+)`", lambda m: codes.append(m.group(1)) or "\0%d\0" % (len(codes) - 1), text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*(.+?)\*", r"<i>\1</i>", text)
    # keep a sign and its number together in right-to-left text
    text = re.sub(r"[+−]?\d[\d,.]*%", lambda m: '<bdi dir="ltr">%s</bdi>' % m.group(0), text)
    return re.sub(r"\0(\d+)\0", lambda m: "<code>%s</code>" % codes[int(m.group(1))], text)


def convert(lines):
    out, i = [], 0
    while i < len(lines):
        line = lines[i].strip()
        start = i
        if not line or line == "---":
            i += 1
        elif line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            out.append("<h%d>%s</h%d>" % (level, inline(line[level:].strip()), level))
            i += 1
        elif line.startswith("!["):
            caption, src = re.match(r"!\[(.*?)\]\((.*?)\)", line).groups()
            image = HERE / src
            if not image.is_file():
                raise SystemExit("Missing image: %s" % image)
            out.append('<figure><img src="%s" alt=""><figcaption>%s</figcaption></figure>'
                       % (image.as_uri(), inline(caption)))
            i += 1
        elif line.startswith("|"):
            while i < len(lines) and lines[i].strip().startswith("|"):
                i += 1
            rows = [[inline(c.strip()) for c in r.strip().strip("|").split("|")] for r in lines[start:i]]
            out.append("<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (
                "".join("<th>%s</th>" % c for c in rows[0]),
                "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r) for r in rows[2:])))
        elif re.match(r"(-|\d+\.) ", line):
            tag = "ul" if line.startswith("-") else "ol"
            while i < len(lines) and re.match(r"(-|\d+\.) ", lines[i].strip()):
                i += 1
            out.append("<%s>%s</%s>" % (tag, "".join(
                "<li>%s</li>" % inline(re.sub(r"^(-|\d+\.) ", "", r.strip())) for r in lines[start:i]), tag))
        elif line.startswith(">"):
            out.append("<blockquote>%s</blockquote>" % inline(line[1:].strip()))
            i += 1
        else:
            out.append("<p>%s</p>" % inline(line))
            i += 1
    return "\n".join(out)


def main():
    text = SOURCE.read_text(encoding="utf-8")
    title = re.search(r"^# (.+)$", text, re.M).group(1)
    body = convert(text[text.index("\n## 1."):].splitlines())
    page = """<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>%s</title>
<style>%s</style></head><body><section class="cover"><div class="bar"></div><h1>%s</h1>
<p class="question">%s</p><p>إعداد: محمود حمدي</p><p>محلل بيانات | Odoo ERP</p><p>ديسمبر 2026</p>
<p class="note">%s</p></section>%s</body></html>""" % (title, STYLE, title, QUESTION, NOTE, body)

    browser = next((b for b in BROWSERS if os.path.exists(b)), None)
    if not browser:
        sys.exit("Chrome or Edge is needed to build the PDF.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        source, result = Path(tmp, "case.html"), Path(tmp, "case.pdf")
        source.write_text(page, encoding="utf-8")
        subprocess.run([
            browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
            "--allow-file-access-from-files", "--user-data-dir=%s" % Path(tmp, "profile"),
            "--print-to-pdf=%s" % result, source.as_uri(),
        ], check=True, timeout=60, capture_output=True)
        TARGET.write_bytes(result.read_bytes())
    print("%s: %d KB" % (TARGET.name, TARGET.stat().st_size // 1024))


if __name__ == "__main__":
    main()
