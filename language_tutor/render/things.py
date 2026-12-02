"""Small drawings for a word card.

A drawing appears only when the sentence names something that can be shown.
The same drawings are reused on the list, the example card, and a two-use page.
"""

from __future__ import annotations

import math
import re

from PIL import ImageDraw


def thing_kind(*texts: str) -> str:
    blob = " ".join(texts).casefold()
    for kind, pattern in _PATTERNS:
        if re.search(pattern, blob):
            return kind
    return ""


def thing_reach(kind: str) -> float:
    """How far the drawing extends from its center, before scaling."""
    return _REACH.get(kind, 70)


def draw_thing(draw: ImageDraw.ImageDraw, kind: str, cx: int, cy: int, scale: float = 1.0) -> None:
    painter = _PAINTERS.get(kind)
    if painter is None or scale <= 0:
        return
    painter(draw, cx, cy, scale)


def _w(scale: float, px: float) -> int:
    return max(2, int(round(px * scale)))


def _sun(draw, cx, cy, scale):
    radius = 42 * scale
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(244, 176, 48))
    for index in range(8):
        angle = math.radians(index * 45)
        draw.line(
            (
                cx + 52 * scale * math.cos(angle),
                cy + 52 * scale * math.sin(angle),
                cx + 74 * scale * math.cos(angle),
                cy + 74 * scale * math.sin(angle),
            ),
            fill=(214, 140, 48),
            width=_w(scale, 6),
        )


def _star(draw, cx, cy, scale):
    points = []
    for index in range(10):
        radius = (68 if index % 2 == 0 else 28) * scale
        angle = math.radians(-90 + index * 36)
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(points, fill=(244, 176, 48))


def _cup(draw, cx, cy, scale):
    draw.rounded_rectangle(
        (cx - 46 * scale, cy - 28 * scale, cx + 34 * scale, cy + 48 * scale),
        radius=_w(scale, 16),
        fill=(255, 255, 255),
        outline=(166, 54, 48),
        width=_w(scale, 5),
    )
    draw.ellipse((cx - 46 * scale, cy - 40 * scale, cx + 34 * scale, cy - 8 * scale), fill=(146, 42, 28))
    draw.arc(
        (cx + 28 * scale, cy - 8 * scale, cx + 68 * scale, cy + 36 * scale),
        start=280,
        end=80,
        fill=(166, 54, 48),
        width=_w(scale, 6),
    )


def _book(draw, cx, cy, scale):
    draw.rounded_rectangle(
        (cx - 54 * scale, cy - 40 * scale, cx + 54 * scale, cy + 44 * scale),
        radius=_w(scale, 8),
        fill=(186, 84, 54),
    )
    draw.rectangle((cx - 4 * scale, cy - 40 * scale, cx + 4 * scale, cy + 44 * scale), fill=(122, 48, 32))
    draw.line((cx - 36 * scale, cy - 16 * scale, cx - 12 * scale, cy - 16 * scale), fill=(255, 236, 214), width=_w(scale, 3))
    draw.line((cx + 14 * scale, cy - 16 * scale, cx + 38 * scale, cy - 16 * scale), fill=(255, 236, 214), width=_w(scale, 3))


def _rain(draw, cx, cy, scale):
    draw.ellipse((cx - 58 * scale, cy - 36 * scale, cx + 10 * scale, cy + 22 * scale), fill=(186, 204, 214))
    draw.ellipse((cx - 16 * scale, cy - 52 * scale, cx + 58 * scale, cy + 18 * scale), fill=(170, 192, 206))
    for shift in (-28, 0, 28):
        draw.line(
            (cx + shift * scale, cy + 28 * scale, cx + (shift - 8) * scale, cy + 58 * scale),
            fill=(90, 140, 176),
            width=_w(scale, 4),
        )


def _house(draw, cx, cy, scale):
    draw.polygon(
        [(cx, cy - 62 * scale), (cx - 62 * scale, cy - 4 * scale), (cx + 62 * scale, cy - 4 * scale)],
        fill=(186, 84, 54),
    )
    draw.rectangle((cx - 46 * scale, cy - 4 * scale, cx + 46 * scale, cy + 58 * scale), fill=(244, 214, 170))
    draw.rectangle((cx - 12 * scale, cy + 16 * scale, cx + 12 * scale, cy + 58 * scale), fill=(122, 72, 42))


def _clock(draw, cx, cy, scale):
    draw.ellipse(
        (cx - 58 * scale, cy - 58 * scale, cx + 58 * scale, cy + 58 * scale),
        fill=(255, 252, 245),
        outline=(166, 54, 48),
        width=_w(scale, 6),
    )
    draw.line((cx, cy, cx, cy - 32 * scale), fill=(42, 34, 28), width=_w(scale, 5))
    draw.line((cx, cy, cx + 28 * scale, cy + 8 * scale), fill=(42, 34, 28), width=_w(scale, 5))


def _ticket(draw, cx, cy, scale):
    draw.rounded_rectangle(
        (cx - 62 * scale, cy - 36 * scale, cx + 62 * scale, cy + 36 * scale),
        radius=_w(scale, 10),
        fill=(255, 236, 214),
        outline=(166, 54, 48),
        width=_w(scale, 5),
    )
    draw.line((cx + 16 * scale, cy - 36 * scale, cx + 16 * scale, cy + 36 * scale), fill=(214, 140, 48), width=_w(scale, 3))
    _star(draw, cx - 16 * scale, cy, scale * 0.28)


def _bed(draw, cx, cy, scale):
    draw.rounded_rectangle(
        (cx - 66 * scale, cy - 8 * scale, cx + 66 * scale, cy + 36 * scale),
        radius=_w(scale, 12),
        fill=(244, 214, 170),
        outline=(166, 54, 48),
        width=_w(scale, 4),
    )
    draw.ellipse((cx - 48 * scale, cy - 40 * scale, cx - 8 * scale, cy + 4 * scale), fill=(255, 252, 245), outline=(166, 54, 48), width=_w(scale, 4))
    draw.rectangle((cx - 66 * scale, cy + 28 * scale, cx + 66 * scale, cy + 44 * scale), fill=(186, 84, 54))


def _glass(draw, cx, cy, scale):
    draw.polygon(
        [
            (cx - 36 * scale, cy - 40 * scale),
            (cx + 36 * scale, cy - 40 * scale),
            (cx + 22 * scale, cy + 28 * scale),
            (cx - 22 * scale, cy + 28 * scale),
        ],
        fill=(186, 214, 224),
        outline=(90, 140, 176),
    )
    draw.rectangle((cx - 8 * scale, cy + 28 * scale, cx + 8 * scale, cy + 48 * scale), fill=(90, 140, 176))
    draw.ellipse((cx - 28 * scale, cy + 44 * scale, cx + 28 * scale, cy + 58 * scale), fill=(90, 140, 176))


def _wave(draw, cx, cy, scale):
    width = _w(scale, 6)
    for shift in (-24, 0, 24):
        draw.arc(
            (cx - 70 * scale, cy - 20 * scale + shift, cx + 10 * scale, cy + 28 * scale + shift),
            start=200,
            end=340,
            fill=(90, 140, 176),
            width=width,
        )


def _croissant(draw, cx, cy, scale):
    draw.arc(
        (cx - 64 * scale, cy - 48 * scale, cx + 64 * scale, cy + 48 * scale),
        start=200,
        end=340,
        fill=(214, 140, 48),
        width=_w(scale, 18),
    )


def _stop(draw, cx, cy, scale):
    radius = 58 * scale
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(166, 54, 48))
    draw.rectangle((cx - 34 * scale, cy - 8 * scale, cx + 34 * scale, cy + 8 * scale), fill=(255, 252, 245))


_PATTERNS = (
    ("croissant", r"\b(?:cornetto|croissant)\b"),
    ("cup", r"\b(?:caffè|caffe|coffee|tè|tea)\b"),
    ("book", r"\b(?:libro|book|leggo|leggere)\b"),
    ("rain", r"\b(?:piove|pioggia|rain)\b"),
    ("ticket", r"\b(?:cinema|film|movie)\b"),
    ("house", r"\b(?:casa|home)\b"),
    ("clock", r"\b(?:tardi|late)\b"),
    ("bed", r"\b(?:letto|dormo|dormire|riposo|rest|sleep)\b"),
    ("glass", r"\b(?:acqua|water|vino|wine)\b"),
    ("wave", r"\b(?:mare|sea)\b"),
    ("stop", r"\b(?:basta|stop|fermati)\b"),
    ("sun", r"\b(?:domani|tomorrow|sole)\b"),
    ("star", r"\b(?:wish|stella|great)\b"),
)

_PAINTERS = {
    "sun": _sun,
    "star": _star,
    "cup": _cup,
    "book": _book,
    "rain": _rain,
    "house": _house,
    "clock": _clock,
    "ticket": _ticket,
    "bed": _bed,
    "glass": _glass,
    "wave": _wave,
    "croissant": _croissant,
    "stop": _stop,
}

# The furthest point of each drawing from its center, in pixels at scale 1.
_REACH = {
    "sun": 78,
    "star": 70,
    "cup": 72,
    "book": 56,
    "rain": 62,
    "house": 66,
    "clock": 62,
    "ticket": 66,
    "bed": 70,
    "glass": 60,
    "wave": 74,
    "croissant": 68,
    "stop": 62,
}
