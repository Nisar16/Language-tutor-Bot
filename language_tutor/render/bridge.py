"""The opening of a multi-mode video, and the card between two modes.

The opening names the topic and every part, stays silent, and holds for one
second. A later card names only the next mode. A short wipe carries the picture
forward.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from language_tutor.render.frames import HEIGHT, WIDTH, _board_page, _draw_board_title, _font, _soft_panel
from language_tutor.render.guests import pick_guest, shown_guest

_CARD = {
    "dialogue": "Dialogue",
    "words": "Words",
    "mistakes": "Mistakes",
    "quiz": "Quiz",
    "compare": "Compare",
    "conjugation": "Conjugation",
    "past": "Past",
    "lives": "Lives",
    "listening": "Listening",
    "grammar": "Grammar",
    "vocabulary": "Vocabulary",
    "situation": "Situation",
    "completion": "Finish the line",
    "natural": "Say it naturally",
}

_INK = (92, 28, 36)
_MUTED = (120, 104, 92)
_PAPER = (255, 248, 240)
_GOLD = (186, 146, 88)


def card_name(mode: str, check: str = "", previous_mode: str = "") -> str:
    """The word on the card. Entering a quiz says Quiz. A new quiz kind says that kind."""
    if mode == "quiz" and previous_mode != "quiz":
        return _CARD["quiz"]
    key = check if mode == "quiz" and check in _CARD else mode
    return _CARD.get(key, "Next")


def contents_frames(
    folder: Path,
    topic: str,
    rows: list[tuple[str, str]],
    wide: bool,
    header: str,
    language: str,
) -> list[dict]:
    """The contents card. It stays silent and up for one second."""
    del language
    folder.mkdir(parents=True, exist_ok=True)
    guest = pick_guest(f"{topic}|contents")
    image = _paint_contents(topic, rows, wide, header, guest, 1.0)
    path = folder / "contents-1.png"
    image.save(path)
    return [_row(path, 1, 1.0)]


def bridge_frames(
    folder: Path,
    topic: str,
    mode: str,
    check: str,
    wide: bool,
    header: str,
    language: str = "en",
    previous_mode: str = "",
) -> list[dict]:
    """The next mode, shown once and left silent."""
    del language
    folder.mkdir(parents=True, exist_ok=True)
    label = card_name(mode, check, previous_mode)
    guest = pick_guest(f"{topic}|{mode}|{check}|bridge")
    image = _paint_next(topic, label, wide, header, guest, 1.0)
    path = folder / "bridge-1.png"
    image.save(path)
    return [_row(path, 1, 0.7)]


def wipe_frames(
    folder: Path,
    stem: str,
    base: Image.Image,
    cover: Image.Image,
    shot_id: int,
    part: int,
    steps: int = 3,
) -> list[dict]:
    """A short move from one still into the next."""
    folder.mkdir(parents=True, exist_ok=True)
    frames = []
    for step in range(1, steps + 1):
        image = _wipe(base, cover, step, steps)
        path = folder / f"{stem}-{step}.png"
        image.save(path)
        frames.append(
            {
                "shot_id": shot_id,
                "beat": 20 + step,
                "kind": "bridge",
                "at_sec": 0.0,
                "duration_sec": 0.04,
                "voice": "",
                "language": "",
                "path": str(path),
                "part": part,
                "flash": True,
            }
        )
    return frames


def _row(path: Path, beat: int, duration: float) -> dict:
    return {
        "shot_id": 0,
        "beat": beat,
        "kind": "bridge",
        "at_sec": 0.0,
        "duration_sec": duration,
        "voice": "",
        "language": "",
        "path": str(path),
        "flash": True,
    }


def _title(text: str) -> str:
    words = " ".join(text.split())
    if not words:
        return ""
    return words[:1].upper() + words[1:]


def _paint_contents(topic: str, rows: list[tuple[str, str]], wide: bool, header: str, guest: str, rise: float) -> Image.Image:
    width, height = (1920, 1080) if wide else (WIDTH, HEIGHT)
    image = _board_page(width, height)
    _draw_board_title(image, header.strip() or topic)
    draw = ImageDraw.Draw(image)
    if wide:
        host_box = (1220, 250, 1860, 1024)
        left, right, room_top, room_bottom = 56, 1180, 220, 1020
    else:
        host_box = (180, 1320, width - 180, 1880)
        left, right, room_top, room_bottom = 48, width - 48, 250, 1280
    one_topic = len({item[0] for item in rows}) <= 1
    title = _title(topic) or "Lesson"
    title_font = _fit(draw, title, right - left - 72, 54 if wide else 48, 28, kind="serif")
    count = max(1, len(rows))
    row_h = 84 if wide else 96
    block = 28 + 36 + title_font.size + 28 + count * row_h + 16
    room = room_bottom - room_top
    if block > room:
        row_h = max(64, (room - (28 + 36 + title_font.size + 28 + 16)) // count)
        block = room
    panel_top = room_top + max(0, (room - block) // 2)
    panel = (left, panel_top, right, panel_top + block)
    image = _soft_panel(image, panel)
    draw = ImageDraw.Draw(image)
    cursor = panel[1] + 28
    kicker = _font(22, bold=True)
    draw.text((panel[0] + 36, cursor), "TODAY", font=kicker, fill=_GOLD)
    cursor += 36
    draw.text((panel[0] + 36, cursor), title, font=title_font, fill=_INK)
    cursor += title_font.size + 28
    for index, (row_topic, label) in enumerate(rows, start=1):
        _content_row(draw, panel[0] + 28, cursor, panel[2] - 28, row_h - 10, index, row_topic, label, one_topic, index == 1)
        cursor += row_h
    return _host(image, guest, host_box, rise)


def _content_row(draw, left, top, right, height, number: int, topic: str, label: str, one_topic: bool, first: bool) -> None:
    fill = (255, 236, 214) if first else (255, 252, 248)
    edge = _INK if first else (226, 214, 196)
    draw.rounded_rectangle((left, top, right, top + height), radius=18, fill=fill, outline=edge, width=3 if first else 2)
    badge = _font(22, bold=True)
    draw.ellipse((left + 16, top + 14, left + 58, top + 56), fill=_INK if first else _GOLD)
    mark = str(number)
    used = draw.textlength(mark, font=badge)
    draw.text((left + 37 - used / 2, top + 22), mark, font=badge, fill=_PAPER)
    name = label if one_topic else f"{_title(topic)}  ·  {label}"
    font = _fit(draw, name, right - left - 90, 32, 20, kind="serif")
    draw.text((left + 76, top + (height - font.size) / 2), name, font=font, fill=_INK if first else _MUTED)


def _paint_next(topic: str, label: str, wide: bool, header: str, guest: str, rise: float) -> Image.Image:
    width, height = (1920, 1080) if wide else (WIDTH, HEIGHT)
    image = _board_page(width, height)
    _draw_board_title(image, header.strip() or topic)
    draw = ImageDraw.Draw(image)
    if wide:
        panel = (56, 250, 1180, 980)
        host_box = (1220, 250, 1860, 1024)
    else:
        panel = (48, 280, width - 48, 1180)
        host_box = (180, 1240, width - 180, 1880)
    image = _soft_panel(image, panel)
    draw = ImageDraw.Draw(image)
    kicker = _font(22, bold=True)
    draw.text((panel[0] + 40, panel[1] + 36), "UP NEXT", font=kicker, fill=_GOLD)
    font = _fit(draw, label.upper(), panel[2] - panel[0] - 80, 92 if wide else 78, 36, kind="serif")
    text_w = draw.textlength(label.upper(), font=font)
    x = panel[0] + (panel[2] - panel[0] - text_w) / 2
    y = panel[1] + (panel[3] - panel[1] - font.size) / 2 - 20
    draw.text((x, y), label.upper(), font=font, fill=_INK)
    note = _font(28, bold=True)
    invite = "Keep watching."
    note_w = draw.textlength(invite, font=note)
    draw.text((panel[0] + (panel[2] - panel[0] - note_w) / 2, y + font.size + 18), invite, font=note, fill=_MUTED)
    return _host(image, guest, host_box, rise)


def _fit(draw, text: str, width: int, start: int, floor: int, kind: str = "ui"):
    size = start
    font = _font(size, bold=True, kind=kind)
    while size > floor and draw.textlength(text, font=font) > width:
        size -= 2
        font = _font(size, bold=True, kind=kind)
    return font


def _host(image: Image.Image, guest: str, box: tuple[int, int, int, int], rise: float) -> Image.Image:
    """The host stands in the open side. Rise 1 is fully in the frame."""
    path = Path(__file__).resolve().parent / "assets" / "guests" / f"{shown_guest(guest)}_rest.png"
    if not path.exists() or rise <= 0:
        return image
    with Image.open(path) as opened:
        sprite = opened.convert("RGBA")
    bounds = sprite.getbbox()
    if bounds:
        sprite = sprite.crop(bounds)
    left, top, right, bottom = box
    room_h = bottom - top
    room_w = right - left
    height = min(room_h, int(room_h * max(0.2, rise)))
    width = max(1, int(sprite.width * height / sprite.height))
    if width > room_w:
        width = room_w
        height = max(1, int(sprite.height * width / sprite.width))
    fitted = sprite.resize((width, height), Image.Resampling.LANCZOS)
    x = left + (room_w - width) // 2
    y = bottom - height
    if y < top:
        y = top
    plate = image.convert("RGBA")
    plate.paste(fitted, (x, y), fitted)
    return plate.convert("RGB")


def _wipe(base: Image.Image, cover: Image.Image, step: int, steps: int) -> Image.Image:
    progress = step / max(1, steps)
    eased = progress * progress * (3 - 2 * progress)
    if base.size != cover.size:
        base = base.resize(cover.size, Image.Resampling.LANCZOS)
    image = base.copy()
    width, height = cover.size
    cut = max(1, int(width * eased))
    image.paste(cover.crop((0, 0, cut, height)), (0, 0))
    if 6 < cut < width - 6:
        ImageDraw.Draw(image).line((cut, 0, cut, height), fill=_GOLD, width=6)
    return image
