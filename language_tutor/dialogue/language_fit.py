"""Tell when a saved lesson was written in a different language than the request."""

from __future__ import annotations

import re

_CLUES = {
    "it": {"io", "sono", "non", "che", "il", "lo", "gli", "una", "per", "faccio", "mangio", "corro", "dormo"},
    "de": {"ich", "nicht", "und", "der", "die", "das", "ein", "eine", "ist", "mache", "laufe", "esse", "schlafe"},
    "fr": {"je", "suis", "nous", "vous", "les", "est", "pas", "dans", "avec"},
    "es": {"yo", "soy", "el", "los", "una", "por", "estoy", "como"},
    "en": {"the", "and", "are", "you", "my"},
}


def wrong_language(target_language: str, texts: list[str]) -> bool:
    """True when the lines clearly belong to a language other than the one requested."""
    code = "".join(char for char in target_language.casefold() if char.isalpha())[:2]
    tokens: set[str] = set()
    for text in texts:
        tokens.update(re.findall(r"[a-zàáèéìíòóùúäöüßñ]+", text.casefold()))
    scores = {language: len(tokens & clues) for language, clues in _CLUES.items()}
    if not any(scores.values()):
        return False
    best = max(scores, key=lambda language: scores[language])
    return best != code and scores[best] > scores.get(code, 0)
