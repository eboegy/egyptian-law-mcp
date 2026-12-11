#!/usr/bin/env python3
"""Read an instrument from its own text layer, for PDFs whose layer is sound.

The older official PDFs on eta.gov.eg store Arabic in visual order, with the
lam-alef ligature split and reversed ("التعديالت" for "التعديلات"), so their
text has to be OCR'd from the page image. The Presidency's constitution is a
Word export: its layer carries real Arabic in logical order and exact digits.
For a file like that the layer is the better source, not the worse one, and no
page has to be rendered at all.

This reader takes the article numbers and the article text from that layer,
repairs the few ligature forms the export still mangles, and writes the same
articles.json the OCR reader writes, so the assembler does not care which one
produced it.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / ".cache"

# Bidi controls and the marks the export leaves in the stream.
MARKS = dict.fromkeys(map(ord, "\u202a\u202b\u202c\u202d\u202e\u200e\u200f\u2066\u2067\u2068\u2069\u00ad"), None)
# The export still splits alef-lam-lam into alef + lam + lam in visual order.
REPAIRS = [("األ", "الأ"), ("اإل", "الإ"), ("اآل", "الآ"), ("ًل", "لا"), ("ٱ", "ا")]
HEADING = re.compile(r"^\s*ماد[ةه]\s*[\(\)\[\]]*\s*([0-9٠-٩]{1,4})\s*[\(\)\[\]]*\s*$")
PART = re.compile(r"^\s*(الباب|الفصل|القسم|الفرع|مقدمة)\b")
RUNNING = re.compile(r"^\s*دستور جمهورية مصر العربية\s*$")
RULE = re.compile(r"^[\s\u0640\-_.]+$")
PAGENUM = re.compile(r"^\s*[-–]?\s*[0-9٠-٩]{1,3}\s*[-–]?\s*$")

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def clean(line: str) -> str:
    line = line.translate(MARKS).replace("\xa0", " ").replace("\u200b", "")
    for bad, good in REPAIRS:
        line = line.replace(bad, good)
    # The export puts the number inside brackets that come back empty once the
    # bidi marks are gone: "مادة ()٩٤".
    while "()" in line:
        line = line.replace("()", "")
    return line.strip()


def pages(pdf: Path) -> list[str]:
    result = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"],
                            capture_output=True, text=True, check=True)
    return result.stdout.split("\f")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", required=True)
    args = parser.parse_args()

    instrument = args.only
    pdf = CACHE / instrument / "source.pdf"
    articles: list[dict] = []
    headings: list[str] = []
    seen: dict[int, dict] = {}
    part = 1
    current: dict | None = None

    for number, page in enumerate(pages(pdf), start=1):
        for raw in page.splitlines():
            line = clean(raw)
            if not line or RUNNING.match(line) or RULE.match(line) or PAGENUM.match(line):
                continue
            heading = HEADING.match(line)
            if heading:
                printed = int(heading.group(1).translate(DIGITS))
                if printed in seen:
                    current = None
                    continue
                current = {"number": printed, "text": "", "page": number, "part": part,
                           "number_read": printed, "number_source": "read"}
                seen[printed] = current
                articles.append(current)
                continue
            if PART.match(line) and len(line) < 60:
                headings.append(line)
                if current is not None and not current["text"]:
                    current["text"] += line + "\n"
                    continue
            if current is not None:
                current["text"] += line + "\n"

    for article in articles:
        article["text"] = article["text"].strip()

    numbers = sorted(seen)
    coverage = {
        "parts": max((a["part"] for a in articles), default=1),
        "articles": len(articles),
        "numbers_unread": [],
        "numbers_missing": [n for n in range(1, (numbers[-1] if numbers else 0) + 1) if n not in seen],
    }
    payload = {"instrument": instrument, "articles": articles, "headings": headings,
               "skipped": [], "preamble": "", "coverage": coverage}
    out = CACHE / instrument / "articles.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    empty = [a["number"] for a in articles if len(a["text"]) < 20]
    print(f"{instrument}: {len(articles)} articles, missing {coverage['numbers_missing']}, short {empty[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
