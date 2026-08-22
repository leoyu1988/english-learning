import re
import unicodedata


_WHITESPACE = re.compile(r"\s+")
_TERMINAL_PUNCTUATION = re.compile(r"[.,!?。！？]+$")


def normalize_english(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).strip()
    normalized = _WHITESPACE.sub(" ", normalized).casefold()
    return _TERMINAL_PUNCTUATION.sub("", normalized).strip()
