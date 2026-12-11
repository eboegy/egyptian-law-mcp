"""The MCP server: Egyptian legislation for any MCP client.

Run it over stdio (the transport every desktop client speaks):

    python -m egyptian_law.server

or, once installed, ``egyptian-law-mcp``.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .corpus import Corpus, load_corpus

__all__ = ["build_server", "main"]

INSTRUCTIONS = """\
Egyptian legislation: the text of laws and the Constitution, article by article.

Every answer carries the instrument it came from and a citation you can paste.
The text is transcribed from the official source named in each record; the
Official Gazette prevails over this corpus, and this is not legal advice.
"""


def build_server(corpus: Optional[Corpus] = None):
    """Build the MCP server around a corpus (loaded from disk when not given)."""
    from mcp.server.mcpserver import MCPServer

    corpus = corpus if corpus is not None else load_corpus()
    server = MCPServer(name="egyptian-law", version="0.1.0", instructions=INSTRUCTIONS)

    @server.tool()
    def list_laws() -> List[Dict]:
        """List the instruments in the corpus with article counts and sources."""
        return corpus.list_instruments()

    @server.tool()
    def search_articles(query: str, limit: int = 5, law: Optional[str] = None) -> List[Dict]:
        """Search article text. `query` is Arabic or English; `law` narrows to one instrument id."""
        return [hit.to_json() for hit in corpus.search(query, limit=limit, instrument_id=law)]

    @server.tool()
    def get_article(law: str, article: str) -> Dict:
        """Return one article in full, with its citation and source."""
        instrument = corpus.get(law)
        if instrument is None:
            return {"error": f"unknown instrument: {law}", "known": [i.id for i in corpus.instruments]}
        found = instrument.article(article)
        if found is None:
            return {
                "error": f"{law} has no article {article}",
                "articles": [a.number for a in instrument.articles][:40],
            }
        return {
            "instrument_id": instrument.id,
            "instrument": instrument.title_ar,
            "article": found.number,
            "text": found.text,
            "citation": instrument.citation(found.number),
            "source_url": instrument.source_url,
            "retrieved_at": instrument.retrieved_at,
        }

    @server.tool()
    def get_law(law: str) -> Dict:
        """Return one instrument: metadata, preamble and every article."""
        instrument = corpus.get(law)
        if instrument is None:
            return {"error": f"unknown instrument: {law}", "known": [i.id for i in corpus.instruments]}
        return {
            "instrument_id": instrument.id,
            "title_ar": instrument.title_ar,
            "title_en": instrument.title_en,
            "number": instrument.number,
            "year": instrument.year,
            "citation": instrument.citation(),
            "source_url": instrument.source_url,
            "retrieved_at": instrument.retrieved_at,
            "preamble": instrument.preamble,
            "articles": [{"number": a.number, "text": a.text} for a in instrument.articles],
        }

    @server.tool()
    def cite(law: str, article: Optional[str] = None) -> Dict:
        """Return the citation for an instrument, or for one article of it."""
        instrument = corpus.get(law)
        if instrument is None:
            return {"error": f"unknown instrument: {law}", "known": [i.id for i in corpus.instruments]}
        return {
            "citation": instrument.citation(article),
            "source_url": instrument.source_url,
            "retrieved_at": instrument.retrieved_at,
        }

    return server


def main() -> None:
    build_server().run("stdio")


if __name__ == "__main__":
    main()
