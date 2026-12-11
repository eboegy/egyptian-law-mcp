import pytest

from egyptian_law import Corpus, Instrument

pytest.importorskip("mcp.server.mcpserver")


def _corpus():
    instrument = Instrument.from_json(
        {
            "id": "sample-1-2020",
            "title_ar": "قانون تجريبي",
            "number": "1",
            "year": 2020,
            "articles": [{"number": "1", "text": "نص المادة الأولى"}],
        }
    )
    return Corpus([instrument])


def test_build_server():
    from egyptian_law.server import build_server

    server = build_server(_corpus())
    assert server.name == "egyptian-law"
