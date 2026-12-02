"""Load the lesson request from the input file."""

from __future__ import annotations

import json
from pathlib import Path

from language_tutor.dialogue.prompts import topic_items
from language_tutor.dialogue.quiz_cards import (
    completion_plan,
    grammar_plan,
    natural_plan,
    quiz_style_name,
    situation_plan,
    vocabulary_plan,
)
from language_tutor.dialogue.providers import LessonError, canonical_language
from language_tutor.schema import LessonRequest

LEVELS = {"A1", "A2", "B1", "B2"}
MODES = {"dialogue", "words", "conjugation", "past", "compare", "mistakes", "quiz", "lives"}
MODE_ALIASES = {
    "conversation": "dialogue",
    "chat": "dialogue",
    "vocab": "words",
    "vocabulary": "words",
    "phrases": "words",
    "verb": "conjugation",
    "verbs": "conjugation",
    "conjugate": "conjugation",
    "passato": "past",
    "passato_prossimo": "past",
    "present_to_past": "past",
    "past_tense": "past",
    "vs": "compare",
    "versus": "compare",
    "difference": "compare",
    "differences": "compare",
    "contrast": "compare",
    "mistake": "mistakes",
    "mistakes": "mistakes",
    "error": "mistakes",
    "errors": "mistakes",
    "quiz": "quiz",
    "quizzes": "quiz",
    "lives": "lives",
    "one word": "lives",
    "different lives": "lives",
    "word lives": "lives",
    "one word, different lives": "lives",
}
PROVIDERS = {"auto", "offline", "llm"}
STYLES = {"comic", "2d_cartoon", "3d", "whiteboard", "cinematic"}
STYLE_ALIASES = {
    "cartoon": "2d_cartoon",
    "2d": "2d_cartoon",
    "3D": "3d",
    "board": "whiteboard",
    "cinema": "cinematic",
}
STOPS = ("prompt", "conversation", "storyboard", "frames", "voice", "video", "metadata")
STOP_ALIASES = {
    "pictures": "frames",
    "picture": "frames",
    "shots": "storyboard",
    "shot": "storyboard",
    "lesson": "conversation",
    "upload": "metadata",
    "youtube": "metadata",
    "social": "metadata",
}


def load_request(path: Path) -> LessonRequest:
    if not path.exists():
        raise LessonError(f"Missing input file: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise LessonError(f"{path.name} is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise LessonError(f"{path.name} must be a JSON object.")

    data = {key: value for key, value in raw.items() if not str(key).startswith("_")}
    missing = [key for key in ("topic", "learner_language", "target_language", "level", "mode", "line_count", "provider") if key not in data]
    if missing:
        raise LessonError(f"{path.name} is missing: {', '.join(missing)}.")

    topic, listed_topics = _subjects(data.get("topic", ""), data.get("topics", ()))
    level = str(data["level"]).strip().upper()
    modes = _mode_list(data.get("mode", ""))
    mode = modes[0]
    form = _format(data.get("format", ""))
    provider = str(data["provider"]).strip().lower()
    if level not in LEVELS:
        raise LessonError(f"level must be one of: {', '.join(sorted(LEVELS))}.")
    quiz_kinds = _quiz_list(data.get("quiz", ""), required="quiz" in modes)
    quiz = quiz_kinds[0] if quiz_kinds else ""
    if not topic and mode != "dialogue" and not (mode == "quiz" and quiz in {"vocabulary", "completion", "natural", "grammar", "situation"}):
        raise LessonError("topic is empty. Fill it in the input file.")
    quiz_style = _quiz_style(data.get("quiz_style", ""))
    if provider not in PROVIDERS:
        raise LessonError(f"provider must be one of: {', '.join(sorted(PROVIDERS))}.")
    style = STYLE_ALIASES.get(str(data.get("style", "")).strip().lower(), str(data.get("style", "")).strip().lower())
    if style and style not in STYLES:
        raise LessonError(f"style must be empty or one of: {', '.join(sorted(STYLES))}.")
    source_text = str(data.get("source_text", "")).strip() or _read_source_file(path.parent / "source.txt")
    outside_source = _yes(data.get("outside_source", False))
    from language_tutor.dialogue.program import VIDEO_MAX

    upper = VIDEO_MAX if form == "video" else (16 if source_text else 8)
    line_count, lengths = _line_counts(data["line_count"], upper)
    if lengths and len(lengths) != len(modes):
        raise LessonError("line_count needs one number, or one number for each mode, in the same order.")
    listed = bool(topic_items(topic)) and mode not in {"conjugation", "past", "compare"}
    exact_words = ()
    if mode == "quiz" and quiz == "vocabulary" and vocabulary_plan(topic, level).kind == "exact":
        exact_words = vocabulary_plan(topic, level).words
    elif mode == "quiz" and quiz == "completion" and completion_plan(topic, level).kind == "exact":
        exact_words = completion_plan(topic, level).items
    elif mode == "quiz" and quiz == "natural" and natural_plan(topic, level).kind == "exact":
        exact_words = natural_plan(topic, level).items
    elif mode == "quiz" and quiz == "grammar" and grammar_plan(topic, level).kind == "exact":
        exact_words = grammar_plan(topic, level).items
    elif mode == "quiz" and quiz == "situation" and situation_plan(topic, level).kind == "exact":
        exact_words = situation_plan(topic, level).items
    if exact_words:
        line_count = max(1, min(VIDEO_MAX, len(exact_words)))
    elif listed:
        line_count = max(1, min(VIDEO_MAX, len(topic_items(topic))))
    elif mode == "conjugation" and not source_text:
        from language_tutor.dialogue.prompts import topic_subjects

        verbs = () if listed_topics else tuple(topic_subjects(topic))
        if len(verbs) >= 2:
            topic = verbs[0]
            listed_topics = verbs
        line_count = 6
    elif mode == "lives" and not source_text and not listed_topics:
        from language_tutor.dialogue.prompts import topic_subjects

        verbs = tuple(topic_subjects(topic))
        if len(verbs) >= 2:
            topic = verbs[0]
            listed_topics = verbs
    elif mode == "past" and not source_text:
        line_count = 6
    elif not 4 <= line_count <= upper:
        raise LessonError(f"line_count must be from 4 to {upper}.")

    if mode in {"mistakes", "words"}:
        from language_tutor.dialogue.prompts import topic_subjects

        names = listed_topics or tuple(topic_subjects(topic))
        if len(names) >= 2:
            topic = ", ".join(names)
            listed_topics = ()
    elif mode == "dialogue" and not listed_topics and not source_text:
        from language_tutor.dialogue.prompts import topic_subjects

        names = tuple(topic_subjects(topic))
        if len(names) >= 2:
            topic = names[0]
            listed_topics = names
    elif mode == "compare" and not listed_topics and not source_text:
        from language_tutor.dialogue.prompts import compare_topics

        names = tuple(compare_topics(topic))
        if len(names) >= 2:
            topic = names[0]
            listed_topics = names

    return LessonRequest(
        topic=topic,
        learner_language=canonical_language(str(data["learner_language"])),
        target_language=canonical_language(str(data["target_language"])),
        level=level,
        style=style,
        mode=mode,
        length=line_count,
        lengths=lengths,
        learner_name=str(data.get("learner_name", "Alex")).strip() or "Alex",
        local_name=str(data.get("local_name", "")).strip(),
        extra_instructions=str(data.get("extra_instructions", "")).strip(),
        source_text=source_text,
        outside_source=outside_source,
        provider=provider,
        include_examples=_yes(data.get("include_examples", False)),
        include_labels=_yes(data.get("include_labels", False)),
        include_quiz=_yes(data.get("include_quiz", False)),
        show_hand=_yes(data.get("show_hand", False)),
        show_stick=_yes(data.get("show_stick", False)),
        header=str(data.get("header", "")).strip(),
        headline=str(data.get("headline", "")).strip(),
        channel=channel_name(data.get("channel", "bella ciao")),
        voice=_voice(data.get("voice", "male")),
        stop_after=_stop_after(data.get("stop_after", "frames")),
        reset=_yes(data.get("reset", False)),
        compare=_compare_kind(data.get("compare", "")),
        quiz=quiz,
        quiz_style=quiz_style,
        parts=_parts(data.get("parts", ())),
        topics=listed_topics,
        modes=modes if len(modes) > 1 else (),
        quizzes=quiz_kinds if len(quiz_kinds) > 1 else (),
        format=form,
    )


def channel_name(value: object) -> str:
    """bella ciao, animix italia, or amore studio. Empty stays on Bella Ciao."""
    name = " ".join(str(value or "").casefold().split())
    aliases = {
        "": "bella",
        "bella": "bella",
        "bella ciao": "bella",
        "ciao": "bella",
        "animix": "animix",
        "animix italia": "animix",
        "amore": "amore",
        "amore studio": "amore",
        "amore stdio": "amore",
    }
    if name not in aliases:
        raise LessonError("channel must be bella ciao, animix italia, or amore studio.")
    return aliases[name]


def _voice(value: object) -> str:
    name = str(value).strip().lower()
    if name in {"male", "man", "m"}:
        return "male"
    if name in {"female", "woman", "f"}:
        return "female"
    raise LessonError("voice must be male or female.")


def _stop_after(value: object) -> str:
    name = STOP_ALIASES.get(str(value).strip().lower(), str(value).strip().lower())
    if name not in STOPS:
        raise LessonError(f"stop_after must be one of: {', '.join(STOPS)}.")
    return name


def _compare_kind(value: object) -> str:
    """A compare lesson can name one kind. pp is past versus present. pf is past versus future."""
    name = " ".join(str(value or "").strip().lower().split())
    aliases = {
        "": "",
        "pp": "pp",
        "past vs present": "pp",
        "present vs past": "pp",
        "past-present": "pp",
        "present-past": "pp",
        "pf": "pf",
        "past vs future": "pf",
        "future vs past": "pf",
        "past-future": "pf",
        "future-past": "pf",
        "situation": "situation",
        "situations": "situation",
        "scene": "situation",
    }
    if name not in aliases:
        raise LessonError(
            "compare must be empty, pp, pf, or situation. "
            "pp is past versus present. pf is present to future. situation is two words."
        )
    return aliases[name]


def _quiz_style(value: object) -> str:
    """Empty mixes the two vocabulary cards. Any other mode can leave this empty."""
    style = quiz_style_name(str(value or ""))
    if style:
        return "" if style == "mix" and not str(value or "").strip() else style
    raise LessonError("quiz_style must be empty, mix, word_meaning, or meaning_in_context.")


def _format(value: object) -> str:
    """Empty follows the modes. short is one mode. video can be one mode or several."""
    name = " ".join(str(value or "").split()).lower()
    aliases = {
        "": "",
        "short": "short",
        "shorts": "short",
        "video": "video",
        "videos": "video",
        "full": "video",
        "youtube": "video",
    }
    if name not in aliases:
        raise LessonError("format must be empty, short, or video.")
    return aliases[name]


def _mode_list(value: object) -> tuple[str, ...]:
    """One mode, or several modes for one video."""
    if isinstance(value, list):
        pieces = value
    else:
        text = " ".join(str(value).split()).lower()
        single = MODE_ALIASES.get(text, text)
        if single in MODES:
            return (single,)
        pieces = [part.strip() for part in str(value).split(",") if part.strip()]
    modes: list[str] = []
    for item in pieces:
        text = " ".join(str(item).split()).lower()
        mode = MODE_ALIASES.get(text, text)
        if mode not in MODES:
            raise LessonError(f"mode must be one of: {', '.join(sorted(MODES))}.")
        if mode not in modes:
            modes.append(mode)
    if not modes:
        raise LessonError(f"mode must be one of: {', '.join(sorted(MODES))}.")
    return tuple(modes)


def _quiz_list(value: object, required: bool) -> tuple[str, ...]:
    """One quiz kind, or several when the video uses the quiz mode more than once."""
    if isinstance(value, list):
        pieces = [str(item) for item in value if str(item).strip()]
    else:
        text = " ".join(str(value or "").split()).lower()
        try:
            one = _quiz_kind(text, "dialogue") if text else ""
        except LessonError:
            one = ""
            pieces = [part.strip() for part in text.split(",") if part.strip()]
        else:
            pieces = [text] if one else []
    kinds: list[str] = []
    for piece in pieces:
        kind = _quiz_kind(piece, "quiz" if required else "dialogue")
        if kind and kind not in kinds:
            kinds.append(kind)
    if required and not kinds:
        raise LessonError(
            "quiz must be vocabulary, completion, natural, grammar, situation, or listening."
        )
    return tuple(kinds)


def _line_counts(value: object, upper: int) -> tuple[int, tuple[int, ...]]:
    """One number is every mode. A list, or 20, 8, is one count per mode."""
    if isinstance(value, list):
        pieces = value
    else:
        text = str(value).strip()
        pieces = [part.strip() for part in text.split(",")] if "," in text else [text]
    numbers: list[int] = []
    for piece in pieces:
        if str(piece).strip() == "":
            continue
        try:
            number = int(piece)
        except (TypeError, ValueError) as exc:
            raise LessonError(f"line_count must be a whole number from 4 to {upper}.") from exc
        if not 4 <= number <= upper:
            raise LessonError(f"line_count must be from 4 to {upper}.")
        numbers.append(number)
    if not numbers:
        raise LessonError(f"line_count must be a whole number from 4 to {upper}.")
    if len(numbers) == 1:
        return numbers[0], ()
    return numbers[0], tuple(numbers)


def _parts(value: object) -> tuple:
    """Each part is one mode in the video. An empty list keeps the single mode above."""
    if not isinstance(value, list):
        if value in (None, "", ()):
            return ()
        raise LessonError("parts must be a list. Each item is a mode, or an object with mode and quiz.")
    parsed = []
    for item in value:
        if isinstance(item, str):
            item = {"mode": item}
        if not isinstance(item, dict):
            raise LessonError("Each part needs a mode.")
        mode = MODE_ALIASES.get(str(item.get("mode", "")).strip().lower(), str(item.get("mode", "")).strip().lower())
        if mode not in MODES:
            raise LessonError(f"mode must be one of: {', '.join(sorted(MODES))}.")
        quiz = _quiz_kind(item.get("quiz", ""), mode)
        topic = " ".join(str(item.get("topic", "")).split())
        count = item.get("line_count", item.get("length"))
        line_count = None
        if count not in (None, ""):
            try:
                line_count = int(count)
            except (TypeError, ValueError) as exc:
                raise LessonError("A part line_count must be a whole number from 1 to 40.") from exc
            if not 1 <= line_count <= 40:
                raise LessonError("A part line_count must be a whole number from 1 to 40.")
        parsed.append({"mode": mode, "quiz": quiz, "topic": topic, "line_count": line_count})
    return tuple(parsed)


def _subjects(topic_value: object, topics_value: object) -> tuple[str, tuple]:
    """One topic stays one lesson. A list of two or more is one video with each subject."""
    if isinstance(topic_value, list):
        names = tuple(" ".join(str(item).split()) for item in topic_value if " ".join(str(item).split()))
        if not names:
            return "", ()
        if len(names) == 1:
            return names[0], _topics(topics_value)
        return names[0], names
    return str(topic_value).strip(), _topics(topics_value)


def _topics(value: object) -> tuple:
    """A list puts each topic in the same video. One string stays one topic."""
    if not isinstance(value, (list, str)):
        if value in (None, "", ()):
            return ()
        raise LessonError("topics must be a list, one topic per item.")
    if isinstance(value, str):
        text = " ".join(value.split())
        return (text,) if text else ()
    names = tuple(" ".join(str(item).split()) for item in value if " ".join(str(item).split()))
    return names


def _quiz_kind(value: object, mode: str) -> str:
    """A quiz lesson names one category. Any other mode leaves this empty."""
    name = " ".join(str(value or "").strip().lower().split())
    aliases = {
        "": "",
        "vocabulary": "vocabulary",
        "vocab": "vocabulary",
        "word": "vocabulary",
        "completion": "completion",
        "sentence": "completion",
        "sentence completion": "completion",
        "complete": "completion",
        "natural": "natural",
        "speak": "natural",
        "grammar": "grammar",
        "situation": "situation",
        "real life": "situation",
        "real-life": "situation",
        "listening": "listening",
        "listen": "listening",
    }
    if name not in aliases:
        raise LessonError(
            "quiz must be empty, vocabulary, completion, natural, grammar, situation, or listening."
        )
    kind = aliases[name]
    if mode == "quiz" and not kind:
        raise LessonError(
            "quiz must be vocabulary, completion, natural, grammar, situation, or listening."
        )
    return kind


def _yes(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _read_source_file(path: Path) -> str:
    if not path.exists():
        return ""
    body: list[str] = []
    started = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if not started and (not line.strip() or line.strip().startswith("#")):
            continue
        started = True
        body.append(line)
    return "\n".join(body).strip()
