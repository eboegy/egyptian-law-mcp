"""Arabic text handling: cleanup after PDF extraction, and search keys.

Two different jobs live here.

``clean_extracted`` takes text that came out of a PDF and makes it readable
again: bidi control characters removed, presentation forms folded to plain
Arabic letters, tatweel dropped, stray spaces collapsed.

``search_key`` takes readable Arabic and reduces it to what two spellings of the
same word share: no diacritics, no tatweel, alef and hamza forms unified, final
yaa and ta marbuta unified, Arabic-Indic digits turned into Western ones. The
search index stores keys, never the display text.
"""

from __future__ import annotations

import re
import unicodedata

__all__ = [
    "clean_extracted",
    "search_key",
    "to_western_digits",
    "to_arabic_indic",
    "collapse_whitespace",
]

_BIDI_CONTROLS = dict.fromkeys(
    map(ord, "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u200b\u200c\u200d\ufeff"),
    None,
)

_ARABIC_INDIC = "٠١٢٣٤٥٦٧٨٩"
_EXTENDED_ARABIC_INDIC = "۰۱۲۳۴۵۶۷۸۹"
_WESTERN = "0123456789"

_TO_WESTERN = {ord(a): w for a, w in zip(_ARABIC_INDIC, _WESTERN)}
_TO_WESTERN.update({ord(a): w for a, w in zip(_EXTENDED_ARABIC_INDIC, _WESTERN)})
_TO_ARABIC = {ord(w): a for w, a in zip(_WESTERN, _ARABIC_INDIC)}

#: Letters that carry diacritics in fully vocalised text.
_DIACRITICS = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]")

#: Alef with any hamza form, and the bare alef, all fold to bare alef.
_ALEF_FORMS = {"\u0622": "\u0627", "\u0623": "\u0627", "\u0625": "\u0627", "\u0671": "\u0627"}
_ALEF_TABLE = {ord(k): v for k, v in _ALEF_FORMS.items()}
_YAA_FORMS = {"\u0649": "\u064a", "\u06cc": "\u064a"}
_YAA_TABLE = {ord(k): v for k, v in _YAA_FORMS.items()}


def to_western_digits(text: str) -> str:
    """Turn ٠١٢٣٤٥٦٧٨٩ and ۰۱۲۳۴۵۶۷۸۹ into 0123456789."""
    return text.translate(_TO_WESTERN)


def to_arabic_indic(text: str) -> str:
    """Turn 0123456789 into ٠١٢٣٤٥٦٧٨٩."""
    return text.translate(_TO_ARABIC)


def collapse_whitespace(text: str) -> str:
    """Collapse runs of spaces, and runs of blank lines, without touching line breaks."""
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def clean_extracted(text: str) -> str:
    """Make PDF-extracted Arabic readable again.

    The steps, in order: drop bidi controls and zero-width marks, fold
    presentation forms to plain letters (NFKC), drop tatweel, then repair the
    one systematic defect of these files: the lam-alef ligature arrives in
    visual order as alef followed by lam, so ``األ`` has to become ``الأ``,
    ``اإل`` has to become ``الإ`` and ``اآل`` has to become ``الآ``.

    Anything past those cases is left alone on purpose. Guessing at a mid-word
    reversal would corrupt correct words, and a legal corpus that quietly
    rewrites words is worse than one that admits where it came from.
    """
    text = text.translate(_BIDI_CONTROLS)
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u0640", "")
    text = text.replace("\u0623\u0644", "\u0644\u0623")  # أل -> لأ  (visual-order ligature)
    text = text.replace("\u0625\u0644", "\u0644\u0625")
    text = text.replace("\u0622\u0644", "\u0644\u0622")
    return collapse_whitespace(text)


def search_key(text: str) -> str:
    """Reduce Arabic text to the form used for matching."""
    text = text.translate(_BIDI_CONTROLS)
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u0640", "")
    text = _DIACRITICS.sub("", text)
    text = text.translate(_ALEF_TABLE)
    text = text.translate(_YAA_TABLE)
    text = text.replace("\u0629", "\u0647")  # ta marbuta -> haa
    text = text.replace("\u0624", "\u0648").replace("\u0626", "\u064a")
    text = to_western_digits(text)
    text = re.sub(r"[^\w\s\u0600-\u06ff]", " ", text)
    return collapse_whitespace(text.lower())
