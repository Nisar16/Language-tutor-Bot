"""One frequent mistake, in two spoken beats.

The wrong Italian is said as a normal sentence, with a wrong icon beside it.
The correct Italian follows at once, with a check beside it. The icon pulses
while that line is spoken. The reason is written and not spoken.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw

from language_tutor.progress import report
from language_tutor.render.compare_board import _paint_title_plate, _stand_guest
from language_tutor.render.dialogue_board import _scene_band
from language_tutor.render.frames import (
    HEIGHT,
    WIDTH,
    _center,
    _draw_board_title,
    _font,
    _wrap,
)
from language_tutor.render.guests import guests_for_lines
from language_tutor.render.places import words_stage
from language_tutor.schema import Lesson, Line

INK = (52, 42, 36)
WRONG = (166, 54, 48)
RIGHT = (28, 110, 62)
GLOSS = (122, 96, 70)
CREAM = (255, 248, 236)
GOLD = (255, 214, 150)
GOLD_INK = (146, 42, 28)
PAPER = (255, 252, 248)
PULSE = (0.86, 1.0, 1.16, 1.08, 1.0)


def mistake_frames(lesson: Lesson, folder: Path, header: str = "", wide: bool = False) -> list[dict]:
    """Say the wrong line, then the correct line, and leave the reason on the card."""
    folder.mkdir(parents=True, exist_ok=True)
    stage, place = words_stage(folder)
    guests = guests_for_lines(f"{lesson.topic}|mistakes", max(1, len(lesson.lines)))
    frames: list[dict] = []
    beat = 0
    for index, line in enumerate(lesson.lines):
        report(f"Drawing mistake {index + 1} of {len(lesson.lines)}.")
        wrong, correct = _sides(line.target)
        guest = guests[index]
        why = _why(line.learning_point)
        english = " ".join(str(line.learner).split())
        spoken_wrong = _spoken(wrong)
        spoken_right = _spoken(correct)
        teaches = _teach_word(wrong, correct)
        samples = _examples(line.example)
        heading = _card_title(lesson.topic, lesson.grammar_focus)
        for step, scale in enumerate(PULSE):
            page = _paint_card(
                stage,
                header,
                wrong,
                "",
                english,
                "",
                guest,
                False,
                scale,
                1.0,
                samples,
                index + 1,
                len(lesson.lines),
                lesson.topic,
                heading,
                wide,
            )
            beat = _store(
                frames,
                folder,
                page,
                beat,
                spoken_wrong if step == 0 else "",
                lesson.target_language,
                place,
                guest,
                2.4,
                "wrong" if step == 0 else "",
                "",
            )
        beat += 1
        for step, scale in enumerate(PULSE):
            page = _paint_card(
                stage,
                header,
                wrong,
                correct,
                english,
                why,
                guest,
                True,
                1.0,
                scale,
                samples,
                index + 1,
                len(lesson.lines),
                lesson.topic,
                heading,
                wide,
            )
            beat = _store(
                frames,
                folder,
                page,
                beat,
                spoken_right if step == 0 else "",
                lesson.target_language,
                place,
                guest,
                2.8,
                "correct" if step == 0 else "",
                teaches if step == 0 else "",
            )
        beat += 1
    return frames


def _store(frames, folder, image, beat, voice, language, place, guest, duration, delivery, teaches) -> int:
    path = folder / f"mistake-beat-{beat:02d}-{len(frames):02d}.png"
    image.save(path)
    frames.append(
        {
            "shot_id": 1,
            "beat": beat,
            "kind": "mistakes",
            "at_sec": 0.3,
            "duration_sec": duration,
            "voice": voice,
            "language": language,
            "path": str(path),
            "gesture": True,
            "speaker_gender": "female",
            "place": place,
            "guest": guest,
            "delivery": delivery,
            "teaches": teaches,
        }
    )
    return beat


def _sides(text: str) -> tuple[str, str]:
    cleaned = " ".join(str(text).split())
    if "||" not in cleaned:
        return "", cleaned
    left, right = cleaned.split("||", 1)
    return left.strip(), right.strip()


def _meanings(text: str) -> tuple[str, str]:
    """The translation of the wrong sentence, then the translation of the correct one."""
    cleaned = " ".join(str(text).split())
    if "||" not in cleaned:
        return cleaned, cleaned
    left, right = [part.strip() for part in cleaned.split("||", 1)]
    return left or right, right or left


def _moment(topic: str, wrong: str, correct: str, english: str):
    """The two people in the place this sentence is about. The picture is the memory hook."""
    from language_tutor.render.dialogue_scene import turn_picture

    lesson = Lesson(
        topic=topic or "talk",
        learner_language="en",
        target_language="it",
        level="A1",
        style="whiteboard",
        mode="dialogue",
        aspect_ratio="9:16",
        grammar_focus="",
        setting=topic or "talk",
        gloss_language="en",
        provider="card",
        lines=[Line(1, "learner", f"{wrong} {correct}", english, topic, 2.4, "target")],
    )
    photo, _caption, _beat = turn_picture(lesson, lesson.lines[0], None)
    return photo


def _spoken(text: str) -> str:
    words = " ".join(str(text).split())
    if not words:
        return ""
    words = words[0].upper() + words[1:]
    if words[-1] not in ".!?":
        words += "."
    return words


def _why(text: str) -> str:
    words = " ".join(str(text).split())
    if not words:
        return ""
    found = re.search(r".+?[.!?]", words)
    if found:
        words = found.group(0).strip()
    parts = words.split()
    if len(parts) > 18:
        words = " ".join(parts[:18])
    return words


def _word(token: str) -> str:
    return "".join(char for char in token.casefold() if char.isalpha())


def _teach_word(wrong: str, correct: str) -> str:
    """The one word the correct line should lift."""
    focus = _focus_words(wrong, correct)
    for part in re.findall(r"[^\s]+", correct):
        if _word(part) in focus:
            return part.strip(".,!?;:…\"'")
    return ""


def _focus_words(wrong: str, correct: str) -> set[str]:
    """The words in the correct line that were not in the wrong one."""
    wrong_words = {_word(part) for part in re.findall(r"[^\s]+", wrong)}
    wrong_words.discard("")
    found = set()
    for part in re.findall(r"[^\s]+", correct):
        key = _word(part)
        if key and key not in wrong_words:
            found.add(key)
    return found


def _paint_card(
    page,
    header,
    wrong,
    correct,
    english,
    why,
    guest,
    show_answer: bool,
    wrong_scale: float,
    answer_scale: float,
    examples: list[str] | None = None,
    number: int = 1,
    total: int = 1,
    topic: str = "",
    heading: str = "",
    wide: bool = False,
):
    """The situation stays still. The sentence changes, and each sentence keeps its translation."""
    if wide:
        return _paint_wide(
            header,
            wrong,
            correct,
            english,
            why,
            show_answer,
            examples,
            number,
            total,
            topic,
            heading,
        )
    samples = examples or []
    wrong_english, right_english = _meanings(english)
    image = page.copy()
    ImageDraw.Draw(image).rectangle((0, 0, WIDTH, HEIGHT), fill=(255, 248, 240))
    _draw_board_title(image, header.strip() or "Lesson")
    _paint_title_plate(image, heading or _card_title(topic, ""))
    draw = ImageDraw.Draw(image)
    _count(draw, number, total, 300)
    photo = _moment(topic, wrong, correct or wrong, right_english or wrong_english)
    picture = (48, 348, WIDTH - 48, 760)
    image = _scene_band(image, photo, picture)
    if not show_answer:
        draw = ImageDraw.Draw(image)
        _band(draw, (48, 788, WIDTH - 48, 1120), (255, 232, 228), WRONG)
        bottom = _line_with_icon(image, wrong, 840, 48, INK, "x", wrong_scale, "", False)
        if wrong_english:
            _plain_line(ImageDraw.Draw(image), wrong_english, bottom + 12, GLOSS, 30)
        return _stand_guest(image, guest, 1160, "center", 400)
    draw = ImageDraw.Draw(image)
    _band(draw, (48, 788, WIDTH - 48, 980), (255, 236, 232), WRONG)
    bottom = _line_with_icon(image, wrong, 808, 30, INK, "x", 0.72, "", False)
    if wrong_english:
        _plain_line(ImageDraw.Draw(image), wrong_english, min(bottom + 4, 920), GLOSS, 24)
    _band(ImageDraw.Draw(image), (48, 1004, WIDTH - 48, 1260), (226, 244, 232), RIGHT)
    bottom = _line_with_icon(image, correct, 1040, 40, RIGHT, "check", answer_scale, wrong, False)
    cursor = bottom + 6
    ink = ImageDraw.Draw(image)
    if right_english:
        _plain_line(ink, right_english, min(cursor, 1188), INK, 26)
        cursor = 1276
    else:
        cursor = 1276
    if why:
        cursor = _reason(ink, why, cursor) + 12
    if samples and cursor < 1500:
        cursor = _more(ink, samples[:2], correct, right_english, cursor)
    guest_top = max(cursor + 8, 1480)
    if guest_top > 1640:
        return image
    return _stand_guest(image, guest, guest_top, "center", 240)


def _paint_wide(header, wrong, correct, english, why, show_answer, examples, number, total, topic, heading):
    """One wide card. The sentences stay together on the left. The situation fills the right."""
    width, height = 1920, 1080
    image = Image.new("RGB", (width, height), (255, 248, 240))
    _draw_board_title(image, header.strip() or "Lesson")
    wrong_english, right_english = _meanings(english)
    photo = _moment(topic, wrong, correct or wrong, right_english or wrong_english)
    image = _scene_band(image, photo, (1048, 248, 1856, 1008))
    draw = ImageDraw.Draw(image)
    left, column = 72, 920
    title = heading or _card_title(topic, "")
    title_font = _font(30, bold=True, kind="ui")
    title_rows = _wrap(draw, title, title_font, column - 80)[:2] or [title]
    pill_h = len(title_rows) * (title_font.size + 6) + 18
    pill_w = min(column - 24, max(draw.textlength(row, font=title_font) for row in title_rows) + 64)
    pill_x = left + (column - pill_w) / 2
    draw.rounded_rectangle((pill_x, 236, pill_x + pill_w, 236 + pill_h), radius=22, fill=(255, 252, 246), outline=(214, 196, 168), width=2)
    cursor = 244
    for row in title_rows:
        _center(draw, row, title_font, int(pill_x), int(pill_w), cursor, INK)
        cursor += title_font.size + 6
    count = _font(22, bold=True, kind="ui")
    _center(draw, f"{number} of {total}", count, left, column, 236 + pill_h + 10, GOLD_INK)
    top = 236 + pill_h + 52
    bottom = 1008
    if not show_answer:
        _wide_band(
            image,
            (left, top, left + column, bottom),
            (255, 232, 228),
            WRONG,
            wrong,
            wrong_english,
            "x",
            40,
            INK,
            "",
        )
        return image
    wrong_h = 168
    _wide_band(
        image,
        (left, top, left + column, top + wrong_h),
        (255, 236, 232),
        WRONG,
        wrong,
        wrong_english,
        "x",
        28,
        INK,
        "",
    )
    correct_top = top + wrong_h + 16
    reason_font = _font(26, bold=True, kind="serif")
    reason_rows = _wrap(draw, why, reason_font, column - 80)[:2] if why else []
    reason_h = (len(reason_rows) * (reason_font.size + 8) + 28) if reason_rows else 0
    reason_top = bottom - reason_h if reason_rows else bottom
    correct_bottom = reason_top - (16 if reason_rows else 0)
    _wide_band(
        image,
        (left, correct_top, left + column, correct_bottom),
        (226, 244, 232),
        RIGHT,
        correct,
        right_english,
        "check",
        36,
        RIGHT,
        wrong,
    )
    if reason_rows:
        ink = ImageDraw.Draw(image)
        ink.rounded_rectangle((left + 8, reason_top, left + column - 8, bottom), radius=22, fill=CREAM, outline=GOLD_INK, width=3)
        line = reason_top + 14
        for row in reason_rows:
            _center(ink, row, reason_font, left + 16, column - 32, line, GOLD_INK)
            line += reason_font.size + 8
    return image


def _wide_band(image, box, fill, edge, text, gloss, kind, size, color, wrong):
    left, top, right, bottom = box
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(box, radius=28, fill=fill, outline=edge, width=4)
    font = _font(size, bold=True, kind="ui")
    gloss_font = _font(max(22, size - 10), bold=False, kind="serif")
    span = right - left - 150
    rows = _marked_rows(draw, text, font, span, _focus_words(wrong, text) if wrong else set())
    gloss_rows = _wrap(draw, gloss, gloss_font, span)[:2] if str(gloss).strip() else []
    block = len(rows) * (font.size + 10) + (12 + len(gloss_rows) * (gloss_font.size + 6) if gloss_rows else 0)
    y = top + max(18, ((bottom - top) - block) / 2)
    icon_y = y + font.size / 2
    _icon(draw, left + 58, icon_y, kind, 1.0)
    text_x = left + 108
    for row in rows:
        x = text_x
        for piece, marked in row:
            width = draw.textlength(piece, font=font)
            if marked and piece.strip():
                draw.rounded_rectangle((x - 6, y - 4, x + width + 6, y + font.size + 6), radius=12, fill=GOLD)
                draw.text((x, y), piece, font=font, fill=GOLD_INK)
            else:
                draw.text((x, y), piece, font=font, fill=color)
            x += width
        y += font.size + 10
    if gloss_rows:
        y += 4
        for row in gloss_rows:
            draw.text((text_x, y), row, font=gloss_font, fill=GLOSS if kind == "x" else INK)
            y += gloss_font.size + 6
    return image


def _marked_rows(draw, text, font, limit, focus: set[str]) -> list[list[tuple[str, bool]]]:
    pieces = re.findall(r"\s+|[^\s]+", str(text)) if text else []
    words = [piece for piece in pieces if _word(piece)]
    hits = [piece for piece in words if _word(piece) in focus]
    if not hits or len(hits) > 3 or len(hits) == len(words):
        focus = set()
    rows: list[list[tuple[str, bool]]] = [[]]
    used = 0.0
    for piece in pieces:
        marked = bool(focus) and _word(piece) in focus
        shown = piece.upper() if marked else piece
        width = draw.textlength(shown, font=font)
        if rows[-1] and used + width > limit:
            rows.append([])
            used = 0.0
            if not piece.strip():
                continue
        rows[-1].append((shown, marked))
        used += width
    return [row for row in rows if row][:3] or [[("", False)]]


def _card_title(topic: str, focus: str) -> str:
    """The subject of these mistakes, such as the train station."""
    generic = {"", "common", "common mistakes", "mistakes", "beginner", "beginner mistakes", "what not to say"}
    chosen = " ".join(str(topic).split())
    if chosen.casefold() in generic:
        chosen = " ".join(str(focus).split()) or chosen or "Mistakes"
    small = {"a", "an", "the", "of", "at", "in", "on", "for", "to", "and"}
    parts = []
    for index, word in enumerate(chosen.split()):
        if index and word.casefold() in small:
            parts.append(word.lower())
        else:
            parts.append(word[:1].upper() + word[1:])
    return " ".join(parts)


def _examples(text: str) -> list[str]:
    return [part.strip() for part in str(text).split("||") if part.strip()][:3]


def _band(draw, box: tuple[int, int, int, int], fill: tuple[int, int, int], edge: tuple[int, int, int]) -> None:
    draw.rounded_rectangle(box, radius=32, fill=fill, outline=edge, width=4)


def _tag(draw, text: str, y: int, color: tuple[int, int, int]) -> None:
    font = _font(22, bold=True, kind="ui")
    _center(draw, text, font, 80, WIDTH - 160, y, color)


def _count(draw, number: int, total: int, y: int) -> None:
    font = _font(22, bold=True, kind="ui")
    _center(draw, f"{number} of {total}", font, 80, WIDTH - 160, y, GOLD_INK)


def _more(draw, samples: list[str], correct: str, english: str, y: int) -> int:
    font = _font(24, bold=True, kind="ui")
    _center(draw, "TRY THESE TOO", font, 88, WIDTH - 176, y, GOLD_INK)
    cursor = y + font.size + 10
    body = _font(30, bold=True, kind="serif")
    for sample in samples:
        width = min(WIDTH - 180, draw.textlength(sample, font=body) + 48)
        left = (WIDTH - width) / 2
        draw.rounded_rectangle((left, cursor - 6, left + width, cursor + body.size + 10), radius=16, fill=CREAM)
        _center(draw, sample, body, 88, WIDTH - 176, cursor, INK)
        cursor += body.size + 22
    return cursor


def _line_with_icon(image, text: str, y: int, size: int, color, kind: str, scale: float, wrong: str, strike: bool = False) -> int:
    """A fixed slot keeps the sentence still while the icon beside it pulses."""
    draw = ImageDraw.Draw(image)
    font = _font(size, bold=True, kind="ui")
    slot = 92
    limit = WIDTH - 200 - slot
    focus = _focus_words(wrong, text) if wrong else set()
    pieces = re.findall(r"\s+|[^\s]+", text) if text else []
    words = [piece for piece in pieces if _word(piece)]
    hits = [piece for piece in words if _word(piece) in focus]
    if not hits or len(hits) > 3 or len(hits) == len(words):
        focus = set()
    rows: list[list[tuple[str, bool]]] = [[]]
    used = 0.0
    for piece in pieces:
        marked = bool(focus) and _word(piece) in focus
        shown = piece.upper() if marked else piece
        width = draw.textlength(shown, font=font)
        if rows[-1] and used + width > limit:
            rows.append([])
            used = 0.0
            if not piece.strip():
                continue
        rows[-1].append((shown, marked))
        used += width
    rows = [row for row in rows if row][:2] or [[("", False)]]
    text_w = max(sum(draw.textlength(piece, font=font) for piece, _mark in row) for row in rows)
    line_h = font.size + 16
    origin = (WIDTH - (slot + 18 + text_w)) / 2
    text_x = origin + slot + 18
    if kind == "check":
        band = len(rows) * line_h + 10
        draw.rounded_rectangle(
            (text_x - 20, y - 16, text_x + text_w + 20, y + band),
            radius=26,
            fill=(232, 246, 236),
        )
    _icon(draw, origin + slot / 2, y + font.size / 2, kind, scale)
    cursor = y
    for row in rows:
        x = text_x
        for piece, marked in row:
            width = draw.textlength(piece, font=font)
            if marked and piece.strip():
                draw.rounded_rectangle(
                    (x - 6, cursor - 6, x + width + 6, cursor + font.size + 8),
                    radius=12,
                    fill=GOLD,
                )
                draw.text((x, cursor), piece, font=font, fill=GOLD_INK)
            else:
                draw.text((x, cursor), piece, font=font, fill=color)
            x += width
        cursor += line_h
    if strike and text_w:
        mid = y + font.size * 0.55
        draw.line((text_x, mid, text_x + text_w, mid), fill=WRONG, width=4)
    return cursor


def _icon(draw, cx: float, cy: float, kind: str, scale: float) -> None:
    radius = 30 * scale
    if scale > 1.02:
        ring = radius + 10
        draw.ellipse((cx - ring, cy - ring, cx + ring, cy + ring), outline=WRONG if kind == "x" else RIGHT, width=4)
    color = WRONG if kind == "x" else RIGHT
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=color)
    inset = radius * 0.42
    if kind == "check":
        draw.line((cx - inset, cy, cx - inset * 0.15, cy + inset * 0.75), fill=PAPER, width=max(5, int(radius // 5)))
        draw.line((cx - inset * 0.15, cy + inset * 0.75, cx + inset, cy - inset * 0.65), fill=PAPER, width=max(5, int(radius // 5)))
        return
    draw.line((cx - inset, cy - inset, cx + inset, cy + inset), fill=PAPER, width=max(5, int(radius // 5)))
    draw.line((cx + inset, cy - inset, cx - inset, cy + inset), fill=PAPER, width=max(5, int(radius // 5)))


def _plain_line(draw, text: str, y: int, color, size: int) -> None:
    font = _font(size, bold=True, kind="serif" if size < 40 else "ui")
    width = WIDTH - 176
    rows = _wrap(draw, text, font, width)[:2] or [""]
    cursor = y
    for row in rows:
        _center(draw, row, font, 88, width, cursor, color)
        cursor += font.size + 8


def _reason(draw, text: str, y: int) -> int:
    font = _font(30, bold=True, kind="serif")
    rows = _wrap(draw, text, font, WIDTH - 220)[:2]
    height = len(rows) * (font.size + 8) + 28
    top = y
    draw.rounded_rectangle((90, top, WIDTH - 90, top + height), radius=22, fill=CREAM, outline=GOLD_INK, width=3)
    cursor = top + 14
    for row in rows:
        _center(draw, row, font, 110, WIDTH - 220, cursor, GLOSS)
        cursor += font.size + 8
    return top + height
