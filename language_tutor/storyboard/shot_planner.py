"""Turn a lesson script into a vertical shot list.

One teaching point stays one shot. A sample that only shows that point in use
stays on the same card. This stage plans the frames. It does not draw them.
"""

from __future__ import annotations

from dataclasses import replace

from language_tutor.schema import BoardBeat, Lesson, Line, QuizItem, Shot, Storyboard

LANGUAGE_NAMES = {
    "en": "English",
    "it": "Italian",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
}

STYLE_LOOK = {
    "comic": "Vertical 9:16 comic panel",
    "2d_cartoon": "Vertical 9:16 2D cartoon frame",
    "3d": "Vertical 9:16 3D scene",
    "whiteboard": "Vertical 9:16 whiteboard frame with large handwriting",
    "cinematic": "Vertical 9:16 cinematic shot",
}

MODE_STYLE = {
    "explanation": "whiteboard",
    "words": "whiteboard",
    "conjugation": "whiteboard",
    "past": "whiteboard",
    "compare": "whiteboard",
    "mistakes": "whiteboard",
    "quiz": "whiteboard",
    "lives": "whiteboard",
    "pattern": "whiteboard",
    "dialogue": "2d_cartoon",
    "qa": "2d_cartoon",
    "story": "cinematic",
}

TEACHER_MODES = {"explanation", "words", "conjugation", "past", "pattern", "story", "compare", "mistakes", "quiz", "lives"}


def resolve_style(lesson: Lesson) -> str:
    if lesson.mode == "past":
        return "whiteboard"
    if lesson.mode in {"compare", "mistakes", "quiz", "lives"}:
        return "whiteboard"
    chosen = lesson.style.strip().lower()
    if chosen in STYLE_LOOK:
        return chosen
    return MODE_STYLE.get(lesson.mode, "whiteboard")


def plan_shots(lesson: Lesson, include_quiz: bool = False) -> Storyboard:
    if include_quiz and not lesson.quiz:
        lesson = _quiz_from_lines(lesson)
    style = resolve_style(lesson)
    look = STYLE_LOOK[style]
    names = {character.id: character.name for character in lesson.characters}
    descriptions = {character.id: character.description for character in lesson.characters}
    roles = {character.id: character.role for character in lesson.characters}
    cast = ", ".join(f"{character.name} ({character.role})" for character in lesson.characters)
    board = style == "whiteboard"
    shots: list[Shot] = [] if board else [_establish(lesson, look, cast, board)]

    for offset, line in enumerate(lesson.lines):
        if board and offset and shots and _gloss_repeat(lesson.lines[offset - 1], line):
            shots[-1].line_indexes.append(line.index)
            continue
        speaker_name = names.get(line.speaker, line.speaker)
        appearance = descriptions.get(line.speaker, "")
        role = roles.get(line.speaker, "")
        shots.append(
            _line_shot(
                lesson,
                line,
                look=look,
                speaker_name=speaker_name,
                appearance=appearance,
                role=role,
                offset=offset,
                shot_id=len(shots) + 1,
                board=board,
            )
        )

    if include_quiz and lesson.quiz:
        shots.append(_quiz(lesson, look, len(shots) + 1, board))
    return Storyboard(aspect_ratio="9:16", style=style, shots=shots)


def render_storyboard(lesson: Lesson, storyboard: Storyboard) -> str:
    left = _language_name(lesson.learner_language)
    right = _language_name(lesson.target_language)
    lines = [
        lesson.topic,
        f"9:16 · {storyboard.style} · {lesson.mode}",
        f"Grammar: {lesson.grammar_focus}",
        "",
    ]
    if storyboard.style == "whiteboard":
        lines.extend([f"Page: left {left} · right {right}", "Each line appears when the voice says it.", ""])
    for shot in storyboard.shots:
        who = f" · {shot.speaker}" if shot.speaker else ""
        owned = f" · line {', '.join(str(index) for index in shot.line_indexes)}" if shot.line_indexes else ""
        lines.append(f"{shot.shot_id}. {shot.kind} · {shot.camera} · {shot.duration_sec}s{who}{owned}")
        if shot.beats and storyboard.style == "whiteboard":
            for beat in shot.beats:
                lines.append(f"   {beat.at_sec:.1f}s · {beat.kind}")
                if beat.voice.strip():
                    lines.append(f"      Voice: {beat.voice}")
                if beat.learner.strip():
                    lines.append(f"      Left: {beat.learner}")
                if beat.target.strip():
                    lines.append(f"      Right: {beat.target}")
        else:
            if shot.spoken.strip():
                lines.append(f"   Spoken: {shot.spoken}")
            if shot.on_screen_text.strip():
                for row in shot.on_screen_text.splitlines():
                    if row.strip():
                        lines.append(f"   On screen: {row}")
        if shot.example.strip():
            lines.append(f"   Example: {shot.example}")
        if shot.answer_text.strip() and storyboard.style != "whiteboard":
            for row in shot.answer_text.splitlines():
                if row.strip():
                    lines.append(f"   Answer: {row}")
        lines.append(f"   Frame: {shot.description}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _sentence(text: str) -> str:
    cleaned = " ".join(text.split())
    if not cleaned:
        return ""
    if cleaned[-1] not in ".!?":
        cleaned += "."
    return cleaned


def _language_name(code: str) -> str:
    return LANGUAGE_NAMES.get(code, code)


def _schedule(steps: list[tuple[str, str, str, str]]) -> tuple[list[BoardBeat], float]:
    beats: list[BoardBeat] = []
    moment = 0.4
    for kind, voice, learner, target in steps:
        if not voice and not learner and not target:
            continue
        beats.append(BoardBeat(round(moment, 1), voice, learner, target, kind))
        moment += 1.8
    duration = round(min(16.0, max(2.8, moment + 0.8)), 1)
    return beats, duration


def _establish(lesson: Lesson, look: str, cast: str, board: bool) -> Shot:
    if lesson.mode in TEACHER_MODES:
        description = " ".join(
            part
            for part in (
                f"{look}.",
                "Title card for a lesson.",
                _sentence(lesson.setting),
                _sentence(f"{cast} is present"),
                "The title is the topic, not a new scene.",
            )
            if part
        )
        camera = "title"
    else:
        description = (
            f"{look}. Wide view of {lesson.setting}. "
            f"Topic: {lesson.topic}. Characters in frame: {cast}."
        )
        camera = "wide"
    beats: list[BoardBeat] = []
    duration = 2.5
    if board:
        left_name = _language_name(lesson.learner_language)
        right_name = _language_name(lesson.target_language)
        description = (
            f"{look}. Split page. Left column is {left_name}. Right column is {right_name}. "
            "The title appears on the right when it is spoken. The grammar line appears on the left next."
        )
        beats, duration = _schedule(
            [
                ("title", lesson.topic, "", lesson.topic),
                ("focus", lesson.grammar_focus, lesson.grammar_focus, ""),
            ]
        )
    return Shot(
        shot_id=1,
        kind="establish",
        camera=camera,
        description=description,
        speaker=None,
        line_indexes=[],
        on_screen_text=lesson.topic,
        answer_text="",
        duration_sec=duration,
        spoken="",
        example="",
        beats=beats,
    )


def _line_shot(
    lesson: Lesson,
    line: Line,
    look: str,
    speaker_name: str,
    appearance: str,
    role: str,
    offset: int,
    shot_id: int,
    board: bool,
) -> Shot:
    spoken, on_screen, example = _frame_text(line)
    teaching = lesson.mode in TEACHER_MODES or role == "teacher"
    if teaching:
        kind = "teach"
        camera = "card"
        focus = line.target.strip() or spoken
        description = " ".join(
            part
            for part in (
                f"{look}.",
                _sentence(f"One teaching card with {speaker_name}"),
                _sentence(appearance),
                _sentence(f"The word being taught is large: {focus}"),
                _sentence(f"Setting: {lesson.setting}"),
                "The example stays on this same card. It is not a new shot." if example else "",
            )
            if part
        )
    else:
        kind = "dialogue"
        camera = "close-up" if offset % 2 else "medium"
        description = (
            f"{look}. {camera.capitalize()} of {speaker_name}. {appearance} "
            f"Setting: {lesson.setting}. They say: {spoken}"
        )
    beats = _line_beats(line) if board else []
    if board:
        left_name = _language_name(lesson.learner_language)
        right_name = _language_name(lesson.target_language)
        description = (
            f"{look}. Split page. Left is {left_name}, right is {right_name}. "
            f"{speaker_name} speaks one line at a time, and that line appears on its side. "
            "The example is the last line on this same card."
            if example
            else f"{look}. Split page. Left is {left_name}, right is {right_name}. {left_name} appears first, then {right_name}."
        )
    return Shot(
        shot_id=shot_id,
        kind=kind,
        camera=camera,
        description=description.strip(),
        speaker=line.speaker,
        line_indexes=[line.index],
        on_screen_text=on_screen,
        answer_text="",
        duration_sec=_beat_duration(beats, _shot_duration(line)),
        spoken=spoken,
        example=example,
        beats=beats,
    )


def _gloss_repeat(previous: Line, line: Line) -> bool:
    """A second line that only repeats the English of the line before it."""
    gloss = previous.learner.strip()
    foreign = previous.target.strip()
    if not gloss or not foreign or gloss == foreign:
        return False
    return line.target.strip() == gloss and line.learner.strip() == gloss


def _line_beats(line: Line) -> list[BoardBeat]:
    focus = line.target.strip()
    meaning = line.learner.strip()
    example = line.example.strip()
    steps: list[tuple[str, str, str, str]] = []
    # English first, then the language being taught, on one bilingual card.
    if meaning and meaning != focus:
        steps.append(("meaning", meaning, meaning, ""))
    if focus:
        steps.append(("focus", focus, "" if meaning != focus else meaning, focus))
    if example:
        steps.append(("example", example, "", example))
    beats, _duration = _schedule(steps)
    return beats


def _beat_duration(beats: list[BoardBeat], fallback: float) -> float:
    if not beats:
        return fallback
    return round(min(16.0, max(fallback, beats[-1].at_sec + 1.6)), 1)


def _recap(lesson: Lesson, look: str, shot_id: int, board: bool) -> Shot:
    words = [f"{item.target} — {item.learner}" for item in lesson.vocabulary]
    card = [item for item in lesson.recap if item.strip()]
    card.extend(words)
    beats = _recap_beats(lesson) if board else []
    description = f"{look}. Recap card for the grammar focus: {lesson.grammar_focus}"
    if beats:
        description = (
            f"{look}. Split recap page. Tips appear on the left, one at a time. "
            "Each word then appears on the right with its meaning on the left."
        )
    return Shot(
        shot_id=shot_id,
        kind="recap",
        camera="title",
        description=description,
        speaker=None,
        line_indexes=[],
        on_screen_text="\n".join(card).strip(),
        answer_text="",
        duration_sec=_beat_duration(beats, 4.5),
        spoken="",
        example="",
        beats=beats,
    )


def _recap_beats(lesson: Lesson) -> list[BoardBeat]:
    steps: list[tuple[str, str, str, str]] = []
    for bullet in lesson.recap:
        text = bullet.strip()
        if text:
            steps.append(("tip", text, text, ""))
    for item in lesson.vocabulary:
        word = item.target.strip()
        meaning = item.learner.strip()
        if word:
            steps.append(("word", word, "", word))
        if meaning:
            steps.append(("meaning", meaning, meaning, ""))
    beats, _duration = _schedule(steps)
    return beats


def _quiz_from_lines(lesson: Lesson) -> Lesson:
    """Two checks taken from the lines, when the reply left the quiz empty."""
    items: list[QuizItem] = []
    for line in lesson.lines:
        answer = " ".join(str(line.target).split())
        meaning = " ".join(str(line.learner).split())
        if not answer:
            continue
        if meaning and meaning.casefold() != answer.casefold():
            question = f"How do you say {meaning}?" if lesson.learner_language == "en" else meaning
        else:
            question = "Which phrase belongs in this lesson?"
        items.append(QuizItem(question, answer))
        if len(items) == 2:
            break
    if not items:
        return lesson
    return replace(lesson, quiz=items)


def _quiz(lesson: Lesson, look: str, shot_id: int, board: bool) -> Shot:
    beats = _quiz_beats(lesson) if board else []
    description = f"{look}. Quiz card. Show each question first, then its answer."
    if beats:
        description = (
            f"{look}. Split quiz page. Each question appears on the left and is spoken. "
            "After a beat, its answer appears on the right and is spoken."
        )
    return Shot(
        shot_id=shot_id,
        kind="quiz",
        camera="title",
        description=description,
        speaker=None,
        line_indexes=[],
        on_screen_text="\n".join(item.question for item in lesson.quiz),
        answer_text="\n".join(item.answer for item in lesson.quiz),
        duration_sec=_beat_duration(beats, 5.5),
        spoken="",
        example="",
        beats=beats,
    )


def _quiz_beats(lesson: Lesson) -> list[BoardBeat]:
    steps: list[tuple[str, str, str, str]] = []
    for item in lesson.quiz:
        steps.append(("question", item.question.strip(), item.question.strip(), ""))
        steps.append(("answer", item.answer.strip(), "", item.answer.strip()))
    beats, _duration = _schedule(steps)
    return beats


def _frame_text(line: Line) -> tuple[str, str, str]:
    focus = line.target.strip()
    meaning = line.learner.strip()
    example = line.example.strip()
    say_in = line.say_in or "both"
    if say_in == "learner":
        spoken = meaning or focus
        parts = [part for part in (focus, meaning) if part]
    elif say_in == "target":
        spoken = focus or meaning
        parts = [part for part in (focus, meaning) if part]
    else:
        spoken = focus or meaning
        parts = [focus] if focus else []
        if meaning and meaning != focus:
            parts.append(meaning)
    deduped: list[str] = []
    for part in parts:
        if part not in deduped:
            deduped.append(part)
    if example:
        deduped.append(f"Example: {example}")
    return spoken, "\n".join(deduped), example


def _shot_duration(line: Line) -> float:
    base = line.duration_sec if line.duration_sec > 0 else 3.2
    if line.example.strip():
        base += 1.5
    return round(min(12.0, max(2.4, base)), 1)
