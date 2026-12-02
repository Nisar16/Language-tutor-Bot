"""A second look at a words lesson, by a model that did not write it.

The deterministic review in words.py still decides history, thin lessons,
and repeated lists. This check only adds Italian, meaning, and one-concept
judgment when a model answers. A silent model does not approve the lesson
and does not block it. This is not a YouTube decision.
"""

from __future__ import annotations

import json

from language_tutor.dialogue.model_router import extract_message, race_posts
from language_tutor.dialogue.words_brief import words_fields
from language_tutor.review.words import lesson_mixes_senses
from language_tutor.dialogue.providers import LessonError, _extract_json, _lesson_from_model
from language_tutor.schema import Lesson, LessonRequest
from language_tutor.storyboard.shot_planner import LANGUAGE_NAMES


def _taught(lesson: Lesson) -> str:
    return LANGUAGE_NAMES.get(lesson.target_language, lesson.target_language)


def confirm_words(provider, lesson: Lesson) -> tuple[list[str], str]:
    """Return problems, and a note when no independent model answered."""
    taught = _taught(lesson)
    routes = getattr(provider, "routes", None)
    if not routes:
        return [], f"No separate model checked the {taught}. The lesson still has to pass the words review."
    payload = {
        "topic": lesson.topic,
        "objective": lesson.grammar_focus,
        "lines": [
            {
                "target": line.target,
                "meaning": line.learner,
                "reason": line.learning_point,
                "example": line.example,
            }
            for line in lesson.lines
        ],
    }
    messages = [
        {
            "role": "system",
            "content": (
                f"You are an independent {taught} {lesson.level} teacher. You did not write this lesson. "
                "Return one JSON object and nothing else. "
                '{"accept": true or false, "problems": ["short reason"]} '
                f"Reject only for wrong or unnatural {taught}, a wrong meaning, "
                "one verb copied onto sentences that are different events, or language a beginner cannot use. "
                "The same word in the learner language can be two words in the language being taught. "
                "A verb that is true when a person is away is the wrong verb when the sentence means you do not catch a bus, or you do not get a chance. "
                "Do not accept one verb only to keep a single concept. "
                "Do not reject a repeated sheet, a short video, or a style choice."
            ),
        },
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    found: dict = {}

    def accept(route, status: int, body: str) -> tuple[bool, str]:
        if status != 200:
            return False, body
        try:
            found["data"] = _extract_json(extract_message(body))
        except (LessonError, ValueError, json.JSONDecodeError) as exc:
            return False, str(exc)
        return True, "ok"

    route, _notes = race_posts(routes, messages, 0.1, accept, timeout=90, attempts=1)
    if route is None or "data" not in found:
        return [], f"No separate model checked the {taught}. The lesson still has to pass the words review."
    data = found["data"]
    if not isinstance(data, dict):
        return [], f"No separate model checked the {taught}. The lesson still has to pass the words review."
    if data.get("accept") is True:
        return [], f"An independent teacher accepted the {taught}, the meanings, and the one concept."
    problems = data.get("problems") or ["The independent teacher did not accept this words lesson."]
    if isinstance(problems, str):
        problems = [problems]
    cleaned = [str(item).strip() for item in problems if str(item).strip()]
    return cleaned or ["The independent teacher did not accept this words lesson."], ""


def revise_words(provider, request: LessonRequest, lesson: Lesson, problems: list[str]) -> Lesson | None:
    """Ask the lesson model once to repair a words lesson. None when no model answers."""
    routes = getattr(provider, "routes", None)
    if not routes:
        return None
    payload = {
        "topic": request.topic,
        "line_count": request.length,
        "grammar_focus": lesson.grammar_focus,
        "setting": lesson.setting,
        "problems": problems,
        "lines": [
            {
                "target": line.target,
                "learner": line.learner,
                "learning_point": line.learning_point,
                "example": line.example,
            }
            for line in lesson.lines
        ],
    }
    messages = [
        {
            "role": "system",
            "content": "Return one JSON lesson and nothing else. No markdown.",
        },
        {
            "role": "user",
            "content": (
                f"Rewrite this {LANGUAGE_NAMES.get(request.target_language, request.target_language)} {request.level} words lesson. Keep the topic and the line count. "
                "Each sentence keeps its own meaning. Do not copy one verb onto a sentence where that verb would be false. "
                "grammar_focus is one sentence saying what the beginner will be able to do. "
                "Each learning_point says when to say the phrase and the mistake it prevents. "
                f"{words_fields(request)} "
                f"Each example is a {LANGUAGE_NAMES.get(request.target_language, request.target_language)} sentence that uses the phrase, then || then the {LANGUAGE_NAMES.get(request.learner_language, request.learner_language)}. "
                "Do not switch to a different language. "
                "say_in is target. Speaker id is teacher. "
                "Do not add words from a different kind.\n"
                f"{json.dumps(payload, ensure_ascii=False)}"
            ),
        },
    ]
    found: dict = {}

    def accept(route, status: int, body: str) -> tuple[bool, str]:
        if status != 200:
            return False, body
        try:
            data = _extract_json(extract_message(body))
            if not data.get("characters"):
                data["characters"] = [character.__dict__ for character in lesson.characters]
            if not data.get("quiz"):
                data["quiz"] = [item.__dict__ for item in lesson.quiz]
            if not data.get("recap"):
                data["recap"] = lesson.recap
            data.setdefault("setting", lesson.setting)
            data.setdefault("grammar_focus", lesson.grammar_focus)
            lines = []
            for item in data.get("lines") or []:
                if not isinstance(item, dict):
                    continue
                item.setdefault("speaker", "teacher")
                item.setdefault("say_in", "target")
                item.setdefault("learning_point", "")
                item.setdefault("example", "")
                item.setdefault("learner", "")
                item.setdefault("target", "")
                lines.append(item)
            if not lines:
                return False, "The repair has no lines."
            data["lines"] = lines
            found["lesson"] = _lesson_from_model(data, request, lesson.provider)
            mixed = lesson_mixes_senses(found["lesson"])
            if mixed:
                return False, mixed
        except (LessonError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
            return False, str(exc)
        return True, "ok"

    route, _notes = race_posts(routes, messages, 0.3, accept, timeout=120, attempts=1)
    if route is None:
        return None
    revised = found.get("lesson")
    if revised is None or revised.mode != "words":
        return None
    return revised
