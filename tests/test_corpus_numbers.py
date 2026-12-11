"""The corpus may not contain a number that the printed page does not carry.

The reader takes article numbers from the PDF's own text layer and the text from
OCR of the row beside them. That split is what makes the numbering exact, and it
is also what can go wrong quietly: a row attached to the wrong neighbour, a page
whose table restarts, a heading that swallows the article under it. Each of
those shows up as a numbering fault, so the corpus is checked for numbering
faults directly rather than trusting the reader.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus.jsonl"
MANIFEST = ROOT / "manifest.json"


def load_corpus():
    if not CORPUS.exists():
        pytest.skip("corpus.jsonl has not been built yet")
    with open(CORPUS, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


@pytest.mark.parametrize("instrument", load_corpus(), ids=lambda row: row["id"])
def test_article_numbers_rise_from_one(instrument):
    """Numbers rise from 1, never repeat, and every gap is declared.

    A law printed in more than one numbered part starts again at 1, so each part
    is checked on its own. A gap is allowed only when the manifest lists that
    number as missing: an undeclared gap means the reader lost an article
    without saying so, which is the failure this test exists to catch.
    """
    declared = set()
    if MANIFEST.exists():
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        for entry in manifest["instruments"]:
            if entry["id"] == instrument["id"]:
                declared = set((entry.get("coverage") or {}).get("numbers_missing") or [])

    by_part: dict[int, list[int]] = {}
    for article in instrument["articles"]:
        by_part.setdefault(article.get("part", 1), []).append(int(article["number"]))

    for part, numbers in by_part.items():
        assert numbers[0] == 1, f"{instrument['id']} part {part}: starts at {numbers[0]}"
        assert numbers == sorted(numbers), f"{instrument['id']} part {part}: numbers go backwards"
        assert len(numbers) == len(set(numbers)), f"{instrument['id']} part {part}: repeated number"
        gaps = [n for n in range(1, max(numbers) + 1) if n not in set(numbers)]
        undeclared = [n for n in gaps if n not in declared]
        assert not undeclared, (
            f"{instrument['id']} part {part}: numbers missing but not declared in the manifest: {undeclared[:10]}"
        )


@pytest.mark.parametrize("instrument", load_corpus(), ids=lambda row: row["id"])
def test_every_article_has_text(instrument):
    empty = [article["number"] for article in instrument["articles"] if len(article["text"].strip()) < 20]
    assert not empty, f"{instrument['id']}: articles with almost no text: {empty[:10]}"


@pytest.mark.parametrize("instrument", load_corpus(), ids=lambda row: row["id"])
def test_every_article_is_marked_for_review(instrument):
    unreviewed = [a["number"] for a in instrument["articles"] if a.get("review_status") != "needs_review"
                  and not a.get("reviewed_by")]
    assert not unreviewed, f"{instrument['id']}: articles without a review state: {unreviewed[:10]}"


def test_manifest_names_a_source_for_every_instrument():
    if not MANIFEST.exists():
        pytest.skip("manifest.json has not been built yet")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for entry in manifest["instruments"]:
        if entry["status"] in {"excluded", "pending"}:
            continue
        assert entry.get("source_url", "").startswith("http"), entry["id"]
        assert entry.get("retrieved_at"), entry["id"]
        assert len(entry.get("sha256", "")) == 64, entry["id"]
