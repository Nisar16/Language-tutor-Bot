"""Objects the characters can hold.

The people stay the saved pictures. A cup or a jacket is drawn on top, in a
hand or across the shoulders, and moved from one place to another during the
line. This is not a new face and not a new body.
"""

from __future__ import annotations

import re

from PIL import Image, ImageDraw, ImageFilter

_CUP: Image.Image | None = None
_HANGER: Image.Image | None = None


def assign_props(beats: list[dict], shots: list) -> None:
    """Mark the shot where a cup is picked up, handed over, or a jacket is tried on."""
    spoken = {}
    for shot in shots:
        shot_id = int(getattr(shot, "shot_id", 0) if not isinstance(shot, dict) else shot.get("shot_id", 0))
        text = getattr(shot, "spoken", "") if not isinstance(shot, dict) else shot.get("spoken", "")
        spoken[shot_id] = str(text or "")
    phase = ""
    for beat in beats:
        text = spoken.get(int(beat.get("shot_id", 0)), "").casefold()
        action = beat.get("speaker_action")
        obj = beat.get("object") or ""
        line = text
        if obj == "cup" and action == "present_object" and re.search(r"prepar|subito", line):
            beat["prop"] = {"kind": "cup", "motion": "pickup"}
            phase = "teacher"
        elif obj == "cup" and action == "present_object":
            beat["prop"] = {"kind": "cup", "motion": "rest"}
            phase = "counter"
        elif phase == "counter" and obj == "cup":
            beat["prop"] = {"kind": "cup", "motion": "rest"}
        elif phase == "teacher" and re.search(r"grazie|thank", text):
            beat["prop"] = {"kind": "cup", "motion": "handoff"}
            phase = "learner"
        elif phase == "learner":
            beat["prop"] = {"kind": "cup", "motion": "held"}
        elif obj == "jacket" and action == "present_object":
            beat["prop"] = {"kind": "jacket", "motion": "show"}
            phase = "jacket"
        elif phase == "jacket" and re.search(r"provar|try it on|try the", text):
            beat["prop"] = {"kind": "jacket", "motion": "wear"}
            phase = "worn"
        elif phase == "worn":
            beat["prop"] = {"kind": "jacket", "motion": "wear"}


def place_prop(image: Image.Image, spans: dict, shifts: dict, prop: dict, progress: float, speaker: str) -> None:
    """Draw the object in the scene, before the camera crop, so it stays in the hand."""
    if not prop or len(spans) < 2:
        return
    kind = prop.get("kind")
    motion = prop.get("motion") or "rest"
    amount = max(0.0, min(1.0, progress))
    if kind == "cup":
        start, end = _cup_ends(spans, shifts, motion, speaker)
        if motion == "rest":
            point = start
        elif motion == "held":
            point = end
        else:
            point = _mix(start, end, amount)
        _stamp(image, _cup(), point[0], point[1], 86)
        return
    if kind != "jacket" or "learner" not in spans or "teacher" not in spans:
        return
    if motion == "wear":
        hand = _hand(spans, shifts, "learner", speaker == "learner")
        _stamp(image, _hanger(), hand[0], hand[1] + 10, 132)
        return
    hand = _offer(spans, shifts)
    _stamp(image, _hanger(), hand[0], hand[1] + 24, 146)


def _cup_ends(spans, shifts, motion: str, speaker: str) -> tuple[tuple[int, int], tuple[int, int]]:
    counter = _counter(spans, shifts)
    teacher = _offer(spans, shifts)
    learner = _hand(spans, shifts, "learner", speaker == "learner")
    if motion == "pickup":
        return counter, teacher
    if motion == "handoff":
        return teacher, learner
    if motion == "held":
        return learner, learner
    return counter, counter


def _counter(spans, shifts) -> tuple[int, int]:
    """On the counter between the two people, clear of both bodies."""
    lx0, ly0, lx1, ly1 = spans["learner"]
    tx0, _, _, _ = spans["teacher"]
    ldx, ldy = shifts.get("learner", (0, 0))
    tdx, _ = shifts.get("teacher", (0, 0))
    return (lx1 + ldx + tx0 + tdx) // 2, ly0 + ldy + int((ly1 - ly0) * 0.47)


def _offer(spans, shifts) -> tuple[int, int]:
    """The open palm. A wide picture includes the arm, so the palm sits inside it."""
    x0, y0, x1, y1 = spans["teacher"]
    dx, dy = shifts.get("teacher", (0, 0))
    width = x1 - x0
    height = y1 - y0
    wide = width > height * 0.40
    inward = 0.30 if wide else -0.06
    height_at = 0.34 if wide else 0.40
    return x0 + dx + int(width * inward), y0 + dy + int(height * height_at)


def _hand(spans, shifts, role: str, talking: bool) -> tuple[int, int]:
    x0, y0, x1, y1 = spans[role]
    dx, dy = shifts.get(role, (0, 0))
    return x1 + dx - int((x1 - x0) * 0.10), y0 + dy + int((y1 - y0) * 0.58)


def _stamp(image: Image.Image, sprite: Image.Image, x: int, y: int, width: int) -> None:
    height = max(1, int(sprite.height * width / sprite.width))
    sized = sprite.resize((width, height), Image.Resampling.LANCZOS)
    left = int(x - sized.width / 2)
    top = int(y - sized.height * 0.90)
    base = image.convert("RGBA")
    base.alpha_composite(sized, (left, top))
    image.paste(base.convert("RGB"))


def _mix(start: tuple[int, int], end: tuple[int, int], amount: float) -> tuple[int, int]:
    amount = amount * amount * (3 - 2 * amount)
    return (
        int(start[0] + (end[0] - start[0]) * amount),
        int(start[1] + (end[1] - start[1]) * amount),
    )


def _cup() -> Image.Image:
    global _CUP
    if _CUP is None:
        image = Image.new("RGBA", (220, 250), (0, 0, 0, 0))
        shadow = Image.new("RGBA", (220, 250), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).ellipse((48, 196, 172, 228), fill=(90, 60, 36, 80))
        image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6)))
        pen = ImageDraw.Draw(image)
        pen.arc((148, 78, 208, 168), 300, 80, fill=(236, 228, 214, 255), width=14)
        pen.polygon([(58, 78), (162, 78), (176, 188), (44, 188)], fill=(248, 244, 236, 255))
        pen.polygon([(70, 86), (150, 86), (160, 180), (58, 180)], fill=(255, 252, 247, 255))
        pen.ellipse((52, 58, 168, 108), fill=(244, 236, 224, 255))
        pen.ellipse((64, 66, 156, 102), fill=(92, 58, 36, 255))
        pen.ellipse((72, 70, 148, 96), fill=(236, 228, 214, 255))
        pen.ellipse((86, 76, 112, 90), fill=(255, 255, 255, 180))
        _CUP = image
    return _CUP


def _hanger() -> Image.Image:
    global _HANGER
    if _HANGER is None:
        image = Image.new("RGBA", (260, 300), (0, 0, 0, 0))
        pen = ImageDraw.Draw(image)
        pen.arc((112, 8, 148, 48), 200, 20, fill=(150, 108, 62, 255), width=8)
        pen.line((130, 40, 130, 78), fill=(150, 108, 62, 255), width=8)
        pen.polygon([(28, 118), (130, 70), (232, 118)], fill=(176, 128, 74, 255))
        pen.polygon([(36, 112), (224, 112), (200, 250), (60, 250)], fill=(38, 44, 58, 255))
        pen.polygon([(118, 112), (142, 112), (150, 250), (110, 250)], fill=(24, 28, 38, 255))
        pen.polygon([(48, 120), (96, 120), (78, 168)], fill=(54, 60, 76, 255))
        _HANGER = image
    return _HANGER

