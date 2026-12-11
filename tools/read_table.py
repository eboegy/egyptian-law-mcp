#!/usr/bin/env python3
"""Turn a ruled-table law PDF into numbered articles, page by page.

Each page is rendered, read as a table (see ``layout.py``), and cached as JSON,
so a run can be stopped and resumed and no page is read twice. Articles are then
stitched across pages: a row that carries a number starts an article, a row
without one continues the article above it, and a row that is a section heading
(الكتاب، الباب، الفصل) is recorded as a heading rather than glued to the text.

    python tools/read_table.py --only cybercrime-175-2018 --max-pages 4
    python tools/read_table.py --only cybercrime-175-2018 --assemble
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from collections import Counter
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
sys.path.insert(0, str(ROOT / "tools"))

import layout  # noqa: E402

BIDI = dict.fromkeys(map(ord, "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u061c"), None)


def strip_controls(text: str) -> str:
    """Drop the invisible direction marks OCR leaves behind.

    They are not part of what the page says: they are the model's attempt at
    bidi control, and validate refuses them because a copied article should not
    carry invisible characters into someone's brief.
    """
    return text.translate(BIDI).replace("\u200b", "").strip()


PAGE_HEADER = re.compile(r"القانون\s+رقم\s+.{0,20}?\s*لسنة")
SECTION_RE = re.compile(r"^\s*(?:ال)?(?:كتاب|باب|فصل|قسم|فرع)\b")
SECTION_ANY = re.compile(r"(?:الكتاب|الباب|الفصل|القسم|الفرع)")
SPELLED_RE = re.compile(r"^\s*(?:ال)?(?:مادة|المادة)?\s*$")


def render(pdf: Path, page: int, dpi: int, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    base = dest.with_suffix("")
    subprocess.run(
        ["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-gray", "-png", str(pdf), str(base)],
        check=False, capture_output=True,
    )
    produced = sorted(dest.parent.glob(f"{dest.stem}-*.png")) or sorted(dest.parent.glob(f"{dest.stem}.png"))
    if not produced:
        raise RuntimeError(f"could not render page {page} of {pdf}")
    produced[0].replace(dest)
    return dest


def rows_for(source: dict, page: int, dpi: int) -> list[dict]:
    instrument = source["id"]
    cache = CACHE / instrument / "rows" / f"page-{page:04d}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    pdf = CACHE / instrument / "source.pdf"
    png = render(pdf, page, dpi, CACHE / instrument / "render" / f"page-{page:04d}.png")
    rows = [
        {"top": row.top, "number": row.number, "text": row.text, "raw": row.number_raw,
         "heading": row.heading}
        for row in layout.read_page(png, pdf=pdf, page=page, dpi=dpi)
    ]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    png.unlink(missing_ok=True)
    return rows


def page_count(pdf: Path) -> int:
    result = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, check=False)
    match = re.search(r"^Pages:\s+(\d+)", result.stdout, re.M)
    return int(match.group(1)) if match else 0


ARTICLE_HEADING = re.compile(r"^\s*(?:ال)?ماد[ةه]")


def assemble(instrument: str) -> dict:
    pages: list[tuple[int, list[dict]]] = []
    for cache in sorted((CACHE / instrument / "rows").glob("page-*.json")):
        pages.append((int(cache.stem.split("-")[1]), json.loads(cache.read_text(encoding="utf-8"))))

    def first_number(rows: list[dict]) -> int | None:
        for row in rows:
            if row.get("number") is not None:
                return row["number"]
        return None

    # The number that follows each row, taken from the whole document rather
    # than from the page. A number at the top of a page may be a real jump (the
    # Civil Code prints "المواد من 389 إلى 417 ملغاة" and carries on at 418) or
    # a cross-reference that happens to be the first thing on the page. What
    # separates them is what comes next: a real jump is followed by a larger
    # number, a cross-reference by a smaller one. Without this, article 914 was
    # read at the foot of one page as a reference, taken as an article at the
    # top of the next, and the thirty-four articles that followed it were
    # swallowed into it.
    flat = [(page, position, row) for page, rows in pages for position, row in enumerate(rows)]
    following_number: dict[tuple[int, int], int | None] = {}
    upcoming: int | None = None
    for page, position, row in reversed(flat):
        following_number[(page, position)] = upcoming
        if row.get("number") is not None:
            upcoming = row["number"]

    articles: list[dict] = []
    headings: list[str] = []
    skipped: list[dict] = []
    carry = ""
    part = 1
    last_read: int | None = None

    for index, (page, rows) in enumerate(pages):
        following = first_number(pages[index + 1][1]) if index + 1 < len(pages) else None
        for position, row in enumerate(rows):
            text = strip_controls(row["text"])
            if row["number"] is None and PAGE_HEADER.search(text):
                # The running header repeats the law's name at the top of every
                # page. It is not part of any article.
                skipped.append({"page": page, "number": None, "text": text[:60]})
                continue
            if row["number"] is None and text and (
                SECTION_RE.match(text) or (len(text) < 90 and SECTION_ANY.search(text[:40]))
            ):
                # A heading only gets its own row when it has no number beside
                # it. A numbered row that happens to open with a heading is an
                # article, and dropping it would delete the article.
                headings.append(text)
                continue
            if len(text) < 15 and row["number"] is None:
                if text:
                    skipped.append({"page": page, "number": None, "text": text})
                continue
            if row["number"] is not None:
                if carry:
                    text = carry + "\n" + text
                    carry = ""
                # Some of these PDFs hold more than one numbered part: a decree,
                # then the law itself, each starting again at article 1. A 1
                # that arrives after the count has already passed 1 starts a new
                # part, so two article 1s stay two different articles.
                # A restart has to look like an article heading, not like a
                # numbered clause inside one. Labour 14/2025 numbers its
                # sub-paragraphs (1), (2), (3), and a bare "1 followed by a 2"
                # test turned thirteen of those into new parts, splitting a
                # 311-article law into fifteen.
                restarts = (
                    row["number"] == 1
                    and last_read is not None
                    and last_read >= 2
                    and any(later.get("number") == 2 for later in rows[position + 1:position + 4])
                )
                if restarts:
                    # A 1 that is followed by a 2 is a new numbered part. A 1 on
                    # its own is a footnote or a list marker and stays where it
                    # is, in the article above.
                    part += 1
                    last_read = None
                following = following_number.get((page, position))
                # A small jump that skips a number which turns up next is a
                # cross-reference, not the next article: Companies 159/1981
                # mentions article 163 inside article 159, and taking that
                # mention as the article itself swallowed 160, 161 and 162.
                reference = (
                    last_read is not None and following is not None
                    and last_read < following < row["number"]
                )
                advances = last_read is not None and (
                    last_read < row["number"] <= last_read + 6
                    # A page can lose its number column entirely, so the first
                    # number on the next page can be far ahead of the last one
                    # read. A jump at a page boundary is a gap in the reading,
                    # not a cross-reference, and the gap is recorded rather than
                    # swallowed: everything after it would otherwise be dropped.
                    or (
                        row["number"] > last_read
                        and not any(earlier.get("number") is not None for earlier in rows[:position])
                        and (following or 0) > row["number"]
                    )
                )
                if not restarts and last_read is not None and (reference or not advances):
                    # A number that does not move forward, or jumps far ahead, is
                    # a cross-reference, a list marker or a date, not the next
                    # article. Its text belongs to the article above, and the
                    # sequence is not disturbed by it.
                    if articles:
                        articles[-1]["parts"].append(text)
                    continue
                last_read = row["number"]
                articles.append({"number": None, "read_number": row["number"], "text": text,
                                 "page": page, "part": part, "parts": [text]})
                continue
            last_on_page = position == len(rows) - 1
            last_number = articles[-1]["read_number"] if articles else None
            if last_on_page and last_number is not None and following == last_number + 1:
                # The article that starts at the foot of this page carries its
                # number with the rest of it on the next page, so this text
                # belongs to that article and not to the one above.
                carry = (carry + "\n" + text).strip() if carry else text
                continue
            if articles:
                articles[-1]["parts"].append(text)

    if carry and articles:
        articles[-1]["parts"].append(carry)

    for article in articles:
        article["text"] = "\n".join(part for part in article.pop("parts") if part).strip()

    # The promulgation decree is printed above the table and carries digits of
    # its own (the law's number, dates). The body starts at article 1, so
    # everything before that first article 1 is preamble, not articles.
    first_one = next((index for index, article in enumerate(articles) if article.get("read_number") == 1), None)
    preamble: list[str] = []
    if first_one:
        preamble = [article["text"] for article in articles[:first_one]]
        articles = articles[first_one:]
    articles = _dedupe(articles, skipped)
    articles = _renumber(articles)

    return {"instrument": instrument, "articles": articles, "headings": headings,
            "skipped": skipped, "preamble": "\n".join(preamble), "coverage": _coverage(articles)}


def _renumber(articles: list[dict]) -> list[dict]:
    """Number each article by the number printed beside it, and say when it could not.

    The printed number is the truth. A row whose number was read keeps it, as
    long as it moves the sequence forward; a row whose number could not be read
    takes the next number after the one above it, and is recorded as taken from
    the order rather than read. Nothing is renumbered to make the sequence look
    complete: if an article was not found, its number is simply absent from the
    corpus, and the coverage record says so.
    """
    previous: dict[int, int] = {}
    previous_page: dict[int, int] = {}
    for article in articles:
        part = article.get("part", 1)
        read = article.pop("read_number", None)
        article["number_read"] = read
        last = previous.get(part, 0)
        # A jump forward at the start of a new page is real: the Civil Code
        # prints "المواد من 54 إلى 80 ملغاة" where forty repealed articles used
        # to be, and the numbering continues at 81 on the same page. Renumbering
        # those articles by their order would shift every number in the code.
        jumped_page = (
            read is not None and read > last and 0 < read - last <= 100
            and previous_page.get(part) is not None and article.get("page") != previous_page.get(part)
        )
        if read is not None and (last < read <= last + 6 or jumped_page):
            article["number"] = read
            article["number_source"] = "read"
        else:
            article["number"] = last + 1
            article["number_source"] = "sequence"
        previous[part] = article["number"]
        previous_page[part] = article.get("page")
    return articles


def _dedupe(articles: list[dict], skipped: list[dict]) -> list[dict]:
    """Keep one article per printed number.

    A page whose table restarts, or a decree printed above the table, can read
    the same number twice. Only one of them is the article; the longer text is
    the one that was read properly, and the other is recorded rather than
    dropped in silence.
    """
    best: dict[tuple[int, int], dict] = {}
    order: list[object] = []
    for article in articles:
        read = article.get("number_read")
        key = (article.get("part", 1), read) if read is not None else id(article)
        if read is None:
            order.append(key)
            best[key] = article
            continue
        if key not in best:
            best[key] = article
            order.append(key)
        elif len(article["text"]) > len(best[key]["text"]):
            skipped.append({"page": article.get("page"), "number": read,
                            "text": "duplicate of article %s, shorter copy" % read})
            best[key] = article
        else:
            skipped.append({"page": article.get("page"), "number": read,
                            "text": "duplicate of article %s, shorter copy" % read})
    return [best[key] for key in order]


def _coverage(articles: list[dict]) -> dict:
    """What is missing, by the instrument's own numbering.

    ``numbers_unread`` are the articles whose number was taken from the order
    because the digit beside it could not be read; the review sheet asks the
    reviewer to confirm exactly those by eye. ``numbers_missing`` are the numbers
    the instrument prints that no article in this corpus carries, which is the
    honest measure of how complete the reading is.
    """
    per_part: dict[int, list[int]] = {}
    for article in articles:
        per_part.setdefault(article.get("part", 1), []).append(article["number"])
    missing: list[int] = []
    for numbers in per_part.values():
        present = set(numbers)
        missing += [n for n in range(1, max(numbers) + 1) if n not in present]
    unread = [article["number"] for article in articles if article.get("number_source") == "sequence"]
    return {
        "parts": len(per_part),
        "articles": len(articles),
        "numbers_unread": unread,
        "numbers_missing": sorted(missing),
    }


def _looks_like_heading(text: str) -> bool:
    return len(text) <= 60 and text.count("\n") == 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only")
    parser.add_argument("--max-pages", type=int, default=4)
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--assemble", action="store_true")
    args = parser.parse_args()

    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    chosen = [s for s in sources if not args.only or s["id"] == args.only]
    if args.assemble:
        for source in chosen:
            result = assemble(source["id"])
            out = CACHE / source["id"] / "articles.json"
            out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{source['id']}: {len(result['articles'])} articles, {len(result['headings'])} headings")
        return 0

    for source in chosen:
        pdf = CACHE / source["id"] / "source.pdf"
        total = page_count(pdf)
        done = len(list((CACHE / source["id"] / "rows").glob("page-*.json")))
        budget = args.max_pages
        for page in range(1, total + 1):
            if (CACHE / source["id"] / "rows" / f"page-{page:04d}.json").exists():
                continue
            if budget <= 0:
                break
            rows = rows_for(source, page, args.dpi)
            numbers = [row["number"] for row in rows if row["number"] is not None]
            print(f"{source['id']} page {page}/{total}: {len(rows)} rows, numbers {numbers}")
            budget -= 1
        remaining = total - len(list((CACHE / source["id"] / "rows").glob("page-*.json")))
        print(f"{source['id']}: {done} pages were done, {remaining} remaining")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
