#!/usr/bin/env python3
"""Read a printed law page as a table, not as a block of text.

Most of the official Egyptian law PDFs print the text as a ruled table: the
article number sits alone in a narrow cell on the right (the text runs right to
left) and the article fills the wide cell beside it. A single-block OCR mode
flattens that layout, and the number column is the first thing it loses: the
text survives, the numbering does not, and every article boundary goes with it.

This module keeps the geometry. The ruled lines are found by looking at the
pixels, the two columns are read separately in one pass each, and every line of
text is assigned to the table row it falls in. Nothing depends on the word
"مادة" being printed, because on these instruments it is not: the number alone
is the article marker.

The reading is deliberately literal. A row whose number cannot be read keeps a
``None`` number rather than being guessed at, and the caller decides what to do.
"""

from __future__ import annotations

import csv
import io
import unicodedata
import re
import struct
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

# Two digit sets appear in these layers: the Arabic-Indic one the Ministry of
# Justice files use, and the extended (Persian-style) one the Ministry of Finance
# file uses. Both mean the same numbers, and a reader that knows only the first
# silently drops every article in the second.
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
MIN_RULE_FRACTION = 0.35
# The vertical border of the number cell is thinner than the row rules, and on
# some pages it is broken by the watermark, so it needs a lower bar.
MIN_VERTICAL_FRACTION = 0.18
MIN_ROW_HEIGHT = 24
# The pages carry a grey watermark across the text. Dropping everything lighter
# than this removes it, and the printed ink is far darker than the watermark.
INK_THRESHOLD = 140


def western(text: str) -> str:
    return text.translate(ARABIC_DIGITS)


def _group(positions: list[int], gap: int = 3) -> list[int]:
    groups: list[list[int]] = []
    for position in positions:
        if groups and position - groups[-1][-1] <= gap:
            groups[-1].append(position)
        else:
            groups.append([position])
    return [int(sum(group) / len(group)) for group in groups]


def inked(path: Path) -> Image.Image:
    array = np.array(Image.open(path).convert("L"))
    return Image.fromarray(np.where(array > INK_THRESHOLD, 255, 0).astype("uint8"))


def _longest_run(line: np.ndarray) -> int:
    best = run = 0
    for value in line:
        if value:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return best


def rules(image: Image.Image, fraction: float = MIN_RULE_FRACTION) -> tuple[list[int], list[int]]:
    """Horizontal and vertical rule positions, found from the ink itself.

    A rule is a continuous run of ink. A line of text also covers most of the
    width, but it is broken into words, so density alone mistakes every line of
    print for a table border and cuts the page into one row per line.
    """
    dark = np.array(image) < 128
    height, width = dark.shape
    horizontal = [y for y in range(height) if _longest_run(dark[y]) >= width * fraction]
    vertical_fraction = min(fraction, MIN_VERTICAL_FRACTION)
    vertical = [x for x in range(width) if _longest_run(dark[:, x]) >= height * vertical_fraction]
    return _group(horizontal), _group(vertical)


@dataclass
class Line:
    top: int
    left: int
    text: str


def tsv_lines(image: Image.Image, psm: int = 6, whitelist: str | None = None, lang: str = "ara") -> list[Line]:
    """OCR one image region and return its lines with their vertical position."""
    with tempfile.TemporaryDirectory() as workdir:
        png = Path(workdir) / "region.png"
        base = Path(workdir) / "region"
        image.save(png)
        command = ["tesseract", str(png), str(base), "-l", lang, "--psm", str(psm),
                   "-c", "tessedit_create_tsv=1"]
        if whitelist:
            command += ["-c", f"tessedit_char_whitelist={whitelist}"]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        produced = base.with_suffix(".tsv")
        if not produced.exists() or not produced.stat().st_size:
            raise RuntimeError(f"tesseract produced no boxes: {result.stderr[:200]}")
        payload = produced.read_text(encoding="utf-8")

    lines: dict[tuple[str, str, str], Line] = {}
    words: dict[tuple[str, str, str], list[tuple[int, str]]] = {}
    for row in csv.DictReader(io.StringIO(payload), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row.get("level") != "5":
            continue
        text = (row.get("text") or "").strip()
        if not text:
            continue
        key = (row["block_num"], row["par_num"], row["line_num"])
        lines.setdefault(key, Line(top=int(row["top"]), left=int(row["left"]), text=""))
        words.setdefault(key, []).append((int(row["left"]), text))
    result_lines = []
    for key, line in lines.items():
        ordered = [text for _, text in sorted(words[key], key=lambda pair: pair[0], reverse=True)]
        line.text = " ".join(ordered).strip()
        result_lines.append(line)
    return sorted(result_lines, key=lambda line: line.top)


@dataclass
class Row:
    top: int
    bottom: int
    number: int | None
    number_raw: str
    text: str
    lines: list[str] = field(default_factory=list)
    heading: bool = False


def layer_numbers(pdf: Path, page: int) -> tuple[list[tuple[int, float, float, bool]], float, float]:
    """The article numbers as the PDF's own text layer has them.

    The text layer of these PDFs is unusable for Arabic, because every lam-alef
    is stored in visual order. It is exact for digits, though, and the article
    numbers are digits in a column of their own: the one thing the layer gets
    right is the one thing OCR gets wrong. So the numbers and the row positions
    come from the layer, and the article text comes from OCR of the same rows.

    Returns (number, yMin, xCentre) in PDF points, and the page height.
    """
    result = subprocess.run(
        ["pdftotext", "-f", str(page), "-l", str(page), "-bbox", str(pdf), "-"],
        capture_output=True, text=True, check=False,
    )
    payload = result.stdout
    page_height = 0.0
    page_width = 0.0
    match = re.search(r'<page width="([0-9.]+)" height="([0-9.]+)"', payload)
    if match:
        page_width, page_height = float(match.group(1)), float(match.group(2))
    words = [
        (float(match.group(2)), (float(match.group(1)) + float(match.group(3))) / 2, match.group(5))
        for match in re.finditer(
            r'<word xMin="([0-9.]+)" yMin="([0-9.]+)" xMax="([0-9.]+)" yMax="([0-9.]+)">([^<]*)</word>',
            payload,
        )
    ]
    # The word for "article" is stored reversed and in presentation forms, so a
    # heading line is recognised by normalising it back rather than by looking
    # for the string "المادة", which never appears in this layer.
    heading_rows = {
        y for y, _, text in words
        if _is_article_word(text)
    }
    numbers: list[tuple[int, float, float, bool]] = []
    for y_min, x_centre, text in words:
        digits = re.sub(r"[^0-9]", "", western(text))
        if not digits or len(digits) > 4 or int(digits) < 1:
            continue
        if "-" in text or "–" in text:
            # A page number, printed as "-14-".
            continue
        if page_height and y_min > page_height * 0.92:
            # A number in the bottom margin is a folio, not an article.
            continue
        is_heading = any(abs(y_min - y) < 6 for y in heading_rows)
        if not is_heading and page_width:
            # A centred number on a short line is a heading even when the word
            # for "article" did not survive the layer's reversal.
            # A heading line carries the word for "article" and nothing else
            # that is made of letters. Some of these files centre the heading,
            # some set it hard against the right margin, so the position is not
            # what makes it a heading; how few letters share its line is. Counting every token fails here: the
            # export splits "مادة" into two runs and leaves the brackets as
            # tokens of their own, so a bare heading can reach seven tokens
            # while a line of prose carries no more than five words. Counting
            # the tokens that contain letters is what separates the two.
            same_line_letters = len([
                other for other in words
                if abs(other[0] - y_min) < 4 and any("\u0600" <= ch <= "\u06ff" and ch.isalpha() for ch in other[2])
            ])
            is_heading = same_line_letters <= 2
        # An article number stands alone on its line, beside the word for
        # "article" at most. A year or a page reference sits inside a sentence,
        # and those are what put 1964 into the numbering. A heading line is
        # exempt: it carries the amendment note after the number and wraps.
        if not is_heading:
            same_line_letters = [
                other for other in words
                if abs(other[0] - y_min) < 4 and any("\u0600" <= ch <= "\u06ff" and ch.isalpha() for ch in other[2])
            ]
            if len(same_line_letters) > 2:
                continue
        numbers.append((int(digits), y_min, x_centre, is_heading))
    numbers.sort(key=lambda item: item[1])
    # A heading can come back as more than one number: the export splits
    # "(١٠٢)" and leaves a stray "1" beside the real number on the same line.
    # One line carries one article number, so the longest token on that line
    # wins and the fragments are dropped.
    merged: list[tuple[int, float, float, bool]] = []
    for item in numbers:
        if merged and abs(item[1] - merged[-1][1]) < 4:
            if len(str(item[0])) > len(str(merged[-1][0])):
                merged[-1] = item
            continue
        merged.append(item)
    return merged, page_height, page_width


def _is_article_word(text: str) -> bool:
    """True for the printed word for "article", in either order.

    The older PDFs store Arabic in visual order, so the word arrives reversed
    and in presentation forms and has to be turned back. The Presidency's
    constitution is a Word export that stores it in logical order, where the
    plain form is the one that matches and the reversal never does. Both are
    accepted: a heading missed here costs the article its number, and the
    article then reads as part of the one above it.
    """
    normalised = unicodedata.normalize("NFKC", text).strip()
    plain = {word for word in {"المادة", "مادة", "الماده", "ماده"}}
    return normalised in plain or normalised[::-1] in plain


def _read_with_layer(path: Path, pdf: Path, page: int, dpi: int) -> list[Row]:
    """Rows taken from the layer's own article numbers, text read from the page."""
    image = inked(path)
    width, height = image.size
    _, v_rules = rules(image)
    left_edge = v_rules[0] if v_rules else int(width * 0.03)
    right_edge = v_rules[-1] if v_rules else int(width * 0.97)
    inner = [x for x in v_rules[1:-1] if (right_edge - x) < width * 0.28] if len(v_rules) >= 3 else []
    number_left_px = max(inner) if inner else int(width * 0.88)

    found, page_height, page_width = layer_numbers(pdf, page)
    if not found or not page_height:
        return []
    scale = height / page_height
    # Two ways these instruments print an article number. In a ruled table it
    # sits in its own margin cell, bounded by the table's vertical rule. In
    # running text it is a heading line beside the word for "article". Either
    # way the digits come from the layer and never from OCR. The law's own
    # number, stamped in the top margin of every page, is a header: it sits in
    # the same column as the article numbers and is not one of them.
    margin_numbers = [
        (number, y_min) for number, y_min, x_centre, _ in found
        if x_centre >= number_left_px / scale - 3 and y_min > page_height * 0.07
    ]
    headed_numbers = [
        (number, y_min) for number, y_min, x_centre, is_heading in found
        if is_heading and y_min > page_height * 0.07
    ]
    flow_layout = False
    if len(margin_numbers) >= 3:
        # The margin column is where these numbers live, but not every one of
        # them: the last article on a page is sometimes set further in, beside
        # the word for "article" rather than under the column above it. A number
        # printed next to that word is an article number whatever its column, so
        # it joins the list instead of being dropped.
        numbers = margin_numbers + [
            (number, y_min) for number, y_min in headed_numbers
            if (number, y_min) not in margin_numbers
        ]
        numbers.sort(key=lambda item: item[1])
    elif headed_numbers:
        numbers = headed_numbers
        # Running text fills the page: there is no number column to respect, and
        # a stray vertical rule (the one under a chapter title, the edge of a
        # table on another page) must not be mistaken for the text's edge. When
        # it was, the first words of every line were cut off and an article read
        # "ق ينظمه القانون" instead of "الإضراب السلمى حق ينظمه القانون".
        flow_layout = True
    elif margin_numbers:
        numbers = margin_numbers
    else:
        numbers = []

    if not numbers:
        return []

    # The layer reports in PDF points; the page is cropped in pixels. Multiplying
    # by the scale is what makes the two the same coordinate system: without it a
    # Letter page rendered at 200dpi puts every band in the top third of the page
    # and every article below it reads as blank.
    margin = 4 * scale
    bounds: list[tuple[int, int]] = []
    for index, (_, position) in enumerate(numbers):
        top = int(position * scale - margin)
        bottom = int(numbers[index + 1][1] * scale - margin) if index + 1 < len(numbers) else height
        bounds.append((max(0, top), min(height, bottom)))

    # Anything above the first number belongs to the article that started on the
    # page before this one.
    if bounds and bounds[0][0] > margin * 2:
        bounds.insert(0, (0, bounds[0][0]))
        numbers.insert(0, (None, 0.0))

    if flow_layout:
        left_edge, right_edge = 0, width
    rows: list[Row] = []
    for (top, bottom), (number, _) in zip(bounds, numbers):
        if bottom - top < MIN_ROW_HEIGHT // 2:
            continue
        cell = image.crop((left_edge + 3, top + 2, right_edge - 3, bottom - 2))
        lines = [line.text for line in tsv_lines(cell, psm=6)]
        if not any(line.strip() for line in lines):
            # A row that reads as blank is usually a layout the single-block
            # mode cannot segment, not an empty article.
            for fallback in (4, 11):
                lines = [line.text for line in tsv_lines(cell, psm=fallback)]
                if any(line.strip() for line in lines):
                    break
        elif len(" ".join(lines)) < 60:
            # A one-line article is what single-block mode gets wrong: it splits
            # the line into pieces and reorders them, so "الإضراب السلمى حق
            # ينظمه القانون" comes back as "ق ينظمه القانون" and the right half
            # of the line is lost. Sparse-text mode reads it whole.
            for fallback in (11, 7):
                candidate = [line.text for line in tsv_lines(cell, psm=fallback)]
                if len(" ".join(candidate)) > len(" ".join(lines)):
                    lines = candidate
        rows.append(Row(top=top, bottom=bottom, number=number, number_raw=str(number or ""),
                        text="\n".join(lines).strip(), lines=lines,
                        heading=number is not None))

    # A band that came out nearly empty is usually a row whose text sits lower
    # than the crop expected. The page is read once more as running text, and
    # any article that comes back longer wins.
    if any(len(row.text) < 20 for row in rows):
        flow = {row.number: row.text for row in _read_flow_page(path) if row.number is not None}
        for row in rows:
            candidate = flow.get(row.number or -1, "")
            if len(candidate) > len(row.text):
                row.text = candidate
    return rows


# The heading line often carries the amendment note after the number, and it
# wraps onto a second line, so only the opening is required. A line that starts
# with "المادة" and a number that does not move the sequence forward is treated
# as a cross-reference and stays part of the article above it.
HEADING_RE = re.compile(r"^\s*(?:ال)?ماد[ةه]\s*[\(\[]?\s*([0-9]{1,4})")


def _heading_numbers(found, y_min: float) -> bool:
    return any(is_heading and abs(y - y_min) < 6 for _, y, _, is_heading in found)


def _read_flow_page(path: Path) -> list[Row]:
    """Read a page printed as running text: a centred "المادة N" above each article.

    Some of these instruments are not tables at all. The article number is a
    heading line, and the article is everything under it until the next heading.
    The page is read once, and the heading lines are found by their text.
    """
    image = inked(path)
    width, height = image.size
    _, v_rules = rules(image)
    left_edge = v_rules[0] if v_rules else int(width * 0.03)
    right_edge = v_rules[-1] if v_rules else int(width * 0.97)
    lines = tsv_lines(image, psm=6)

    headings: list[tuple[int, int, Line]] = []
    for line in lines:
        match = HEADING_RE.match(western(line.text))
        if match:
            headings.append((int(match.group(1)), line.top, line))
    if not headings:
        return []

    rows: list[Row] = []
    for index, (number, top, heading_line) in enumerate(headings):
        bottom = headings[index + 1][1] if index + 1 < len(headings) else height
        body = [line.text for line in lines if top + 8 < line.top < bottom]
        rows.append(Row(top=top, bottom=bottom, number=number, number_raw=str(number),
                        text="\n".join(body).strip(), lines=body))
    return rows


def _split_on_blank_runs(image, bands, left_edge, number_left):
    """Split a band where the text column is visibly blank between two rows.

    When the watermark eats a row rule, two articles arrive as one band: the
    second number is lost and its text is glued onto the first article. The
    printed page still leaves a gap of white between the two, so a band taller
    than the others with a clear blank run inside it is cut there.
    """
    if not bands:
        return bands
    heights = sorted(bottom - top for top, bottom in bands)
    median = heights[len(heights) // 2]
    ink = np.array(image.crop((left_edge, 0, number_left, image.size[1]))) < 128
    profile = ink.any(axis=1)
    out: list[tuple[int, int]] = []
    for top, bottom in bands:
        if bottom - top < median * 1.8:
            out.append((top, bottom))
            continue
        runs = []
        start = None
        for y in range(top, bottom):
            if not profile[y]:
                start = y if start is None else start
            elif start is not None:
                runs.append((start, y))
                start = None
        if start is not None:
            runs.append((start, bottom))
        cut = max(runs, key=lambda run: run[1] - run[0], default=None)
        if cut is None or cut[1] - cut[0] < median * 0.5 or cut[0] <= top or cut[1] >= bottom:
            out.append((top, bottom))
            continue
        middle = (cut[0] + cut[1]) // 2
        out.append((top, middle))
        out.append((middle, bottom))
    return out


def _arabic_letters(text: str) -> int:
    return sum(1 for character in text if "\u0600" <= character <= "\u06ff" and character.isalpha())


def read_page(path: Path, pdf: Path | None = None, page: int | None = None, dpi: int = 200) -> list[Row]:
    """Read one rendered page as table rows: (article number, article text)."""
    if pdf is not None and page is not None:
        rows = _read_with_layer(path, pdf, page, dpi)
        if rows:
            return rows
    flow = _read_flow_page(path)
    if flow:
        return flow

    # A page with no number of any kind is the continuation of an article that
    # started on the page before. Its text still has to be kept, so it comes
    # back as one unnumbered row and the caller appends it to that article.
    image = inked(path)
    width, height = image.size
    _, v_rules = rules(image)
    left_edge = v_rules[0] if v_rules else int(width * 0.03)
    right_edge = v_rules[-1] if v_rules else int(width * 0.97)
    lines = [line.text for line in tsv_lines(image.crop((left_edge, 0, right_edge, height)), psm=6)]
    text = "\n".join(lines).strip()
    if len(text) < 15:
        return []
    return [Row(top=0, bottom=height, number=None, number_raw="", text=text, lines=lines)]
    image = inked(path)
    width, height = image.size
    h_rules, v_rules = rules(image)
    if len(v_rules) < 3 or len(h_rules) < 2:
        return []

    left_edge, right_edge = v_rules[0], v_rules[-1]
    inner = [x for x in v_rules[1:-1] if (right_edge - x) < width * 0.28]
    if not inner:
        return []
    number_left = max(inner)
    if number_left <= left_edge or (right_edge - number_left) < width * 0.05:
        return []

    bands = [(top, bottom) for top, bottom in zip(h_rules, h_rules[1:]) if bottom - top >= MIN_ROW_HEIGHT]
    if not bands:
        return []

    bands = _split_on_blank_runs(image, bands, left_edge, number_left)
    pad = 3
    text_column = image.crop((left_edge + pad, bands[0][0] + pad, number_left - pad, bands[-1][1] - pad))
    number_column = image.crop((number_left + pad, bands[0][0] + pad, right_edge - pad, bands[-1][1] - pad))

    text_lines = tsv_lines(text_column, psm=6)

    rows = [Row(top=top, bottom=bottom, number=None, number_raw="", text="") for top, bottom in bands]

    # Each number is read from its own cell rather than from the column as a
    # whole: one digit alone in a box, enlarged, is a much easier question than
    # a column of digits with the rows running together.
    for row in rows:
        cell = image.crop((number_left + pad, row.top + pad, right_edge - pad, row.bottom - pad))
        cell = cell.resize((cell.width * 4, cell.height * 4), Image.LANCZOS)
        raw = " ".join(line.text for line in tsv_lines(cell, psm=7, whitelist="0123456789")).strip()
        digits = re.sub(r"[^0-9]", "", western(raw))
        if not digits:
            # A single digit in a box is a different question from a line of
            # digits, and the model answers it better when asked that way.
            bigger = cell.resize((cell.width * 2, cell.height * 2), Image.LANCZOS)
            raw = " ".join(line.text for line in tsv_lines(bigger, psm=10, whitelist="0123456789")).strip()
            digits = re.sub(r"[^0-9]", "", western(raw))
        row.number_raw = raw
        if digits and len(digits) <= 4 and int(digits) >= 1:
            row.number = int(digits)

    def band_for(position: int) -> Row | None:
        for row in rows:
            if row.top <= position < row.bottom:
                return row
        return None

    for line in text_lines:
        row = band_for(line.top + bands[0][0] + pad)
        if row is None:
            continue
        row.lines.append(line.text)

    for row in rows:
        row.text = "\n".join(row.lines).strip()

    return [row for row in rows if row.number is not None or _arabic_letters(row.text) >= 12]
