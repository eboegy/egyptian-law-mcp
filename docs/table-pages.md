# Reading a law that is printed as a table

Most of the official Egyptian law PDFs do not print a law as prose. They print
it as a ruled table: the article number in a narrow column on the right, the
article itself in the wide column beside it. Reading such a page with an OCR
mode that assumes one block of text loses the number column first. The text
survives, the numbering does not, and every article boundary goes with it.

The reader in `tools/layout.py` therefore takes the two halves of the page from
two different places, and this is the whole idea:

- **The article numbers come from the PDF's own text layer.** That layer is
  unusable for Arabic: every lam-alef is stored in visual order, so
  `التعديلات` is stored as `التعديالت` and no amount of cleaning recovers it. The
  layer is exact for digits, though, and article numbers are digits in a column
  of their own. `pdftotext -bbox` gives each digit with its position on the page,
  and that position is the row boundary.
- **The article text comes from OCR of the row.** The page is rendered, the grey
  watermark is dropped by thresholding the ink, and each row between two numbers
  is read on its own.

Three failure modes this removes, all of which shipped silently in earlier
versions of this importer:

1. **A misread digit.** OCR reads `٢٧` as `٧` often enough that a corpus built
   that way quietly loses an article and misnumbers the rest. The layer never
   misreads a digit.
2. **A lost row.** Splitting on detected table rules loses rows wherever the
   watermark has eaten a rule, and the second article in a merged row is then
   glued onto the end of the first. Using the printed numbers as boundaries
   means a row cannot be lost without its number going missing too, and a missing
   number is visible in the manifest.
3. **A phantom row.** A cross-reference (`المادة ٨٩ من القانون رقم ...`), a list
   marker or a date printed in the same column looks exactly like an article
   number. A number that does not move the sequence forward by a plausible step
   is now treated as part of the article above it.

## The same page printed as running text

Not every instrument is a table. Some print `المادة ١٦` as a centred heading
above each article, often with an amendment note after it that wraps onto a
second line. The layer is still the source of the number: the word for
"article" is recognised by normalising it back out of presentation forms and
reversing it, because the string `المادة` never appears in the layer as such.
A centred digit alone on a short line counts as a heading too, since the word
sometimes does not survive at all.

## Two mistakes that cost a whole instrument

**Mixing points and pixels.** The layer reports positions in PDF points; the
page is cropped in pixels. On a Letter page rendered at 200dpi the difference is
a factor of 2.8, and without the conversion every band lands in the top third of
the page while everything below it is swallowed by the last band. The symptom is
not an error: it is articles with no text and a long list of missing numbers, on
one instrument and not the others, because the scale depends on the page size.
Multiply the layer's `yMin` by `image_height / page_height` before cropping.

**Knowing one digit set.** Arabic is printed with two: the Arabic-Indic digits
(`٠١٢٣٤٥٦٧٨٩`) that the Ministry of Justice files use, and the extended
Arabic-Indic digits (`۰۱۲۳۴۵۶۷۸۹`) that the Ministry of Finance file uses. A
translator that knows only the first leaves the second as-is, the digits are then
stripped as non-numeric, and every article in the file disappears without a
single error message. `ARABIC_DIGITS` in `layout.py` maps both.

A third one is not a bug but a trap: a heading is a heading because of how few
letters share its line, not because of where it sits. Some files centre it, some
set it hard against the right margin, and one splits the word for "article" into
two text runs, so the line carries five tokens and still contains only one word.

## What to check when adding an instrument

- `python tools/read_table.py --only <id> --max-pages 9 --dpi 200` then
  `--assemble`, and read the `coverage` dict in `.cache/<id>/articles.json`.
- `numbers_unread` lists articles whose number came from the table's order
  rather than from the page. Each one is a number the reviewer must confirm by
  eye.
- `numbers_missing` lists numbers the instrument prints that no article in the
  corpus carries. A non-empty list is a defect to fix or a gap to declare in the
  README, never a number to quietly renumber away.
