"""Keep a lives short on the exact word named in the file.

A model often writes a correct life, then labels it with a translation or a
conjugated form. The card and every expression stay on the word that was asked for.
"""

from __future__ import annotations

import re
from dataclasses import replace

from language_tutor.schema import Lesson

# Words that introduce an expression. They are not the verb the topic names.
_SKIP = frozenset(
    {
        "mi", "ti", "ci", "vi", "si", "lo", "la", "li", "le", "gli", "ne",
        "un", "uno", "una", "il", "i", "di", "a", "da", "in", "con", "su",
        "per", "tra", "fra", "che", "non", "io", "tu", "lui", "lei", "noi",
        "voi", "loro", "e", "ed", "o", "ma", "the", "a", "an", "to", "my", "your",
    }
)


def named_lives_word(topic: str) -> str:
    """The one word a lives short must use. A phrase is a theme, so the model may choose."""
    text = " ".join(str(topic).split()).strip(" .")
    if not text or " " in text or text.casefold() in {"word", "words", "lives"}:
        return ""
    return text


def has_word(text: str, word: str) -> bool:
    if not word:
        return False
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, flags=re.IGNORECASE) is not None


def lock_expression(target: str, word: str) -> str:
    """Put the exact word where the expression's verb is, and leave a line that already has it."""
    text = " ".join(str(target).split())
    if not word or has_word(text, word):
        return text
    tokens = text.split()
    index = next(
        (i for i, token in enumerate(tokens) if _bare(token).casefold() not in _SKIP and _bare(token)),
        None,
    )
    rest = " ".join(tokens[index + 1 :]) if index is not None else text
    ending = text[-1] if text and text[-1] in ".!?" else ""
    rest = rest.rstrip(".!?")
    phrase = f"{word} {rest}".strip()
    if ending and not phrase.endswith(ending):
        phrase += ending
    return phrase


def lock_focus(focus: str, word: str) -> str:
    """The card title is the asked word. The meaning stays beside it."""
    gloss = ""
    for part in str(focus).split("||"):
        piece = " ".join(part.split())
        folded = piece.casefold()
        if not piece or folded == word.casefold():
            continue
        if folded.startswith("the ") and "word" in folded:
            continue
        if "plain" in folded and "meaning" in folded:
            continue
        gloss = piece
        break
    if not gloss:
        return word
    return f"{word} || {gloss}"


def lock_lives_lesson(lesson: Lesson) -> Lesson:
    word = named_lives_word(lesson.topic)
    if lesson.mode != "lives" or not word:
        return lesson
    lines = [replace(line, target=lock_expression(line.target, word)) for line in lesson.lines]
    return replace(lesson, grammar_focus=lock_focus(lesson.grammar_focus, word), lines=lines)


def _bare(token: str) -> str:
    return token.strip(".,;:!?¡¿\"'«»()[]")
