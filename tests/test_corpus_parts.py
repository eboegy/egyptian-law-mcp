"""An instrument can carry two numbered parts, and a citation must pick the right one.

Several of these files print the promulgation decree above the law, and the
decree's articles restart at 1. If a lookup returns whichever article 1 comes
first in the file, then "Companies Law, article 1" cites the decree's enacting
clause. The instrument's own part is the one that holds the law, and that is what
a bare number has to mean.
"""

import json

import pytest

from egyptian_law.corpus import Instrument, load_corpus


def _instrument(rows):
    return Instrument.from_json({"id": "x", "title_ar": "قانون", "articles": rows})


def test_bare_number_comes_from_the_instruments_own_part():
    instrument = _instrument([
        {"number": "1", "part": 1, "text": " decree "},
        {"number": "1", "part": 2, "text": " law one "},
        {"number": "2", "part": 2, "text": " law two "},
    ])
    assert instrument.dominant_part == 2
    assert instrument.article("1").text == " law one "


def test_a_named_part_is_honoured():
    instrument = _instrument([
        {"number": "1", "part": 1, "text": " decree "},
        {"number": "1", "part": 2, "text": " law one "},
        {"number": "2", "part": 2, "text": " law two "},
    ])
    assert instrument.article("1", part=1).text == " decree "


def test_part_survives_a_round_trip():
    instrument = _instrument([{"number": "1", "part": 2, "text": " law "}])
    again = Instrument.from_json(json.loads(json.dumps(instrument.to_json())))
    assert again.articles[0].part == 2


def test_no_two_articles_share_a_part_and_number():
    corpus = load_corpus()
    for instrument in corpus.instruments:
        seen = set()
        for article in instrument.articles:
            key = (article.part, article.number)
            assert key not in seen, f"{instrument.id} repeats article {article.number} in part {article.part}"
            seen.add(key)
