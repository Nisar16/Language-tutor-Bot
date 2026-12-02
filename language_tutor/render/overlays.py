"""Shop details drawn on top of a scene.

The Italian line stays the large text. The English sits under it, smaller.
A price the characters mention is shown as a tag, so the words and the shop agree.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1920

_FOCUS = (
    "posso provarla",
    "più economico",
    "piu economico",
    "quanto costa",
    "posso aiutarla",
    "sto cercando",
    "giacca nera",
    "un po' cara",
    "un po’ cara",
    "settanta",
    "cinquanta",
    "economico",
)


_NUMBER_WORDS = (
    ("settanta", 70),
    ("seventy", 70),
    ("cinquanta", 50),
    ("fifty", 50),
    ("quaranta", 40),
    ("forty", 40),
    ("trenta", 30),
    ("thirty", 30),
    ("venti", 20),
    ("twenty", 20),
    ("cento", 100),
    ("hundred", 100),
    ("dieci", 10),
    ("ten", 10),
    ("nove", 9),
    ("nine", 9),
    ("otto", 8),
    ("eight", 8),
    ("sette", 7),
    ("seven", 7),
    ("sei", 6),
    ("six", 6),
    ("cinque", 5),
    ("five", 5),
    ("quattro", 4),
    ("four", 4),
    ("tre", 3),
    ("three", 3),
    ("due", 2),
    ("two", 2),
    ("uno", 1),
    ("one", 1),
)


def price_euros(text: str) -> int | None:
    folded = text.casefold()
    for word, value in _NUMBER_WORDS:
        if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", folded):
            return value
    match = re.search(r"€\s*(\d+)|\b(\d+)\s*(?:euro|euros|dollars?|pounds?)\b", folded)
    if match is None:
        return None
    return int(match.group(1) or match.group(2))


def price_label(euros: int, kind: str = "") -> str:
    if kind == "cup":
        return "Coffee"
    if kind == "ticket":
        return "Ticket"
    if kind == "menu":
        return "Menu"
    if kind == "map":
        return "Map"
    if kind == "key":
        return "Key"
    if euros >= 70:
        return "Black jacket"
    if kind == "jacket":
        return "Other jacket"
    return "Price"


def focus_phrase(text: str) -> str | None:
    folded = text.casefold()
    best = None
    for phrase in _FOCUS:
        if phrase.casefold() in folded and (best is None or len(phrase) > len(best)):
            best = phrase
    return best


def draw_hook(image: Image.Image, title: str = "", challenge: str = "") -> None:
    if title:
        ImageDraw.Draw(image).text((64, 48), title, font=_font(32, bold=True), fill=(255, 236, 196))
    if challenge:
        _chip(image, 100, challenge, _font(40, bold=True), (255, 255, 255))


def draw_object(image: Image.Image, kind: str, x: int = 400, y: int = 188) -> None:
    """A small card for an item the line is about. It is not an object in someone's hand."""
    names = {
        "cup": "Coffee",
        "jacket": "Jacket",
        "menu": "Menu",
        "ticket": "Ticket",
        "map": "Map",
        "key": "Key",
        "platform": "Platform",
        "bill": "Bill",
    }
    label = names.get(kind)
    if not label:
        return
    plate = Image.new("RGBA", image.size, (0, 0, 0, 0))
    pen = ImageDraw.Draw(plate)
    pen.rounded_rectangle((x, y, x + 250, y + 96), radius=16, fill=(255, 248, 230, 235), outline=(120, 84, 40, 255), width=3)
    image.paste(Image.alpha_composite(image.convert("RGBA"), plate).convert("RGB"))
    ImageDraw.Draw(image).text((x + 28, y + 28), label, font=_font(36, bold=True), fill=(32, 28, 24))


def draw_price(image: Image.Image, euros: int, x: int = 400, y: int = 188, label: str = "") -> None:
    if not label:
        label = price_label(euros)
    swatch = (28, 28, 32) if euros >= 70 else (46, 74, 120)
    plate = Image.new("RGBA", image.size, (0, 0, 0, 0))
    pen = ImageDraw.Draw(plate)
    pen.line((x + 78, y - 36, x + 78, y + 8), fill=(90, 70, 48, 255), width=4)
    pen.rounded_rectangle((x, y, x + 250, y + 168), radius=16, fill=(255, 248, 230, 235), outline=(120, 84, 40, 255), width=3)
    pen.rounded_rectangle((x + 18, y + 18, x + 58, y + 58), radius=8, fill=swatch + (255,))
    image.paste(Image.alpha_composite(image.convert("RGBA"), plate).convert("RGB"))
    draw = ImageDraw.Draw(image)
    draw.text((x + 70, y + 22), label, font=_font(22, bold=True), fill=(90, 64, 36))
    draw.text((x + 22, y + 72), f"€{euros}", font=_font(64, bold=True), fill=(32, 28, 24))


def draw_bilingual(image: Image.Image, italian: str, english: str) -> None:
    """Italian on a white pill, English on a yellow pill, the way the reference café film captions a line."""
    title_size = 46 if len(italian) <= 42 else 38
    bottom = HEIGHT - 96
    if english.strip():
        bottom = _pill(image, english, _font(30, bold=True), (255, 214, 46, 235), (28, 28, 28), bottom, None)
        bottom -= 8
    _pill(image, italian, _font(title_size, bold=True), (255, 255, 255, 230), (24, 24, 24), bottom, focus_phrase(italian))


def _pill(image: Image.Image, text: str, font, fill, ink, bottom: int, mark: str | None) -> int:
    """Draw one caption pill sitting on `bottom`. Return the top edge."""
    draw = ImageDraw.Draw(image)
    size = getattr(font, "size", 40)
    rows = _wrap(draw, text, font, WIDTH - 200) or [text]
    text_w = max(int(draw.textlength(row, font=font)) for row in rows)
    width = min(WIDTH - 80, text_w + 56)
    height = len(rows) * (size + 8) + 28
    x = (WIDTH - width) // 2
    y = bottom - height
    plate = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(plate).rounded_rectangle((x, y, x + width, y + height), radius=22, fill=fill)
    image.paste(Image.alpha_composite(image.convert("RGBA"), plate).convert("RGB"))
    cursor = y + 14
    draw = ImageDraw.Draw(image)
    for row in rows:
        _marked(draw, row, font, x + 16, width - 32, cursor, ink, mark, (140, 78, 16))
        cursor += size + 8
    return y


def _chip(image: Image.Image, y: int, text: str, font, fill) -> None:
    draw = ImageDraw.Draw(image)
    width = WIDTH - 120
    rows = _wrap(draw, text, font, width - 64) or [text]
    size = getattr(font, "size", 40)
    height = len(rows) * (size + 10) + 36
    plate = Image.new("RGBA", image.size, (0, 0, 0, 0))
    pen = ImageDraw.Draw(plate)
    pen.rounded_rectangle((48, y, WIDTH - 48, y + height), radius=22, fill=(12, 14, 18, 200))
    image.paste(Image.alpha_composite(image.convert("RGBA"), plate).convert("RGB"))
    draw = ImageDraw.Draw(image)
    cursor = y + 18
    for row in rows:
        _marked(draw, row, font, 72, width - 48, cursor, fill, None, fill)
        cursor += size + 10


def _marked(draw, text, font, x, width, y, fill, mark, mark_fill) -> None:
    used = draw.textlength(text, font=font)
    start = x + max(0, (width - used) / 2)
    if not mark:
        draw.text((start, y), text, font=font, fill=fill)
        return
    folded = text.casefold()
    at = folded.find(mark.casefold())
    if at < 0:
        draw.text((start, y), text, font=font, fill=fill)
        return
    before, mid, after = text[:at], text[at : at + len(mark)], text[at + len(mark) :]
    draw.text((start, y), before, font=font, fill=fill)
    start += draw.textlength(before, font=font)
    draw.text((start, y), mid, font=font, fill=mark_fill)
    start += draw.textlength(mid, font=font)
    draw.text((start, y), after, font=font, fill=fill)


def _wrap(draw, text, font, width) -> list[str]:
    words = text.split()
    if not words:
        return []
    rows: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if draw.textlength(trial, font=font) <= width:
            current = trial
        else:
            rows.append(current)
            current = word
    rows.append(current)
    return rows


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    names = ("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")
    windows = Path(r"C:\Windows\Fonts")
    for name in names:
        path = windows / name
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()
