# Contributing

Two kinds of contribution are wanted: more laws, and better text.

## Adding a law

1. Find the official PDF. The Presidency, the Official Gazette (alamiria.com),
   the Ministry of Justice, and the regulators (eta.gov.eg, fra.gov.eg,
   gafi.gov.eg, pdpc.gov.eg) each publish the laws they administer.
2. Add an entry to `sources.json` with the title in Arabic and English, the
   number, the year, the publisher, the URL and the date you retrieved it.
3. Run `python tools/ingest.py --only <id>` and then
   `python tools/ingest.py --assemble`.
4. Open a pull request with the updated `sources.json`, `corpus.jsonl` and
   `manifest.json`.

A law without an official URL is not accepted, however good the text.

## Reporting bad text

Open an issue with the instrument, the article number, what the article says in
the corpus and what the official PDF says. Please do not fix a single article by
hand: the corpus is generated, and a hand edit disappears on the next build.

## Code

`ruff check .` and `pytest` must pass. Keep the library free of runtime
dependencies.
