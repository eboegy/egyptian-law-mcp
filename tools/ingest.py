#!/usr/bin/env python3
"""Build the corpus from official PDFs.

This is the part that matters. The corpus is not hand-written JSON: it is
produced from the PDF that the official publisher serves, and the pipeline is
reproducible by anyone.

    python tools/ingest.py --list
    python tools/ingest.py --only cybercrime-175-2018 --max-pages 20
    python tools/ingest.py --assemble

Work is cached per page in ``.cache/<instrument>/<page>.txt``, so a run can be
stopped and resumed, and a page is only ever fetched and read once.

Two extraction backends:

``ocr``
    Render the page at 150 dpi in greyscale and read it with Tesseract's Arabic
    model. This is the default and the one the shipped corpus uses: the official
    PDFs carry a text layer whose lam-alef ligature is stored in visual order,
    which silently turns "التعديلات" into "التعديالت" in every word of the
    corpus. OCR reads the page as printed and does not have that defect.

``text``
    Take the PDF's own text layer. Fast, and fine for PDFs exported from a word
    processor. ``clean_extracted`` repairs what it can prove, and
    ``tools/validate.py`` refuses a page that still looks damaged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
SOURCES = ROOT / "sources.json"
CORPUS = ROOT / "corpus.jsonl"
MANIFEST = ROOT / "manifest.json"

sys.path.insert(0, str(ROOT))
from egyptian_law.arabic import clean_extracted, to_western_digits  # noqa: E402

ARTICLE_RE = re.compile(
    r"(?m)^[ \t]*[\(\[]?[ \t]*(?:ال)?مادة[ \t]*[\(\[]?[ \t]*([0-9]{1,4})?"
)
SPELLED = {
    "الأولى": 1, "الاولى": 1, "الثانية": 2, "الثالثة": 3, "الرابعة": 4, "الخامسة": 5,
    "السادسة": 6, "السابعة": 7, "الثامنة": 8, "التاسعة": 9, "العاشرة": 10,
}


def run(cmd, **kwargs):
    return subprocess.run(cmd, capture_output=True, text=True, check=False, **kwargs)


def load_sources():
    with open(SOURCES, encoding="utf-8") as handle:
        return json.load(handle)


def pdf_path(source):
    dest = CACHE / source["id"] / "source.pdf"
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    result = run(
        ["curl", "-sSL", "--max-time", "90", "-A", "Mozilla/5.0 (compatible; egyptian-law-ingest/0.1)",
         "-o", str(dest), source["source_url"], "-w", "%{http_code}"]
    )
    if result.stdout.strip() not in ("200",) or not dest.exists() or dest.stat().st_size < 1000:
        raise RuntimeError(f"download failed for {source['id']}: {result.stdout} {result.stderr[:200]}")
    return dest


def page_count(pdf):
    result = run(["pdfinfo", str(pdf)])
    match = re.search(r"^Pages:\s+(\d+)", result.stdout, re.M)
    return int(match.group(1)) if match else 0


def page_text_ocr(pdf, page, dpi, lang):
    png = CACHE / pdf.parent.name / f"page-{page:04d}.png"
    run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-gray", "-png", str(pdf), str(png.with_suffix(""))])
    produced = sorted(png.parent.glob(f"page-{page:04d}*.png"))
    if not produced:
        raise RuntimeError(f"could not render page {page} of {pdf}")
    result = run(["tesseract", str(produced[0]), "stdout", "-l", lang, "--psm", "6"])
    produced[0].unlink(missing_ok=True)
    return result.stdout


def page_text_layer(pdf, page):
    result = run(["pdftotext", "-f", str(page), "-l", str(page), "-layout", str(pdf), "-"])
    return result.stdout


def cached_page(source, pdf, page):
    path = CACHE / source["id"] / f"page-{page:04d}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8")
    backend = source.get("extract", "ocr")
    if backend == "text":
        text = page_text_layer(pdf, page)
    else:
        text = page_text_ocr(pdf, page, source.get("dpi", 150), source.get("lang", "ara"))
    text = clean_extracted(text)
    path.write_text(text, encoding="utf-8")
    return text


def split_articles(text):
    """Split an instrument into a preamble and numbered articles.

    The boundary is the heading itself ("مادة", "المادة"), not the number after
    it: OCR reads an Arabic-Indic numeral as a question mark often enough that a
    number-first splitter loses articles. The number is taken from the heading
    when it is legible, and from the sequence when it is not.
    """
    normalised = to_western_digits(text)
    marks = []
    for match in ARTICLE_RE.finditer(normalised):
        number = match.group(1)
        marks.append((match.start(), match.end(), int(number) if number else None))
    if len(marks) < 3:
        # Some layouts put the heading mid-line, so fall back to any occurrence.
        for match in re.finditer(r"[\s\(\[]*(?:ال)?مادة[ \t]*[\(\[]?[ \t]*([0-9]{1,4})?[ \t]*[\)\]]?[ \t]*[:\-–]", normalised):
            number = match.group(1)
            marks.append((match.start(), match.end(), int(number) if number else None))
    if len(marks) < 3:
        marks = [
            (m.start(), m.end(), SPELLED.get(m.group(1)))
            for m in re.finditer(
                r"(?m)^[ \t]*[\(\[]?[ \t]*(?:ال)?مادة[ \t]*[\(\[]?[ \t]*(" + "|".join(SPELLED) + r")",
                normalised,
            )
        ]
    if not marks:
        return text.strip(), []

    preamble = text[: marks[0][0]].strip()
    articles, seen = [], {}
    previous = 0
    for index, (start, end, number) in enumerate(marks):
        stop = marks[index + 1][0] if index + 1 < len(marks) else len(text)
        body = re.sub(r"\s+", " ", text[end:stop]).strip(" -–—:،.")
        if not body:
            continue
        if number is None or number <= previous:
            number = previous + 1
        previous = number
        if number in seen:
            if len(body) > len(articles[seen[number]]["text"]):
                articles[seen[number]]["text"] = body
            continue
        seen[number] = len(articles)
        articles.append({"number": str(number), "text": body})
    return preamble, articles


def _split_coverage(coverage: dict, ranges: list[dict]) -> dict:
    """Separate the numbers the official text itself marks as repealed from the ones that are merely absent.

    A gap with a reason beside it is knowledge; the same gap with an invented
    reason is the failure this project exists to avoid. Only a range printed in
    the file, with the page it is printed on and the words it uses, may be
    called repealed. Everything else stays "absent, reason not established",
    and a test fails the build if a repealed range arrives without its locator.
    """
    missing = list(coverage.get("numbers_missing", []))
    repealed: list[int] = []
    locators: list[dict] = []
    for entry in ranges:
        for number in range(int(entry["from"]), int(entry["to"]) + 1):
            repealed.append(number)
        locators.append({"from": entry["from"], "to": entry["to"],
                         "page": entry["page"], "quote": entry["quote"]})
    repealed_set = set(repealed) & set(missing)
    coverage = dict(coverage)
    coverage["numbers_repealed"] = sorted(repealed_set)
    coverage["numbers_absent_unexplained"] = sorted(set(missing) - repealed_set)
    coverage["repealed_sources"] = locators
    return coverage


def assemble():
    sources = load_sources()
    rows, manifest_rows = [], []
    for source in sources:
        if source.get("excluded"):
            manifest_rows.append({"id": source["id"], "status": "excluded", "reason": source["excluded"]})
            continue
        pdf = CACHE / source["id"] / "source.pdf"
        if not pdf.exists():
            continue
        total = page_count(pdf)
        table = CACHE / source["id"] / "articles.json"
        pages = [CACHE / source["id"] / f"page-{page:04d}.txt" for page in range(1, total + 1)]
        if not table.exists() and not all(page.exists() for page in pages):
            done = sum(1 for page in pages if page.exists())
            manifest_rows.append({"id": source["id"], "status": "pending", "pages_done": done, "pages": total})
            continue
        text = "\n\n".join(page.read_text(encoding="utf-8") for page in pages if page.exists())
        coverage = {}
        if table.exists():
            # The ruled-table reader: article numbers from the PDF's own text
            # layer, article text from OCR of the same rows.
            data = json.loads(table.read_text(encoding="utf-8"))
            preamble = data.get("preamble", "")
            articles = [
                {
                    "number": str(article["number"]),
                    "part": article.get("part", 1),
                    "text": article["text"],
                    "number_source": article["number_source"],
                    "page": article.get("page"),
                    "reviewed_by": None,
                    "reviewed_at": None,
                    "review_status": "needs_review",
                }
                for article in data["articles"]
            ]
            coverage = data.get("coverage", {})
            coverage = _split_coverage(coverage, source.get("repealed_ranges", []))
            extraction = "ocr+text-layer"
        else:
            preamble, articles = split_articles(text)
            extraction = source.get("extract", "ocr")
        row = {
            "id": source["id"],
            "title_ar": source["title_ar"],
            "title_en": source.get("title_en", ""),
            "citation_ar": source.get("citation_ar", source["title_ar"]),
            "kind": source.get("kind", "law"),
            "number": str(source.get("number", "")),
            "year": source.get("year"),
            "status": source.get("status", ""),
            "publisher": source.get("publisher", ""),
            "source_url": source["source_url"],
            "retrieved_at": source.get("retrieved_at", ""),
            "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
            "extraction": extraction,
            "coverage": coverage,
            "preamble": preamble,
            "articles": articles,
        }
        rows.append(row)
        manifest_rows.append(
            {
                "id": source["id"],
                "status": (
                    "ok" if len(articles) >= 3 and not coverage.get("gaps")
                    else "no-articles" if len(articles) < 3
                    else "coverage-gap"
                ),
                "pages": total,
                "articles": len(articles),
                "characters": len(text),
                "sha256": row["sha256"],
                "source_url": source["source_url"],
                "retrieved_at": row["retrieved_at"],
                "extraction": row["extraction"],
                "coverage": coverage,
                "numbers_from_sequence": sum(1 for a in articles if a.get("number_source") == "sequence"),
                "review": "needs_review",
            }
        )

    with open(CORPUS, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "instruments": manifest_rows,
        "totals": {
            "instruments": len(rows),
            "articles": sum(len(row["articles"]) for row in rows),
            "characters": sum(len(row["preamble"]) + sum(len(a["text"]) for a in row["articles"]) for row in rows),
        },
        "corpus_sha256": hashlib.sha256(CORPUS.read_bytes()).hexdigest(),
    }
    with open(MANIFEST, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true", help="show the sources and what is cached")
    parser.add_argument("--only", action="append", default=[], help="process one instrument id (repeatable)")
    parser.add_argument("--max-pages", type=int, default=0, help="stop after this many new pages")
    parser.add_argument("--assemble", action="store_true", help="write corpus.jsonl and manifest.json only")
    args = parser.parse_args()

    sources = [s for s in load_sources() if not args.only or s["id"] in args.only]

    if args.list:
        for source in sources:
            pdf = CACHE / source["id"] / "source.pdf"
            total = page_count(pdf) if pdf.exists() else "?"
            done = len(list((CACHE / source["id"]).glob("page-*.txt")))
            print(f"{source['id']:<28} pages={total:<5} cached={done:<5} {source['title_ar'][:40]}")
        return

    if args.assemble:
        manifest = assemble()
        print(json.dumps(manifest["totals"], ensure_ascii=False))
        return

    processed = 0
    started = time.time()
    for source in sources:
        pdf = pdf_path(source)
        total = page_count(pdf)
        for page in range(1, total + 1):
            if args.max_pages and processed >= args.max_pages:
                print(f"stopped after {processed} new pages ({time.time() - started:.0f}s)")
                return
            path = CACHE / source["id"] / f"page-{page:04d}.txt"
            if path.exists():
                continue
            cached_page(source, pdf, page)
            processed += 1
            print(f"{source['id']} page {page}/{total}", flush=True)
    manifest = assemble()
    print(json.dumps(manifest["totals"], ensure_ascii=False))


if __name__ == "__main__":
    main()
