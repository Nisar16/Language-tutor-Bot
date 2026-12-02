"""Checks that a lesson is safe to hand to later video stages."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from language_tutor.dialogue.quiz_cards import quiz_gaps
from language_tutor.schema import Lesson, Storyboard

MAX_TARGET_WORDS = 10
MIN_LINES = 4
MAX_LINES = 40


@dataclass
class CheckResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


_TRANSLATION_MODES = {"dialogue", "words", "conjugation", "past", "pattern", "qa", "story", "explanation", "lives"}


def mistake_change(wrong: str, correct: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The words that actually change. A new number is not a new mistake."""

    def tokens(text: str) -> list[str]:
        return re.findall(r"[^\W\d_]+", text.casefold(), flags=re.UNICODE)

    removed = Counter(tokens(wrong))
    added = Counter(tokens(correct))
    return tuple(sorted((removed - added).elements())), tuple(sorted((added - removed).elements()))


def _same_line(left: str, right: str) -> bool:
    def cleaned(text: str) -> str:
        return "".join(char for char in text.casefold() if char.isalnum())

    return bool(cleaned(left)) and cleaned(left) == cleaned(right)


def _missing_translations(lesson: Lesson) -> list[str]:
    """Every taught line keeps its learner-language translation, in every language pair."""
    if lesson.mode not in _TRANSLATION_MODES:
        return []
    known = lesson.learner_language or "learner"
    errors: list[str] = []
    for line in lesson.lines:
        if not line.target.strip():
            continue
        gloss = line.learner.strip()
        if not gloss:
            errors.append(f"Line {line.index} needs the complete {known} translation of the target line.")
        elif _same_line(gloss, line.target):
            errors.append(f"Line {line.index} repeats the target language. It needs the {known} translation.")
    return errors


def quiz_required(mode: str, include_quiz: bool) -> bool:
    """A dialogue has no quiz. A quiz lesson keeps its questions in the lines."""
    return include_quiz and mode not in {"quiz", "dialogue", "lives"}


def validate_lesson(
    lesson: Lesson,
    expected_length: int | None = None,
    min_lines: int = MIN_LINES,
    include_quiz: bool = True,
) -> CheckResult:
    result = CheckResult()
    if not lesson.grammar_focus.strip():
        result.errors.append("Lesson needs one grammar focus.")
    if not lesson.setting.strip():
        result.errors.append("Lesson needs a setting.")
    if len(lesson.lines) < min_lines or len(lesson.lines) > MAX_LINES:
        result.errors.append(
            f"Lesson needs {min_lines}-{MAX_LINES} lines, got {len(lesson.lines)}."
        )
    if expected_length is not None and len(lesson.lines) != expected_length:
        result.warnings.append(
            f"Requested {expected_length} lines and received {len(lesson.lines)}."
        )
    if len(lesson.recap) < 2:
        result.errors.append("Lesson needs at least 2 recap bullets.")
    if quiz_required(lesson.mode, include_quiz) and len(lesson.quiz) < 1:
        result.errors.append("Lesson needs at least 1 quiz item.")
    if len(lesson.vocabulary) < 3:
        result.errors.append("Lesson needs at least 3 vocabulary items.")

    known = {character.id for character in lesson.characters}
    roles = {character.role for character in lesson.characters}
    if lesson.mode in {"dialogue", "qa"}:
        if "learner" not in roles or "local" not in roles:
            result.errors.append("This lesson shape needs one learner and one local speaker.")
    elif "teacher" not in roles:
        result.errors.append("This lesson shape needs a teacher speaker.")

    seen_indexes: set[int] = set()
    for line in lesson.lines:
        if line.index in seen_indexes:
            result.errors.append(f"Duplicate line index {line.index}.")
        seen_indexes.add(line.index)
        if line.speaker not in known:
            result.errors.append(f"Line {line.index} uses unknown speaker '{line.speaker}'.")
        say_in = line.say_in or "both"
        if say_in == "learner" and not line.learner.strip():
            result.errors.append(f"Line {line.index} is spoken in the learner language but has no text.")
        elif say_in == "target" and not line.target.strip():
            result.errors.append(f"Line {line.index} is spoken in the target language but has no text.")
        elif say_in == "both" and not line.target.strip():
            result.errors.append(f"Line {line.index} is missing the spoken target line.")
        target_words = len(line.target.split())
        if say_in in {"target", "both"} and target_words > MAX_TARGET_WORDS:
            result.warnings.append(
                f"Line {line.index} has {target_words} target words. Keep subtitles to {MAX_TARGET_WORDS}."
            )
        if line.duration_sec < 2 or line.duration_sec > 8:
            result.warnings.append(f"Line {line.index} duration looks unusual: {line.duration_sec}s.")

    if lesson.mode == "mistakes":
        seen_changes: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()
        for line in lesson.lines:
            sides = [part.strip() for part in line.target.split("||")]
            if len(sides) < 2 or not sides[0] or not sides[1]:
                result.errors.append(f"Line {line.index} needs the wrong line and the correct line, separated by ||.")
                break
            if not line.learner.strip():
                result.errors.append(f"Line {line.index} needs the learner-language meaning of the correct line.")
                break
            if "||" in line.learner:
                meanings = [part.strip() for part in line.learner.split("||")]
                if len(meanings) < 2 or not meanings[0] or not meanings[1]:
                    result.errors.append(
                        f"Line {line.index} needs the translation of the wrong line and the translation of the correct line."
                    )
                    break
            if not line.learning_point.strip():
                result.errors.append(f"Line {line.index} needs a short written reason.")
                break
            change = mistake_change(sides[0], sides[1])
            if change == ((), ()):
                result.errors.append(
                    f"Line {line.index} only changes a number or a mark. Use a mistake learners actually make."
                )
                break
            if change in seen_changes:
                result.errors.append(
                    f"Line {line.index} repeats a mistake already in the lesson. Do not add another line just to fill the space."
                )
                break
            seen_changes.add(change)

    if lesson.mode == "lives":
        seen_expressions: set[str] = set()
        for line in lesson.lines:
            key = "".join(char for char in line.target.casefold() if char.isalnum())
            if not key:
                result.errors.append(f"Line {line.index} needs the expression.")
                break
            if key in seen_expressions:
                result.errors.append(
                    f"Line {line.index} repeats an expression already in the lesson."
                )
                break
            seen_expressions.add(key)

    result.errors.extend(quiz_gaps(lesson))

    if lesson.mode == "compare":
        headings = [part.strip() for part in lesson.grammar_focus.split("||")]
        if len(headings) < 2 or not headings[0] or not headings[1]:
            result.errors.append("A comparison needs two headings separated by ||.")
        for line in lesson.lines:
            target_sides = [part.strip() for part in line.target.split("||")]
            learner_sides = [part.strip() for part in line.learner.split("||")]
            if (
                len(target_sides) < 2
                or not target_sides[0]
                or not target_sides[1]
                or len(learner_sides) < 2
                or not learner_sides[0]
                or not learner_sides[1]
            ):
                result.errors.append(f"Line {line.index} needs both sides, separated by ||.")
                break

    result.errors.extend(_missing_translations(lesson))

    if lesson.gloss_language != lesson.learner_language:
        result.warnings.append(
            f"Glosses are in '{lesson.gloss_language}', while the learner language is '{lesson.learner_language}'."
        )
    return result


def validate_storyboard(lesson: Lesson, storyboard: Storyboard, include_quiz: bool = False) -> CheckResult:
    result = CheckResult()
    if storyboard.aspect_ratio != "9:16":
        result.errors.append("Storyboard must stay 9:16.")
    line_kinds = {"dialogue", "teach"}
    coverage: dict[int, int] = {line.index: 0 for line in lesson.lines}
    for shot in storyboard.shots:
        if shot.kind in line_kinds:
            if not shot.line_indexes:
                result.errors.append(f"{shot.kind} shot {shot.shot_id} has no line.")
            for index in shot.line_indexes:
                if index not in coverage:
                    result.errors.append(f"Shot {shot.shot_id} references missing line {index}.")
                else:
                    coverage[index] += 1
        elif shot.line_indexes:
            result.errors.append(f"{shot.kind} shot {shot.shot_id} should not own lesson lines.")
        if shot.example.strip() and shot.kind not in line_kinds:
            result.errors.append(f"Shot {shot.shot_id} has an example but is not a lesson shot.")
    for index, count in coverage.items():
        if count != 1:
            result.errors.append(f"Line {index} is covered {count} times. It needs exactly one shot.")
    kinds = {shot.kind for shot in storyboard.shots}
    if storyboard.style != "whiteboard" and "establish" not in kinds:
        result.errors.append("Storyboard is missing an establish shot.")
    if include_quiz and "quiz" not in kinds:
        result.errors.append("Storyboard is missing a quiz shot.")
    if "recap" in kinds:
        result.errors.append("Storyboard should not include a recap shot.")
    if not kinds & line_kinds:
        result.errors.append("Storyboard is missing a shot for the lesson lines.")
    return result
