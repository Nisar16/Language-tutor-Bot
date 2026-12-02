"""The stored list is not a lesson. Mistake mode asks the model."""

from __future__ import annotations

from pathlib import Path

from language_tutor.dialogue.mistake_library import Mistake, select_mistakes
from language_tutor.dialogue.validate import MIN_LINES
from language_tutor.schema import Character, Lesson, LessonRequest, Line, QuizItem, VocabItem

_HISTORY = "mistake-ids.txt"


def uses_mistake_library(request: LessonRequest) -> bool:
    """Stored mistakes are not used. The prompt asks for mistakes people actually make."""
    del request
    return False


def read_seen_mistakes(root: Path) -> set[str]:
    path = root / ".cache" / _HISTORY
    try:
        return {line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}
    except OSError:
        return set()


def remember_mistakes(root: Path, ids: list[str]) -> None:
    path = root / ".cache" / _HISTORY
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = read_seen_mistakes(root)
    ordered = list(seen) + [item for item in ids if item not in seen]
    path.write_text("\n".join(ordered) + "\n", encoding="utf-8")


def build_mistake_lesson(request: LessonRequest, seen: set[str] | None = None) -> tuple[Lesson, list[str]]:
    count = max(MIN_LINES, min(16, request.length))
    picked = select_mistakes(request.topic, request.level, count, seen)
    lines = [_line(index, item) for index, item in enumerate(picked, start=1)]
    words = _vocab(picked)
    quiz = []
    if request.include_quiz and picked:
        quiz = [
            QuizItem(f"How do you say: {item.english}", item.correct)
            for item in picked[:2]
        ]
    focus = picked[0].explanation if len(picked) == 1 else "Real mistakes English speakers make in Italian."
    lesson = Lesson(
        topic=request.topic,
        learner_language=request.learner_language,
        target_language=request.target_language,
        level=request.level,
        style="whiteboard",
        mode="mistakes",
        aspect_ratio="9:16",
        grammar_focus=focus,
        setting="Real mistakes English speakers make in Italian.",
        gloss_language=request.learner_language,
        provider="mistake-library",
        characters=[
            Character("teacher", "Teacher", "teacher", "A calm tutor at the board.", "teacher_warm"),
        ],
        vocabulary=words,
        lines=lines,
        recap=_recap(picked),
        quiz=quiz,
    )
    return lesson, [item.id for item in picked]


def _line(index: int, item: Mistake) -> Line:
    return Line(
        index,
        "teacher",
        f"{item.incorrect} || {item.correct}",
        item.english,
        item.explanation,
        3.2,
        "target",
        " || ".join(item.examples),
    )


def _vocab(items: list[Mistake]) -> list[VocabItem]:
    rows: list[VocabItem] = []
    for item in items:
        word = item.correct.split()[0]
        rows.append(VocabItem(word, item.english))
        if len(rows) == 3:
            break
    while len(rows) < 3:
        rows.append(VocabItem("ho", "I have"))
    return rows


def _recap(items: list[Mistake]) -> list[str]:
    bullets = [item.explanation for item in items[:3]]
    while len(bullets) < 2:
        bullets.append("Say the Italian a native uses for that meaning.")
    return bullets
