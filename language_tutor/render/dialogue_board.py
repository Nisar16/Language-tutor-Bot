"""A conversation card: the line, its meaning, and a new picture for that moment.

The voice is only the spoken sentence. The English and the note stay on the card.
The picture is an animated scene, and it changes as the talk moves on.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from language_tutor.progress import report
from language_tutor.render.dialogue_scene import scene_for, turn_picture
from language_tutor.render.frames import (
    HEIGHT,
    WIDTH,
    _board_page,
    _draw_board_title,
    _font,
    _page_span,
    _soft_panel,
    _wrap,
)
from language_tutor.schema import Lesson, Line, Storyboard

INK = (52, 42, 36)
POP = (20, 96, 230)
GLOSS = (122, 96, 70)
WARM = (166, 54, 48)
MEANING = (58, 44, 34)
_GLOSS = re.compile(r"\s*\([^)]{0,48}=[^)]{0,48}\)")
SIDE = 76
PHOTO_BOTTOM = 1808


def dialogue_frames(
    lesson: Lesson,
    storyboard: Storyboard,
    folder: Path,
    header: str,
    gender: str = "female",
    with_photo: bool = True,
    headline: str = "",
    wide: bool = False,
) -> list[dict]:
    """One card per spoken turn. Each line gets the picture of that moment."""
    del gender
    scene = scene_for(lesson)
    lines = {line.index: line for line in lesson.lines}
    names = {character.id: character.name for character in lesson.characters}
    turns = [shot for shot in storyboard.shots if shot.line_indexes and shot.kind != "quiz"]
    frames: list[dict] = []
    previous: Line | None = None
    history: list[Line] = []
    previous_beat: int | None = None
    total = len(turns)
    for count, shot in enumerate(turns, start=1):
        line = lines.get(shot.line_indexes[0])
        if line is None:
            continue
        report(f"Drawing line {count} of {total}.")
        photo = None
        beat = -1
        if with_photo:
            photo, _caption, beat = turn_picture(lesson, line, previous_beat)
        image = _paint_turn(
            lesson, line, previous, names, count, total, header, photo, scene.title, headline, wide, history
        )
        path = folder / f"shot-{shot.shot_id:02d}.png"
        image.save(path)
        spoken = line.target.strip() or line.learner.strip()
        frames.append(
            {
                "shot_id": shot.shot_id,
                "beat": 1,
                "kind": "dialogue",
                "at_sec": 0.0,
                "duration_sec": line.duration_sec or shot.duration_sec,
                "voice": spoken,
                "language": lesson.target_language if line.target.strip() else lesson.learner_language,
                "speaker_gender": "male" if line.speaker == "learner" else "female",
                "path": str(path),
            }
        )
        previous = line
        history.append(line)
        previous_beat = beat
    return frames


def _paint_turn(
    lesson: Lesson,
    line: Line,
    previous: Line | None,
    names: dict[str, str],
    count: int,
    total: int,
    header: str,
    photo: Image.Image | None,
    place: str,
    headline: str = "",
    wide: bool = False,
    history: list[Line] | None = None,
) -> Image.Image:
    del names
    if wide:
        return _paint_wide(lesson, line, history or [], count, total, header, photo, place, headline)
    image = _board_page()
    _draw_board_title(image, "")
    card_top = _title_lockup(image, headline.strip() or header.strip(), _subject(place, lesson.topic), count, total)
    scratch = ImageDraw.Draw(image)
    note = " ".join(line.learning_point.split())
    show_note = bool(note) and note.lower() not in {line.target.strip().lower(), line.learner.strip().lower()}
    content = 28
    if previous is not None:
        content += _earlier_height(scratch, previous)
    content += _current_height(scratch, line)
    if show_note:
        content += 12 + _note_height(scratch, note)
    room = (PHOTO_BOTTOM - 640 - 24) - card_top
    if previous is not None and content > room:
        previous = None
        content = 28 + _current_height(scratch, line)
        if show_note:
            content += 12 + _note_height(scratch, note)
    panel_bottom = card_top + content
    photo_top = panel_bottom + 24
    if PHOTO_BOTTOM - photo_top < 640:
        photo_top = PHOTO_BOTTOM - 640
        panel_bottom = photo_top - 24
    panel = (SIDE, card_top, WIDTH - SIDE, panel_bottom)
    photo_box = (SIDE, photo_top, WIDTH - SIDE, PHOTO_BOTTOM)
    image = _soft_panel(image, panel)
    draw = ImageDraw.Draw(image)
    cursor = card_top + 18
    if previous is not None:
        cursor = _earlier(draw, previous, cursor)
    cursor = _current(draw, line, cursor)
    note_top = cursor + 12
    if show_note and note_top + 56 <= panel_bottom - 12:
        _note(draw, note, note_top, panel_bottom - 16)
    return _scene_band(image, photo, photo_box)


def _paint_wide(
    lesson: Lesson,
    line: Line,
    history: list[Line],
    count: int,
    total: int,
    header: str,
    photo: Image.Image | None,
    place: str,
    headline: str,
) -> Image.Image:
    """A 16:9 lesson. The talk so far is on the left. The picture is this moment."""
    image = _board_page(1920, 1080)
    _draw_board_title(image, "")
    draw = ImageDraw.Draw(image)
    title = _as_title(lesson.topic) or _subject(place, lesson.topic)
    kicker = " ".join((headline or header).split())
    if kicker and kicker.lower() != title.lower():
        _centered_span(draw, kicker, _font(18, bold=True), 72, 280, 1600, (148, 108, 58))
    size = 40
    font = _font(size, bold=True, kind="serif")
    while size > 26 and draw.textlength(title, font=font) > 1200:
        size -= 2
        font = _font(size, bold=True, kind="serif")
    _centered_span(draw, title, font, 100, 280, 1600, (92, 28, 36))
    _centered_span(draw, f"{count} of {total}", _font(18, bold=True), 156, 280, 1600, GLOSS)
    draw = ImageDraw.Draw(image)
    aim = _aim_text(lesson.grammar_focus, title)
    ordered = list(lesson.lines) or ([item for item in history if item.index != line.index] + [line])
    extra = 70 if aim else 0
    text_size = 32
    pages = _dialogue_pages(draw, ordered, text_size, extra)
    index = next((number for number, item in enumerate(ordered) if item.index == line.index), len(ordered) - 1)
    start, end, page_no = _page_span(pages, index)
    spoken = ordered[start : index + 1]
    while text_size > 22 and _script_height(draw, spoken, line, text_size) + extra > 760:
        text_size -= 2
    if len(pages) > 1:
        _centered_span(draw, f"{page_no} of {len(pages)}", _font(18, bold=True), 188, 72, 988, (146, 42, 28))
    block = _script_height(draw, spoken, line, text_size) + extra
    cursor = 230 if page_no > 1 or block > 620 else 230 + (760 - block) // 2
    block_top = cursor
    if aim:
        cursor = _aim_line(draw, aim, cursor)
    for item in spoken:
        cursor = _script_line(draw, item, cursor, text_size, item.index == line.index)
    photo_top = 214 if cursor > 900 else block_top
    photo_bottom = 1032 if cursor > 900 else min(1032, max(cursor + 8, photo_top + 520))
    return _scene_band(image, photo, (1048, photo_top, 1872, photo_bottom))


def _dialogue_pages(draw: ImageDraw.ImageDraw, lines: list[Line], size: int, extra: int) -> list[tuple[int, int]]:
    """Each page starts at the top with the next line that no longer fits."""
    if not lines:
        return [(0, 0)]
    heights = [_script_block(draw, item, size, True) + 10 for item in lines]
    room = 760 - extra
    pages: list[tuple[int, int]] = []
    start = 0
    while start < len(lines):
        end = start + 1
        used = heights[start]
        while end < len(lines) and used + heights[end] <= room:
            used += heights[end]
            end += 1
        pages.append((start, end))
        start = end
    return pages


def _aim_text(focus: str, title: str) -> str:
    text = " ".join(focus.split())
    if len(text.split()) < 4 or text.lower() == title.lower():
        return ""
    return text


def _aim_line(draw: ImageDraw.ImageDraw, text: str, top: int) -> int:
    font = _font(22, kind="serif")
    rows = _wrap(draw, text, font, 860)[:2]
    height = 16 + len(rows) * 28
    draw.rounded_rectangle((72, top, 988, top + height), radius=14, fill=(255, 246, 230), outline=(214, 176, 120), width=2)
    y = top + 8
    for row in rows:
        draw.text((92, y), row, font=font, fill=(92, 62, 36))
        y += 28
    return top + height + 14


def _script_height(draw: ImageDraw.ImageDraw, lines: list[Line], current: Line, size: int) -> int:
    total = 0
    for item in lines:
        total += _script_block(draw, item, size, item.index == current.index) + 10
    return total


def _script_block(draw: ImageDraw.ImageDraw, line: Line, size: int, current: bool) -> int:
    face = _font(size + (6 if current else 0), bold=current, kind="serif")
    gloss = _font(max(16, size - 6), kind="serif")
    italian = " ".join(line.target.split()) or " ".join(line.learner.split())
    english = _plain_english(line.learner)
    rows = _wrap(draw, italian, face, 860)[:2]
    meaning = _wrap(draw, english, gloss, 860)[:2] if english and english.lower() != italian.lower() else []
    return 14 + len(rows) * (face.size + 4) + len(meaning) * (gloss.size + 2) + 8


def _script_line(draw: ImageDraw.ImageDraw, line: Line, top: int, size: int, current: bool) -> int:
    face = _font(size + (6 if current else 0), bold=current, kind="serif")
    gloss = _font(max(16, size - 6), kind="serif")
    italian = " ".join(line.target.split()) or " ".join(line.learner.split())
    english = _plain_english(line.learner)
    rows = _wrap(draw, italian, face, 860)[:2]
    meaning = _wrap(draw, english, gloss, 860)[:2] if english and english.lower() != italian.lower() else []
    height = _script_block(draw, line, size, current)
    fill = (255, 252, 247) if current else (248, 244, 236)
    ink = _accent(line.speaker) if current else (186, 168, 148)
    draw.rounded_rectangle((72, top, 988, top + height), radius=16, fill=fill, outline=ink, width=3 if current else 1)
    draw.rectangle((72, top + 10, 80, top + height - 10), fill=_accent(line.speaker))
    y = top + 8
    italian_ink = INK if current else (90, 74, 62)
    for row in rows:
        draw.text((96, y), row, font=face, fill=italian_ink)
        y += face.size + 4
    for row in meaning:
        draw.text((96, y), row, font=gloss, fill=MEANING if current else GLOSS)
        y += gloss.size + 2
    return top + height + 10


def _centered_span(draw, text: str, font, y: int, left: int, right: int, fill) -> None:
    used = draw.textlength(text, font=font)
    draw.text((left + max(0, (right - left - used) / 2), y), text, font=font, fill=fill)


def _subject(place: str, topic: str) -> str:
    """The thing this conversation is about, such as the railway."""
    place = " ".join(place.split())
    topic = " ".join(topic.split())
    if place and place.lower() not in {"the conversation", "dialogue"}:
        return _as_title(place)
    return _as_title(topic or place or "Dialogue")


def _as_title(text: str) -> str:
    small = {"a", "an", "the", "of", "at", "in", "on", "for"}
    words = text.split()
    titled = []
    for index, word in enumerate(words):
        if index and word.lower() in small:
            titled.append(word.lower())
        else:
            titled.append(word[:1].upper() + word[1:])
    return " ".join(titled)


def _title_lockup(image: Image.Image, kicker: str, title: str, count: int, total: int) -> int:
    """The conversation topic is the centered title. Names stay off the page."""
    draw = ImageDraw.Draw(image)
    y = 196
    eyebrow = " ".join(kicker.split())
    if eyebrow and eyebrow.lower() != title.lower():
        font = _font(20, bold=True)
        _centered(draw, eyebrow, font, y, (148, 108, 58))
        y += 32
    words = " ".join(title.split()) or "Dialogue"
    size = 52
    font = _font(size, bold=True, kind="serif")
    while size > 34 and draw.textlength(words, font=font) > WIDTH - 180:
        size -= 2
        font = _font(size, bold=True, kind="serif")
    _centered(draw, words, font, y, (92, 28, 36))
    y += font.size + 16
    rule = 88
    draw.line(((WIDTH - rule) / 2, y, (WIDTH + rule) / 2, y), fill=(186, 120, 42), width=4)
    y += 14
    mark = f"{count} of {total}"
    _centered(draw, mark, _font(18, bold=True), y, GLOSS)
    return y + 42


def _centered(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, y: int, fill: tuple[int, int, int]) -> None:
    used = draw.textlength(text, font=font)
    draw.text(((WIDTH - used) / 2, y), text, font=font, fill=fill)


def _plain_english(text: str) -> str:
    """The sentence only. A trailing gloss such as (provo = I try) stays off the card."""
    return " ".join(_GLOSS.sub(" ", text).split())


def _accent(speaker: str) -> tuple[int, int, int]:
    return POP if speaker == "learner" else (166, 78, 48)


def _wrap_width(edge: int | None, portrait: int) -> int:
    if edge is None:
        return portrait
    return max(240, edge - 180)


def _earlier_height(draw: ImageDraw.ImageDraw, line: Line, edge: int | None = None) -> int:
    font = _font(28, kind="serif")
    small = _font(24, kind="serif")
    room = _wrap_width(edge, 760)
    rows = _wrap(draw, " ".join(line.target.split()), font, room)[:1]
    gloss = _wrap(draw, _plain_english(line.learner), small, room)[:1]
    return 16 + len(rows) * 36 + len(gloss) * 30 + 14


def _current_height(draw: ImageDraw.ImageDraw, line: Line, edge: int | None = None) -> int:
    italian = " ".join(line.target.split()) or " ".join(line.learner.split())
    english = _plain_english(line.learner)
    face = _font(54, bold=True, kind="serif")
    gloss = _font(32, kind="serif")
    room = _wrap_width(edge, 780)
    rows = _wrap(draw, italian, face, room)[:2]
    meaning = _wrap(draw, english, gloss, room)[:2] if english and english != italian else []
    return 28 + len(rows) * 62 + len(meaning) * 40


def _note_height(draw: ImageDraw.ImageDraw, text: str) -> int:
    rows = _wrap(draw, " ".join(text.split()), _font(28, kind="serif"), 760)[:2]
    return 24 + len(rows) * 36


def _earlier(draw: ImageDraw.ImageDraw, line: Line, top: int, edge: int | None = None) -> int:
    font = _font(28, kind="serif")
    small = _font(24, kind="serif")
    italian = " ".join(line.target.split())
    english = _plain_english(line.learner)
    room = _wrap_width(edge, 760)
    rows = _wrap(draw, italian, font, room)[:1]
    gloss = _wrap(draw, english, small, room)[:1]
    height = _earlier_height(draw, line, edge)
    right = WIDTH - 108 if edge is None else edge
    draw.rounded_rectangle((108, top, right, top + height), radius=18, fill=(248, 244, 236), outline=(226, 214, 196), width=2)
    draw.rectangle((108, top + 12, 116, top + height - 12), fill=_accent(line.speaker))
    y = top + 12
    for row in rows:
        draw.text((132, y), row, font=font, fill=(72, 58, 46))
        y += 34
    for row in gloss:
        draw.text((132, y), row, font=small, fill=(110, 90, 72))
        y += 28
    return top + height + 14


def _current(draw: ImageDraw.ImageDraw, line: Line, top: int, edge: int | None = None) -> int:
    italian = " ".join(line.target.split()) or " ".join(line.learner.split())
    english = _plain_english(line.learner)
    face = _font(54, bold=True, kind="serif")
    gloss = _font(32, kind="serif")
    room = _wrap_width(edge, 780)
    rows = _wrap(draw, italian, face, room)[:2]
    meaning = _wrap(draw, english, gloss, room)[:2] if english and english != italian else []
    height = _current_height(draw, line, edge)
    ink = _accent(line.speaker)
    right = WIDTH - 108 if edge is None else edge
    draw.rounded_rectangle((108, top, right, top + height), radius=22, fill=(255, 252, 247), outline=ink, width=3)
    draw.rectangle((108, top + 16, 118, top + height - 16), fill=ink)
    y = top + 16
    for row in rows:
        draw.text((136, y), row, font=face, fill=INK)
        y += 60
    for row in meaning:
        draw.text((136, y + 2), row, font=gloss, fill=MEANING)
        y += 38
    return top + height


def _note(draw: ImageDraw.ImageDraw, text: str, top: int, limit: int, edge: int | None = None) -> None:
    font = _font(28, kind="serif")
    room = _wrap_width(edge, 760)
    rows = [row for row in _wrap(draw, text, font, room)[:2] if row.strip()]
    if not rows:
        return
    height = _note_height(draw, text)
    bottom = min(top + height, limit)
    if bottom - top < 48:
        return
    right = WIDTH - 150 if edge is None else edge
    draw.rounded_rectangle((112, top, right, bottom), radius=16, fill=(255, 248, 236), outline=(186, 146, 88), width=2)
    draw.rectangle((128, top + 14, 136, bottom - 14), fill=WARM)
    y = top + 12
    for row in rows:
        if y + font.size > bottom - 8:
            break
        draw.text((152, y), row, font=font, fill=INK)
        y += 34


def _scene_band(image: Image.Image, photo: Image.Image | None, box: tuple[int, int, int, int]) -> Image.Image:
    """The lower picture is this moment, with no caption written on it."""
    plate = image.convert("RGBA")
    left, top, right, bottom = box
    if photo is None:
        ImageDraw.Draw(plate).rounded_rectangle(box, radius=28, fill=(232, 214, 186, 255))
        return plate.convert("RGB")
    scale = max((right - left) / photo.width, (bottom - top) / photo.height)
    resized = photo.resize((round(photo.width * scale), round(photo.height * scale)), Image.Resampling.LANCZOS)
    crop_x = max(0, (resized.width - (right - left)) // 2)
    crop_y = max(0, (resized.height - (bottom - top)) // 3)
    fitted = resized.crop((crop_x, crop_y, crop_x + (right - left), crop_y + (bottom - top)))
    mask = Image.new("L", fitted.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, fitted.width, fitted.height), radius=28, fill=255)
    plate.paste(fitted, (left, top), mask)
    return plate.convert("RGB")
