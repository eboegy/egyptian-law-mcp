#!/usr/bin/env python3
"""Check the corpus before it is published.

Run in CI and before a release. A corpus that fails here does not ship.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from egyptian_law.arabic import to_western_digits  # noqa: E402

BIDI = "\u200e\u200f\u202a\u202b\u202c\u202d\u202e"


def main() -> int:
    corpus_path = ROOT / "corpus.jsonl"
    manifest_path = ROOT / "manifest.json"
    if not corpus_path.exists() or not manifest_path.exists():
        print("corpus.jsonl or manifest.json missing")
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    problems = []
    rows = [json.loads(line) for line in corpus_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    if len(rows) != manifest["totals"]["instruments"]:
        problems.append("manifest instrument count does not match corpus")

    for row in rows:
        name = row.get("id", "?")
        for field in ("source_url", "retrieved_at", "sha256", "publisher", "title_ar"):
            if not row.get(field):
                problems.append(f"{name}: missing {field}")
        if not str(row["source_url"]).startswith("http"):
            problems.append(f"{name}: source_url is not a URL")
        if len(row.get("articles", [])) < 3:
            problems.append(f"{name}: fewer than 3 articles")
        # A law printed in more than one numbered part starts again at article
        # 1, so a number is only a duplicate within its own part.
        numbers = [(a.get("part", 1), to_western_digits(a["number"])) for a in row.get("articles", [])]
        if len(numbers) != len(set(numbers)):
            problems.append(f"{name}: duplicate article numbers")
        text = row.get("preamble", "") + " ".join(a["text"] for a in row.get("articles", []))
        if any(control in text for control in BIDI):
            problems.append(f"{name}: bidi control characters left in the text")
        arabic = sum(1 for char in text if "\u0600" <= char <= "\u06ff")
        if text and arabic / len(text) < 0.5:
            problems.append(f"{name}: less than half the text is Arabic")

    if problems:
        print("\n".join(problems))
        return 1

    print(f"ok: {len(rows)} instruments, {sum(len(r['articles']) for r in rows)} articles")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
