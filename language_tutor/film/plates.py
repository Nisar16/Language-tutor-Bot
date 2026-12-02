"""Place the saved character pictures in the saved room.

These are the rendered people and rooms already in the project. A talking
pose and a listening pose are the only body frames they contain. A close-up
is a tighter view of that same picture, not a new face.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from language_tutor.film.world import camera_at, span_at
from language_tutor.render.overlays import draw_bilingual

_ROOT = Path(__file__).resolve().parents[1] / "render" / "assets" / "characters" / "3d"
_WIDTH = 1080
_HEIGHT = 1920
_FLOOR = 1710
_CLOTHING = ("cloth", "jacket", "boutique", "coat", "giacca", "wardrobe", "suit", "negozio", "shop")
_CAFE = ("caff", "cafe", "coffee", "espresso", "bar", "ristorante")
_CAST: dict[str, Image.Image] | None = None


def room_file(setting: str, topic: str) -> Path | None:
    """The saved room for this lesson, or nothing when that place was never drawn."""
    text = f"{setting} {topic}".casefold()
    if any(word in text for word in _CLOTHING):
        shop = _ROOT / "room_shop.png"
        return shop if shop.is_file() else None
    if any(word in text for word in _CAFE):
        room = _ROOT / "room.png"
        return room if room.is_file() else None
    return None


def render_frame(
    scene: dict,
    time: float,
    mouth_open: float = 0.0,
    mouth_width: float = 1.0,
    italian: str = "",
    english: str = "",
    size: tuple[int, int] = (1080, 1920),
    viseme: str = "rest",
) -> Image.Image:
    plate = _room(scene).copy()
    span = span_at(scene, time)
    speaker = "" if span is None else str(span.get("speaker") or "")
    learner = _pose("learner", speaker == "learner")
    teacher = _pose("teacher", speaker == "teacher")
    boxes = {}
    if learner is not None:
        boxes["learner"] = _place(plate, learner, 70, _FLOOR, 1120 if speaker == "learner" else 1040, "left")
    if teacher is not None:
        boxes["teacher"] = _place(plate, teacher, _WIDTH - 40, _FLOOR, 1120 if speaker == "teacher" else 1040, "right")
    image = plate.convert("RGB")
    who = "teacher" if camera_at(scene, time) == "close_server" else "learner" if camera_at(scene, time) == "close_visitor" else ""
    if who and who in boxes:
        image = _close(image, boxes[who], boxes)
    if size != (_WIDTH, _HEIGHT):
        image = image.resize(size, Image.Resampling.LANCZOS)
    if italian.strip() and size == (_WIDTH, _HEIGHT):
        draw_bilingual(image, italian, english)
    return image


def _room(scene: dict) -> Image.Image:
    path = room_file(str(scene.get("setting", "")), str(scene.get("topic", "")))
    if path is None:
        return Image.new("RGB", (_WIDTH, _HEIGHT), (214, 206, 196))
    return _cached_room(str(path)).copy()


@lru_cache(maxsize=4)
def _cached_room(path: str) -> Image.Image:
    image = Image.open(path).convert("RGB")
    if image.size != (_WIDTH, _HEIGHT):
        image = image.resize((_WIDTH, _HEIGHT), Image.Resampling.LANCZOS)
    return image


def _cast() -> dict[str, Image.Image]:
    global _CAST
    if _CAST is None:
        _CAST = {}
        for name in ("learner", "teacher", "learner_talk", "teacher_talk", "learner_listen", "teacher_listen"):
            path = _ROOT / f"{name}.png"
            if path.is_file():
                _CAST[name] = Image.open(path).convert("RGBA")
    return _CAST


def _pose(role: str, speaking: bool) -> Image.Image | None:
    cast = _cast()
    if speaking and f"{role}_talk" in cast:
        picture = cast[f"{role}_talk"]
    elif f"{role}_listen" in cast:
        picture = cast[f"{role}_listen"]
    else:
        picture = cast.get(role)
    return picture


def _place(image: Image.Image, person: Image.Image, x: int, floor_y: int, height: int, anchor: str) -> tuple[int, int, int, int]:
    width = max(1, int(person.width * height / max(person.height, 1)))
    resized = person.resize((width, height), Image.Resampling.LANCZOS)
    paste_x = x - width if anchor == "right" else x
    paste_y = floor_y - height
    foot = paste_x + width // 2
    shadow = Image.new("RGBA", (width, 36), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((12, 4, width - 12, 32), fill=(80, 58, 36, 90))
    shadow = shadow.filter(ImageFilter.GaussianBlur(6))
    base = image.convert("RGBA")
    base.alpha_composite(shadow, (paste_x, floor_y - 16))
    base.alpha_composite(resized, (paste_x, paste_y))
    image.paste(base.convert("RGB"))
    return (paste_x, paste_y, paste_x + width, floor_y)


def _close(image: Image.Image, box: tuple[int, int, int, int], boxes: dict) -> Image.Image:
    x0, y0, x1, y1 = box
    body_w = max(1, x1 - x0)
    body_h = max(1, y1 - y0)
    view_h = body_h * 0.46
    view_w = view_h * _WIDTH / _HEIGHT
    head_x = x0 + body_w * 0.5
    left = head_x - view_w * 0.5
    top = y0 - 30
    others = [item for item in boxes.values() if item != box]
    if others:
        ox0, _, ox1, _ = others[0]
        if ox0 > x1:
            left = min(left, ox0 - view_w - 8)
        elif ox1 < x0:
            left = max(left, ox1 + 8)
    left = max(0.0, min(left, _WIDTH - view_w))
    top = max(0.0, min(top, _HEIGHT - view_h))
    scale = _WIDTH / view_w
    enlarged = image.resize((int(_WIDTH * scale), int(_HEIGHT * scale)), Image.Resampling.LANCZOS)
    crop_x = int(left * scale)
    crop_y = int(top * scale)
    crop_x = max(0, min(crop_x, enlarged.width - _WIDTH))
    crop_y = max(0, min(crop_y, enlarged.height - _HEIGHT))
    return enlarged.crop((crop_x, crop_y, crop_x + _WIDTH, crop_y + _HEIGHT))
