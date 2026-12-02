"""Lesson writers.

Offline packs run with no key and no GPU.
An OpenAI-compatible chat API, including Grok, is used when a key is set.
"""

from __future__ import annotations

import json
import os
import re

from language_tutor.dialogue.model_router import (
    ModelRoute,
    collect_routes,
    extract_message,
    find_working_route,
    key_warnings,
    race_posts,
    request_parts,
    route_failure_message,
    post_json_retry,
    walk_routes,
)
from language_tutor.dialogue.compare_pairs import (
    apply_presentation,
    choose_template,
    examples_share_context,
    prepare_compare,
)
from language_tutor.dialogue.conjugation_point import conjugation_gaps, settle_conjugation, topic_is_sentence
from language_tutor.dialogue.lives_word import lock_lives_lesson
from language_tutor.dialogue.offline_bank import ALEX, LOCALS, PACKS, match_scenario
from language_tutor.dialogue.program import line_cap, video_short
from language_tutor.dialogue.prompts import (
    PromptPackage,
    known_name,
    hint_limit,
    lesson_length,
    topic_locks_lines,
    mistake_reason_rule,
    taught_name,
    topic_is_order,
)
from language_tutor.dialogue.keep import lesson_can_show, repair_for_show
from language_tutor.dialogue.quiz_cards import quiz_can_play
from language_tutor.dialogue.validate import MIN_LINES, mistake_change, quiz_required, validate_lesson
from language_tutor.review.words import lesson_mixes_senses
from language_tutor.progress import report
from language_tutor.schema import Character, Lesson, LessonRequest, Line, QuizItem, VocabItem

LANGUAGE_NAMES = {
    "it": "it",
    "italian": "it",
    "de": "de",
    "german": "de",
    "es": "es",
    "spanish": "es",
    "fr": "fr",
    "french": "fr",
    "en": "en",
    "english": "en",
}


class LessonError(RuntimeError):
    """The lesson could not be built."""


def canonical_language(code: str) -> str:
    key = code.strip().lower().replace("_", "-")
    if key not in LANGUAGE_NAMES:
        known = ", ".join(sorted({"en", "it", "de", "es", "fr"}))
        raise LessonError(f"Unknown language '{code}'. Offline lessons support: {known}.")
    return LANGUAGE_NAMES[key]


def _swap_name(text: str, old: str, new: str) -> str:
    if not old or not new or old == new:
        return text
    return text.replace(old, new)


def estimate_duration(target: str, learner: str) -> float:
    words = len(target.split()) + len(learner.split())
    return round(max(2.4, min(6.0, 1.6 + words * 0.22)), 1)


class OfflineLessonProvider:
    name = "offline"

    def generate(self, request: LessonRequest, prompt: PromptPackage) -> tuple[Lesson, list[str]]:
        del prompt
        if request.source_text.strip():
            raise LessonError(
                "Pasted wording needs a model to interpret it. Add a working key in .env, or clear 01_input/source.txt."
            )
        notes: list[str] = []
        target = canonical_language(request.target_language)
        learner = canonical_language(request.learner_language)
        scenario = match_scenario(request.topic)
        if scenario == "survival":
            notes.append(
                "This topic has no ready-made scene, so the lesson uses survival phrases. "
                "Set XAI_API_KEY for a script about the exact topic."
            )
        if learner != "en":
            notes.append("Offline glosses are in English. A model is required for other learner languages.")
        if request.mode != "dialogue":
            notes.append("Offline lessons are short dialogues. Words, conjugation, and the other shapes need a working model key.")
        if request.length != 6:
            notes.append(f"Offline scenes have 6 lines. This run keeps {min(6, max(4, request.length))}.")
        if request.extra_instructions:
            notes.append("Extra instructions are for the model. This offline scene keeps its ready-made lines.")

        pack = PACKS[target][scenario]
        _local_id, default_local_name, local_description, local_voice = LOCALS[target]
        _alex_id, default_learner_name, alex_description, alex_voice = ALEX
        learner_name = request.learner_name.strip() or default_learner_name
        local_name = request.local_name.strip() or default_local_name
        role_to_id = {"learner": "learner", "local": "local"}
        keep = min(6, max(4, request.length))
        raw_lines = pack["lines"][:keep]

        lines = []
        for index, (role, target_text, gloss, point) in enumerate(raw_lines, start=1):
            target_text = _swap_name(target_text, default_learner_name, learner_name)
            target_text = _swap_name(target_text, default_local_name, local_name)
            gloss = _swap_name(gloss, default_learner_name, learner_name)
            gloss = _swap_name(gloss, default_local_name, local_name)
            point = _swap_name(point, default_learner_name, learner_name)
            point = _swap_name(point, default_local_name, local_name)
            lines.append(
                Line(
                    index=index,
                    speaker=role_to_id[role],
                    target=target_text,
                    learner=gloss,
                    learning_point=point,
                    duration_sec=estimate_duration(target_text, gloss),
                )
            )

        lesson = Lesson(
            topic=request.topic,
            learner_language=learner,
            target_language=target,
            level=request.level,
            style=request.style,
            mode="dialogue",
            aspect_ratio="9:16",
            grammar_focus=pack["grammar_focus"],
            setting=pack["setting"],
            gloss_language="en",
            provider=self.name,
            characters=[
                Character("learner", learner_name, "learner", alex_description, alex_voice),
                Character("local", local_name, "local", local_description, local_voice),
            ],
            vocabulary=[VocabItem(target_text, gloss) for target_text, gloss in pack["vocabulary"]],
            lines=lines,
            recap=[_swap_name(_swap_name(item, default_learner_name, learner_name), default_local_name, local_name) for item in pack["recap"]],
            quiz=[
                QuizItem(
                    _swap_name(_swap_name(question, default_learner_name, learner_name), default_local_name, local_name),
                    _swap_name(_swap_name(answer, default_learner_name, learner_name), default_local_name, local_name),
                )
                for question, answer in pack["quiz"]
            ],
        )
        return lesson, notes


class LlmLessonProvider:
    def __init__(self, routes: list[ModelRoute]) -> None:
        self.routes = routes
        self.route = routes[0]
        self.name = f"llm:{routes[0].model}"

    def generate(self, request: LessonRequest, prompt: PromptPackage, send=None) -> tuple[Lesson, list[str]]:
        messages = [
            {"role": "system", "content": prompt.system},
            {"role": "user", "content": prompt.user},
        ]
        found: dict[str, Lesson] = {}

        def accept(route: ModelRoute, status: int, body: str) -> tuple[bool, str]:
            if status != 200:
                return False, body
            try:
                data = _extract_json(extract_message(body), request)
                lesson = _lesson_from_model(data, request, f"llm:{route.model}")
                lesson = repair_for_show(lesson)
            except (LessonError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
                return False, str(exc)
            if request.mode == "compare":
                lesson = prepare_compare(lesson, request.topic, request.compare)
            minimum = 1
            if request.mode == "compare":
                expect = None
            elif topic_locks_lines(request):
                expect = lesson_length(request)
            elif request.source_text.strip() and not request.outside_source:
                expect = None
            elif request.mode in {"conjugation", "past"}:
                expect = request.length
            else:
                expect = None
            if expect is not None and len(lesson.lines) != expect:
                return False, f"Requested {expect} lines and received {len(lesson.lines)}."
            cap = line_cap(request)
            if cap is not None and len(lesson.lines) > cap:
                return False, f"line_count is at most {cap}. The reply has {len(lesson.lines)} lines."
            short = video_short(request, len(lesson.lines))
            if short:
                return False, short
            check = validate_lesson(
                lesson,
                expected_length=expect,
                min_lines=minimum,
                include_quiz=quiz_required(request.mode, request.include_quiz),
            )
            if check.errors:
                if lesson_can_show(lesson):
                    found["lesson"] = lesson
                    return True, "ok"
                format_only = request.mode == "compare" and all("separated by ||" in error for error in check.errors)
                if format_only:
                    found["lesson"] = lesson
                    return True, "ok"
                if request.mode == "compare" and _compare_needs_pairs(lesson) and "partial" not in found:
                    found["partial"] = lesson
                    found["partial_route"] = route
                return False, "; ".join(check.errors)
            if request.mode == "words" and not request.source_text.strip():
                mixed = lesson_mixes_senses(lesson)
                if mixed and not lesson_can_show(lesson):
                    found["partial"] = lesson
                    found["partial_route"] = route
                    return False, mixed
            if request.mode == "conjugation" and not request.source_text.strip():
                lesson = settle_conjugation(lesson)
                if not request.include_examples:
                    for line in lesson.lines:
                        line.example = ""
                gaps = conjugation_gaps(lesson, require_examples=request.include_examples, topic=request.topic)
                if gaps and not lesson_can_show(lesson):
                    rank = len(gaps)
                    if rank < found.get("partial_rank", 99):
                        found["partial"] = lesson
                        found["partial_route"] = route
                        found["partial_rank"] = rank
                    return False, "; ".join(gaps)
            found["lesson"] = lesson
            return True, "ok"

        if send is None:
            route, notes = race_posts(self.routes, messages, 0.4, accept, timeout=120, attempts=2)
        else:
            def call(route: ModelRoute) -> tuple[int, str]:
                url, payload = request_parts(route, messages, temperature=0.4)
                status, body = send(url, payload, route.api_key, route.extra_headers, 120, route.use_bearer)
                ok, detail = accept(route, status, body)
                if ok:
                    return 200, "ok"
                return (status if status != 200 else 422), detail

            route, notes = walk_routes(self.routes, call)
        lesson = found.get("lesson")
        if lesson is None and request.mode == "words" and found.get("partial") is not None:
            lesson = found["partial"]
            route = found.get("partial_route")
            notes.append("The first replies used one verb for different events.")
        if lesson is None and request.mode == "conjugation" and found.get("partial") is not None:
            partial = settle_conjugation(found["partial"])
            if not request.include_examples:
                for line in partial.lines:
                    line.example = ""
            if not conjugation_gaps(partial, require_examples=request.include_examples, topic=request.topic):
                lesson = partial
                route = found["partial_route"]
                notes.append("The repeated person label was removed from the examples, and the short fact was kept.")
            else:
                report("The first replies were only the six forms. Asking for the fact and the scene.")
                notes.append("The first replies were only a table. Asking for the fact and the scene.")
                repaired, reason = _repair_conjugation(found["partial_route"], request, partial, send)
                if repaired is not None:
                    lesson = repaired
                    route = found["partial_route"]
                    notes.append("The table was rewritten with a fact and one scene.")
                elif reason:
                    notes.append(reason)
        if lesson is None and request.mode == "compare" and found.get("partial") is not None:
            lesson = found["partial"]
            route = found["partial_route"]
            notes.append("The first reply had one side. Asking the model what to show.")
        if route is None or lesson is None:
            if request.mode == "conjugation" and any("learning_point" in note or "table form" in note or "real scene" in note for note in notes):
                raise LessonError(
                    "The models replied, and the conjugation was still only a table.\n"
                    + "\n".join(f"- {note}" for note in notes)
                )
            raise LessonError(route_failure_message(notes))
        if lesson.mode == "compare":
            needed = _compare_needs_pairs(lesson)
            prepared = prepare_compare(lesson, request.topic, request.compare)
            if needed and not _compare_needs_pairs(prepared):
                report("The rows had one side. They are now two columns.")
                notes.append("Both sides were placed on each row.")
            lesson = prepared
        if _compare_needs_pairs(lesson):
            report("The rows have one side. Asking the model to place both sides on each row.")
            notes.append("The first reply put one side on a row. Asking for both sides.")
            repaired = _repair_compare(route, request, lesson, send)
            if repaired is not None:
                lesson = prepare_compare(repaired, request.topic, request.compare)
                notes.append("Both sides were placed on each row.")
        if lesson.mode == "compare" and choose_template(lesson, request.topic, "") != "sentence":
            report("Asking which word, which short meaning, and which one example to show.")
            notes.append("The draft is in. Asking the model what to put on screen.")
            shaped = _shape_compare(route, request, lesson, send)
            if shaped is not None:
                lesson = shaped
                notes.append("The screen uses the pair the model chose.")
        if lesson.mode == "mistakes":
            report("Checking these are mistakes beginners really say.")
            notes.append("The draft is in. Checking each mistake is one people really say.")
            shaped = _shape_mistakes(route, request, lesson, send)
            if shaped is not None:
                lesson = shaped
                notes.append("The card uses the lines chosen for this lesson.")
        self.route = route
        self.name = f"llm:{route.model}"
        return lesson, notes


def resolve_provider(choice: str, transport=None) -> OfflineLessonProvider | LlmLessonProvider:
    selected = choice.strip().lower()
    if selected == "offline":
        return OfflineLessonProvider()
    if selected not in {"auto", "llm"}:
        raise LessonError("Provider must be auto, offline, or llm.")
    routes = collect_routes(os.environ)
    if selected == "auto" and not routes:
        return OfflineLessonProvider()
    if not routes:
        raise LessonError(
            "provider is llm, and no API key is set. Add a key such as OPENAI_API_KEY, OPENROUTER_API_KEY, or GEMINI_API_KEY to .env."
        )
    if transport is not None:
        route, notes = find_working_route(routes, transport)
        if route is None:
            details = key_warnings(dict(os.environ)) + notes
            raise LessonError(route_failure_message(details))
        routes = [route]
    return LlmLessonProvider(routes)


def _extract_json(content: str, request: LessonRequest | None = None) -> dict:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.split("\n", 1)[-1]
    start = text.find("{")
    if start < 0:
        raise LessonError("The language model did not return JSON.")
    blob = text[start:]
    end = blob.rfind("}")
    candidates = [blob if end < 0 else blob[: end + 1]]
    candidates.append(_without_trailing_commas(candidates[0]))
    candidates.append(_close_json(blob))
    error = "The language model did not return JSON."
    for candidate in candidates:
        if not candidate:
            continue
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError as exc:
            error = f"The language model returned invalid JSON: {exc}"
            continue
        if isinstance(data, dict):
            return data
    salvaged = _salvage_lines(blob, request)
    if salvaged is not None:
        return salvaged
    raise LessonError(error)


def _without_trailing_commas(text: str) -> str:
    return re.sub(r",\s*([}\]])", r"\1", text)


def _close_json(text: str) -> str:
    """Finish a lesson that was cut off at the end of the reply."""
    stack: list[str] = []
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "{[":
            stack.append("}" if char == "{" else "]")
        elif char in "}]" and stack and stack[-1] == char:
            stack.pop()
    closed = text
    if in_string:
        closed += '"'
    closed = _without_trailing_commas(closed)
    closed += "".join(reversed(stack))
    return closed


def _salvage_lines(text: str, request: LessonRequest | None) -> dict | None:
    """Keep every complete question when the rest of the JSON is broken."""
    decoder = json.JSONDecoder()
    lines = []
    index = 0
    while index < len(text):
        start = text.find("{", index)
        if start < 0:
            break
        try:
            item, end = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            index = start + 1
            continue
        index = end
        if isinstance(item, dict) and str(item.get("target", "")).strip() and str(item.get("learner", "")).strip():
            item.setdefault("speaker", "teacher")
            lines.append(item)
    if len(lines) < 4:
        return None
    setting = _json_string(text, "setting")
    if not setting and request is not None and request.mode == "quiz":
        setting = f"quiz={request.quiz or 'listening'}"
    vocabulary = []
    for item in lines:
        if len(vocabulary) == 3:
            break
        vocabulary.append({"target": str(item.get("target", "")).split("||")[0].strip(), "learner": "a useful phrase"})
    while len(vocabulary) < 3:
        vocabulary.append({"target": f"word {len(vocabulary) + 1}", "learner": "a useful phrase"})
    return {
        "characters": [
            {
                "id": "teacher",
                "name": "Teacher",
                "role": "teacher",
                "description": "A calm tutor.",
                "voice": "teacher_warm",
            }
        ],
        "vocabulary": vocabulary,
        "lines": lines,
        "grammar_focus": _json_string(text, "grammar_focus") or "Listening",
        "setting": setting or "everyday",
        "recap": ["Listen to the whole line.", "Then choose."],
    }


def _json_string(text: str, key: str) -> str:
    found = re.search(rf'"{re.escape(key)}"\s*:\s*"([^"\n]*)"', text)
    return found.group(1).strip() if found else ""


def _lesson_from_model(data: dict, request: LessonRequest, provider: str) -> Lesson:
    try:
        characters = [
            Character(
                id=str(item["id"]),
                name=str(item["name"]),
                role=str(item["role"]),
                description=str(item.get("description", "")),
                voice=str(item.get("voice", "neutral")),
            )
            for item in data["characters"]
        ]
        vocabulary = [
            VocabItem(target=str(item["target"]).strip(), learner=str(item["learner"]).strip())
            for item in data.get("vocabulary", [])
            if str(item.get("target", "")).strip() and str(item.get("learner", "")).strip()
        ]
        lines = []
        for index, item in enumerate(data["lines"], start=1):
            target = str(item["target"]).strip()
            learner = str(item["learner"]).strip()
            example = str(item.get("example", "")).strip()
            if request.mode == "compare":
                target, learner = _fold_compare_row(target, learner, example)
            lines.append(
                Line(
                    index=index,
                    speaker=str(item["speaker"]),
                    target=target,
                    learner=learner,
                    learning_point=str(item.get("learning_point", "")),
                    duration_sec=estimate_duration(f"{target} {example}", learner),
                    say_in=_say_in(item.get("say_in", "both")),
                    example=example,
                )
            )
        vocabulary = _fill_vocabulary(vocabulary, lines)
        quiz = [
            QuizItem(question=str(item["question"]), answer=str(item["answer"]))
            for item in data.get("quiz", [])
            if str(item.get("question", "")).strip() and str(item.get("answer", "")).strip()
        ]
    except (KeyError, TypeError) as exc:
        raise LessonError(f"The language model JSON is missing {exc}.") from exc

    lesson = Lesson(
        topic=_chosen_topic(data, request),
        learner_language=canonical_language(request.learner_language),
        target_language=canonical_language(request.target_language),
        level=request.level,
        style=request.style,
        mode=_chosen_lesson_mode(data, request),
        aspect_ratio="9:16",
        grammar_focus=str(data.get("grammar_focus", "")).strip(),
        setting=str(data.get("setting", "")).strip(),
        gloss_language=canonical_language(request.learner_language),
        provider=provider,
        characters=characters,
        vocabulary=vocabulary,
        lines=lines,
        recap=[str(item).strip() for item in data.get("recap", []) if str(item).strip()],
        quiz=quiz,
    )
    if request.mode == "lives":
        lesson = lock_lives_lesson(lesson)
    return lesson


def _compare_needs_pairs(lesson: Lesson) -> bool:
    if lesson.mode != "compare":
        return False
    return any("||" not in line.target or "||" not in line.learner for line in lesson.lines)


def _split_sides(text: str) -> tuple[str, str] | None:
    cleaned = " ".join(text.split())
    for sep in ("||", "|", " / ", " vs ", " versus "):
        if sep not in cleaned:
            continue
        left, right = cleaned.split(sep, 1)
        left, right = left.strip(" -"), right.strip(" -")
        if left and right:
            return left, right
    return None


def _fold_compare_row(target: str, learner: str, example: str) -> tuple[str, str]:
    """Turn a one-sided row into left || right when the other side is already in the reply."""
    target_sides = _split_sides(target)
    learner_sides = _split_sides(learner)
    if target_sides and learner_sides:
        return f"{target_sides[0]} || {target_sides[1]}", f"{learner_sides[0]} || {learner_sides[1]}"
    example_sides = _split_sides(example)
    if example_sides and "||" not in target and target.strip() and learner.strip():
        return f"{target.strip()} || {example_sides[0]}", f"{learner.strip()} || {example_sides[1]}"
    return target, learner


def _conjugation_repair_text(request: LessonRequest, payload: dict) -> str:
    """Ask for the fact and the scene. Example sentences are asked for only when the video shows them."""
    if topic_is_sentence(request.topic):
        sentence = (
            "The topic is a sentence. Each target is that whole sentence for one person, not only the verb. "
            "Each learner is the whole sentence in the learner language.\n"
        )
    else:
        sentence = ""
    if request.include_examples and not topic_is_sentence(request.topic):
        examples = (
            " The six examples happen there.\n"
            "example is a sentence from the scene that uses the form and does not contain the person plus the form, "
            "then || then the same sentence in the learner language.\n"
        )
    else:
        examples = "\nLeave every example field empty.\n"
    if topic_is_sentence(request.topic):
        opening = (
            f"This conjugation of {request.topic} kept only the verb. "
            "Rewrite each target into the whole sentence for that person, and each learner into the whole sentence in the learner language.\n"
        )
    else:
        opening = (
            f"This conjugation of {request.topic} is only a table. Rewrite the teaching, not the forms.\n"
            "Keep each target and each learner exactly.\n"
        )
    return (
        f"{opening}"
        "grammar_focus is the meaning of the verb, one to three words.\n"
        "setting is one real scene, two to four words, with no period."
        f"{examples}"
        f"{sentence}"
        "learning_point is empty on an ordinary row. "
        "On a row that shows a fact true of this verb and wrong for a neighbour, it is one to three words. "
        "At least one row has that fact. When a few letters inside the form carry it, add || and those letters.\n"
        "Do not copy these instructions into a field.\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )


def _repair_conjugation(route: ModelRoute, request: LessonRequest, lesson: Lesson, send) -> tuple[Lesson | None, str]:
    """Ask once for the fact and the scene when the reply was only six forms."""
    payload = {
        "grammar_focus": lesson.grammar_focus,
        "setting": lesson.setting,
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
        {"role": "system", "content": "Return one JSON object and nothing else. No markdown."},
        {
            "role": "user",
            "content": _conjugation_repair_text(request, payload),
        },
    ]
    url, payload_body = request_parts(route, messages, temperature=0.2)
    status, body = post_json_retry(
        url,
        payload_body,
        route.api_key,
        route.extra_headers,
        120,
        route.use_bearer,
        attempts=2,
        post=send,
    )
    if status != 200:
        return None, f"The rewrite did not land: {status} {body[:180]}"
    try:
        data = _extract_json(extract_message(body))
    except LessonError as exc:
        return None, f"The rewrite did not land: {exc}"
    if not data.get("characters"):
        data["characters"] = [character.__dict__ for character in lesson.characters]
    if not data.get("vocabulary"):
        data["vocabulary"] = [item.__dict__ for item in lesson.vocabulary]
    if not data.get("quiz"):
        data["quiz"] = [item.__dict__ for item in lesson.quiz]
    if not data.get("recap"):
        data["recap"] = lesson.recap
    data.setdefault("setting", lesson.setting)
    data.setdefault("grammar_focus", lesson.grammar_focus)
    repaired_lines = []
    for index, item in enumerate(data.get("lines") or []):
        if not isinstance(item, dict):
            continue
        previous = lesson.lines[index] if index < len(lesson.lines) else None
        short_sentence = previous is not None and topic_is_sentence(request.topic) and len(previous.target.split()) < 3
        if previous is not None and not short_sentence:
            item["target"] = previous.target
            item["learner"] = previous.learner
        item.setdefault("speaker", previous.speaker if previous else "teacher")
        item.setdefault("say_in", "target")
        item.setdefault("learning_point", "")
        item.setdefault("example", "")
        repaired_lines.append(item)
    data["lines"] = repaired_lines
    try:
        repaired = _lesson_from_model(data, request, lesson.provider)
    except LessonError as exc:
        return None, f"The rewrite did not land: {exc}"
    repaired = settle_conjugation(repaired)
    if not request.include_examples:
        for line in repaired.lines:
            line.example = ""
    gaps = conjugation_gaps(repaired, require_examples=request.include_examples, topic=request.topic)
    if gaps:
        return None, "The rewrite was still only a table. " + " ".join(gaps)
    return repaired, ""


def _lesson_minimum(request: LessonRequest) -> int:
    if request.mode == "quiz":
        return 1
    if request.mode == "compare" and request.compare == "situation":
        return 2
    return MIN_LINES


def _shape_lines(kind: str) -> str:
    if kind == "situation":
        return ""
    return (
        "lines has four objects. The first line is the one pair a beginner needs. "
        "Each side is at most six words. Put both sides in one line so the difference is obvious together.\n"
        "The other three lines teach that same difference with new wording.\n"
    )


def _shape_sample(request: LessonRequest) -> str:
    taught = taught_name(request)
    known = known_name(request)
    fields = '"grammar_focus":"Left || Right || to go up || to go down",'
    if request.compare == "situation":
        fields += (
            '"use_left":"Short general point for the left word.",'
            '"use_right":"Contrasting general point for the right word.",'
            f'"lines":[{{"target":"{taught} || {taught}","learner":"{known} || {known}"}}]'
        )
        return "{" + fields + "}"
    fields += f'"lines":[{{"target":"Short left. || Short right.","learner":"Left {known}. || Right {known}."}}]'
    return "{" + fields + "}"


def _situation_shape(request: LessonRequest) -> str:
    """The second pass checks the drafted uses and rewrites a weak contrast."""
    taught = taught_name(request)
    known = known_name(request)
    if request.compare == "situation":
        return (
            "use_left and use_right are written once for the pair, not once per line. "
            "Each is a short general point, not a sentence, at most 8 words. "
            "Start with a gerund or a noun. No I, you, he, she, names, or quoted speech. "
            "It must stay true when the people and the place change, and it must fit any kind of pair, not only movement. "
            "If a drafted use is an example sentence, a dictionary gloss, vague, or swappable with the other word, rewrite it into that point. "
            "The two points must contrast, and a native speaker would accept the distinction. "
            "Do not invent a grammatical rule. Do not copy the placeholder.\n"
            "lines has two example pairs. They stay separate from the point. "
            "The two examples must be different contexts. "
            "Fit the left example to the left word's own use. Fit the right example to the right word's own use. "
            "Different people, a different place, and a different sentence. "
            "Do not tell one moment twice. "
            "Do not make the right side a copy of the left with only the word swapped. "
            "If a draft pair is one moment told twice, or copies one side with the word swapped, rewrite each side into its own context. "
            f"The left {taught} and its {known} must show the left meaning and use_left. "
            f"The right {taught} and its {known} must show the right meaning and use_right. "
            "Each side is at most eight words.\n"
        )
    return (
        "left_key and right_key are the difference in at most six words each. "
        "Leave a key empty when the gloss already says it.\n"
    )


def _shape_compare(route: ModelRoute, request: LessonRequest, lesson: Lesson, send, attempt: int = 0) -> Lesson | None:
    """Read the draft, then let the model choose the words, the gloss, and the one pair on screen."""
    draft = {
        "topic": request.topic,
        "grammar_focus": lesson.grammar_focus,
        "lines": [
            {
                "target": line.target,
                "learner": line.learner,
                "learning_point": line.learning_point,
            }
            for line in lesson.lines
        ],
    }
    messages = [
        {"role": "system", "content": "Return one JSON object and nothing else. No markdown."},
        {
            "role": "user",
            "content": (
                f"You are a senior {taught_name(request)} teacher preparing one beginner comparison.\n"
                "The topic names the two sides. Do not switch to a different pair.\n"
                "Read the draft and decide what goes on screen.\n"
                f"grammar_focus is 'Left {taught_name(request)} || Right {taught_name(request)} || direct {known_name(request)} || direct {known_name(request)}'.\n"
                "Every target and every learner contains ||. A line with one side is rejected.\n"
                "Shape only, not the lesson: "
                + _shape_sample(request)
                + "\n"
                "Each gloss is the direct meaning, at most four words. "
                "Do not write that a word means something, and do not explain the rule inside the gloss.\n"
                f"{_situation_shape(request)}"
                f"{_shape_lines(request.compare)}"
                f"target is '{taught_name(request)} || {taught_name(request)}'. learner is '{known_name(request)} || {known_name(request)}'.\n"
                "Use a draft line when it already shows the difference.\n"
                f"{_context_rewrite(request, lesson)}"
                f"Topic: {request.topic}\n"
                f"{json.dumps(draft, ensure_ascii=False)}"
            ),
        },
    ]
    url, payload = request_parts(route, messages, temperature=0.2)
    status, body = post_json_retry(
        url, payload, route.api_key, route.extra_headers, 120, route.use_bearer, attempts=2, post=send,
    )
    if status != 200:
        return None
    try:
        data = _extract_json(extract_message(body))
    except LessonError:
        return None
    shaped = apply_presentation(lesson, data)
    if shaped is None:
        return None
    check = validate_lesson(shaped, min_lines=_lesson_minimum(request), include_quiz=request.include_quiz)
    if check.errors:
        return None
    if request.compare == "situation" and examples_share_context(shaped) and attempt < 1:
        return _shape_compare(route, request, shaped, send, attempt + 1)
    return shaped


def _context_rewrite(request: LessonRequest, lesson: Lesson) -> str:
    """Name a pair that retells one moment, so the rewrite splits it into two contexts."""
    if request.compare != "situation" or not examples_share_context(lesson):
        return ""
    shown = [line.target.strip() for line in lesson.lines if "||" in line.target]
    if not shown:
        return ""
    return (
        "The draft examples are one moment told twice. Rewrite them. "
        "The left example and the right example need different people, a different place, and a different sentence. "
        + " | ".join(shown)
        + "\n"
    )


def _source_rule(request: LessonRequest) -> str:
    count = hint_limit(request) or lesson_length(request)
    taught = taught_name(request)
    known = known_name(request)
    if request.source_text.strip() and not request.outside_source:
        return (
            "The pasted lines are a hint. Build the lesson the same way you would with no paste.\n"
            "outside_source is off. Do not go broader than the hint. "
            "Do not add a mistake that is not already in the hint.\n"
            f"Number of lines: {count}.\n"
        )
    if request.source_text.strip() and request.outside_source:
        return (
            "The pasted lines are a hint. Build the lesson the same way you would with no paste.\n"
            "outside_source is on. Start from the hint. "
            f"You may go broader than the hint until there are {request.length} lines.\n"
        )
    return (
        "A line counts only when the wrong sentence is a frequent real mistake, "
        f"the kind {known}-speaking beginners actually say in class.\n"
        f"A typo, a sentence that is already correct {taught}, or an error you invented does not count. "
        "Replace that line with a different frequent mistake in this topic.\n"
        f"Number of lines: {count}. Each line is a different mistake.\n"
    )


def _shape_mistakes(route: ModelRoute, request: LessonRequest, lesson: Lesson, send) -> Lesson | None:
    """Keep the pasted rows, or check that a free lesson is a real beginner mistake."""
    draft = {
        "topic": request.topic,
        "lines": [
            {
                "target": line.target,
                "learner": line.learner,
                "learning_point": line.learning_point,
            }
            for line in lesson.lines
        ],
    }
    if topic_is_order(request.topic):
        area = "The word order is not the subject. The pasted rows are the material.\n"
    else:
        area = "The topic names the area. Stay inside it. Do not switch to a different area.\n"
    messages = [
        {"role": "system", "content": "Return one JSON object and nothing else. No markdown."},
        {
            "role": "user",
            "content": (
                f"You are a senior {taught_name(request)} teacher checking a beginner lesson on what not to say.\n"
                f"{area}"
                f"{_source_rule(request)}"
                f"target is 'wrong {taught_name(request)} || correct {taught_name(request)}'. "
                "The correct side is the natural sentence a native says for the same meaning.\n"
                f"learner is the {known_name(request)} of the wrong line || the {known_name(request)} of the correct line. "
                "Keep both translations.\n"
                f"{mistake_reason_rule(request)}\n"
                "Read each drafted learning_point. "
                f"If it restates the {known_name(request)}, gives another example, or only fills the space, rewrite it into that direct rule.\n"
                "Drop a line that repeats another line's change, even with a new noun or a new number. "
                "Drop a line that only changes a number, a spelling mark, or a missing word. "
                "Drop a line whose wrong side is already valid for that meaning. "
                "Do not add a simpler line to fill the count.\n"
                "The same check must work for any area: verbs, prepositions, articles, gender, "
                "there is, liking, word order, or agreement.\n"
                "Do not teach a rule that is not true.\n"
                '{"grammar_focus":"the area","lines":[{"target":"wrong '
                f'{taught_name(request)} || correct {taught_name(request)}",'
                f'"learner":"{known_name(request)} of the correct line.","learning_point":"The direct rule for this pair."}}]}}\n'
                "Do not copy the placeholder.\n"
                f"Topic: {request.topic}\n"
                f"{json.dumps(draft, ensure_ascii=False)}"
            ),
        },
    ]
    url, payload = request_parts(route, messages, temperature=0.2)
    status, body = post_json_retry(
        url, payload, route.api_key, route.extra_headers, 120, route.use_bearer, attempts=2, post=send,
    )
    if status != 200:
        return None
    try:
        data = _extract_json(extract_message(body))
    except LessonError:
        return None
    shaped = _apply_mistakes(lesson, data, hint_limit(request) or lesson_length(request))
    if shaped is None:
        return None
    check = validate_lesson(shaped, min_lines=_lesson_minimum(request), include_quiz=request.include_quiz)
    if check.errors:
        return None
    return shaped


def _apply_mistakes(lesson: Lesson, data: dict, length: int) -> Lesson | None:
    incoming = data.get("lines")
    if not isinstance(incoming, list):
        return None
    chosen = []
    seen_changes: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()
    for item in incoming:
        if not isinstance(item, dict):
            continue
        target = " ".join(str(item.get("target", "")).split())
        learner = " ".join(str(item.get("learner", "")).split())
        why = _one_why(str(item.get("learning_point", "")))
        if "||" not in target or not learner or not why:
            continue
        wrong, correct = [part.strip() for part in target.split("||", 1)]
        if not wrong or not correct or _plain_words(wrong) == _plain_words(correct):
            continue
        change = mistake_change(wrong, correct)
        if change == ((), ()) or change in seen_changes:
            continue
        seen_changes.add(change)
        chosen.append((f"{wrong} || {correct}", learner, why))
        if len(chosen) == length:
            break
    if len(chosen) < _lesson_minimum_count(length):
        return None
    speaker = lesson.lines[0].speaker if lesson.lines else "teacher"
    lesson.lines = [
        Line(index, speaker, target, learner, why, 2.4, "target")
        for index, (target, learner, why) in enumerate(chosen, start=1)
    ]
    focus = " ".join(str(data.get("grammar_focus", "")).split())
    if focus:
        lesson.grammar_focus = focus
    return lesson


def _one_why(text: str) -> str:
    words = " ".join(str(text).split())
    if not words:
        return ""
    found = re.search(r".+?[.!?]", words)
    if found:
        words = found.group(0).strip()
    parts = words.split()
    if len(parts) > 12:
        words = " ".join(parts[:12])
    return words


def _plain_words(text: str) -> str:
    return "".join(char for char in text.casefold() if char.isalpha())


def _lesson_minimum_count(length: int) -> int:
    return min(MIN_LINES, max(1, length))


def _repair_compare(route: ModelRoute, request: LessonRequest, lesson: Lesson, send) -> Lesson | None:
    payload_lesson = {
        "grammar_focus": lesson.grammar_focus,
        "lines": [
            {"target": line.target, "learner": line.learner, "example": line.example}
            for line in lesson.lines
        ],
    }
    messages = [
        {
            "role": "system",
            "content": "Return one JSON object and nothing else. No markdown.",
        },
        {
            "role": "user",
            "content": (
                "Rewrite this comparison. Every line must have two parallel sides.\n"
                f"target is left {taught_name(request)} || right {taught_name(request)}.\n"
                f"learner is left {known_name(request)} || right {known_name(request)}.\n"
                "Same sentence frame on both sides. Only the difference changes.\n"
                "Keep the topic order. Do not leave a row with one side.\n"
                f"Topic: {request.topic}\n"
                f"{json.dumps(payload_lesson, ensure_ascii=False)}"
            ),
        },
    ]
    url, payload = request_parts(route, messages, temperature=0.2)
    status, body = post_json_retry(
        url,
        payload,
        route.api_key,
        route.extra_headers,
        120,
        route.use_bearer,
        attempts=2,
        post=send,
    )
    if status != 200:
        return None
    try:
        data = _extract_json(extract_message(body))
    except LessonError:
        return None
    if not data.get("characters"):
        data["characters"] = [character.__dict__ for character in lesson.characters]
    if not data.get("vocabulary"):
        data["vocabulary"] = [item.__dict__ for item in lesson.vocabulary]
    if not data.get("quiz"):
        data["quiz"] = [item.__dict__ for item in lesson.quiz]
    if not data.get("recap"):
        data["recap"] = lesson.recap
    data.setdefault("setting", lesson.setting)
    data.setdefault("grammar_focus", lesson.grammar_focus)
    repaired_lines = []
    for index, item in enumerate(data.get("lines") or []):
        if not isinstance(item, dict):
            continue
        previous = lesson.lines[index] if index < len(lesson.lines) else None
        item.setdefault("speaker", previous.speaker if previous else "teacher")
        item.setdefault("say_in", "target")
        item.setdefault("learning_point", previous.learning_point if previous else "")
        item.setdefault("example", "")
        repaired_lines.append(item)
    data["lines"] = repaired_lines
    try:
        repaired = _lesson_from_model(data, request, lesson.provider)
    except LessonError:
        return None
    if _compare_needs_pairs(repaired):
        return None
    return repaired


def _fill_vocabulary(vocabulary: list[VocabItem], lines: list[Line]) -> list[VocabItem]:
    seen = {item.target.casefold() for item in vocabulary}
    for line in lines:
        if len(vocabulary) >= 3:
            break
        target = line.target.strip()
        gloss = line.learner.strip()
        if not target or target.casefold() in seen or not gloss or len(gloss.split()) > 12:
            continue
        vocabulary.append(VocabItem(target=target, learner=gloss))
        seen.add(target.casefold())
    return vocabulary


def _say_in(value: object) -> str:
    key = str(value or "both").strip().lower()
    return {
        "learner": "learner",
        "explain": "learner",
        "narration": "learner",
        "target": "target",
        "teach": "target",
        "phrase": "target",
        "both": "both",
        "dialogue": "both",
    }.get(key, "both")


def _chosen_topic(data: dict, request: LessonRequest) -> str:
    del data
    return request.topic


def _chosen_lesson_mode(data: dict, request: LessonRequest) -> str:
    del data
    return request.mode
