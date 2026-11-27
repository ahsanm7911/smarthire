import re
import unicodedata

_LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}
_SPACES = re.compile(r"[   -​  　]+")
_ZERO_WIDTH = re.compile(r"[‌‍﻿]")


def normalize_text(text: str) -> str:
    """Unicode cleanup that keeps tabs (column gaps) and dashes (date ranges) intact."""
    for k, v in _LIGATURES.items():
        text = text.replace(k, v)
    text = unicodedata.normalize("NFKC", text)
    text = _ZERO_WIDTH.sub("", text)
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = text.replace("−", "-").replace("‐", "-").replace("‑", "-")
    parts = [_SPACES.sub(" ", p).strip() for p in text.split("\t")]
    return "\t".join(p for p in parts if p)


def strip_punct(text: str) -> str:
    return re.sub(r"[^\w&/+#. ]+", " ", text).strip()
