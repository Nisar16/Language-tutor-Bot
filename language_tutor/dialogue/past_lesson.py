"""Beginner steps from the present into the everyday Italian past.

One short board: the three ending types stay on the page, then the choice
between essere and avere, then one example for each ending.
Words and conjugation lessons do not use this script.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple

from language_tutor.schema import Character, Lesson, LessonRequest, Line, QuizItem, VocabItem

TRICK_LINE = "Let's make the past."
REPLACE_LINE = "Let's make the past."
CHOOSE_LINE = "Choose essere or avere."
BOTH_LINE = "We use both steps."
CHART_BEATS = (("helpers", "Choose essere or avere."),)
STEP_ONE = "First, change the ending. Are becomes ato, ere becomes uto, and ire becomes ito."
ENDING_CAPTION = "First, change the ending."
CHOICE_CAPTION = "Choose essere or avere."


class _Word(NamedTuple):
    infinitive: str
    gloss: str
    participle: str
    past: str
    ending: str
    helper: str


# Regular past forms only. helper is ho (avere, most verbs) or sono (essere, moving).
_POOL = {
    word.infinitive: word
    for word in (
        _Word("mangiare", "to eat", "mangiato", "I ate.", "are", "ho"),
        _Word("comprare", "to buy", "comprato", "I bought.", "are", "ho"),
        _Word("lavorare", "to work", "lavorato", "I worked.", "are", "ho"),
        _Word("ascoltare", "to listen", "ascoltato", "I listened.", "are", "ho"),
        _Word("guardare", "to watch", "guardato", "I watched.", "are", "ho"),
        _Word("parlare", "to speak", "parlato", "I spoke.", "are", "ho"),
        _Word("andare", "to go", "andato", "I went.", "are", "sono"),
        _Word("arrivare", "to arrive", "arrivato", "I arrived.", "are", "sono"),
        _Word("entrare", "to enter", "entrato", "I entered.", "are", "sono"),
        _Word("tornare", "to return", "tornato", "I returned.", "are", "sono"),
        _Word("restare", "to stay", "restato", "I stayed.", "are", "sono"),
        _Word("ricevere", "to receive", "ricevuto", "I received.", "ere", "ho"),
        _Word("vendere", "to sell", "venduto", "I sold.", "ere", "ho"),
        _Word("ripetere", "to repeat", "ripetuto", "I repeated.", "ere", "ho"),
        _Word("credere", "to believe", "creduto", "I believed.", "ere", "ho"),
        _Word("cadere", "to fall", "caduto", "I fell.", "ere", "sono"),
        _Word("sentire", "to hear", "sentito", "I heard.", "ire", "ho"),
        _Word("finire", "to finish", "finito", "I finished.", "ire", "ho"),
        _Word("pulire", "to clean", "pulito", "I cleaned.", "ire", "ho"),
        _Word("dormire", "to sleep", "dormito", "I slept.", "ire", "ho"),
        _Word("partire", "to leave", "partito", "I left.", "ire", "sono"),
        _Word("salire", "to go up", "salito", "I went up.", "ire", "sono"),
    )
}

# Each turn is one ho verb and one sono verb for every ending.
_PAIRS = {
    "are": (
        ("mangiare", "andare"),
        ("comprare", "arrivare"),
        ("lavorare", "entrare"),
        ("guardare", "tornare"),
        ("parlare", "restare"),
    ),
    "ere": (
        ("ricevere", "cadere"),
        ("vendere", "cadere"),
        ("credere", "cadere"),
        ("ripetere", "cadere"),
    ),
    "ire": (
        ("sentire", "partire"),
        ("finire", "salire"),
        ("dormire", "partire"),
        ("pulire", "salire"),
    ),
}


def uses_past_steps(request: LessonRequest) -> bool:
    """Italian for an English speaker uses this script, so the steps stay exact."""
    return (
        request.mode == "past"
        and request.target_language == "it"
        and request.learner_language == "en"
        and not request.source_text.strip()
    )


def build_past_lesson(request: LessonRequest, turn: int = 0) -> Lesson:
    pairs = trick_verbs(request.topic, turn)
    lines = _steps(pairs)
    vocab = _vocab(pairs)
    quiz = []
    if request.include_quiz:
        quiz = [
            QuizItem(f"What is the past form of {pairs[0].infinitive}?", pairs[0].participle),
            QuizItem(f"What is the past form of {pairs[2].infinitive}?", pairs[2].participle),
        ]
    return Lesson(
        topic=request.topic,
        learner_language=request.learner_language,
        target_language=request.target_language,
        level=request.level,
        style="whiteboard",
        mode="past",
        aspect_ratio="9:16",
        grammar_focus="Change the ending, then choose essere or avere.",
        setting="A whiteboard that keeps the three past types on the page.",
        gloss_language=request.learner_language,
        provider="past-steps",
        characters=[
            Character(
                "teacher",
                "Teacher",
                "teacher",
                "A calm tutor at the board.",
                "teacher_warm",
            )
        ],
        vocabulary=vocab,
        lines=lines,
        recap=[
            "Change are to ato, ere to uto, and ire to ito.",
            "Choose essere or avere.",
            "One example for each ending.",
        ],
        quiz=quiz,
    )


def trick_words(topic: str, turn: int = 0) -> tuple[_Word, ...]:
    """One verb for each ending, in order: are, ere, ire."""
    return trick_verbs(topic, turn)


def trick_verbs(topic: str, turn: int = 0) -> tuple[_Word, _Word, _Word]:
    """One example for each ending. A named infinitive wins. Otherwise the turn picks one."""
    named: dict[str, _Word] = {}
    for token in re.findall(r"[a-zàèéìòù]+", topic.lower()):
        word = _POOL.get(token)
        if word and word.ending not in named:
            named[word.ending] = word
    verbs = []
    for ending in ("are", "ere", "ire"):
        ho_name, _sono_name = _PAIRS[ending][turn % len(_PAIRS[ending])]
        verbs.append(named.get(ending, _POOL[ho_name]))
    return (verbs[0], verbs[1], verbs[2])


def topic_pins_words(topic: str) -> bool:
    """True when the topic already names a verb, so the set does not rotate."""
    return any(token in _POOL for token in re.findall(r"[a-zàèéìòù]+", topic.lower()))


def read_past_turn(root: Path) -> int:
    path = root / ".cache" / "past-trio.txt"
    try:
        return max(0, int(path.read_text(encoding="utf-8").strip() or "0"))
    except (OSError, ValueError):
        return 0


def advance_past_turn(root: Path) -> None:
    path = root / ".cache" / "past-trio.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(read_past_turn(root) + 1), encoding="utf-8")


def _steps(pairs: tuple[_Word, _Word, _Word]) -> list[Line]:
    rows = [
        _line(1, "past", TRICK_LINE, "title", "learner", "", 2.4),
        _line(2, "ato", STEP_ONE, "replace", "learner", "", 5.4),
        _line(3, "io", CHOICE_CAPTION, "chart", "learner", "", 3.2),
    ]
    for index, word in enumerate(pairs, start=4):
        rows.append(_example_line(index, word))
    return rows


def _example_line(index: int, word: _Word) -> Line:
    name = f"{word.infinitive[:1].upper()}{word.infinitive[1:]}"
    say = f"{name} becomes {word.participle}."
    english = word.past.rstrip(".")
    example = (
        f"{word.ending} || {word.helper} || {word.infinitive} || {word.participle} "
        f"|| {word.gloss} || {english}"
    )
    return _line(index, word.participle, say, "example", "learner", example, 4.2)


def _line(
    index: int,
    target: str,
    learner: str,
    point: str,
    say_in: str,
    example: str = "",
    duration: float = 3.2,
) -> Line:
    return Line(index, "teacher", target, learner, point, duration, say_in, example)


def _vocab(pairs: tuple[_Word, ...]) -> list[VocabItem]:
    items = [VocabItem("passato prossimo", "the everyday past")]
    seen = {"passato prossimo"}
    for word in pairs:
        if word.participle in seen:
            continue
        seen.add(word.participle)
        items.append(VocabItem(word.participle, word.past.rstrip(".")))
        if len(items) == 4:
            return items
    return items
