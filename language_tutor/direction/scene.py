"""Read each spoken line and decide the shot.

The same rules cover a shop, a café, or a station. A greeting stays a two-shot.
A reaction moves closer to the person who reacts. A price keeps the tag in view.
Characters do not swap sides from one line to the next.
"""

from __future__ import annotations

_GREETING = (
    "buongiorno",
    "buonasera",
    "buonanotte",
    "salve",
    "ciao",
    "hello",
    "good morning",
    "good evening",
    "good afternoon",
)
_REACTION = (
    "cara",
    "caro",
    "expensive",
    "too much",
    "purtroppo",
    "sorry",
    "wow",
    "davvero",
)
_REQUEST = (
    "cerco",
    "cercando",
    "vorrei",
    "looking for",
    "i'd like",
    "i would like",
    "posso",
    "can i",
)
_PRICE = (
    "costa",
    "euro",
    "dollar",
    "pound",
    "prezzo",
    "price",
    "quanto costa",
    "how much",
    "settanta",
    "cinquanta",
    "seventy",
    "fifty",
)


def direct_shots(shots: list, setting: str = "") -> list[dict]:
    """One direction for each storyboard shot, in order."""
    previous = "wide"
    directed = []
    for shot in shots:
        kind = getattr(shot, "kind", "") if not isinstance(shot, dict) else shot.get("kind", "")
        spoken = _text(shot, "spoken")
        speaker = _role(_text(shot, "speaker"))
        if kind == "establish" or not spoken.strip():
            beat = _beat(speaker or "learner", "establish", "calm", [], "wide", "listener", "listener")
        else:
            purpose, emotion, objects = read_line(spoken, _text(shot, "on_screen_text"))
            camera = choose_camera(purpose, objects, previous)
            speaker_gaze = "object" if "price" in objects or purpose == "request" else "listener"
            listener_gaze = "object" if "price" in objects else "speaker"
            beat = _beat(speaker or "learner", purpose, emotion, objects, camera, speaker_gaze, listener_gaze)
            previous = camera
        beat["shot_id"] = int(getattr(shot, "shot_id", 0) if not isinstance(shot, dict) else shot.get("shot_id", 0))
        beat["setting"] = setting
        directed.append(beat)
    return directed


def read_line(spoken: str, gloss: str = "") -> tuple[str, str, list[str]]:
    text = f"{spoken} {gloss}".casefold()
    objects = ["price"] if any(word in text for word in _PRICE) else []
    if any(word in text for word in _REACTION):
        return "reaction", "surprised", objects
    if "?" in spoken and any(word in text for word in _PRICE):
        return "question", "curious", objects or ["price"]
    if any(word in text for word in _GREETING):
        return "greeting", "friendly", objects
    if "?" in spoken:
        return "question", "curious", objects
    if any(word in text for word in _REQUEST):
        return "request", "calm", objects
    if objects:
        return "answer", "calm", objects
    return "statement", "calm", objects


def choose_camera(purpose: str, objects: list[str], previous: str) -> str:
    """Pick a framing for this line. Do not cut to a new angle on every sentence."""
    if purpose == "greeting":
        return "two"
    if purpose == "reaction":
        return "medium" if previous == "speaker" else "speaker"
    if purpose == "answer" and "price" in objects:
        return "medium"
    if purpose == "question" and "price" in objects:
        return "two" if previous == "medium" else "medium"
    if purpose == "question":
        return "two" if previous == "speaker" else "speaker"
    if purpose == "request":
        return "medium" if previous == "two" else "two"
    if previous == "two":
        return "medium"
    return "two"


def review_direction(beats: list[dict]) -> list[str]:
    notes = []
    spoken = [beat for beat in beats if beat.get("purpose") != "establish"]
    if len(spoken) > 3 and len({beat["camera"] for beat in spoken}) < 2:
        notes.append("The camera repeats one framing for the whole conversation.")
    for beat in spoken:
        if beat["speaker"] == beat["listener"]:
            notes.append(f"Shot {beat.get('shot_id')} has nobody listening.")
        if beat["learner_side"] != "left" or beat["teacher_side"] != "right":
            notes.append(f"Shot {beat.get('shot_id')} moves someone to the other side.")
    return notes


def _beat(speaker: str, purpose: str, emotion: str, objects: list[str], camera: str, speaker_gaze: str, listener_gaze: str) -> dict:
    listener = "teacher" if speaker == "learner" else "learner"
    return {
        "speaker": speaker,
        "listener": listener,
        "purpose": purpose,
        "emotion": emotion,
        "objects": objects,
        "camera": camera,
        "speaker_gaze": speaker_gaze,
        "listener_gaze": listener_gaze,
        "speaker_action": _speaker_action(purpose, objects),
        "listener_action": _listener_action(purpose, objects),
        "learner_side": "left",
        "teacher_side": "right",
    }


def _speaker_action(purpose: str, objects: list[str]) -> str:
    if purpose == "greeting":
        return "welcome"
    if purpose == "reaction":
        return "react"
    if "price" in objects:
        return "show the price"
    if purpose == "request":
        return "ask toward the listener"
    if purpose == "question":
        return "ask"
    return "speak"


def _listener_action(purpose: str, objects: list[str]) -> str:
    if "price" in objects:
        return "look at the price"
    if purpose == "question":
        return "take in the question"
    return "listen"


def _role(name: str) -> str:
    if name == "learner":
        return "learner"
    if name in {"teacher", "local"}:
        return "teacher"
    return ""


def _text(shot, field: str) -> str:
    if isinstance(shot, dict):
        return str(shot.get(field, "") or "")
    return str(getattr(shot, field, "") or "")
