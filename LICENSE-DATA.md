# Corpus licence: CC0 1.0 Universal

The corpus in this repository (`corpus.jsonl`, `sources.json`, `manifest.json`)
is dedicated to the public domain under
[CC0 1.0 Universal](https://creativecommons.org/publicdomain/zero/1.0/).

You can copy it, redistribute it, change it and use it commercially, without
asking and without attribution.

## What the corpus is

Egyptian legislative texts, republished as an open corpus. The maintainer is a
lawyer and has confirmed that official legislative texts can be republished this
way.

## What the corpus is not

- **Not the authoritative text.** The Official Gazette prevails over anything
  here. Before relying on an article, check it against the official source named
  in the record.
- **Not legal advice.**
- **Not a consolidated version with a legal status of its own.** Each record
  names the instrument, its number and year, and the official URL it was
  transcribed from, with the date it was retrieved. Amendments published after
  that date are not in it.

## Provenance

Every record carries:

| Field | Meaning |
| --- | --- |
| `source_url` | The official URL the text was transcribed from |
| `retrieved_at` | The date it was retrieved |
| `sha256` | The hash of the file that was read |
| `publisher` | The body that published it |
| `extraction` | How the text was read (`ocr` or `text`) |
