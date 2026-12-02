"""One short is one mode. Several modes are one full video.

A short may still visit several topics. A full video reads the settings for
every requested mode and asks the model to order the parts. Each part then
keeps that mode's own cards, voice, and checks.
"""

from __future__ import annotations

import os
from dataclasses import replace

from language_tutor.schema import Lesson, LessonRequest, lesson_from_dict

_PLAN_SYSTEM = (
    "You plan one beginner video from the modes and settings in the file. "
    "Return one JSON object and no other text."
)


def video_sections(request: LessonRequest) -> list[LessonRequest]:
    """A short: one mode, and one block per topic."""
    if request.parts:
        return _sections(request, _repeat(request.topics or (request.topic,), request.parts))
    topics = request.topics or (request.topic,)
    kinds = request.quizzes or ((request.quiz,) if request.mode == "quiz" and request.quiz else ())
    if len(topics) == 1 and len(kinds) <= 1:
        return [request]
    parts = []
    if request.mode == "quiz" and kinds:
        parts.extend({"mode": "quiz", "quiz": kind, "topic": "", "line_count": None} for kind in kinds)
    else:
        parts.append({"mode": request.mode, "quiz": "", "topic": "", "line_count": None})
    return _sections(request, _repeat(topics, parts))


VIDEO_MIN = 8
VIDEO_MAX = 40


def video_bounds(request: LessonRequest) -> tuple[int, int] | None:
    """A video may use any length in this range. A short stays on its own count."""
    if not is_video(request):
        return None
    if request.mode in {"conjugation", "past", "compare"}:
        return None
    if request.mode == "quiz" and request.length <= 4:
        return None
    high = request.length if VIDEO_MIN <= request.length <= VIDEO_MAX else VIDEO_MAX
    low = VIDEO_MIN
    if request.mode == "quiz" and VIDEO_MIN <= request.length <= VIDEO_MAX:
        low = max(4, min(VIDEO_MIN, request.length - 2))
    return low, high


def video_short(request: LessonRequest, count: int) -> str:
    """A video under the floor is not a finished lesson."""
    bounds = video_bounds(request)
    if bounds is None or count >= bounds[0]:
        return ""
    return f"A video needs at least {bounds[0]} lines. The reply has {count}."


def line_cap(request: LessonRequest) -> int | None:
    """The most lines a flexible lesson may write. A fixed chart has no cap here."""
    if request.mode in {"conjugation", "past", "compare"}:
        return None
    from language_tutor.dialogue.prompts import topic_locks_lines

    if topic_locks_lines(request):
        return None
    bounds = video_bounds(request)
    if bounds is not None and request.length != bounds[1]:
        return bounds[1]
    return request.length


def is_video(request: LessonRequest) -> bool:
    """format video is a video even with one mode. Empty follows the mode count."""
    if request.format == "short":
        return False
    if request.format == "video":
        return True
    return len(request.modes) > 1


def resolve_sections(request: LessonRequest) -> tuple[list[LessonRequest], list[str]]:
    """A short is one mode. format video keeps one mode and asks the model how long to make it."""
    if request.parts:
        return video_sections(request), []
    if not is_video(request):
        if request.modes:
            return _sections(request, _fallback(request)), ["Short. The modes stay in the order written in the file."]
        return video_sections(request), []
    if len(request.modes) <= 1:
        plan, notes = _decide_one(request)
        return _sections(request, plan), notes
    plan, notes = _decide_plan(request)
    return _sections(request, plan), notes


def _repeat(topics: tuple, parts: tuple | list) -> list[dict]:
    rows = []
    for topic in topics:
        for part in parts:
            rows.append({**part, "topic": str(part.get("topic") or "").strip() or topic})
    return rows


def _sections(request: LessonRequest, parts: list[dict]) -> list[LessonRequest]:
    many = len(parts) > 1
    sections: list[LessonRequest] = []
    for part in parts:
        mode = str(part.get("mode") or request.mode)
        quiz = str(part.get("quiz") or "") if mode == "quiz" else ""
        if mode == "quiz" and not quiz:
            quiz = request.quiz
        sections.append(
            replace(
                request,
                topic=str(part.get("topic") or request.topic),
                mode=mode,
                quiz=quiz,
                length=_section_length(request, mode, part, many),
                lengths=(),
                parts=(),
                topics=(),
                modes=(),
                quizzes=(),
                material="",
                source_text="" if many and mode == "quiz" else request.source_text,
            )
        )
    return sections


def _decide_plan(request: LessonRequest) -> tuple[list[dict], list[str]]:
    return _ask(
        request,
        _plan_user(request),
        _accepted_plan,
        _fallback,
        "Offline run. The parts follow the modes in the file.",
        "No model is configured, so the parts follow the modes in the file.",
        "The model ordered the full video from the file.",
        "The model plan was not usable, so the parts follow the modes in the file.",
    )


def _decide_one(request: LessonRequest) -> tuple[list[dict], list[str]]:
    """A video of one mode. The model chooses the length and must not add a mode."""
    return _ask(
        request,
        _one_user(request),
        _accepted_one,
        _fallback_one,
        "Offline run. This video stays in the one mode from the file.",
        "No model is configured, so this video stays in the one mode from the file.",
        "The model shaped this video inside the one mode from the file.",
        "The model plan was not usable, so this video stays in the one mode from the file.",
    )


def _ask(
    request: LessonRequest,
    user: str,
    accept_plan,
    fallback,
    offline_note: str,
    empty_note: str,
    used_note: str,
    failed_note: str,
) -> tuple[list[dict], list[str]]:
    if request.provider == "offline":
        return fallback(request), [offline_note]
    from language_tutor.dialogue.model_router import collect_routes, extract_message, race_posts
    from language_tutor.dialogue.providers import _extract_json

    routes = collect_routes(os.environ)
    if not routes:
        return fallback(request), [empty_note]
    found: dict[str, list[dict]] = {}

    def accept(route, status: int, body: str) -> tuple[bool, str]:
        del route
        if status != 200:
            return False, body
        try:
            plan = accept_plan(request, _extract_json(extract_message(body)))
        except (ValueError, KeyError, TypeError) as exc:
            return False, str(exc)
        if not plan:
            return False, "The plan used a mode, a quiz, or a topic that is not in the file."
        found["plan"] = plan
        return True, "ok"

    _route, notes = race_posts(
        routes,
        [{"role": "system", "content": _PLAN_SYSTEM}, {"role": "user", "content": user}],
        0.2,
        accept,
        timeout=60,
        attempts=1,
    )
    if found.get("plan"):
        notes.append(used_note)
        return found["plan"], notes
    notes.append(failed_note)
    return fallback(request), notes


def _fallback_one(request: LessonRequest) -> list[dict]:
    """One pass of the file’s mode for every topic. A quiz video keeps every quiz kind."""
    topics = request.topics or (request.topic,)
    kinds = request.quizzes or ((request.quiz,) if request.mode == "quiz" and request.quiz else ())
    parts = []
    for topic in topics:
        if request.mode == "quiz" and len(kinds) > 1:
            for kind in kinds:
                parts.append({"mode": "quiz", "quiz": kind, "topic": topic, "line_count": None})
        else:
            quiz = request.quiz if request.mode == "quiz" else ""
            parts.append({"mode": request.mode, "quiz": quiz, "topic": topic, "line_count": None})
    return parts


def _accepted_one(request: LessonRequest, data: dict) -> list[dict] | None:
    """The plan may change length and order. It may not leave the one mode or the topics."""
    raw = data.get("parts") if isinstance(data, dict) else None
    if not isinstance(raw, list) or not raw:
        return None
    allowed_topics = set(request.topics or (request.topic,))
    allowed_kinds = set(request.quizzes or ((request.quiz,) if request.mode == "quiz" and request.quiz else ()))
    from language_tutor.request_file import MODE_ALIASES, _quiz_kind

    cleaned = []
    seen_topics: set[str] = set()
    seen_kinds: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            return None
        text = " ".join(str(item.get("mode") or request.mode).split()).lower()
        mode = MODE_ALIASES.get(text, text)
        if mode != request.mode:
            return None
        topic = " ".join(str(item.get("topic") or request.topic).split())
        if topic not in allowed_topics:
            return None
        quiz = ""
        if mode == "quiz":
            try:
                quiz = _quiz_kind(item.get("quiz") or request.quiz, "quiz")
            except Exception:
                return None
            if allowed_kinds and quiz not in allowed_kinds:
                return None
            seen_kinds.add(quiz)
        count = item.get("line_count", item.get("length"))
        if count not in (None, ""):
            try:
                count = int(count)
            except (TypeError, ValueError):
                return None
            if not 4 <= count <= VIDEO_MAX:
                return None
        else:
            count = None
        if VIDEO_MIN <= request.length <= VIDEO_MAX:
            count = None
        cleaned.append({"mode": mode, "quiz": quiz, "topic": topic, "line_count": count})
        seen_topics.add(topic)
    if seen_topics != allowed_topics:
        return None
    if request.mode == "quiz" and allowed_kinds and seen_kinds != allowed_kinds:
        return None
    return cleaned


def _one_user(request: LessonRequest) -> str:
    topics = list(request.topics or (request.topic,))
    kinds = list(request.quizzes or ((request.quiz,) if request.mode == "quiz" and request.quiz else ()))
    lines = [
        "Plan one full video that stays in one mode. Do not add another mode.",
        f"Mode: {request.mode}.",
        f"Level: {request.level}. Taught language: {request.target_language}. Learner language: {request.learner_language}.",
        f"Topics, and you must use every one: {', '.join(topics)}.",
        (
            f"Line count in the file: {request.length}. That count is the most. Do not change it."
            if VIDEO_MIN <= request.length <= VIDEO_MAX
            else f"Line count in the file: {request.length}. A video uses from {VIDEO_MIN} to {VIDEO_MAX} lines."
        ),
        f"Compare setting: {request.compare or 'empty'}.",
        f"Quiz kinds, only if the mode is quiz: {', '.join(kinds) or 'none'}.",
        f"Examples on the word card: {str(request.include_examples).lower()}.",
        f"Extra instructions: {request.extra_instructions.strip() or 'none'}.",
        "A conjugation or a past part stays 6 lines.",
        'Return {"parts": [{"topic": "", "mode": "", "quiz": "", "line_count": 6}]}.',
    ]
    return "\n".join(lines)


def _fallback(request: LessonRequest) -> list[dict]:
    """Teach each topic, then check it with every quiz kind named in the file."""
    topics = request.topics or (request.topic,)
    kinds = request.quizzes or ((request.quiz,) if request.quiz else ())
    parts = []
    for topic in topics:
        for mode in request.modes:
            if mode == "quiz":
                for kind in kinds or ("vocabulary",):
                    parts.append({"mode": "quiz", "quiz": kind, "topic": topic, "line_count": None})
            else:
                parts.append({"mode": mode, "quiz": "", "topic": topic, "line_count": None})
    return parts


def _accepted_plan(request: LessonRequest, data: dict) -> list[dict] | None:
    raw = data.get("parts") if isinstance(data, dict) else None
    if not isinstance(raw, list) or not raw:
        return None
    allowed_modes = set(request.modes)
    allowed_kinds = set(request.quizzes or ((request.quiz,) if request.quiz else ()))
    allowed_topics = set(request.topics or (request.topic,))
    from language_tutor.request_file import MODE_ALIASES, MODES, _quiz_kind

    cleaned = []
    seen_modes: set[str] = set()
    seen_kinds: set[str] = set()
    seen_topics: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            return None
        text = " ".join(str(item.get("mode", "")).split()).lower()
        mode = MODE_ALIASES.get(text, text)
        if mode not in MODES or mode not in allowed_modes:
            return None
        topic = " ".join(str(item.get("topic") or request.topic).split())
        if topic not in allowed_topics:
            return None
        quiz = ""
        if mode == "quiz":
            try:
                quiz = _quiz_kind(item.get("quiz") or request.quiz, "quiz")
            except Exception:
                return None
            if allowed_kinds and quiz not in allowed_kinds:
                return None
            seen_kinds.add(quiz)
        cleaned.append({"mode": mode, "quiz": quiz, "topic": topic, "line_count": None})
        seen_modes.add(mode)
        seen_topics.add(topic)
    if seen_modes != allowed_modes or seen_topics != allowed_topics:
        return None
    if "quiz" in allowed_modes and allowed_kinds and seen_kinds != allowed_kinds:
        return None
    if not _taught_before_check(cleaned):
        return None
    return cleaned


def _taught_before_check(parts: list[dict]) -> bool:
    """A quiz follows the scene it checks. It does not open the video."""
    will_teach = {item["topic"] for item in parts if item["mode"] != "quiz"}
    taught: set[str] = set()
    for item in parts:
        if item["mode"] != "quiz":
            taught.add(item["topic"])
        elif item["topic"] in will_teach and item["topic"] not in taught:
            return False
    return True


def _plan_user(request: LessonRequest) -> str:
    topics = list(request.topics or (request.topic,))
    kinds = list(request.quizzes or ((request.quiz,) if request.quiz else ()))
    lines = [
        "Plan one full video. A short would be only one mode. This file names several modes.",
        f"Level: {request.level}. Taught language: {request.target_language}. Learner language: {request.learner_language}.",
        f"Topics, in this order: {', '.join(topics)}.",
        f"Modes you may use, and must use at least once: {', '.join(request.modes)}.",
        _count_sentence(request),
        f"Compare setting: {request.compare or 'empty'}.",
        f"Quiz kinds you may use, and must use at least once if quiz is a mode: {', '.join(kinds) or 'none'}.",
        f"Examples on the word card: {str(request.include_examples).lower()}.",
        f"Extra instructions: {request.extra_instructions.strip() or 'none'}.",
        "Teach a topic before you quiz it. The quiz uses only the lines just taught. Do not quiz a different situation.",
        "Each part keeps the line count written for its mode. Do not change that count.",
        "A conjugation or a past part stays 6 lines.",
        'Return {"parts": [{"topic": "", "mode": "", "quiz": "", "line_count": 6}]}.',
    ]
    return "\n".join(lines)


def with_material(request: LessonRequest, material: str) -> LessonRequest:
    """The quiz may use only the lines already shown for this topic."""
    return replace(request, material=material.strip())


def scene_material(record: dict) -> str:
    """The place, the aim, and the lines the next part has to stay inside."""
    rows = [taught_material(record.get("lines", []))]
    setting = " ".join(str(record.get("setting", "")).split())
    focus = " ".join(str(record.get("focus", "")).split())
    head = []
    if setting:
        head.append(f"Same place: {setting}")
    if focus:
        head.append(f"Same aim: {focus}")
    return "\n".join([*head, rows[0]]).strip()


def taught_material(lines: list[dict]) -> str:
    rows = []
    for line in lines:
        target = " ".join(str(line.get("target", "")).split())
        learner = " ".join(str(line.get("learner", "")).split())
        if target and learner:
            rows.append(f"{target} || {learner}")
        elif target:
            rows.append(target)
    return "\n".join(rows)


def shift_pair(frames: list[dict], shots: list, offset: int, part: int) -> int:
    """Give this part its own shot numbers so a later part cannot reuse them."""
    for frame in frames:
        frame["part"] = part
        frame["shot_id"] = int(frame["shot_id"]) + offset
    for shot in shots:
        shot.shot_id = int(shot.shot_id) + offset
    used = [int(frame["shot_id"]) for frame in frames]
    used.extend(int(shot.shot_id) for shot in shots)
    return max(used) if used else offset


def program_lesson(document: dict) -> Lesson:
    """One lesson object for the upload text. The video itself stays in sections."""
    sections = [lesson_from_dict(raw) for raw in document.get("sections", [])]
    first = sections[0]
    lines = []
    number = 1
    for section in sections:
        for line in section.lines:
            lines.append(replace(line, index=number))
            number += 1
    topic = str(document.get("topic") or first.topic)
    return replace(first, topic=topic, mode="program", lines=lines, quiz=[])


def _count_sentence(request: LessonRequest) -> str:
    """The counts the planner must leave alone."""
    if request.lengths and request.modes:
        pairs = ", ".join(
            f"{mode} {request.lengths[index]}"
            for index, mode in enumerate(request.modes)
            if index < len(request.lengths)
        )
        return f"Line counts, in mode order: {pairs}. Each count is the most for that mode."
    return f"Line count in the file: {request.length}. That count is the most for every part."


def _count_for_mode(request: LessonRequest, mode: str) -> int | None:
    """The file's count for this mode when each mode was given its own number."""
    if not request.lengths or not request.modes:
        return None
    try:
        index = tuple(request.modes).index(mode)
    except ValueError:
        return None
    if index >= len(request.lengths):
        return None
    return int(request.lengths[index])


def _section_length(request: LessonRequest, mode: str, part: dict, many: bool) -> int:
    """A verb chart stays six lines. Every other part uses the count written for its mode."""
    del many
    if mode in {"conjugation", "past"}:
        return 6
    count = part.get("line_count")
    if count not in (None, ""):
        return max(1, min(VIDEO_MAX, int(count)))
    assigned = _count_for_mode(request, mode)
    if assigned is not None:
        return assigned
    if is_video(request) and not request.modes and not request.parts:
        return _video_lines(request, mode)
    return request.length


def _video_lines(request: LessonRequest, mode: str) -> int:
    """A one-mode video is longer than the short. A verb chart stays six lines."""
    if mode in {"conjugation", "past"}:
        return 6
    if mode == "quiz":
        return min(VIDEO_MAX, max(request.length, VIDEO_MIN))
    return request.length
