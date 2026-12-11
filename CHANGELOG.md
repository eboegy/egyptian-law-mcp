# Changelog

## [Unreleased]

## [0.1.0-alpha] - 2026-12-11

First public pre-release. Six instruments, 2495 articles, every one marked
`needs_review`: no batch has been signed by a lawyer yet.

The instruments: the Constitution of 2019 (254 articles), the Civil Code
131/1948 (1030, with the 119 numbers repealed by later amendments listed), the
Commercial Code 17/1999 (774), Companies 159/1981 (186), Intellectual Property
82/2002 (206) and Cybercrime 175/2018 (45).

### Added

- `tools/read_table.py` and `tools/layout.py`: read a law page as a ruled table.
  Article numbers come from the PDF's own text layer, which is exact for digits,
  and the article text from OCR of the row between them. Running-text instruments
  (`المادة ١٦` as a centred heading) are read from the same source of truth.
- Coverage reporting per instrument: the article numbers taken from the table's
  order rather than read, and the numbers the instrument prints that the corpus
  does not carry. `tests/test_corpus_numbers.py` fails an undeclared gap.
- `docs/`: citation grammar, corpus specification, the law list, the ingest
  runbook, the review guide, the first review sheet, and `table-pages.md`
  describing how a two-column page is read.
- README coverage table and the review workflow.

### Changed

- Labour 12/2003 is excluded: repealed by 14/2025, and the official copy found
  is a partial text.

## [0.1.0]

### Added

- `egyptian_law` library: corpus loading, Arabic-normalised search, article
  lookup and citation.
- MCP server with `list_laws`, `search_articles`, `get_article`, `get_law` and
  `cite`.
- `tools/ingest.py`: build the corpus from the official PDFs listed in
  `sources.json`, page by page, with a per-page cache so a build can be resumed.
- `manifest.json`: instrument counts, article counts, source URLs, retrieval
  dates and hashes.
- Tests for the Arabic handling, the search and the citations.
