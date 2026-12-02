"""Keep a lesson that can be drawn, for every mode and every subtype.

A wording check or a short count used to stop the run. The card still has a
title, a speaker, and at least one line, so the video continues.
"""

from __future__ import annotations

from dataclasses import replace

from language_tutor.dialogue.quiz_cards import repair_quiz
from language_tutor.schema import Character, Lesson, Line, VocabItem


def lesson_can_show(lesson: Lesson) -> bool:
    """One real line is enough to draw. An empty reply is not."""
    return any(str(line.target).strip() for line in lesson.lines)


def repair_for_show(lesson: Lesson) -> Lesson:
    """Fill the shell every mode needs, then the quiz repairs for every quiz kind."""
    if lesson.mode == "quiz":
        lesson = repair_quiz(lesson)
    lesson = _speakers(lesson)
    lesson = _focus(lesson)
    lesson = _shell(lesson)
    kept = [line for line in lesson.lines if str(line.target).strip()]
    if kept and len(kept) != len(lesson.lines):
        lesson = replace(
            lesson,
            lines=[replace(line, index=number) for number, line in enumerate(kept, start=1)],
        )
    return lesson


def _speakers(lesson: Lesson) -> Lesson:
    characters = list(lesson.characters)
    roles = {character.role for character in characters}
    if lesson.mode in {"dialogue", "qa"}:
        if "learner" not in roles:
            characters.append(Character("learner", "Alex", "learner", "A learner.", "learner_mid"))
        if "local" not in roles:
            characters.append(Character("local", "Local", "local", "A local person.", "local_warm"))
    elif "teacher" not in roles:
        characters.append(Character("teacher", "Teacher", "teacher", "A calm tutor.", "teacher_warm"))
    known = {character.id for character in characters}
    fallback = characters[0].id if characters else "teacher"
    lines: list[Line] = []
    for line in lesson.lines:
        speaker = line.speaker if line.speaker in known else fallback
        lines.append(line if speaker == line.speaker else replace(line, speaker=speaker))
    return replace(lesson, characters=characters, lines=lines)


def _focus(lesson: Lesson) -> Lesson:
    focus = " ".join(lesson.grammar_focus.split())
    if lesson.mode == "compare" and "||" not in focus:
        left = focus or lesson.topic or "Left"
        right = lesson.topic or "Right"
        focus = f"{left} || {right}"
    elif not focus:
        focus = lesson.topic.strip() or lesson.mode.replace("_", " ").title()
    if focus == lesson.grammar_focus:
        return lesson
    return replace(lesson, grammar_focus=focus)


def _shell(lesson: Lesson) -> Lesson:
    setting = lesson.setting.strip() or lesson.mode or "practice"
    recap = list(lesson.recap)
    fillers = ("Read the line.", "Use it once today.")
    while len(recap) < 2:
        recap.append(fillers[len(recap)])
    vocabulary = list(lesson.vocabulary)
    while len(vocabulary) < 3:
        seed = lesson.lines[len(vocabulary)].target if len(lesson.lines) > len(vocabulary) else ""
        word = " ".join(str(seed).split("||")[0].split()) or f"phrase {len(vocabulary) + 1}"
        vocabulary.append(VocabItem(word[:48], "a useful phrase"))
    return replace(lesson, setting=setting, recap=recap, vocabulary=vocabulary)
