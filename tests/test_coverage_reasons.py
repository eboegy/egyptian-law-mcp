"""A gap may only be called repealed when the official text says so, and says where.

The manifest separates two kinds of missing article number: numbers the printed
instrument itself marks as repealed, and numbers that are simply absent. The
first kind is a fact a lawyer can check in the file; the second is an open
question. Letting the two share a free-text "reason" field is how a reading
defect gets published as a legislative fact, so the repeal list is checked here:
every range needs the page it is printed on and the words it uses, and every
absent number has to land in exactly one of the two lists.
"""

import json
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent.parent / "manifest.json"


def _rows():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data.get("instruments", [])


def test_every_repealed_range_carries_its_source():
    for row in _rows():
        coverage = row.get("coverage") or {}
        for entry in coverage.get("repealed_sources", []):
            assert entry.get("page"), f"{row['id']}: a repealed range has no page"
            assert int(entry["page"]) > 0, f"{row['id']}: a repealed range has no real page"
            assert (entry.get("quote") or "").strip(), f"{row['id']}: a repealed range has no quoted words"
            assert int(entry["from"]) <= int(entry["to"]), f"{row['id']}: a repealed range is backwards"


def test_repealed_numbers_come_from_a_sourced_range():
    for row in _rows():
        coverage = row.get("coverage") or {}
        ranges = [(int(e["from"]), int(e["to"])) for e in coverage.get("repealed_sources", [])]
        for number in coverage.get("numbers_repealed", []):
            assert any(low <= int(number) <= high for low, high in ranges), (
                f"{row['id']}: article {number} is marked repealed but no printed range covers it"
            )


def test_every_absent_number_is_classified_exactly_once():
    for row in _rows():
        coverage = row.get("coverage") or {}
        missing = set(coverage.get("numbers_missing", []))
        repealed = set(coverage.get("numbers_repealed", []))
        unexplained = set(coverage.get("numbers_absent_unexplained", []))
        assert repealed & unexplained == set(), f"{row['id']}: a number is both repealed and unexplained"
        assert repealed | unexplained == missing, (
            f"{row['id']}: absent numbers are unclassified: {sorted(missing - (repealed | unexplained))}"
        )


def test_an_unexplained_gap_is_not_described_as_repealed():
    """The words matter: an absent number with no printed range must not be called repealed."""
    for row in _rows():
        coverage = row.get("coverage") or {}
        if coverage.get("numbers_absent_unexplained") and not coverage.get("repealed_sources"):
            assert not coverage.get("numbers_repealed"), row["id"]
