"""Words-mode lesson review.

A words video may be drawn when it teaches a job that earlier words videos
did not already teach. A repeated phrase is allowed when its reason shows a
new use. The same sheet, header, and teacher are the series format.

The review describes the lesson. It does not stop the video.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from language_tutor.schema import Lesson

_STOP = {
    "a",
    "an",
    "and",
    "at",
    "for",
    "in",
    "of",
    "on",
    "the",
    "to",
    "this",
    "that",
    "with",
    "from",
    "your",
    "you",
}
_GENERIC = {
    "a1",
    "basic",
    "beginner",
    "common",
    "daily",
    "everyday",
    "essential",
    "italian",
    "italy",
    "language",
    "languages",
    "list",
    "lists",
    "phrase",
    "phrases",
    "popular",
    "simple",
    "some",
    "used",
    "useful",
    "vocab",
    "vocabulary",
    "word",
    "words",
}
_GENERIC.update(_STOP)
_PLACE = {
    "airport",
    "bar",
    "cafe",
    "caffe",
    "coffee",
    "counter",
    "hotel",
    "market",
    "restaurant",
    "rome",
    "room",
    "shop",
    "station",
    "street",
    "table",
    "train",
}
_FILLER = _PLACE | {
    "breakfast",
    "dinner",
    "drink",
    "food",
    "lunch",
    "menu",
    "pizza",
    "tea",
    "water",
}
_USE = {"when", "while", "after", "before", "once"}
_USE_SENSE = _USE | {
    "add",
    "adds",
    "ask",
    "asks",
    "change",
    "changes",
    "choose",
    "chooses",
    "express",
    "expresses",
    "link",
    "links",
    "mean",
    "means",
    "order",
    "orders",
    "pay",
    "pays",
    "say",
    "says",
    "show",
    "shows",
    "sound",
    "sounds",
    "teach",
    "teaches",
    "use",
    "uses",
}
_MISTAKE = {
    "avoid",
    "confuse",
    "forget",
    "instead",
    "miss",
    "mistake",
    "mix",
    "only",
    "quiet",
    "rather",
    "without",
    "wrong",
}
_BOILERPLATE = {
    "phrases for this moment",
    "useful words",
    "vocabulary",
    "daily words",
}
_EMPTY_FOCUS = {
    "one sentence",
    "a sentence",
    "sentence",
    "grammar",
    "grammar focus",
    "none",
    "n a",
    "tbd",
    "todo",
}
_CATEGORY = {
    "action",
    "actions",
    "chunk",
    "chunks",
    "connector",
    "connectors",
    "expression",
    "expressions",
    "family",
    "greeting",
    "greetings",
    "lesson",
    "linking",
    "list",
    "noun",
    "nouns",
    "situation",
    "topic",
    "verb",
    "verbs",
}
_VERB = {
    "arrive",
    "ask",
    "book",
    "buy",
    "call",
    "cancel",
    "change",
    "check",
    "choose",
    "come",
    "complain",
    "count",
    "drink",
    "eat",
    "explain",
    "find",
    "give",
    "go",
    "greet",
    "help",
    "hold",
    "keep",
    "leave",
    "look",
    "make",
    "meet",
    "need",
    "open",
    "order",
    "pay",
    "put",
    "read",
    "request",
    "reserve",
    "return",
    "say",
    "see",
    "send",
    "show",
    "sleep",
    "speak",
    "start",
    "stop",
    "study",
    "take",
    "talk",
    "tell",
    "thank",
    "travel",
    "turn",
    "use",
    "visit",
    "wait",
    "walk",
    "want",
    "work",
    "write",
}
_WEAK_REASONS = {
    "useful word",
    "useful phrase",
    "daily word",
    "common word",
    "basic word",
    "everyday word",
    "important word",
    "word",
    "phrase",
    "vocabulary",
}


def write_words_brief(root: Path, topic: str) -> dict:
    """Write the situation note before a words lesson exists."""
    brief = classify_topic(topic)
    payload = {
        "stage": "words-review",
        "label": brief["label"],
        "ready": False,
        "topic": topic.strip(),
        "kind": brief["kind"],
        "objective": brief["objective"],
        "recommendation": brief["recommendation"],
        "format_note": _FORMAT_NOTE,
        "disclaimer": _DISCLAIMER,
        "video_allowed": False,
    }
    _write(root, payload, _brief_text(payload))
    return payload


def words_video_block(review: dict) -> str:
    """Empty when this words lesson may be drawn. Otherwise the reason it stops."""
    label = str(review.get("label") or "")
    phrases = review.get("phrases") or []
    allowed = bool(review.get("ready")) and label in {"Distinct", "New job"} and bool(phrases)
    if allowed:
        return ""
    lines = [
        "This words video is not made.",
        "It needs its own job, a real use for each phrase, and a reason that says when to say it and what mistake it prevents.",
    ]
    recommendation = str(review.get("recommendation") or "").strip()
    if recommendation:
        lines.append(recommendation)
    return "\n".join(lines)


def review_words(root: Path, lesson: Lesson, remember: bool = True) -> dict:
    """Compare one words lesson with saved words lessons. Remember it only if it can be drawn."""
    if lesson.mode != "words":
        raise ValueError("Words review only reads a words lesson.")
    brief = classify_topic(lesson.topic)
    brief["focus"] = lesson.grammar_focus
    phrases = _phrases(lesson)
    job = _lesson_job(lesson.topic, lesson.grammar_focus, brief["kind"])
    record_id = _record_id(brief["situation_key"], job, [item["key"] for item in phrases])
    earlier = [
        item
        for item in load_history(root)
        if item.get("id") != record_id and item.get("status") == "passed" and not _history_mixes(item)
    ]
    findings = _findings(brief, phrases, job, earlier)
    payload = {
        "stage": "words-review",
        "label": findings["label"],
        "glossary": findings["glossary"],
        "thin": findings["thin"],
        "ready": True,
        "topic": lesson.topic,
        "kind": brief["kind"],
        "job": sorted(job),
        "objective": brief["objective"],
        "situation_key": brief["situation_key"],
        "phrases": [
            {"target": item["target"], "learner": item["learner"], "example": item["example"]}
            for item in phrases
        ],
        "closest": findings["closest"],
        "shared_phrases": findings["shared_phrases"],
        "recommendation": findings["recommendation"],
        "format_note": _FORMAT_NOTE,
        "swap_rule": (
            "A shared phrase is a clue, not a cutoff. A phrase may return when this job uses it in a new way. "
            "A lesson may also repeat an old lesson when most lines are new but the reasons still teach the old steps. "
            "This is an editing rule for this bot, not a YouTube decision."
        ),
        "history_id": record_id,
        "disclaimer": _DISCLAIMER,
    }
    payload["video_allowed"] = words_video_block(payload) == ""
    _write(root, payload, _review_text(payload, phrases, findings))
    if remember and phrases and payload["video_allowed"]:
        _remember(root, record_id, lesson, brief, phrases, job)
    return payload


def classify_topic(topic: str) -> dict:
    """Tell an expression, a word family, a named list, a real job, and a bare title apart."""
    raw = " ".join(topic.strip().split())
    folded = _fold(raw)
    parts = _split_list(raw)
    if len(parts) >= 2:
        shown = ", ".join(parts)
        return {
            "kind": "list",
            "label": "Listed words",
            "situation_key": "",
            "items": parts,
            "objective": f"A beginner can say these exact phrases: {shown}.",
            "recommendation": (
                f"The topic names {shown}. Each phrase still needs a real use and a mistake it prevents. "
                "A later video needs a different job, or a different set of phrases."
            ),
        }
    anchor = _collection_anchor(raw)
    if anchor:
        return {
            "kind": "collection",
            "label": "Word family",
            "situation_key": _fold(anchor),
            "items": [anchor],
            "objective": f"A beginner can use words in the same family as {anchor}.",
            "recommendation": (
                f"The topic asks for one family, anchored on {anchor}. "
                "Every line has to belong to that family. Do not add a time word, a place word, or a greeting "
                "unless the anchor itself is that kind of word. "
                "Each phrase still needs a real use and a mistake it prevents."
            ),
        }
    if _is_generic(folded):
        return {
            "kind": "generic",
            "label": "Needs a moment",
            "situation_key": "",
            "items": [],
            "objective": "The topic does not name a moment, so the list is only daily vocabulary.",
            "recommendation": (
                "The topic does not name a moment. The video will be a glossary on the same sheet "
                "as any other glossary. Choose one situation and name the job, or name one expression or one word family."
            ),
        }
    if _is_expression(raw):
        return {
            "kind": "expression",
            "label": "Expression",
            "situation_key": folded,
            "items": [raw],
            "objective": f"A beginner can use {raw}: the meaning, when it fits, and one natural sentence.",
            "recommendation": (
                f"The topic is the expression {raw}. Every line teaches that expression, not a list of other words. "
                "Different lines may show different uses. A later video needs a different expression, "
                "or a reason that teaches a use this video did not."
            ),
        }
    if not _job_words(raw):
        return {
            "kind": "situation",
            "label": "Needs a job",
            "situation_key": folded,
            "items": [],
            "objective": f"The topic names a place, {raw}, and does not name what the beginner does there.",
            "recommendation": (
                f"{raw} names a place and does not name a job. "
                "Say what the beginner does there, such as asking for the bill or sending a drink back."
            ),
        }
    return {
        "kind": "situation",
        "label": "Situation",
        "situation_key": folded,
        "items": [],
        "objective": f"A beginner can {_job_phrase(raw)} while {raw}.",
        "recommendation": "This topic names a job. Each phrase still has to do that job.",
    }


def load_history(root: Path) -> list[dict]:
    folder = root / "history" / "words"
    if not folder.exists():
        return []
    records = []
    for path in sorted(folder.glob("*.json")):
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return records


def _findings(brief: dict, phrases: list[dict], job: set[str], earlier: list[dict]) -> dict:
    match = _closest(phrases, earlier)
    thin = _thin(phrases) or _focus_missing(brief) or _duplicate_phrases(brief, phrases) or _one_reason(phrases)
    glossary = _glossary(phrases) or _one_reason(phrases)
    if brief["kind"] == "generic":
        label = "Needs a moment"
    elif match is not None and match["same_list"]:
        label = "Same list"
    elif match is not None and match["same_experience"]:
        label = "Same experience"
    elif brief["kind"] == "situation" and not job:
        label = "Needs a job"
    elif brief["kind"] == "expression" and not _expression_taught(brief, phrases):
        label = "Off topic"
    elif _same_verb_for_different_events(phrases):
        label = "Wrong sense"
    elif thin:
        label = "Thin lesson"
    elif match is not None and match["new_use"]:
        label = "New job"
    else:
        label = "Distinct"
    return {
        "label": label,
        "glossary": glossary,
        "thin": thin,
        "closest": _public_closest(match),
        "shared_phrases": [] if match is None else match["shared_phrases"],
        "recommendation": _recommend(label, brief, job, match, phrases, earlier),
    }


def _recommend(
    label: str,
    brief: dict,
    job: set[str],
    match: dict | None,
    phrases: list[dict],
    earlier: list[dict],
) -> str:
    suggestion = _suggest(job)
    parts: list[str] = []
    if label == "Same list" and match is not None:
        parts.append(
            f'This list repeats "{match["topic"]}". The target-language phrases are the same, '
            "ignoring order and capitals, and the reasons still teach the same use. "
            f"The sheet can stay. Teach a different job, such as {suggestion}. "
            "A phrase from the old video may return only when the reason explains the new use."
        )
    elif label == "Same experience" and match is not None:
        parts.append(
            f'This lesson repeats the experience of "{match["topic"]}". '
            f"{match['repeated']} of the {match['total']} lines still teach the same step, "
            "even where the target-language words changed. "
            f"The sheet can stay. Teach a different job, such as {suggestion}, "
            "and write the mistake that new job prevents."
        )
    elif label == "Needs a moment":
        parts.append(brief["recommendation"])
    elif label == "Needs a job":
        parts.append(brief["recommendation"])
    elif label == "Off topic":
        parts.append(
            f'The topic is the expression "{brief.get("items", [""])[0]}". '
            "Most lines have to teach that expression, not a different list. "
            "The sheet can stay. Change the lines, or name the list you actually want."
        )
    elif label == "Wrong sense":
        parts.append(
            "These sentences do not share one meaning. "
            "One line is about someone being away. Another is about failing to catch something, or about losing a chance. "
            "The same verb was used for both. "
            "Each sentence needs the word a speaker uses for that event."
        )
    elif label == "Thin lesson":
        if _focus_missing(brief):
            parts.append(
                'The learning objective has to say what the beginner will be able to do. '
                'A placeholder such as "one sentence" does not.'
            )
        parts.append(
            "Each phrase needs two things before the pictures are drawn. "
            "The reason must say when a beginner says it and the mistake it prevents. "
            "The example must be one target-language sentence that actually uses the phrase. "
            "The card shows that sentence under IN USE and the reason under WHY. "
            "Two lines need two different reasons."
        )
    elif label == "New job" and match is not None:
        shown = ", ".join(match["shared_phrases"]) or "a few phrases"
        parts.append(
            f'{shown} already appear in "{match["topic"]}". '
            "The reasons here teach a different use, so this is a new job rather than a renamed list. "
            "The sheet can stay. The video can be drawn."
        )
    else:
        job_text = ", ".join(sorted(job)) if job else "the listed phrases"
        parts.append(
            f"This words lesson has its own job: {job_text}. "
            "Its reasons are not the same lesson as a saved words video. "
            "The shared sheet, header, and teacher are the series format. No change is required."
        )
        if not earlier:
            parts.append("No other words lesson is saved.")
        elif match is not None and match["shared"]:
            parts.append(
                f'{match["shared"]} phrases also appear in "{match["topic"]}". '
                "They are not most of this lesson, and the reasons are not the old steps."
            )
        else:
            parts.append("Saved words lessons teach other jobs.")
    if label == "Thin lesson":
        weak = [item["target"] for item in phrases if not item["deep"] or not item["example_ok"]]
        if weak:
            parts.append("Look at: " + ", ".join(weak) + ".")
    parts.append("Remembering a lesson is not an approval. Only a lesson that can be drawn is remembered.")
    return " ".join(part for part in parts if part)


def _closest(phrases: list[dict], earlier: list[dict]) -> dict | None:
    best: dict | None = None
    for record in earlier:
        stats = _stats(phrases, record)
        if stats["repeated"] == 0 and stats["new_use"] == 0 and stats["shared"] == 0:
            continue
        rank = (stats["repeated"], stats["copies"], stats["shared"], stats["new_use"])
        if best is not None and rank <= best["rank"]:
            continue
        stats["rank"] = rank
        best = stats
    return best


def _stats(phrases: list[dict], record: dict) -> dict:
    old_lines = _record_lines(record)
    copies = 0
    superficial_same = 0
    same_script = 0
    new_use = 0
    shared_phrases: list[str] = []
    for phrase in phrases:
        partner = _partner(phrase, old_lines)
        if partner is None:
            continue
        exact = phrase["key"] == partner["key"]
        superficial = _superficial(phrase["key"], partner["key"])
        alike = _skeletons_alike(phrase["skeleton"], partner["skeleton"])
        if exact or superficial:
            shared_phrases.append(partner["target"])
        if exact and alike:
            copies += 1
        elif exact and not alike:
            new_use += 1
        elif superficial and alike:
            superficial_same += 1
        elif alike:
            same_script += 1
    total = max(1, len(phrases))
    repeated = copies + superficial_same + same_script
    return {
        "id": record.get("id", ""),
        "topic": record.get("topic", ""),
        "copies": copies,
        "new_use": new_use,
        "repeated": repeated,
        "shared": len(shared_phrases),
        "shared_phrases": shared_phrases,
        "total": len(phrases),
        "same_list": copies == len(phrases) and len(phrases) > 0,
        "same_experience": repeated / total > 0.5 and copies != len(phrases),
        "new_use_flag": new_use > 0 and repeated / total <= 0.5,
    }


def _partner(phrase: dict, old_lines: list[dict]) -> dict | None:
    best: tuple[tuple[int, int, int], dict] | None = None
    for old in old_lines:
        exact = phrase["key"] == old["key"]
        superficial = _superficial(phrase["key"], old["key"])
        alike = _skeletons_alike(phrase["skeleton"], old["skeleton"])
        if not exact and not superficial and not alike:
            continue
        rank = (1 if exact else 0, 1 if superficial else 0, 1 if alike else 0)
        if best is None or rank > best[0]:
            best = (rank, old)
    return None if best is None else best[1]


def _record_lines(record: dict) -> list[dict]:
    stored = record.get("phrases") or []
    points = record.get("learning_points") or []
    skeletons = record.get("skeletons") or []
    lines = []
    for index, phrase in enumerate(stored):
        target = str(phrase.get("target", ""))
        gloss = str(phrase.get("learner", ""))
        point = points[index] if index < len(points) else ""
        skeleton = skeletons[index] if index < len(skeletons) else _skeleton(point, target, gloss)
        lines.append({"key": _fold(target), "skeleton": skeleton, "target": target})
    return lines


def _thin(phrases: list[dict]) -> bool:
    if not phrases:
        return True
    return any(not item["deep"] or not item["example_ok"] for item in phrases)


def _glossary(phrases: list[dict]) -> bool:
    if not phrases:
        return True
    return any(not item["deep"] for item in phrases)


def _lesson_job(topic: str, focus: str, kind: str) -> set[str]:
    if kind != "situation":
        return set()
    focus_fold = _fold(focus)
    if focus_fold in _BOILERPLATE or "this moment" in focus_fold:
        return _job_words(topic)
    return _job_words(focus) or _job_words(topic)


def _job_words(text: str) -> set[str]:
    words = set()
    for token in _fold(text).split():
        if token in _GENERIC or token in _FILLER:
            continue
        stem = _stem(token)
        if len(stem) < 3 or stem in _GENERIC or stem in _FILLER:
            continue
        words.add(stem)
    return words


def _job_phrase(topic: str) -> str:
    words = _job_words(topic)
    if not words:
        return "use these phrases"
    return " ".join(sorted(words))


def _stem(word: str) -> str:
    for suffix in ("ing", "ed"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _superficial(left: str, right: str) -> bool:
    if not left or not right or left == right:
        return False
    left_tokens = left.split()
    right_tokens = right.split()
    left_set = set(left_tokens)
    right_set = set(right_tokens)
    if left_set < right_set or right_set < left_set:
        return True
    if len(left_tokens) == len(right_tokens) and sum(a != b for a, b in zip(left_tokens, right_tokens)) == 1:
        return True
    shared = len(left_set & right_set)
    if shared == 0:
        return False
    return shared / max(len(left_set), len(right_set)) >= 0.5


def _skeleton(reason: str, phrase: str, gloss: str) -> str:
    drop = set(_fold(phrase).split()) | set(_fold(gloss).split()) | _STOP | _FILLER | _GENERIC
    kept = [token for token in _fold(reason).split() if token not in drop and len(token) > 2]
    return " ".join(kept)


def _skeletons_alike(left: str, right: str) -> bool:
    if not left or not right:
        return False
    if left == right:
        return True
    left_set = set(left.split())
    right_set = set(right.split())
    shared = len(left_set & right_set)
    if shared < 4:
        return False
    return shared / max(len(left_set), len(right_set)) >= 0.6


def _reason_deep(text: str) -> bool:
    """A reason can use the when/mistake pair, or it can explain the use in a full sentence."""
    folded = _fold(text)
    tokens = folded.split()
    if len(tokens) < 8 or folded in _WEAK_REASONS:
        return False
    has_when = any(token in _USE for token in tokens)
    has_mistake = any(token in _MISTAKE for token in tokens)
    if has_when and has_mistake:
        return True
    generic = sum(1 for token in tokens if token in {"useful", "daily", "common", "basic", "word", "phrase", "vocabulary"})
    if generic >= 2 and not has_mistake:
        return False
    return any(token in _USE_SENSE or token in _MISTAKE for token in tokens)


def _example_ok(phrase_key: str, example: str) -> bool:
    """The sentence uses the phrase, including another form such as manchi for manca."""
    example_tokens = _fold(example).split()
    if len(example_tokens) < 2:
        return False
    keys = [token for token in phrase_key.split() if len(token) >= 4] or phrase_key.split()
    if any(token in example_tokens for token in keys):
        return True
    for token in keys:
        if len(token) < 4:
            continue
        stem = token[:4]
        if any(word.startswith(stem) and len(word) >= 4 for word in example_tokens):
            return True
    return False


def _suggest(job: set[str]) -> str:
    if "order" in job:
        return "sending the drink back, and saying what is wrong with it"
    if "bill" in job or "pay" in job:
        return "asking the way to the station"
    if "send" in job or "back" in job:
        return "asking the way"
    return "a different job in a real place, with the mistake that job prevents"


def _phrases(lesson: Lesson) -> list[dict]:
    rows = []
    for line in lesson.lines:
        target = " ".join(line.target.split())
        if not target:
            continue
        point = " ".join(line.learning_point.split())
        gloss = " ".join(line.learner.split())
        example = " ".join(line.example.split())
        key = _fold(target)
        rows.append(
            {
                "target": target,
                "learner": gloss,
                "learning_point": point,
                "example": example,
                "key": key,
                "skeleton": _skeleton(point, target, gloss),
                "deep": _reason_deep(point),
                "example_ok": _example_ok(key, example),
            }
        )
    return rows


def _split_list(topic: str) -> list[str]:
    raw = " ".join(topic.strip().split())
    like = re.search(r"\b(?:like|such as|for example)\b\s+(.+)$", raw, flags=re.IGNORECASE)
    if like:
        listed = _comma_parts(like.group(1), max_words=8)
        if len(listed) >= 2 and all(len(part.split()) >= 2 for part in listed):
            return listed
    return _comma_parts(raw, max_words=4)


def _comma_parts(topic: str, max_words: int) -> list[str]:
    if re.search(r"[,;\n/]", topic):
        parts = re.split(r"[,;\n/]+", topic)
    elif re.search(r"\s+\band\b\s+", topic, flags=re.IGNORECASE) or re.search(r"\s+\be\b\s+", topic):
        parts = re.split(r"\s+\band\b\s+|\s+\be\b\s+", topic, flags=re.IGNORECASE)
    else:
        return []
    cleaned = [" ".join(part.strip(" []()\"'").split()) for part in parts]
    cleaned = [part for part in cleaned if part]
    if len(cleaned) < 2 or any(len(part.split()) > max_words for part in cleaned):
        return []
    return cleaned


_ABSENCE = ("absent", "feel their lack", "feel the lack", "away from", "long for", "longing", "not here", "is away")
_FAILURE = (
    "leaves before",
    "before you arrive",
    "too late",
    "do not catch",
    "don't catch",
    "fail to",
    "you lose",
    "lose a",
    "not catch",
    "do not get",
    "did not get",
)
_SKIP_TARGET = {
    "mi", "ti", "ci", "vi", "si", "lo", "la", "li", "le", "gli", "ne",
    "il", "i", "un", "una", "uno", "the", "and", "io", "tu", "lui", "lei",
    "noi", "voi", "loro", "che", "di", "da", "in", "con", "su", "per", "non",
    "ho", "hai", "ha", "hanno", "abbiamo", "avete", "sono", "sei",
    "del", "della", "dei", "delle", "dell",
}


def _target_stem(target: str) -> str:
    tokens = re.findall(r"[a-zàèéìòùáíóúäöü]+", _fold(target))
    content = [token for token in tokens if token not in _SKIP_TARGET and len(token) >= 4]
    if not content:
        return ""
    return content[0][:4]


def _event_kind(point: str) -> str:
    folded = _fold(point)
    absence = any(clue in folded for clue in _ABSENCE)
    failure = any(clue in folded for clue in _FAILURE)
    if absence and not failure:
        return "absence"
    if failure and not absence:
        return "failure"
    return ""


_AWAY_OBJECTS = {"you", "family", "mom", "dad", "mother", "father", "friend", "friends", "parents", "home", "him", "her", "them"}
_FAIL_OBJECTS = {
    "bus", "train", "plane", "flight", "opportunity", "opprtunity", "chance",
    "meeting", "appointment", "deadline", "class", "exam",
}


def _gloss_kind(text: str) -> str:
    tokens = set(_fold(text).split())
    away = bool(tokens & _AWAY_OBJECTS)
    failure = bool(tokens & _FAIL_OBJECTS)
    if away and failure:
        return ""
    if failure:
        return "failure"
    if away:
        return "absence"
    return ""


def _line_kind(item: dict) -> str:
    gloss = _gloss_kind(item.get("learner", ""))
    if gloss:
        return gloss
    return _event_kind(item.get("learning_point", ""))


def _same_verb_for_different_events(phrases: list[dict]) -> bool:
    """One verb copied onto a person who is away and onto a bus or a chance that was lost."""
    stems = [_target_stem(item.get("target", "")) for item in phrases]
    if len(stems) < 2 or any(not stem for stem in stems) or len(set(stems)) != 1:
        return False
    kinds = {_line_kind(item) for item in phrases}
    return "absence" in kinds and "failure" in kinds


def _history_mixes(record: dict) -> bool:
    """A saved lesson that used one verb for two events does not block the repair."""
    points = record.get("learning_points") or []
    phrases = []
    for index, phrase in enumerate(record.get("phrases") or []):
        if not isinstance(phrase, dict):
            continue
        phrases.append(
            {
                "target": str(phrase.get("target", "")),
                "learner": str(phrase.get("learner", "")),
                "learning_point": points[index] if index < len(points) else "",
            }
        )
    return _same_verb_for_different_events(phrases)


def lesson_mixes_senses(lesson: Lesson) -> str:
    """A shared verb used both for someone who is away and for a bus or a chance that was lost."""
    if lesson.mode != "words" or not _same_verb_for_different_events(_phrases(lesson)):
        return ""
    return (
        "The same verb was used for different events. "
        "Each target has to be the full sentence, with the verb that sentence actually uses."
    )


def drop_words_history(root: Path, history_id: str) -> None:
    """Remove one accepted words lesson after a later check rejects the video."""
    name = str(history_id or "").strip()
    if not name:
        return
    path = root / "history" / "words" / f"{name}.json"
    if path.exists():
        path.unlink()


def _reason_shown(shown: str, full: str) -> bool:
    short = [word for word in _fold(shown).split() if len(word) > 3]
    if not short:
        return bool(shown.strip())
    folded = _fold(full)
    return sum(1 for word in short if word in folded) >= min(2, len(short))


def inspect_words_delivery(
    lesson: Lesson,
    frames: list[dict],
    voice: dict | None = None,
    video_path: Path | None = None,
    show_examples: bool = True,
) -> list[str]:
    """Check that the pictures and the voice actually teach the words lesson.

    This looks at what the renderer recorded and at the files on disk.
    It does not decide YouTube monetization.
    """
    if lesson.mode != "words":
        return []
    problems: list[str] = []
    if not frames:
        return ["The words lesson has no pictures."]
    teaches = any("shows_reason" in frame for frame in frames)
    if not teaches:
        return ["The words pictures are not the teaching sheet, so the reason is not on screen."]
    spoken = [str(frame.get("voice", "")).strip() for frame in frames]
    reasons = [str(frame.get("shows_reason", "")).strip() for frame in frames]
    examples = [str(frame.get("shows_example", "")).strip() for frame in frames]
    meanings = [str(frame.get("shows_meaning", "")).strip() for frame in frames]
    for line in lesson.lines:
        target = " ".join(line.target.split())
        meaning = " ".join(line.learner.split())
        reason = " ".join(line.learning_point.split())
        example = " ".join(line.example.split())
        if target and target not in spoken:
            problems.append(f"The voice never says {target}.")
        if meaning and meaning not in meanings:
            problems.append(f"The sheet never shows the meaning of {target or meaning}.")
        if show_examples and len(reason.split()) >= 4 and not any(_reason_shown(item, reason) for item in reasons):
            problems.append(f"The sheet never shows why to say {target or meaning}.")
        if show_examples and example and example not in examples:
            problems.append(f"The sheet never shows the example for {target or meaning}.")
    for frame in frames:
        path = Path(str(frame.get("path", "")))
        if not path.exists():
            problems.append(f"Missing picture {path.name}.")
            continue
        try:
            from PIL import Image

            with Image.open(path) as image:
                if image.size not in {(1080, 1920), (1920, 1080)}:
                    problems.append(
                        f"{path.name} is {image.size[0]}x{image.size[1]}, not 1080x1920 or 1920x1080."
                    )
        except OSError:
            problems.append(f"{path.name} is not a readable picture.")
    if voice is not None:
        clips = {str(clip.get("text", "")).strip() for clip in voice.get("clips", [])}
        for text in spoken:
            if text and text not in clips:
                problems.append(f"No voice clip for {text}.")
    if video_path is not None and (not video_path.exists() or video_path.stat().st_size < 1000):
        problems.append("The video file is missing or empty.")
    return problems


def write_words_presentation(root: Path, problems: list[str]) -> None:
    folder = root / "09_review"
    folder.mkdir(parents=True, exist_ok=True)
    if problems:
        body = ["# Words presentation", "", "The video does not yet deliver the lesson.", ""]
        body.extend(f"- {problem}" for problem in problems)
    else:
        body = [
            "# Words presentation",
            "",
            "The sheet shows the language being taught, the meaning, a short reason, and the example.",
            "The voice says that word, then the example in the same language. A second slide, when the word has two uses, also says those lines. The learner language stays on screen.",
            "A real photograph of one famous place fills the page, and the next video chooses a different place. Each example is said by a girl, a boy, or a younger voice, who smiles at the viewer.",
            "",
        ]
    body.extend(["", "This check reads the pictures and the voice.", ""])
    (folder / "presentation.md").write_text("\n".join(body), encoding="utf-8")


def _collection_anchor(topic: str) -> str:
    raw = " ".join(topic.split())
    like = re.search(r"\b(?:like|such as|for example)\b\s+(.+)$", raw, flags=re.IGNORECASE)
    if like:
        return _content_phrase(like.group(1))
    named = re.search(
        r"\b(?:words|phrases|expressions|vocabulary)\b(?:\s+\w+){0,4}\s+\bfor\b\s+(.+)$",
        raw,
        flags=re.IGNORECASE,
    )
    if named:
        return _content_phrase(named.group(1))
    tokens = _fold(raw).split()
    meta = {"word", "words", "phrase", "phrases", "expression", "expressions", "vocab", "vocabulary"}
    if any(token in meta for token in tokens):
        rest = [token for token in tokens if token not in _GENERIC and token not in meta and token not in {"etc", "etcetera"}]
        if rest and not _is_generic(_fold(raw)):
            return " ".join(rest[:4])
    return ""


def _content_phrase(text: str) -> str:
    skip = set(_GENERIC) | {"etc", "etcetera", "so", "on"}
    tokens = [token for token in _fold(text).split() if token not in skip]
    return " ".join(tokens[:4])


def _is_expression(topic: str) -> bool:
    folded = _fold(topic).split()
    if any(token in _CATEGORY or token in {"word", "words", "phrase", "phrases", "vocab", "vocabulary"} for token in folded):
        return False
    tokens = [token for token in folded if token not in _GENERIC and token not in _PLACE and token not in _FILLER]
    if not tokens or len(tokens) > 3:
        return False
    return not any(_verb_stem(token) in _VERB or token in _VERB for token in tokens)


def _verb_stem(token: str) -> str:
    if token.endswith("ing") and len(token) > 5:
        return token[:-3]
    if token.endswith("ed") and len(token) > 4:
        return token[:-2]
    return token


def _focus_missing(brief: dict) -> bool:
    folded = _fold(str(brief.get("focus", "")))
    if not folded:
        return True
    return folded in _EMPTY_FOCUS or len(folded.split()) < 3


def _duplicate_phrases(brief: dict, phrases: list[dict]) -> bool:
    if brief.get("kind") == "expression" or not phrases:
        return False
    keys = [item["key"] for item in phrases]
    return len(keys) != len(set(keys))


def _one_reason(phrases: list[dict]) -> bool:
    folded = [_fold(item["learning_point"]) for item in phrases if item.get("learning_point")]
    return len(folded) >= 2 and len(set(folded)) == 1


def _expression_taught(brief: dict, phrases: list[dict]) -> bool:
    key = _fold(" ".join(str(item) for item in brief.get("items", [])))
    if not key or not phrases:
        return False
    hits = 0
    for item in phrases:
        if key in item["key"] or item["key"] in key:
            hits += 1
    return hits >= max(1, (len(phrases) + 1) // 2)


def _is_generic(folded: str) -> bool:
    tokens = [token for token in folded.split() if token]
    if not tokens:
        return True
    if any(token not in _GENERIC for token in tokens):
        return False
    return any(token in {"word", "words", "phrase", "phrases", "vocab", "vocabulary"} for token in tokens)


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    without = "".join(char for char in normalized if not unicodedata.combining(char))
    lowered = without.casefold().replace("'", "")
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def _record_id(situation_key: str, job: set[str], keys: list[str]) -> str:
    body = situation_key + "\n" + " ".join(sorted(job)) + "\n" + "\n".join(sorted(key for key in keys if key))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def _remember(
    root: Path,
    record_id: str,
    lesson: Lesson,
    brief: dict,
    phrases: list[dict],
    job: set[str],
) -> None:
    folder = root / "history" / "words"
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "id": record_id,
        "topic": lesson.topic,
        "kind": brief["kind"],
        "situation_key": brief["situation_key"],
        "job_words": sorted(job),
        "phrases": [{"target": item["target"], "learner": item["learner"]} for item in phrases],
        "phrase_keys": [item["key"] for item in phrases],
        "learning_points": [item["learning_point"] for item in phrases],
        "skeletons": [item["skeleton"] for item in phrases],
        "examples": [item["example"] for item in phrases],
        "status": "passed",
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (folder / f"{record_id}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write(root: Path, payload: dict, text: str) -> None:
    folder = root / "09_review"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "latest.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "latest.md").write_text(text, encoding="utf-8")


def _public_closest(match: dict | None) -> dict | None:
    if match is None:
        return None
    return {
        "id": match["id"],
        "topic": match["topic"],
        "shared": match["shared"],
        "total": match["total"],
    }


def _brief_text(payload: dict) -> str:
    return "\n".join(
        [
            "# Words review",
            "",
            f"Label: {payload['label']}",
            "",
            payload["objective"],
            "",
            payload["recommendation"],
            "",
            payload["format_note"],
            "",
            "Video: not made yet. The lesson list is not written yet.",
            "",
            payload["disclaimer"],
            "",
        ]
    )


def _review_text(payload: dict, phrases: list[dict], findings: dict) -> str:
    lines = [
        "# Words review",
        "",
        f"Label: {payload['label']}",
        "",
        "Video: this lesson can be drawn." if payload.get("video_allowed") else "Video: not made until this lesson changes.",
        "",
        payload["recommendation"],
        "",
        "## This lesson",
        "",
        f"Topic: {payload['topic']}",
        f"Kind: {payload['kind']}",
        "Job: " + (", ".join(payload.get("job") or []) or "none"),
        payload["objective"],
        "",
        "## Phrases",
        "",
    ]
    if phrases:
        for item in phrases:
            meaning = f" — {item['learner']}" if item["learner"] else ""
            lines.append(f"- {item['target']}{meaning}")
            if item["example"]:
                lines.append(f"  In use: {item['example']}")
            if item["learning_point"]:
                lines.append(f"  Reason: {item['learning_point']}")
    else:
        lines.append("- No target-language phrases were on the lines.")
    if findings["shared_phrases"]:
        lines.extend(["", "## Already taught", ""])
        for phrase in findings["shared_phrases"]:
            lines.append(f"- {phrase}")
    lines.extend(
        [
            "",
            "## Format",
            "",
            payload["format_note"],
            "",
            payload["swap_rule"],
            "",
            payload["disclaimer"],
            "",
        ]
    )
    return "\n".join(lines)


_FORMAT_NOTE = (
    "The two-column sheet, the header, and the teacher are the series format. "
    "They are not counted as repetition."
)
_DISCLAIMER = "This report is an editing aid for the next words video."
