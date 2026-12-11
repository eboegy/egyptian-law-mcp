"""Loading, searching and citing an Egyptian law corpus.

The corpus is one JSON object per line (JSON Lines), one instrument per line:

    {
      "id": "cybercrime-175-2018",
      "title_ar": "قانون مكافحة جرائم تقنية المعلومات",
      "title_en": "Anti-Cyber and Information Technology Crimes Law",
      "citation_ar": "قانون مكافحة جرائم تقنية المعلومات رقم 175 لسنة 2018",
      "kind": "law",
      "number": "175",
      "year": 2018,
      "publisher": "Official Gazette",
      "source_url": "https://...",
      "retrieved_at": "2026-12-11",
      "sha256": "...",
      "extraction": "ocr",
      "preamble": "...",
      "articles": [{"number": "1", "text": "..."}]
    }

Nothing here needs a database. A corpus of a few hundred articles is small
enough to hold in memory and index with a plain inverted index built at load.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .arabic import collapse_whitespace, search_key

__all__ = ["Article", "Instrument", "Corpus", "load_corpus", "DEFAULT_CORPUS_PATH"]

#: Where the corpus lives when the package is used from a checkout.
DEFAULT_CORPUS_PATH = os.environ.get(
    "EGYPTIAN_LAW_CORPUS",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "corpus.jsonl"),
)


@dataclass
class Article:
    number: str
    text: str
    instrument_id: str = ""
    part: int = 1

    @property
    def key(self) -> str:
        return search_key(self.text)


@dataclass
class Instrument:
    id: str
    title_ar: str
    title_en: str = ""
    citation_ar: str = ""
    kind: str = "law"
    number: str = ""
    year: Optional[int] = None
    status: str = ""
    publisher: str = ""
    source_url: str = ""
    retrieved_at: str = ""
    sha256: str = ""
    extraction: str = ""
    preamble: str = ""
    articles: List[Article] = field(default_factory=list)

    @property
    def article_count(self) -> int:
        return len(self.articles)

    def to_json(self) -> Dict:
        return {
            "id": self.id,
            "title_ar": self.title_ar,
            "title_en": self.title_en,
            "citation_ar": self.citation_ar or self.title_ar,
            "kind": self.kind,
            "number": self.number,
            "year": self.year,
            "status": self.status,
            "publisher": self.publisher,
            "source_url": self.source_url,
            "retrieved_at": self.retrieved_at,
            "sha256": self.sha256,
            "extraction": self.extraction,
            "preamble": self.preamble,
            "articles": [{"number": a.number, "text": a.text, "part": a.part} for a in self.articles],
        }

    @classmethod
    def from_json(cls, row: Dict) -> "Instrument":
        inst = cls(
            id=row["id"],
            title_ar=row["title_ar"],
            title_en=row.get("title_en", ""),
            citation_ar=row.get("citation_ar", ""),
            kind=row.get("kind", "law"),
            number=str(row.get("number", "")),
            year=row.get("year"),
            status=row.get("status", ""),
            publisher=row.get("publisher", ""),
            source_url=row.get("source_url", ""),
            retrieved_at=row.get("retrieved_at", ""),
            sha256=row.get("sha256", ""),
            extraction=row.get("extraction", ""),
            preamble=row.get("preamble", ""),
        )
        for a in row.get("articles", []):
            inst.articles.append(Article(number=str(a["number"]), text=a["text"],
                                         instrument_id=inst.id, part=int(a.get("part", 1))))
        return inst

    def citation(self, article_number: Optional[str] = None) -> str:
        """A citation a lawyer can paste: instrument name, then the article."""
        base = self.citation_ar or self.title_ar
        if article_number is None:
            return base
        return f"{base}، المادة {article_number}"

    @property
    def dominant_part(self) -> int:
        """The part that holds the instrument itself, not its promulgation decree.

        Some of these files carry a short decree whose articles restart at 1, and
        then the law, whose articles restart at 1 again. The law is the longer of
        the two, by an order of magnitude, so the part with the most articles is
        the one a citation means unless the caller names a part.
        """
        counts: Dict[int, int] = {}
        for a in self.articles:
            counts[a.part] = counts.get(a.part, 0) + 1
        if not counts:
            return 1
        return max(counts, key=lambda part: (counts[part], -part))

    def article(self, number: str, part: Optional[int] = None) -> Optional[Article]:
        """The article with this number, from the instrument's own part by default.

        A number can appear twice in one file, once in the decree and once in the
        law. Returning whichever came first would cite the decree's enacting
        clause for "article 1", so the part is chosen explicitly: the caller's,
        or the instrument's own.
        """
        wanted = _article_key(number)
        wanted_part = self.dominant_part if part is None else int(part)
        for a in self.articles:
            if a.part == wanted_part and _article_key(a.number) == wanted:
                return a
        return None


def _article_key(number: str) -> str:
    return re.sub(r"\s+", "", str(number)).strip("()[]{}.-")


@dataclass
class Hit:
    instrument_id: str
    instrument_title: str
    article_number: Optional[str]
    score: float
    snippet: str
    citation: str

    def to_json(self) -> Dict:
        return {
            "instrument_id": self.instrument_id,
            "instrument": self.instrument_title,
            "article": self.article_number,
            "score": round(self.score, 3),
            "snippet": self.snippet,
            "citation": self.citation,
        }


class Corpus:
    """An in-memory corpus with a small inverted index."""

    def __init__(self, instruments: Sequence[Instrument]):
        self.instruments: List[Instrument] = list(instruments)
        self._by_id: Dict[str, Instrument] = {i.id: i for i in self.instruments}
        self._postings: Dict[str, Dict[Tuple[str, int], int]] = {}
        self._docs: Dict[Tuple[str, int], str] = {}
        self._build_index()

    def _build_index(self) -> None:
        for inst in self.instruments:
            for index, article in enumerate(inst.articles):
                doc_id = (inst.id, index)
                self._docs[doc_id] = article.text
                for token in set(search_key(article.text).split()):
                    self._postings.setdefault(token, {})[doc_id] = (
                        self._postings.setdefault(token, {}).get(doc_id, 0) + 1
                    )
            if inst.preamble:
                doc_id = (inst.id, -1)
                self._docs[doc_id] = inst.preamble
                for token in set(search_key(inst.preamble).split()):
                    self._postings.setdefault(token, {})[doc_id] = 1

    # -- lookups ---------------------------------------------------------
    def get(self, instrument_id: str) -> Optional[Instrument]:
        return self._by_id.get(instrument_id)

    def list_instruments(self) -> List[Dict]:
        return [
            {
                "id": i.id,
                "title_ar": i.title_ar,
                "title_en": i.title_en,
                "kind": i.kind,
                "number": i.number,
                "year": i.year,
                "articles": i.article_count,
                "source_url": i.source_url,
                "retrieved_at": i.retrieved_at,
            }
            for i in self.instruments
        ]

    # -- search ----------------------------------------------------------
    def search(self, query: str, limit: int = 10, instrument_id: Optional[str] = None) -> List[Hit]:
        terms = [t for t in search_key(query).split() if len(t) > 1 or t.isdigit()]
        if not terms:
            return []

        scores: Dict[Tuple[str, int], float] = {}
        for term in terms:
            for doc_id, count in self._postings.get(term, {}).items():
                scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 + min(count, 5) * 0.1

        if instrument_id:
            scores = {d: s for d, s in scores.items() if d[0] == instrument_id}

        hits: List[Hit] = []
        for doc_id, score in sorted(scores.items(), key=lambda kv: -kv[1])[: limit * 3]:
            inst = self._by_id[doc_id[0]]
            article = inst.articles[doc_id[1]] if doc_id[1] >= 0 else None
            text = self._docs[doc_id]
            hits.append(
                Hit(
                    instrument_id=inst.id,
                    instrument_title=inst.title_ar,
                    article_number=article.number if article else None,
                    score=score,
                    snippet=_snippet(text, terms),
                    citation=inst.citation(article.number if article else None),
                )
            )
        return hits[:limit]

    def __len__(self) -> int:
        return len(self.instruments)

    @property
    def article_total(self) -> int:
        return sum(i.article_count for i in self.instruments)


def _snippet(text: str, terms: Iterable[str], width: int = 260) -> str:
    """A window of text around the first query term that appears in it."""
    flat = collapse_whitespace(text)
    key = search_key(flat)
    best = 0
    for term in terms:
        pos = key.find(term)
        if pos > 0:
            best = pos
            break
    start = max(0, best - width // 3)
    window = flat[start : start + width]
    if start:
        window = "…" + window
    if start + width < len(flat):
        window = window + "…"
    return window


def load_corpus(path: Optional[str] = None) -> Corpus:
    """Read a JSON Lines corpus from disk."""
    path = path or DEFAULT_CORPUS_PATH
    instruments: List[Instrument] = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                instruments.append(Instrument.from_json(json.loads(line)))
    return Corpus(instruments)
