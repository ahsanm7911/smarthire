"""Lazy spaCy loader.

Uses the `en_core_web_sm` NER model when installed (names, organisations, locations).
If the model is missing, NER-based fallbacks are skipped and the rule-based
extractors still work; `ner_available()` lets the parser report this.
"""

import logging
import threading
from functools import lru_cache

logger = logging.getLogger("smarthire.parser")
_lock = threading.Lock()


@lru_cache(maxsize=1)
def _load():
    with _lock:
        try:
            import spacy

            return spacy.load("en_core_web_sm", disable=["lemmatizer", "tagger", "attribute_ruler"])
        except (OSError, ImportError):
            logger.warning("spaCy model en_core_web_sm not installed; NER fallbacks disabled")
            return None


def ner_available() -> bool:
    return _load() is not None


def entities(text: str, labels: set[str]) -> list[str]:
    """Named entities of the given labels (e.g. {"PERSON"}), in document order."""
    nlp = _load()
    if nlp is None or not text.strip():
        return []
    doc = nlp(text[:5000])
    return [e.text.strip() for e in doc.ents if e.label_ in labels]


def warmup() -> None:
    _load()
