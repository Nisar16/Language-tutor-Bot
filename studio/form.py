"""Turn the desk form into 01_input/request.json and source.txt.

The pipeline still reads those two files. The desk is only a clearer way to fill them.
"""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from language_tutor.dialogue.providers import LessonError
from language_tutor.request_file import load_request

LANGUAGES = ("en", "it", "es", "fr", "de")
LEVELS = ("A1", "A2", "B1", "B2")
MODES = ("dialogue", "words", "compare", "mistakes", "quiz", "conjugation", "past", "lives")
QUIZ_KINDS = ("vocabulary", "completion", "natural", "grammar", "situation", "listening")
COMPARE_KINDS = ("", "pp", "pf", "situation")
STYLES = ("", "whiteboard", "comic", "2d_cartoon", "3d", "cinematic")
VOICES = ("female", "male")
CHANNELS = ("bella ciao", "animix italia", "amore studio")
STOPS = ("prompt", "conversation", "storyboard", "frames", "voice", "video", "metadata")
FORMATS = ("short", "video")
PROVIDERS = ("auto", "offline", "llm")
QUIZ_STYLES = ("", "word_meaning", "meaning_in_context")

_EMPTY_SOURCE = {"file is empty.", "empty", "none"}


def blank_form() -> dict:
    return {
        "topics": [""],
        "format": "short",
        "modes": ["dialogue"],
        "quiz": "situation",
        "quizzes": [],
        "compare": "",
        "line_count": 6,
        "level": "A1",
        "learner_language": "en",
        "target_language": "it",
        "style": "whiteboard",
        "voice": "female",
        "header": "",
        "channel": "bella ciao",
        "include_quiz": False,
        "include_examples": True,
        "include_labels": False,
        "show_hand": False,
        "show_stick": True,
        "stop_after": "video",
        "reset": True,
        "headline": "",
        "source_text": "",
        "outside_source": False,
        "quiz_style": "",
        "learner_name": "Alex",
        "local_name": "",
        "extra_instructions": "",
        "provider": "auto",
    }


def read_form(root: Path) -> dict:
    """The lesson currently sitting in 01_input, shaped for the desk."""
    form = blank_form()
    path = root / "01_input" / "request.json"
    if not path.exists():
        return form
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise LessonError("01_input/request.json must be a JSON object.")
    data = {key: value for key, value in raw.items() if not str(key).startswith("_")}
    topics = _topic_lines(data.get("topic", ""))
    if topics:
        form["topics"] = topics
    form["format"] = _choice(data.get("format", "short"), FORMATS, "short")
    modes = _string_list(data.get("mode", "dialogue"))
    form["modes"] = [item for item in modes if item in MODES] or ["dialogue"]
    quizzes = _string_list(data.get("quiz", ""))
    quizzes = [item for item in quizzes if item in QUIZ_KINDS]
    form["quizzes"] = quizzes
    form["quiz"] = quizzes[0] if quizzes else "situation"
    form["compare"] = _choice(data.get("compare", ""), COMPARE_KINDS, "")
    form["line_count"] = _int(data.get("line_count", 6), 6)
    form["level"] = _choice(str(data.get("level", "A1")).upper(), LEVELS, "A1")
    form["learner_language"] = _choice(str(data.get("learner_language", "en")).lower(), LANGUAGES, "en")
    form["target_language"] = _choice(str(data.get("target_language", "it")).lower(), LANGUAGES, "it")
    form["style"] = _choice(str(data.get("style", "")).lower(), STYLES, "whiteboard")
    form["voice"] = _choice(str(data.get("voice", "female")).lower(), VOICES, "female")
    form["header"] = str(data.get("header", "")).strip()
    channel = " ".join(str(data.get("channel", "bella ciao")).split()).lower()
    form["channel"] = channel if channel in CHANNELS else "bella ciao"
    form["include_quiz"] = _yes(data.get("include_quiz", False))
    form["include_examples"] = _yes(data.get("include_examples", True))
    form["include_labels"] = _yes(data.get("include_labels", False))
    form["show_hand"] = _yes(data.get("show_hand", False))
    form["show_stick"] = _yes(data.get("show_stick", True))
    form["stop_after"] = _choice(str(data.get("stop_after", "video")).lower(), STOPS, "video")
    form["reset"] = _yes(data.get("reset", True))
    form["headline"] = str(data.get("headline", "")).strip()
    pasted = str(data.get("source_text", "")).strip()
    if not pasted:
        pasted = _read_source(root / "01_input" / "source.txt")
    form["source_text"] = "" if pasted.casefold() in _EMPTY_SOURCE else pasted
    form["outside_source"] = _yes(data.get("outside_source", False))
    style = str(data.get("quiz_style", "")).strip().lower()
    form["quiz_style"] = style if style in QUIZ_STYLES else ""
    form["learner_name"] = str(data.get("learner_name", "Alex")).strip() or "Alex"
    form["local_name"] = str(data.get("local_name", "")).strip()
    form["extra_instructions"] = str(data.get("extra_instructions", "")).strip()
    form["provider"] = _choice(str(data.get("provider", "auto")).lower(), PROVIDERS, "auto")
    return form


def write_form(root: Path, payload: dict) -> dict:
    """Check the lesson with the pipeline loader, then save it into 01_input."""
    document = _document(payload)
    source = _source_file(str(payload.get("source_text", "")).strip())
    request_text = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "request.json").write_text(request_text, encoding="utf-8")
        (folder / "source.txt").write_text(source, encoding="utf-8")
        load_request(folder / "request.json")
    real = root / "01_input"
    real.mkdir(parents=True, exist_ok=True)
    (real / "request.json").write_text(request_text, encoding="utf-8")
    (real / "source.txt").write_text(source, encoding="utf-8")
    return read_form(root)


def _document(payload: dict) -> dict:
    topics = [item.strip() for item in _as_list(payload.get("topics")) if item.strip()]
    if not topics:
        topics = [" ".join(str(payload.get("topic", "")).split())]
        topics = [item for item in topics if item]
    modes = [item for item in _as_list(payload.get("modes") or payload.get("mode")) if item in MODES]
    if not modes:
        raise LessonError("Choose at least one lesson shape.")
    quizzes = [item for item in _as_list(payload.get("quizzes") or payload.get("quiz")) if item in QUIZ_KINDS]
    if "quiz" in modes and not quizzes:
        raise LessonError("A quiz lesson needs a quiz kind.")
    compare = _choice(payload.get("compare", ""), COMPARE_KINDS, "")
    if "compare" in modes and not compare:
        raise LessonError("A compare lesson needs pp, pf, or situation.")
    topic_value: object = topics[0] if len(topics) == 1 else topics
    mode_value: object = modes[0] if len(modes) == 1 else modes
    quiz_value: object = ""
    if quizzes:
        quiz_value = quizzes[0] if len(quizzes) == 1 else quizzes
    return {
        "_help": (
            "Fill the value under each _hint. Keys that start with _ are notes and are ignored. "
            "One topic plus one mode is a short, unless format is video. "
            "One topic plus several modes is one video on that topic. "
            "A list of topics is a separate lesson for each topic."
        ),
        "_topic": "One phrase. Same topic, several modes: leave this as one phrase and list the modes below. Several topics: a list. Dialogue and compare then make one lesson each. Words and mistakes join them into one lesson. Compare pairs stay whole. Two verbs for conjugation or lives: lavorare, parlare.",
        "topic": topic_value,
        "_format": "short is 9:16. video is 16:9. Empty follows the modes: one mode is a short, several modes are a video.",
        "format": _choice(payload.get("format", "short"), FORMATS, "short"),
        "_mode": "One mode or a list. Same topic, different modes, one video: dialogue, words, mistakes, quiz. Order is the order in the video.",
        "mode": mode_value,
        "_quiz": "Used when mode includes quiz. One kind, or a list. Kinds: vocabulary, completion, natural, grammar, situation, listening.",
        "quiz": quiz_value,
        "_compare": "Only for compare. pp is past versus present. pf is present versus future. situation is two words. Empty for every other mode.",
        "compare": compare,
        "_line_count": "The most lines to aim for. Short: 4 to 8. Video: 8 to 20. Conjugation and past stay 6.",
        "line_count": _int(payload.get("line_count", 6), 6),
        "_level": "A1, A2, B1, or B2.",
        "level": _choice(str(payload.get("level", "A1")).upper(), LEVELS, "A1"),
        "_learner_language": "The language of the translations. en, it, es, fr, or de.",
        "learner_language": _choice(str(payload.get("learner_language", "en")).lower(), LANGUAGES, "en"),
        "_target_language": "The language being taught. en, it, es, fr, or de.",
        "target_language": _choice(str(payload.get("target_language", "it")).lower(), LANGUAGES, "it"),
        "_style": "whiteboard, comic, 2d_cartoon, 3d, or cinematic.",
        "style": _choice(str(payload.get("style", "whiteboard")).lower(), STYLES, "whiteboard"),
        "_voice": "female or male.",
        "voice": _choice(str(payload.get("voice", "female")).lower(), VOICES, "female"),
        "_header": "The title on the card.",
        "header": str(payload.get("header", "")).strip(),
        "_channel": "bella ciao, animix italia, or amore studio.",
        "channel": _choice(" ".join(str(payload.get("channel", "bella ciao")).split()).lower(), CHANNELS, "bella ciao"),
        "_include_quiz": "true adds a short check at the end of a lesson that is not already a quiz.",
        "include_quiz": _yes(payload.get("include_quiz", False)),
        "_include_examples": "true shows an example sentence on a words or conjugation card.",
        "include_examples": _yes(payload.get("include_examples", True)),
        "_include_labels": "true shows the grammar labels on a words or conjugation card.",
        "include_labels": _yes(payload.get("include_labels", False)),
        "_show_hand": "true draws the pointing hand.",
        "show_hand": _yes(payload.get("show_hand", False)),
        "_show_stick": "true draws the pointer stick.",
        "show_stick": _yes(payload.get("show_stick", True)),
        "_stop_after": "How far to build: prompt, conversation, storyboard, frames, voice, video, or metadata.",
        "stop_after": _choice(str(payload.get("stop_after", "video")).lower(), STOPS, "video"),
        "_reset": "true rebuilds the lesson from scratch. false reuses a saved lesson when the request has not changed.",
        "reset": _yes(payload.get("reset", True)),
        "_headline": "Optional line stamped on the pictures. Leave empty for none.",
        "headline": str(payload.get("headline", "")).strip(),
        "_source_text": "Leave empty to let the topic write the lesson. Real wording here becomes the lesson lines.",
        "source_text": "",
        "_outside_source": "true marks the wording as coming from outside the file.",
        "outside_source": _yes(payload.get("outside_source", False)),
        "_quiz_style": "Only for a vocabulary quiz. Empty mixes the cards. word_meaning or meaning_in_context forces one card.",
        "quiz_style": payload.get("quiz_style", "").strip().lower() if str(payload.get("quiz_style", "")).strip().lower() in QUIZ_STYLES else "",
        "_learner_name": "The learner's name in a dialogue.",
        "learner_name": str(payload.get("learner_name", "Alex")).strip() or "Alex",
        "_local_name": "The local speaker's name. Empty lets the lesson choose one.",
        "local_name": str(payload.get("local_name", "")).strip(),
        "_extra_instructions": "One extra note for this lesson. Leave empty when you have none.",
        "extra_instructions": str(payload.get("extra_instructions", "")).strip(),
        "_provider": "auto uses the models. offline builds without a model. llm stays on the models.",
        "provider": _choice(str(payload.get("provider", "auto")).lower(), PROVIDERS, "auto"),
    }


def _source_file(text: str) -> str:
    lines = [
        "# Your own wording for this lesson.",
        "# Lines above the wording that start with # are notes and are ignored.",
        "",
    ]
    if text.strip():
        lines.append(text.strip())
        lines.append("")
    return "\n".join(lines)


def _read_source(path: Path) -> str:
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


def _topic_lines(value: object) -> list[str]:
    if isinstance(value, list):
        return [" ".join(str(item).split()) for item in value if " ".join(str(item).split())]
    text = " ".join(str(value).split())
    return [text] if text else []


def _string_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [" ".join(str(item).split()).lower() for item in value if " ".join(str(item).split())]
    text = " ".join(str(value or "").split()).lower()
    if not text:
        return []
    if "," in text:
        return [part.strip() for part in text.split(",") if part.strip()]
    return [text]


def _as_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [" ".join(str(item).split()) for item in value]
    text = str(value or "").strip()
    return [text] if text else []


def _choice(value: object, allowed: tuple, default: str) -> str:
    text = str(value or "").strip()
    folded = text.lower()
    for item in allowed:
        if item.lower() == folded:
            return item
    return default


def _int(value: object, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _yes(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}
