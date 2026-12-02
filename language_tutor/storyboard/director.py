"""Director pass for a locked shot list.

A model may improve camera, acting, and timing. The teaching points stay put.
If the reply adds, drops, or splits a shot, the rule-based plan is kept.
"""

from __future__ import annotations

import json
import os

from language_tutor.dialogue.model_router import (
    ModelRoute,
    collect_routes,
    extract_message,
    post_json_retry,
    request_parts,
    race_posts,
    walk_routes,
)
from language_tutor.schema import Lesson, Shot, Storyboard

DIRECTOR_SYSTEM = """You are a senior short-form lesson director and cameraman.
You receive a locked vertical 9:16 shot list. Improve only how each shot is filmed.
Return one JSON object and nothing else. No markdown fences.

You may change, on each shot:
- camera: a short vertical framing, such as title, card, medium, close-up, or insert
- description: one or two sentences of acting and camera. Say what the teacher does, when the taught word appears large, and when the example is revealed.
- duration_sec: a number from 2.4 to 12, long enough to read an example when that shot has one

Return only shot_id, camera, description, and duration_sec for each shot. Do not copy the other fields.
The style field chooses the picture. Keep that style.
- whiteboard: left column is the learner language, right column is the target language. Each beat appears when its voice line is spoken. Do not show the whole page at once.
- 2d_cartoon: a flat cartoon of the people in the lesson. Keep the character in frame.
- 3d: the same people as solid 3D characters in the place the lesson names. A clothing lesson is a shop, not a cafe. Keep the character in frame. Do not turn it into a cartoon or a whiteboard.
- comic: vertical comic panels of the same lesson.
- cinematic: a filmed vertical scene.
Do not turn a cartoon, comic, or cinematic shot into a whiteboard. Do not turn a whiteboard into a cartoon. Do not move an example to another shot.
Do not add shots. Do not remove shots. Do not add a recap shot. Do not give an example its own shot.
Do not invent a new place or a second character on a teaching card.
On a teaching card, the word appears large first, the explanation is spoken, and the example stays on that same card.
"""


def direct_storyboard(
    lesson: Lesson,
    storyboard: Storyboard,
    route: ModelRoute | None = None,
    send=None,
) -> tuple[Storyboard, list[str]]:
    if lesson.provider == "offline":
        return storyboard, []
    routes = [route] if route is not None else collect_routes(os.environ)
    if not routes:
        return storyboard, ["Shot direction kept the rule plan because no model key is set."]
    found: dict[str, Storyboard] = {}
    reasons: list[str] = []
    messages = [
        {"role": "system", "content": DIRECTOR_SYSTEM},
        {"role": "user", "content": director_brief(lesson, storyboard)},
    ]

    def accept(chosen: ModelRoute, status: int, body: str) -> tuple[bool, str]:
        if status != 200:
            return False, body
        try:
            data = _parse_object(extract_message(body))
        except (ValueError, KeyError, IndexError, json.JSONDecodeError):
            return False, "the reply was not JSON"
        directed, reason = accept_direction(storyboard, data)
        if directed is None:
            return False, reason
        found["board"] = directed
        return True, "ok"

    if send is None:
        chosen, notes = race_posts(routes, messages, 0.4, accept, timeout=120, attempts=1)
    else:
        def call(chosen: ModelRoute) -> tuple[int, str]:
            status, body = _ask(chosen, lesson, storyboard, send)
            ok, detail = accept(chosen, status, body)
            if ok:
                return 200, "ok"
            return (status if status != 200 else 422), detail

        chosen, notes = walk_routes(routes, call)
    if chosen is None or "board" not in found:
        reasons = [f"{note}." if not note.endswith(".") else note for note in notes]
        return storyboard, ["Shot direction kept the rule plan after trying the configured models."] + reasons
    return found["board"], [f"Directed by {chosen.label}."]


def accept_direction(storyboard: Storyboard, data: dict) -> tuple[Storyboard | None, str]:
    shots = data.get("shots") if isinstance(data, dict) else None
    if not isinstance(shots, list):
        return None, "the reply has no shot list."
    incoming: dict[int, dict] = {}
    for item in shots:
        if not isinstance(item, dict) or "shot_id" not in item:
            return None, "a shot is missing its id."
        try:
            shot_id = int(item["shot_id"])
        except (TypeError, ValueError):
            return None, "a shot id is not a number."
        if shot_id in incoming:
            return None, "a shot id is repeated."
        incoming[shot_id] = item
    locked_ids = [shot.shot_id for shot in storyboard.shots]
    if set(incoming) != set(locked_ids):
        return None, "the reply adds or drops a shot."

    directed: list[Shot] = []
    for locked in storyboard.shots:
        item = incoming[locked.shot_id]
        if _changed(item, "kind") and str(item.get("kind", "")).strip() != locked.kind:
            return None, f"shot {locked.shot_id} changed kind."
        if _changed(item, "line_indexes") and _indexes(item.get("line_indexes")) != list(locked.line_indexes):
            return None, f"shot {locked.shot_id} changed its lesson line."
        if _changed(item, "speaker") and _speaker(item.get("speaker")) != locked.speaker:
            return None, f"shot {locked.shot_id} changed speaker."
        if _changed(item, "example") and str(item.get("example", "")).strip() != locked.example.strip():
            return None, f"shot {locked.shot_id} moved or rewrote the example."
        directed.append(_craft(locked, item))
    return Storyboard(aspect_ratio=storyboard.aspect_ratio, style=storyboard.style, shots=directed), ""


def director_brief(lesson: Lesson, storyboard: Storyboard) -> str:
    shots = [
        {
            "shot_id": shot.shot_id,
            "kind": shot.kind,
            "speaker": shot.speaker,
            "line_indexes": list(shot.line_indexes),
            "spoken": shot.spoken,
            "example": shot.example,
            "camera": shot.camera,
            "duration_sec": shot.duration_sec,
        }
        for shot in storyboard.shots
    ]
    payload = {
        "topic": lesson.topic,
        "mode": lesson.mode,
        "style": storyboard.style,
        "setting": lesson.setting,
        "grammar_focus": lesson.grammar_focus,
        "shots": shots,
    }
    return (
        "Direct this locked shot list. Return JSON with a shots array. "
        "Each object has only shot_id, camera, description, and duration_sec.\n"
        + json.dumps(payload, ensure_ascii=False)
    )


def _ask(route: ModelRoute, lesson: Lesson, storyboard: Storyboard, send) -> tuple[int, str]:
    url, payload = request_parts(
        route,
        [
            {"role": "system", "content": DIRECTOR_SYSTEM},
            {"role": "user", "content": director_brief(lesson, storyboard)},
        ],
        temperature=0.4,
    )
    post = send or post_json_retry
    return post(url, payload, route.api_key, route.extra_headers, 120, route.use_bearer)


def _craft(locked: Shot, item: dict) -> Shot:
    camera = str(item.get("camera", "")).strip() or locked.camera
    description = " ".join(str(item.get("description", "")).split())
    if not description:
        description = locked.description
    floor = 2.4
    ceiling = 12.0
    if locked.beats:
        floor = max(floor, locked.beats[-1].at_sec + 1.2)
        ceiling = max(ceiling, floor)
    duration = _duration(item.get("duration_sec"), locked.duration_sec, floor, ceiling)
    return Shot(
        shot_id=locked.shot_id,
        kind=locked.kind,
        camera=camera[:48],
        description=description[:700],
        speaker=locked.speaker,
        line_indexes=list(locked.line_indexes),
        on_screen_text=locked.on_screen_text,
        answer_text=locked.answer_text,
        duration_sec=duration,
        spoken=locked.spoken,
        example=locked.example,
        beats=list(locked.beats),
    )


def _duration(value: object, fallback: float, floor: float = 2.4, ceiling: float = 12.0) -> float:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return fallback
    return round(min(ceiling, max(floor, number)), 1)


def _changed(item: dict, key: str) -> bool:
    return key in item and item.get(key) is not None


def _indexes(value: object) -> list[int] | None:
    if not isinstance(value, list):
        return None
    try:
        return [int(item) for item in value]
    except (TypeError, ValueError):
        return None


def _speaker(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_object(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.split("\n", 1)[-1]
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The director reply has no JSON object.")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("The director reply is not an object.")
    return data
