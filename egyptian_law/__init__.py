"""Egyptian legislation, article by article, for people building legal tools."""

from .arabic import clean_extracted, search_key, to_arabic_indic, to_western_digits
from .corpus import Article, Corpus, Hit, Instrument, load_corpus

__version__ = "0.1.0"

__all__ = [
    "Article",
    "Corpus",
    "Hit",
    "Instrument",
    "clean_extracted",
    "load_corpus",
    "search_key",
    "to_arabic_indic",
    "to_western_digits",
    "__version__",
]
