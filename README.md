# egyptian-law-mcp · القانون المصري

> **إصدار 0.1.0-alpha · نص مستخرج آليًا، لم تجرَ مراجعته بعد**
>
> هذا المتن مستخرج آليًا من ملفات رسمية، وكل مادة فيه تحمل `needs_review`، ولم
> تُوقَّع أي دفعة من قبل محامٍ حتى الآن. أرقام المواد مأخوذة من الصفحة نفسها، إلا
> أن الاستخراج الآلي يخطئ، فلا يُبنى على هذا المتن رأي قانوني، ولا يُستشهد به قبل
> مراجعة الأصل. الجريدة الرسمية هي المرجع. وخطوات المراجعة التي تحوّل هذا المتن
> إلى متن يمكن الاستشهاد به موضحة تحت [Review](#review--المراجعة).
>
> ورقم المادة الغائب عن هذا المتن مذكور في `manifest.json` مع سببه: إما أن النص
> الرسمي نفسه يذكر أن المادة أُلغيت، وحينها يُذكر رقم الصفحة والنص المكتوب، وإما
> أن الرقم غائب والسبب غير ثابت. والحالتان مفصولتان بالاسم، ولا يُوصف رقم بأنه
> ملغى إلا إذا كان النص الرسمي يقول ذلك.

> **Version 0.1.0-alpha · machine-extracted, not yet reviewed**
>
> Every article here was extracted automatically from an official file. Each one
> carries `needs_review`, and no batch has been signed by a lawyer yet. The
> article numbers are read from the page itself, but automatic extraction makes
> mistakes: do not rely on this as legal advice, and check the official text
> before citing it. The Official Gazette prevails. The review process that turns
> this into a corpus you can cite is described under [Review](#review--المراجعة).
>
> An article number that is absent from this corpus is listed in `manifest.json`
> with its reason: either the printed instrument itself marks that article as
> repealed, in which case the manifest gives the page and the words it uses, or
> the number is simply absent and the reason is not established. The two are
> kept apart by name. No number is called repealed on the strength of anything
> but the official text saying so.


[![CI](https://github.com/eboegy/egyptian-law-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/eboegy/egyptian-law-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Data: CC0](https://img.shields.io/badge/data-CC0-lightgrey.svg)](LICENSE-DATA.md)

Egyptian legislation, article by article, for AI assistants and for code.

An MCP server and a Python library over the text of Egyptian laws. Ask an
assistant "what does the cybercrime law say about blocking a website", and it
gets article 7 back with the law's number, year, the article text and a citation
you can paste into a memo.

- **Article level, not document level.** Every answer names the instrument and
  the article, never a chunk of an unnamed PDF.
- **Provenance on every record.** Each instrument carries the official URL it
  was transcribed from, the date it was retrieved and the SHA-256 of the file.
- **Arabic search that works.** The index folds alef and hamza forms, ta marbuta,
  diacritics, tatweel and Arabic-Indic digits, so a query finds the article even
  when the spelling differs.
- **No database, no service.** One JSON Lines file, held in memory. The library
  has no runtime dependencies; the server needs only the MCP SDK.

## Coverage · التغطية

ما في المتن الآن، وما ينقصه، ولماذا. الأعداد والأرقام الغائبة في الجدول ده
مأخوذة من `manifest.json`، والأسباب مكتوبة هنا في نفس السطر.

| Instrument | Articles | Official source | What is missing |
| --- | --- | --- | --- |
| قانون مكافحة جرائم تقنية المعلومات 175/2018 | 45 | `elec.eecourts.gov.eg` | Nothing. Articles 1–45, every number read from the page. |
| قانون حماية حقوق الملكية الفكرية 82/2002 | 206 | `elec.eecourts.gov.eg` | Nothing. Articles 1–206, every number read from the page. |
| قانون الشركات 159/1981 | 189 | `eta.gov.eg` | Nothing missing: articles 1–186, every number read from the page. The file also carries the promulgation decree's three articles, kept in a separate part. |
| دستور جمهورية مصر العربية 2019 | 254 | `presidency.eg` | Every number present, 1–254, each read from the page. Two articles read short of what their page prints (182 and 222): the reader lost a line of each. Said here rather than passed off as complete. |
| القانون المدني 131/1948 | 1067 | `eta.gov.eg` | 82 of the code's 1149 numbers are absent. The file marks 56 of them itself: "المواد من 54 إلى 80 ملغاة" on page 5 and "المواد من 389 إلى 417 ملغاة" on page 31, both recorded in `manifest.json` with their page and wording. The other 26 are simply absent: the printed text does not say why, and the manifest calls them absent with the reason not established rather than repealed. Each has to be checked against the page during review. |
| قانون التجارة 17/1999 | 775 | `eta.gov.eg` | Nothing missing: articles 1–772, every number read from the page. The file also carries the promulgation decree's three articles, kept in a separate part so they can never be returned as the code's article 1. |
| قانون العمل 14/2025 | — | `mof.gov.eg` | Not in this release. The official file was retrieved (110 pages), but the reader splits it into fifteen numbered parts instead of one, so its article numbering cannot be trusted yet. Labour 12/2003 is repealed by this law and is not shipped. |
| قانون العقوبات 58/1937 | — | — | No official full text found. |
| قانون الأحوال الشخصية 143/1994 | — | — | No official full text found. |
| قانون حماية البيانات 151/2020 | — | — | No official full text found. |

## Review · المراجعة

المراجعة بتتم على دفعات من عشرين مادة. كل مادة عليها أربع مراجعات: النص مطابق
للصفحة، الرقم صح، الحالة (ساري/معدّل/ملغى) صح، والمصدر الرسمي مفتوح ومطابق. بعد
الأربعة، المحامي بيوقّع الدفعة، ووقتها بيتكتب `reviewed_by` و`reviewed_at` على
كل مادة في الدفعة.

**دفعة من غير توقيع ما بتنزلش في إصدار.** المواد اللي عليها `needs_review` هي
اللي لسه ما اتوقّعتش، و`manifest.json` بيقول كل واحدة فيها إيه.

نموذج الدفعة الأولى موجود في [`docs/batch-01.md`](docs/batch-01.md)، وقواعد
المراجعة في [`docs/review-guide.md`](docs/review-guide.md).

Review runs in batches of twenty articles. Each article gets four checks: the text
matches the page, the number is right, the status (in force, amended, repealed)
is right, and the official source opens and matches. When all four pass, the
reviewer signs the batch and `reviewed_by` and `reviewed_at` are written onto
every article in it.

**A batch that is not signed never ships.** Articles still marked `needs_review`
are the ones nobody has signed, and `manifest.json` says so for each of them.


## Install

```bash
pip install "egyptian-law @ git+https://github.com/eboegy/egyptian-law-mcp.git"
pip install "egyptian-law[mcp] @ git+https://github.com/eboegy/egyptian-law-mcp.git"
```

For development:

```bash
git clone https://github.com/eboegy/egyptian-law-mcp.git
cd egyptian-law-mcp
pip install -e ".[dev,mcp]"
pytest
```

## Connect it to an MCP client

Any client that speaks MCP over stdio. For Claude Desktop, add this to
`claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "egyptian-law": {
      "command": "python",
      "args": ["-m", "egyptian_law.server"]
    }
  }
}
```

Or, when installed with the console script:

```json
{
  "mcpServers": {
    "egyptian-law": { "command": "egyptian-law-mcp" }
  }
}
```

## The tools it exposes

| Tool | What it does |
| --- | --- |
| `list_laws` | The instruments in the corpus, with article counts and sources |
| `search_articles` | Full-text search over article text, Arabic-normalised, optionally narrowed to one law |
| `get_article` | One article in full, with its citation and source URL |
| `get_law` | One instrument: metadata, preamble and every article |
| `cite` | The citation for an instrument or one of its articles |

## Use it from Python

```python
from egyptian_law import load_corpus

corpus = load_corpus()
hits = corpus.search("حجب المواقع", limit=3)
for hit in hits:
    print(hit.citation, "—", hit.snippet[:120])

article = corpus.get("cybercrime-175-2018").article("7")
print(article.text)
print(corpus.get("cybercrime-175-2018").citation("7"))
```

## The corpus

The corpus is built, never hand-edited. `tools/ingest.py` downloads each
instrument from the official URL recorded in `sources.json`, reads it page by
page, splits it into a preamble and numbered articles, and writes
`corpus.jsonl` plus `manifest.json` with the counts, hashes and retrieval dates.

```bash
python tools/ingest.py --list                  # what is in sources.json, and what is cached
python tools/ingest.py --only labour-12-2003   # add or refresh one instrument
python tools/ingest.py --assemble              # rewrite corpus.jsonl and manifest.json
```

Adding a law is one entry in `sources.json` and one command. That is the part
meant to be reused: point it at another official PDF and the corpus grows.

### Why the importer reads pages instead of copying text

The official PDFs carry a text layer, and that text layer is wrong in a way that
matters: the lam-alef ligature is stored in visual order, so **التعديلات** comes
out as **التعديالت** in every word that has it. A corpus with that defect is
searchable but not quotable, and a lawyer will see it in the first sentence.

So the default backend renders each page and reads it with Tesseract's Arabic
model. The text-layer backend is still there (`"extract": "text"` in
`sources.json`) for PDFs exported from a word processor, where it is clean and
much faster.

Every record says which backend produced it (`"extraction": "ocr"`).

### Coverage

Coverage is what `manifest.json` reports, instrument by instrument. A law is in
the corpus only when its official PDF was retrieved and transcribed; there is no
"probably" row. If you need a law that is not here, add its official URL to
`sources.json` and run the importer.

## Licence

- **Code: MIT.** See [LICENSE](LICENSE).
- **Corpus: CC0.** See [LICENSE-DATA.md](LICENSE-DATA.md). The Official Gazette
  prevails over any text here, each instrument names the official source it came
  from and the date it was retrieved, and nothing in this repository is legal
  advice.

---

## بالعربية

مشروع مفتوح المصدر يجعل نصوص القوانين المصرية متاحة **مادةً مادة** للمساعدين
الذكاء الاصطناعي وللكود: سيرفر MCP ومكتبة بايثون.

- كل إجابة تحمل اسم القانون ورقم المادة ونصها، ومعها **استشهاد** جاهز للنسخ،
  ورابط المصدر الرسمي وتاريخ استخراجه.
- بحث عربي يتجاوز اختلاف الإملاء: توحيد الألف والهمزة والتاء المربوطة، وإزالة
  التشكيل والتطويل، وتحويل الأرقام العربية الهندية.
- لا قاعدة بيانات ولا خدمة تعمل في الخلفية: ملف واحد بصيغة JSON Lines، والمكتبة
  بلا أي اعتماديات وقت التشغيل.

**التغطية:** ما يذكره `manifest.json` فقط، ومفصّلة في جدول [التغطية](#coverage--التغطية)
فوق. القانون لا يدخل المجموعة إلا بعد استخراج نصه من ملف رسمي، ولا توجد صفوف
"تقريبية".

**بناء المجموعة:** `tools/ingest.py` ينزّل الملف من الرابط الرسمي المسجل في
`sources.json`، ويقرأه صفحة صفحة، ويقسمه إلى مقدمة ومواد مرقمة، ثم يكتب
`corpus.jsonl` و`manifest.json`. إضافة قانون جديد = سطر في `sources.json` وأمر
واحد.

**سبب القراءة بالـ OCR:** الطبقة النصية في الملفات الرسمية تخزن لام-ألف في ترتيب
بصري، فتخرج «التعديلات» في صورة «التعديالت» في كل كلمة. مجموعة بهذا العيب
تُبحث ولا تُقتبس، وأول من يلاحظها محامٍ. لذلك يُقرأ كل سطر من صورة الصفحة.

**الترخيص:** الكود MIT، والمجموعة CC0. الجريدة الرسمية هي المرجع، ولا يُعد أي
شيء هنا رأيًا قانونيًا.
