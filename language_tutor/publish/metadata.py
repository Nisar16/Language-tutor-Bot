"""Upload text for the finished vertical lesson.

The picture is 9:16, so the same file is a YouTube Short, a Reel, and a TikTok.
The title is the search a beginner would type. The description repeats only
what the lesson actually teaches. A model may sharpen the wording. If no model
answers, the lesson itself still produces a complete pack.
"""

from __future__ import annotations

import json
import os
import re

from language_tutor.dialogue.model_router import collect_routes, extract_message, race_posts
from language_tutor.progress import report
from language_tutor.schema import Lesson

_NAMES = {
    "en": "English",
    "it": "Italian",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
}

_KEYS = (
    "youtube_title",
    "youtube_description",
    "tags",
    "youtube_hashtags",
    "thumbnail_text",
    "pinned_comment",
    "playlist",
    "audience",
    "shorts_caption",
    "reel_tiktok_caption",
    "social_hashtags",
    "why_this_reaches",
)


def local_metadata(lesson: Lesson, header: str, seconds: float) -> dict:
    """The upload pack from the lesson, before a model rewrites a line."""
    language = _NAMES.get(lesson.target_language, lesson.target_language)
    learner = _NAMES.get(lesson.learner_language, lesson.learner_language)
    words = _topic_words(lesson.topic)
    shown = _shown_pair(lesson.topic, words)
    title = _fit(f"{shown} — {language} for {lesson.level}", 70)
    tags = _tags(words, language, lesson.level)
    youtube_tags = _hashtags(words, language, lesson.level)[:3]
    social_tags = _hashtags(words, language, lesson.level)[:8]
    examples = _examples(lesson)
    series = header.strip() or f"Learn {language} {lesson.level}"
    wide = lesson.aspect_ratio == "16:9"
    length = _length_line(seconds, wide)
    piece = "lesson" if wide else "short"
    description = "\n".join(
        [
            f"{shown} is the mix-up this {piece} clears up for {lesson.level} learners.",
            f"For {learner} speakers. The {language} is spoken. The {learner} stays on screen.",
            "",
            "In this video:",
            *examples,
            "",
            length,
            f"Series: {series}",
            "",
            " ".join(youtube_tags),
        ]
    )
    shape = (
        "The file is 16:9. Upload it as a regular YouTube video. "
        if wide
        else "The file is vertical. Upload it as a YouTube Short, then use the same file for Reels and TikTok. "
    )
    audience = (
        f"Aim this at {learner} speakers at {lesson.level} who are stuck on these exact words. "
        "Leave out native speakers, advanced learners, and children. "
        + shape
        + f"Keep '{series}' in the title so the next lesson is offered to the same person."
    )
    thumbnail = _fit(shown.upper(), 28)
    pinned = f"Which one would you use? Comment the {language}."
    short_caption = _fit(f"{shown}. {lesson.level} {language}, for {learner} speakers.", 140)
    return {
        "youtube_title": title,
        "youtube_description": description.strip(),
        "tags": tags,
        "youtube_hashtags": youtube_tags,
        "thumbnail_text": thumbnail,
        "pinned_comment": pinned,
        "playlist": series,
        "audience": audience,
        "shorts_caption": short_caption,
        "reel_tiktok_caption": f"{short_caption}\n\n{' '.join(social_tags)}",
        "social_hashtags": social_tags,
        "made_for_kids": False,
        "category": "Education",
        "why_this_reaches": (
            "Beginners search the exact words and save a short that shows the difference once. "
            "The title is that search, and the series name brings the same person back."
        ),
        "source": "lesson",
    }


def adopt_reply(local: dict, reply: dict, topic: str) -> dict:
    """Keep a model line only when it still names this lesson and stays short enough."""
    pack = dict(local)
    tokens = _topic_words(topic)
    title = str(reply.get("youtube_title", "")).strip()
    if title and _names_topic(title, tokens) and len(title) <= 100:
        pack["youtube_title"] = _fit(title, 70)
    description = str(reply.get("youtube_description", "")).strip()
    if description and _names_topic(description, tokens) and len(description) <= 4500:
        pack["youtube_description"] = description
    tags = _string_list(reply.get("tags"), 15, 40)
    if len(tags) >= 5:
        pack["tags"] = tags
    youtube_tags = [_hash(item) for item in _string_list(reply.get("youtube_hashtags"), 3, 40)]
    youtube_tags = [item for item in youtube_tags if item][:3]
    if len(youtube_tags) == 3:
        pack["youtube_hashtags"] = youtube_tags
    social = [_hash(item) for item in _string_list(reply.get("social_hashtags"), 8, 40)]
    social = [item for item in social if item][:8]
    if len(social) >= 3:
        pack["social_hashtags"] = social
    for key, limit in (
        ("thumbnail_text", 40),
        ("pinned_comment", 180),
        ("playlist", 80),
        ("audience", 500),
        ("shorts_caption", 160),
        ("reel_tiktok_caption", 400),
        ("why_this_reaches", 280),
    ):
        text = str(reply.get(key, "")).strip()
        if text and (key in {"audience", "why_this_reaches", "playlist"} or _names_topic(text, tokens)):
            pack[key] = _fit(text, limit)
    pack["made_for_kids"] = False
    pack["category"] = "Education"
    pack["source"] = "model"
    return pack


def metadata_text(pack: dict) -> str:
    tags = ", ".join(pack["tags"])
    lines = [
        "YOUTUBE TITLE",
        pack["youtube_title"],
        "",
        "YOUTUBE DESCRIPTION",
        pack["youtube_description"],
        "",
        "TAGS",
        tags,
        "",
        "HASHTAGS ABOVE THE TITLE",
        " ".join(pack["youtube_hashtags"]),
        "",
        "THUMBNAIL TEXT",
        pack["thumbnail_text"],
        "",
        "PINNED COMMENT",
        pack["pinned_comment"],
        "",
        "PLAYLIST",
        pack["playlist"],
        "",
        "SHORTS CAPTION",
        pack["shorts_caption"],
        "",
        "REELS AND TIKTOK",
        pack["reel_tiktok_caption"],
        "",
        "WHO THIS IS FOR",
        pack["audience"],
        "",
        "WHY THIS REACHES",
        pack["why_this_reaches"],
        "",
        "CATEGORY",
        pack["category"],
        "Made for kids: no",
    ]
    return "\n".join(lines) + "\n"


def build_upload_pack(lesson: Lesson, header: str, seconds: float, ask=None) -> dict:
    local = local_metadata(lesson, header, seconds)
    if ask is False:
        return local
    reply = ask(local, lesson) if ask is not None else _ask_models(local, lesson)
    if not reply:
        return local
    return adopt_reply(local, reply, lesson.topic)


def _ask_models(local: dict, lesson: Lesson) -> dict | None:
    routes = collect_routes(dict(os.environ))
    if not routes:
        report("No model is configured, so the upload text comes from the lesson.")
        return None
    brief = {
        "topic": lesson.topic,
        "level": lesson.level,
        "mode": lesson.mode,
        "grammar_focus": lesson.grammar_focus,
        "lines": [{"target": line.target, "learner": line.learner} for line in lesson.lines[:8]],
        "draft": {key: local[key] for key in _KEYS},
    }
    messages = [
        {
            "role": "system",
            "content": (
                "You write upload text for one language-learning video. " if lesson.aspect_ratio == "16:9" else "You write upload text for one language-learning short. "
                "Return one JSON object and nothing else. "
                "Keep the lesson's words. Do not invent a different grammar point. "
                "The title is what a beginner would type into search. "
                "No false promises and no shouting."
            ),
        },
        {
            "role": "user",
            "content": (
                "Sharpen this draft. Same JSON keys. "
                "youtube_title under 70 characters. "
                "youtube_description starts with the mix-up, then who it is for. "
                "youtube_hashtags has exactly 3 items. "
                "tags has 8 to 12 items. "
                "audience names who should see it and who should not. "
                f"{json.dumps(brief, ensure_ascii=False)}"
            ),
        },
    ]
    found: dict[str, dict] = {}

    def accept(route, status: int, body: str) -> tuple[bool, str]:
        if status != 200:
            return False, body
        try:
            data = _extract_json(extract_message(body))
        except (ValueError, json.JSONDecodeError) as exc:
            return False, str(exc)
        if not str(data.get("youtube_title", "")).strip():
            return False, "The upload text had no title."
        found["reply"] = data
        return True, "ok"

    report("Asking a model for the upload text.")
    _route, _notes = race_posts(routes, messages, 0.4, accept, timeout=90, attempts=1)
    return found.get("reply")


def _examples(lesson: Lesson) -> list[str]:
    rows: list[str] = []
    for line in lesson.lines[:4]:
        target = line.target.replace("||", " / ")
        learner = line.learner.replace("||", " / ")
        target = " ".join(target.split())
        learner = " ".join(learner.split())
        if target and learner:
            rows.append(f"- {target} — {learner}")
        elif target:
            rows.append(f"- {target}")
    return rows or ["- The lesson on screen."]


def _topic_words(topic: str) -> list[str]:
    parts = re.split(r"\s+\|\|\s+|\s+vs\s+|\s+versus\s+|[,;/|]+", topic, flags=re.IGNORECASE)
    words: list[str] = []
    for part in parts:
        cleaned = " ".join(part.split())
        if cleaned:
            words.append(cleaned)
    return words[:6]


def _shown_pair(topic: str, words: list[str]) -> str:
    contrast = re.search(r"\bvs\b|\bversus\b|\|\|", topic, flags=re.IGNORECASE)
    if contrast and len(words) >= 2:
        return f"{words[0]} vs {words[1]}"
    if words:
        return ", ".join(words[:3])
    return "This lesson"


def _names_topic(text: str, words: list[str]) -> bool:
    folded = text.casefold()
    if not words:
        return True
    return any(word.casefold() in folded for word in words if len(word) >= 3)


def _tags(words: list[str], language: str, level: str) -> list[str]:
    language_key = language.casefold()
    tags = [
        f"learn {language_key}",
        f"{language_key} for beginners",
        f"{language_key} {level}",
        f"{language_key} short",
    ]
    for word in words[:4]:
        tags.append(word.casefold())
    seen: set[str] = set()
    unique: list[str] = []
    for tag in tags:
        if tag and tag not in seen:
            seen.add(tag)
            unique.append(tag)
    return unique[:12]


def _hashtags(words: list[str], language: str, level: str) -> list[str]:
    tags = [
        _hash(f"Learn{language}"),
        _hash(f"{language}{level}"),
        _hash(f"{language}ForBeginners"),
        _hash(f"{language}Short"),
    ]
    if len(words) >= 2:
        tags.insert(0, _hash(f"{words[0]}Vs{words[1]}"))
    elif words:
        tags.insert(0, _hash(words[0]))
    seen: set[str] = set()
    unique: list[str] = []
    for tag in tags:
        if tag and tag not in seen:
            seen.add(tag)
            unique.append(tag)
    return unique


def _hash(value: str) -> str:
    letters = re.sub(r"[^0-9A-Za-zÀ-ÿ]", "", value)
    if not letters:
        return ""
    return "#" + letters[:28]


def _string_list(value: object, limit: int, item_limit: int) -> list[str]:
    if isinstance(value, str):
        value = re.split(r"[,#\n]", value)
    if not isinstance(value, list):
        return []
    items: list[str] = []
    for item in value:
        text = " ".join(str(item).replace("#", "").split())
        if text:
            items.append(text[:item_limit])
        if len(items) >= limit:
            break
    return items


def _fit(text: str, limit: int) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    trimmed = cleaned[: limit - 1].rsplit(" ", 1)[0]
    return trimmed or cleaned[:limit]


def _length_line(seconds: float, wide: bool = False) -> str:
    if wide:
        if seconds <= 0:
            return "Widescreen 16:9 lesson."
        if seconds < 60:
            return f"About {int(round(seconds))} seconds. Upload it as a regular YouTube video."
        return f"About {int(round(seconds / 60))} minutes. Upload it as a regular YouTube video."
    if seconds <= 0:
        return "Vertical 9:16 lesson."
    if seconds <= 180:
        return f"About {int(round(seconds))} seconds. Upload it as a Short."
    return f"About {int(round(seconds / 60))} minutes. Put it in the series playlist."


def _extract_json(content: str) -> dict:
    text = content.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The model did not return JSON.")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("The model did not return a JSON object.")
    return data
