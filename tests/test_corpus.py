import json

import pytest

from egyptian_law import Corpus, Instrument, load_corpus

SAMPLE = {
    "id": "sample-1-2020",
    "title_ar": "قانون تجريبي",
    "title_en": "Sample Law",
    "citation_ar": "قانون تجريبي رقم 1 لسنة 2020",
    "number": "1",
    "year": 2020,
    "publisher": "Official Gazette",
    "source_url": "https://example.gov.eg/law.pdf",
    "retrieved_at": "2026-12-11",
    "sha256": "0" * 64,
    "extraction": "ocr",
    "preamble": "باسم الشعب",
    "articles": [
        {"number": "1", "text": "يُعمل بأحكام هذا القانون في شأن حجب المواقع المعلوماتية."},
        {"number": "2", "text": "على الوزير المختص تنفيذ هذا القانون."},
    ],
}


@pytest.fixture()
def corpus(tmp_path):
    path = tmp_path / "corpus.jsonl"
    path.write_text(json.dumps(SAMPLE, ensure_ascii=False) + "\n", encoding="utf-8")
    return load_corpus(str(path))


def test_load(corpus):
    assert len(corpus) == 1
    assert corpus.article_total == 2


def test_list_instruments(corpus):
    rows = corpus.list_instruments()
    assert rows[0]["id"] == "sample-1-2020"
    assert rows[0]["articles"] == 2


def test_search_finds_article(corpus):
    hits = corpus.search("حجب المواقع")
    assert hits
    assert hits[0].article_number == "1"


def test_get_article(corpus):
    instrument = corpus.get("sample-1-2020")
    assert instrument.article("2").text.startswith("على الوزير")


def test_citation(corpus):
    instrument = corpus.get("sample-1-2020")
    assert instrument.citation("2") == "قانون تجريبي رقم 1 لسنة 2020، المادة 2"


def test_unknown_instrument(corpus):
    assert corpus.get("nope") is None
    assert corpus.search("حجب", instrument_id="nope") == []


def test_instrument_round_trip():
    instrument = Instrument.from_json(SAMPLE)
    assert instrument.to_json()["id"] == "sample-1-2020"
    assert instrument.article_count == 2
