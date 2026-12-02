"""Two sides of one comparison, on one card.

The topic is a plain request, such as "lavorare present and past" or
"andare vs venire". Italian is spoken. English stays under each side.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from language_tutor.dialogue.compare_pairs import (
    _BASE,
    _PAST_EN,
    _english_past,
    _english_present,
    _future_forms,
    _present_forms,
    read_plan,
)
from language_tutor.progress import report
from language_tutor.render.frames import (
    HEIGHT,
    WIDTH,
    _center,
    _draw_board_title,
    _font,
    _soft_panel,
    _wrap,
)
from language_tutor.render.guests import guests_for_lines, pick_guest, seat_guest, shown_guest
from language_tutor.render.places import words_stage
from language_tutor.schema import Lesson, Line

INK = (52, 42, 36)
POP = (20, 96, 230)
GLOSS = (122, 96, 70)
TRANSLATION = (42, 34, 28)
WARM = (166, 54, 48)
BAND = (226, 236, 255)


def compare_frames(lesson: Lesson, folder: Path, header: str = "", gender: str = "male", wide: bool = False) -> list[dict]:
    """Hook, the real difference, then one example at a time, then the mix-up and the line to keep."""
    plan = read_plan(lesson)
    sides = _sides(lesson)
    rows = [_pair_row(line) for line in lesson.lines]
    rows = [row for row in rows if row[0] or row[1]]
    if plan.template == "sentence":
        return _present_past_frames(lesson, folder, header, sides, rows, plan, gender)
    if plan.template == "situation":
        return _situation_frames(lesson, folder, header, sides, rows, plan, gender, wide)
    rows = rows[:4]
    steps: list[tuple] = [
        ("hook", plan.hook, lesson.learner_language, None),
        ("rule", plan.difference, lesson.learner_language, None),
    ]
    for index, row in enumerate(rows):
        steps.append(("row", _say([row[0], row[1]]), lesson.target_language, index))
    steps.append(("mistake", plan.mistake, lesson.learner_language, None))
    steps.append(("takeaway", plan.takeaway, lesson.learner_language, None))
    frames: list[dict] = []
    stage, place = words_stage(folder)
    report(f"Drawing a {plan.template} comparison.")
    for beat, (kind, voice, language, row_index) in enumerate(steps):
        if kind == "row":
            report(f"Drawing pair {row_index + 1} of {len(rows)}.")
        guest = pick_guest(f"{lesson.topic}|{voice}") if kind == "row" else ""
        image = _paint_step(header, sides, rows, plan.template, kind, row_index, gender, plan, stage, guest)
        path = folder / f"compare-beat-{beat:02d}.png"
        image.save(path)
        frame = _frame(lesson, beat, voice, path, language)
        frame["place"] = place
        frame["guest"] = guest
        frames.append(frame)
    return frames


def _frame(lesson: Lesson, beat: int, voice: str, path: Path, language: str) -> dict:
    return {
        "shot_id": 1,
        "beat": beat,
        "kind": "compare",
        "at_sec": 0.3,
        "duration_sec": 2.8,
        "voice": voice,
        "language": language or lesson.target_language,
        "path": str(path),
    }


def _store(frames, lesson, folder, image, beat, voice, language, gender, place, guest, duration) -> int:
    path = folder / f"compare-beat-{beat:02d}.png"
    image.save(path)
    frames.append(
        {
            "shot_id": 1,
            "beat": beat,
            "kind": "compare",
            "at_sec": 0.3,
            "duration_sec": duration,
            "voice": voice,
            "language": language,
            "path": str(path),
            "gesture": True,
            "speaker_gender": gender,
            "place": place,
            "guest": guest,
        }
    )
    return beat + 1


def _push_talk(frames, lesson, folder, header, stage, place, beat, kicker, text, gender, duration, pp: bool = False) -> int:
    image = _paint_talk(stage, header, kicker, text, gender, pp)
    return _store(frames, lesson, folder, image, beat, _say([text]), lesson.learner_language, gender, place, "", duration)


def _push_example(frames, lesson, folder, image, beat, voice, gender, place, guest) -> int:
    return _store(frames, lesson, folder, image, beat, voice, lesson.target_language, gender, place, guest, 2.8)


def _close_with_choice(frames, lesson, folder, header, stage, place, beat, plan, gender, question, options, correct, pp: bool = False):
    beat = _push_talk(frames, lesson, folder, header, stage, place, beat, "Easy to mix up", plan.mistake, gender, 3.6, pp)
    challenge = _paint_choice(stage, header, question, options, None, gender, pp)
    beat = _store(
        frames, lesson, folder, challenge, beat, _say(["Your turn.", question]),
        lesson.learner_language, gender, place, "", 4.8,
    )
    answer = _paint_choice(stage, header, plan.takeaway, options, correct, gender, pp)
    _store(frames, lesson, folder, answer, beat, _say([plan.takeaway]), lesson.learner_language, gender, place, "", 3.4)
    return frames


def _paint_talk(page, header, kicker, text, gender, pp: bool = False) -> Image.Image:
    image = page.copy()
    _draw_board_title(image, header.strip() or "Lesson")
    if pp:
        _paint_pp_title(image)
    image = _soft_panel(image, (48, 300, WIDTH - 48, 760))
    draw = ImageDraw.Draw(image)
    _kicker_chip(draw, kicker, 340)
    _paint_note(draw, text, 450, 42)
    return _paste_teacher(image, gender, 760)


def _paint_choice(page, header, lead, options, picked, gender, pp: bool = False) -> Image.Image:
    image = page.copy()
    _draw_board_title(image, header.strip() or "Lesson")
    if pp:
        _paint_pp_title(image)
    image = _soft_panel(image, (48, 300, WIDTH - 48, 1140))
    draw = ImageDraw.Draw(image)
    _kicker_chip(draw, "Your turn" if picked is None else "Remember", 332)
    _paint_note(draw, lead, 410, 32)
    font = _font(34, bold=True, kind="ui")
    marks = ("A", "B")
    for index, option in enumerate(list(options)[:2]):
        top = 620 + index * 200
        box = (88, top, WIDTH - 88, top + 170)
        chosen = picked == index
        quiet = picked is not None and not chosen
        outline = (36, 140, 72) if chosen else (214, 198, 174)
        fill = (226, 244, 232) if chosen else ((255, 250, 244) if not quiet else (244, 240, 234))
        draw.rounded_rectangle(box, radius=22, fill=fill, outline=outline, width=6 if chosen else 2)
        ink = (36, 120, 64) if chosen else ((150, 140, 128) if quiet else (WARM if index == 0 else POP))
        _center(draw, f"{marks[index]}   {option}", font, box[0] + 16, box[2] - box[0] - 32, top + 52, ink)
    return _paste_teacher(image, gender, 1140)


def _kicker_chip(draw, text: str, y: int) -> None:
    font = _font(26, bold=True, kind="ui")
    used = draw.textlength(text, font=font)
    width = used + 48
    left = (WIDTH - width) / 2
    draw.rounded_rectangle((left, y, left + width, y + font.size + 18), radius=16, fill=(255, 214, 150))
    _center(draw, text, font, int(left), int(width), y + 8, (146, 42, 28))


def _paint_step(header, sides, rows, template, kind, row_index, gender, plan, page, guest: str = "") -> Image.Image:
    image = page.copy()
    _draw_board_title(image, header.strip() or "Lesson")
    draw = ImageDraw.Draw(image)
    card = (56, 280, WIDTH - 56, 1320 if guest else 1500)
    image = _soft_panel(image, card)
    draw = ImageDraw.Draw(image)
    if kind == "hook":
        _paint_titles(draw, sides, 340)
        _paint_note(draw, plan.hook, 620, 40)
    elif kind == "rule":
        _paint_titles(draw, sides, 330)
        _paint_glosses(draw, sides, 470)
        _paint_note(draw, plan.difference, 620, 36)
    elif kind == "mistake":
        _paint_kicker(draw, "Easy to mix up", 360)
        _paint_note(draw, plan.mistake, 480, 40)
    elif kind == "takeaway":
        _paint_kicker(draw, "Remember", 360)
        _paint_note(draw, plan.takeaway, 480, 44)
    elif template == "situation":
        _paint_situation(draw, sides, rows[row_index])
    elif template == "sentence":
        _paint_tense_chart(draw, sides, rows, row_index)
    elif template == "intention":
        _paint_intention(draw, sides, rows[row_index])
    elif template == "overlap":
        _paint_overlap(draw, sides, rows[row_index], plan.difference)
    else:
        _paint_table(draw, sides, rows, row_index)
    if kind == "row":
        _paint_fact(draw, plan.difference)
    if guest:
        seat_guest(image, guest, "rest")
        return image
    return _paste_teacher(image, gender, card[3])


def _paint_titles(draw, sides, y: int) -> None:
    left_x, col_w, gutter = 76, 430, 68
    right_x = left_x + col_w + gutter
    title_font = _font(52, kind="ui")
    end_font = _font(52, bold=True, kind="ui")
    split = _ending_split(sides[0], sides[1])
    _paint_heading(draw, sides[0], left_x, col_w, y, title_font, end_font, WARM, split, 0)
    _paint_heading(draw, sides[1], right_x, col_w, y, title_font, end_font, POP, split, 1)
    _center(draw, "vs", _font(22, bold=True), left_x + col_w, gutter, y + 14, GLOSS)


def _paint_glosses(draw, sides, y: int) -> None:
    left_x, col_w, gutter = 76, 430, 68
    font = _font(28, kind="serif")
    if sides[2]:
        _center(draw, sides[2], font, left_x, col_w, y, TRANSLATION)
    if sides[3]:
        _center(draw, sides[3], font, left_x + col_w + gutter, col_w, y, TRANSLATION)


def _paint_kicker(draw, text: str, y: int) -> None:
    _center(draw, text, _font(28, bold=True), 88, WIDTH - 176, y, POP)


def _paint_note(draw, text: str, y: int, size: int) -> None:
    font = _font(size, kind="serif")
    lines = _wrap(draw, text, font, WIDTH - 220)[:4]
    cursor = y
    for line in lines:
        _center(draw, line, font, 88, WIDTH - 176, cursor, INK)
        cursor += font.size + 12


def _paint_situation(draw, sides, row) -> None:
    left, right, left_en, right_en = row
    _paint_titles(draw, sides, 320)
    _panel_sentence(draw, 88, 460, 430, left, left_en, WARM, right, toward=True)
    _panel_sentence(draw, 562, 460, 430, right, right_en, POP, left, toward=False)


def _paint_fact(draw: ImageDraw.ImageDraw, text: str) -> None:
    """The one fact that makes this pair its own video, kept on the example."""
    fact = _fact_line(text)
    if not fact:
        return
    font = _font(24, bold=True)
    used = draw.textlength(fact, font=font)
    width = min(WIDTH - 180, used + 36)
    left = (WIDTH - width) / 2
    top = 1188
    draw.rounded_rectangle((left, top, left + width, top + font.size + 16), radius=12, fill=(255, 214, 150))
    _center(draw, fact, font, int(left), int(width), top + 6, (146, 42, 28))


def _fact_line(text: str) -> str:
    cleaned = " ".join(str(text).split())
    for mark in ".!?":
        if mark in cleaned:
            cleaned = cleaned.split(mark)[0]
            break
    words = cleaned.split()
    if len(words) > 12:
        cleaned = " ".join(words[:12])
    return cleaned


def _situation_frames(lesson, folder, header, sides, rows, plan, gender: str, wide: bool = False) -> list[dict]:
    """Both words, their English, and their differences stay on the card. Only the words are said, then the examples."""
    del gender
    report("Drawing a situation comparison.")
    frames: list[dict] = []
    stage, place = words_stage(folder)
    left = _shown_word(sides[0] or "Venire")
    right = _shown_word(sides[1] or "Andare")
    title = f"{left} vs {right}"
    glosses = _situation_glosses(lesson, left, right, sides)
    uses = _pair_uses(lesson, left, right, plan)
    beat = 0
    pair = guests_for_lines(f"{lesson.topic}|situation", 2)
    words = (left, right)
    photo = None
    if wide:
        from language_tutor.render.places import place_photo

        photo = place_photo(place)
    for index, guest in enumerate(pair):
        if wide:
            card = _paint_situation_wide(header, left, right, glosses, uses, index, photo, pair)
        else:
            card = _paint_usages(stage, header, title, left, right, glosses, uses, pair, live=index)
        beat = _store(
            frames, lesson, folder, card, beat, _say([words[index]]),
            lesson.target_language, "female", place, guest, 1.7,
        )
    shown = _two_examples(rows)
    if shown:
        report("Drawing both examples together.")
        keys = (_recap_value(lesson, "left_key"), _recap_value(lesson, "right_key"))
        for row in shown:
            for spoken, guest in enumerate(pair):
                if wide:
                    image = _paint_situation_wide(
                        header, left, right, glosses, uses, spoken, photo, pair, example=row,
                    )
                else:
                    image = _paint_parallel(header, sides, [row], spoken, stage, keys, pair, title, uses)
                beat = _push_example(frames, lesson, folder, image, beat, _say([row[spoken]]), "female", place, guest)
    return frames


def _situation_glosses(lesson: Lesson, left: str, right: str, sides) -> tuple[str, str]:
    """The English under each word. A missing gloss falls back to the word list."""
    found = [_short_gloss(sides[2]), _short_gloss(sides[3])]
    listed = {
        " ".join(item.target.split()).casefold(): _short_gloss(item.learner)
        for item in lesson.vocabulary
    }
    for index, word in enumerate((left, right)):
        if not found[index]:
            found[index] = listed.get(word.casefold(), "")
    return found[0], found[1]


def _paint_situation_wide(header, left, right, glosses, uses, live, photo, guests, example=None) -> Image.Image:
    """The two words and their English stay on the left. The place fills the right."""
    from language_tutor.render.dialogue_board import _scene_band

    image = Image.new("RGB", (1920, 1080), (255, 248, 240))
    _draw_board_title(image, header.strip() or "Lesson")
    image = _scene_band(image, photo, (1056, 228, 1864, 1024))
    draw = ImageDraw.Draw(image)
    gap = 18
    inner_left, inner_right = 72, 984
    col_w = (inner_right - inner_left - gap) // 2
    words = (
        (left, glosses[0], uses[0], WARM),
        (right, glosses[1], uses[1], POP),
    )
    word_height = max(
        _word_card_height(draw, word, gloss, use, col_w) for word, gloss, use, _color in words
    )
    example_height = 0
    fits = None
    if example is not None:
        text_w = col_w - 36
        fits = (
            _fit_example(draw, example[2], example[0], text_w, 24, 32),
            _fit_example(draw, example[3], example[1], text_w, 24, 32),
        )
        example_height = max(fits[0][4], fits[1][4], 120) + 16
    panel_height = word_height + example_height + 32
    room_top, room_bottom = 228, 1024
    panel_top = room_top + max(0, (room_bottom - room_top - panel_height) // 2)
    image = _soft_panel(image, (56, panel_top, 1000, panel_top + panel_height))
    draw = ImageDraw.Draw(image)
    top = panel_top + 16
    for index, (word, gloss, use, color) in enumerate(words):
        x = inner_left + index * (col_w + gap)
        _wide_word_card(draw, x, top, x + col_w, top + word_height, word, gloss, use, color, index == live)
    if fits is not None:
        y = top + word_height + 16
        _paint_example_card(draw, fits[0], inner_left, inner_left + col_w, y, example_height - 16, WARM, live == 0)
        _paint_example_card(draw, fits[1], inner_left + col_w + gap, inner_right, y, example_height - 16, POP, live == 1)
    return _guests_in_picture(image, guests)


def _word_card_height(draw, word, gloss, use, width: int) -> int:
    """The card is only as tall as the word, its English, and its use."""
    font = _fitted_word_font(draw, word, width)
    gloss_font = _font(26, bold=True, kind="serif")
    rows = len(_wrap(draw, gloss, gloss_font, width - 28)[:2]) or 1
    gloss_block = rows * (gloss_font.size + 6)
    use_block = 90 if use else 0
    return 22 + font.size + 8 + 12 + gloss_block + use_block + 16


def _fitted_word_font(draw, word: str, width: int):
    font = _font(40, bold=True, kind="ui")
    shown = word.upper()
    while font.size > 24 and draw.textlength(shown, font=font) > width - 28:
        font = _font(font.size - 2, bold=True, kind="ui")
    return font


def _wide_word_card(draw, left, top, right, bottom, word, gloss, use, color, live: bool) -> None:
    """One compared word, with its English under it, starting at the top of the card."""
    fill = (255, 246, 236) if live else (255, 252, 248)
    edge = color if live else (226, 214, 196)
    draw.rounded_rectangle((left, top, right, bottom), radius=22, fill=fill, outline=edge, width=4 if live else 2)
    width = right - left
    font = _fitted_word_font(draw, word, width)
    shown = word.upper()
    ink = color if live else (120, 104, 92)
    y = top + 22
    _center(draw, shown, font, left, width, y, ink)
    rule = y + font.size + 8
    label = draw.textlength(shown, font=font)
    rule_w = min(width - 40, max(72, label))
    draw.line((left + (width - rule_w) / 2, rule, left + (width + rule_w) / 2, rule), fill=ink, width=4)
    cursor = rule + 16
    gloss_font = _font(26, bold=True, kind="serif")
    for row in _wrap(draw, gloss, gloss_font, width - 28)[:2]:
        _center(draw, row, gloss_font, left, width, cursor, TRANSLATION)
        cursor += gloss_font.size + 6
    if use and cursor + 48 < bottom:
        _use_bar(draw, use, left + 12, width - 24, cursor + 10, min(78, bottom - cursor - 22), color)


def _guests_in_picture(image: Image.Image, guests) -> Image.Image:
    """The two people stand in the picture, clear of the words."""
    plate = image.convert("RGBA")
    box_left, box_bottom = 1100, 1004
    slot = 360
    for index, kind in enumerate(list(guests)[:2]):
        path = Path(__file__).resolve().parent / "assets" / "guests" / f"{shown_guest(kind)}_rest.png"
        if not path.exists():
            continue
        with Image.open(path) as opened:
            sprite = opened.convert("RGBA")
        bounds = sprite.getbbox()
        if bounds:
            sprite = sprite.crop(bounds)
        height = 430
        width = max(1, int(sprite.width * height / sprite.height))
        fitted = sprite.resize((width, height), Image.Resampling.LANCZOS)
        x = box_left + index * slot + max(0, (slot - width) // 2)
        y = box_bottom - height
        plate.paste(fitted, (x, y), fitted)
    return plate.convert("RGB")


def _recap_value(lesson, label: str) -> str:
    prefix = f"{label}:"
    for item in lesson.recap:
        text = str(item).strip()
        if text.lower().startswith(prefix):
            return text.split(":", 1)[1].strip()
    return ""


def _short_gloss(fallback: str) -> str:
    text = " ".join(str(fallback).split())
    if not text:
        return ""
    return text[:1].upper() + text[1:]


_CARD_TOP = 360
_GUEST_LIMIT = 560
_FOOT = HEIGHT - 24


def _open_top(block: int) -> int:
    """Leave air under the header, then let the cards sit above the people."""
    guest_top = _FOOT - _GUEST_LIMIT
    room = guest_top - 28 - _CARD_TOP
    slack = max(0, room - block)
    return _CARD_TOP + slack // 3


def _seat_pair(image: Image.Image, guests, content_bottom: int) -> Image.Image:
    """The two people stand in the lower part of the screen, clear of the cards."""
    top = _FOOT - _GUEST_LIMIT
    limit = _GUEST_LIMIT
    if top < content_bottom + 28:
        top = content_bottom + 28
        limit = max(300, _FOOT - top)
    image = _stand_guest(image, guests[0], top, "left", limit)
    return _stand_guest(image, guests[1], top, "right", limit)


def _paint_usages(page, header, title, left, right, glosses, uses, guests, live: int = -1) -> Image.Image:
    """The two words are the title. The spoken word is the only one in full color."""
    del title
    image = page.copy()
    _draw_board_title(image, header.strip() or "Lesson")
    _image, bottom = _draw_direction_chart(
        image.copy(),
        (left, right, glosses[0], glosses[1]),
        ("", ""),
        uses,
        live,
        _CARD_TOP,
    )
    start = _open_top(bottom - _CARD_TOP)
    image, bottom = _draw_direction_chart(
        image,
        (left, right, glosses[0], glosses[1]),
        ("", ""),
        uses,
        live,
        start,
    )
    return _seat_pair(image, guests, bottom)


def _paint_parallel(header, sides, rows, spoken: int, page: Image.Image, keys: tuple[str, str] = ("", ""), guests: tuple[str, str] | list[str] = ("girl", "boy"), title: str = "", uses: tuple[str, str] = ("", "")) -> Image.Image:
    """Each example keeps its own card. A long sentence wraps instead of running into the other side."""
    del title
    image = page.copy()
    _draw_board_title(image, header.strip() or "Lesson")
    _image, chart_at_top = _draw_direction_chart(image.copy(), sides, keys, uses, top=_CARD_TOP, compact=True)
    chart_h = chart_at_top - _CARD_TOP
    probe = ImageDraw.Draw(image)
    mid = WIDTH // 2
    columns = ((52, mid - 24), (mid + 24, WIDTH - 52))
    text_w = columns[0][1] - columns[0][0] - 36
    guest_top = _FOOT - _GUEST_LIMIT
    room = max(200, guest_top - _CARD_TOP - chart_h - 72)
    fitted: list[tuple] = []
    for it_size in (48, 44, 40, 36, 32, 28, 24):
        en_size = max(20, it_size - 10)
        trial = []
        used = 20
        for row in rows:
            left_fit = _fit_example(probe, row[2], row[0], text_w, en_size, it_size)
            right_fit = _fit_example(probe, row[3], row[1], text_w, en_size, it_size)
            height = max(left_fit[4], right_fit[4])
            trial.append((left_fit, right_fit, height))
            used += height + 18
        fitted = trial
        if used <= room:
            break
    used = 20 + sum(item[2] + 18 for item in fitted)
    start = _open_top(chart_h + 36 + used)
    image, chart_bottom = _draw_direction_chart(image, sides, keys, uses, top=start, compact=True)
    top = chart_bottom + 36
    bottom = top + used
    image = _soft_panel(image, (36, top, WIDTH - 36, bottom))
    draw = ImageDraw.Draw(image)
    y = top + 18
    for left_fit, right_fit, height in fitted:
        _paint_example_card(draw, left_fit, columns[0][0], columns[0][1], y, height, WARM, spoken == 0)
        _paint_example_card(draw, right_fit, columns[1][0], columns[1][1], y, height, POP, spoken == 1)
        y += height + 18
    return _seat_pair(image, guests, bottom)


def _fit_example(draw, english: str, italian: str, width: int, en_size: int, it_size: int) -> tuple:
    """Wrap one example to the column. The height follows the words."""
    en_font = _font(en_size, kind="serif")
    it_font = _font(it_size, bold=True, kind="ui")
    en_text = " ".join(str(english).split())
    it_text = " ".join(str(italian).split())
    en_lines = _wrap(draw, en_text, en_font, width)[:4] if en_text else []
    it_lines = _wrap(draw, it_text, it_font, width)[:4] if it_text else []
    en_h = len(en_lines) * (en_font.size + 4)
    it_h = len(it_lines) * (it_font.size + 5)
    gap = 10 if en_lines and it_lines else 0
    height = 20 + en_h + gap + it_h + 16
    return en_font, it_font, en_lines, it_lines, height


def _paint_example_card(draw, fit: tuple, left: int, right: int, y: int, height: int, color, live: bool) -> None:
    """One example, inside its own rounded card, clear of the example beside it."""
    en_font, it_font, en_lines, it_lines, inner = fit
    if live:
        draw.rounded_rectangle((left, y, right, y + height), radius=20, fill=(255, 246, 236), outline=color, width=5)
    else:
        draw.rounded_rectangle((left, y, right, y + height), radius=20, outline=(226, 214, 196), width=2)
    width = right - left
    spare = max(0, height - inner)
    cursor = y + 12 + spare // 2
    for line in en_lines:
        _center(draw, line, en_font, left, width, cursor, TRANSLATION if live else GLOSS)
        cursor += en_font.size + 4
    if en_lines and it_lines:
        cursor += 6
    ink = color if live else GLOSS
    for line in it_lines:
        _center(draw, line, it_font, left, width, cursor, ink)
        cursor += it_font.size + 5


def _situation_color(text: str) -> tuple[int, int, int]:
    words = {word.strip(".,!?").casefold() for word in str(text).split()}
    if words & {"andare", "vado", "vai", "va", "andiamo", "andate", "vanno"}:
        return POP
    return WARM


def _glance(text: str, limit: int = 22) -> str:
    words = " ".join(str(text).split()).split()
    if not words:
        return ""
    if len(words) <= limit:
        return " ".join(words)
    return " ".join(words[:limit])


def _short_use(text: str, limit: int = 8) -> str:
    """The same short use label the word card prints under a word."""
    clean = " ".join(str(text).split())
    if not clean:
        return ""
    first = clean.split(".")[0].strip(" .!?")
    words = first.split()
    if len(words) > limit:
        first = " ".join(words[:limit])
    if not first:
        return ""
    return first[0].upper() + first[1:]


def _two_examples(rows) -> list:
    """Two pairs. A repeat of the same situation is left out."""
    pool = [row for row in rows if row[0] and row[1]]
    chosen: list = []
    for row in pool:
        if any(_same_example(row, kept) for kept in chosen):
            continue
        chosen.append(row)
        if len(chosen) == 2:
            return chosen
    for row in pool:
        if row not in chosen:
            chosen.append(row)
        if len(chosen) == 2:
            break
    return chosen


def _same_example(row, kept) -> bool:
    return _side_like(row[0], kept[0]) and _side_like(row[1], kept[1])


def _side_like(left: str, right: str) -> bool:
    one, two = _content_tokens(left), _content_tokens(right)
    if not one or not two:
        return left.casefold().strip(" .!?") == right.casefold().strip(" .!?")
    return len(one & two) / len(one | two) >= 0.6


def _content_tokens(text: str) -> set[str]:
    skip = {
        "io", "tu", "lui", "lei", "noi", "voi", "loro",
        "i", "you", "he", "she", "we", "they",
        "the", "a", "an", "to", "in", "di", "da", "il", "la", "lo", "un", "una",
    }
    return {
        word.strip(".,!?").casefold()
        for word in str(text).split()
        if word.strip(".,!?").casefold() not in skip and len(word.strip(".,!?")) > 2
    }


def _pair_uses(lesson, left: str, right: str, plan) -> tuple[str, str]:
    """The use under each word. One side still shows when the other side is missing."""
    del left, right
    found = [_recap_value(lesson, "use_left"), _recap_value(lesson, "use_right")]
    for line in lesson.lines:
        point = " ".join(str(line.learning_point).split())
        if "||" not in point:
            continue
        one, two = [side.strip() for side in point.split("||", 1)]
        found[0] = found[0] or one
        found[1] = found[1] or two
        break
    found[0] = found[0] or _recap_value(lesson, "left_key")
    found[1] = found[1] or _recap_value(lesson, "right_key")
    split = _two_uses(plan.difference) or _two_uses(plan.takeaway)
    if split:
        found[0] = found[0] or split[0]
        found[1] = found[1] or split[1]
    return _short_use(found[0]), _short_use(found[1])


def _two_uses(text: str) -> tuple[str, str] | None:
    clean = " ".join(str(text).split())
    parts = [part.strip() for part in clean.replace("||", ".").split(".") if part.strip()]
    if len(parts) < 2:
        return None
    left, right = parts[0], parts[1]
    if len(left.split()) < 2 or len(right.split()) < 2:
        return None
    return left, right


def _label_block(draw, text: str, width: int) -> tuple:
    """Two readable lines at most. The type stays large enough to read on a phone."""
    clean = " ".join(str(text).split())
    if not clean:
        return _font(26, bold=True), [], 0
    font = _font(26, bold=True)
    inner = max(40, width - 44)
    lines = [clean] if draw.textlength(clean, font=font) <= inner else _wrap(draw, clean, font, inner)[:2]
    height = len(lines) * (font.size + 6) + 36
    return font, lines, height


def _use_bar(draw, text: str, left: int, width: int, y: int, height: int, color) -> None:
    """A gold caption under the word, with that word's color across the top."""
    if not text or height <= 0:
        return
    font, lines, _own = _label_block(draw, text, width)
    draw.rounded_rectangle((left + 2, y + 4, left + width + 2, y + height + 4), radius=20, fill=(214, 156, 78))
    draw.rounded_rectangle((left, y, left + width, y + height), radius=20, fill=(255, 205, 96))
    draw.rounded_rectangle((left + 22, y, left + width - 22, y + 8), radius=4, fill=color)
    block = len(lines) * (font.size + 6)
    cursor = y + max(16, (height - block) / 2 + 2)
    for line in lines:
        _center(draw, line, font, left, width, cursor, (62, 28, 14))
        cursor += font.size + 6


def _draw_direction_chart(image: Image.Image, sides, keys: tuple[str, str] = ("", ""), uses: tuple[str, str] = ("", ""), live: int = -1, top: int = 348, compact: bool = False) -> tuple[Image.Image, int]:
    """The two words and the use of each. The spoken word is the one in color."""
    left = _shown_word(sides[0] or "")
    right = _shown_word(sides[1] or "")
    glosses = (_short_gloss(sides[2]), _short_gloss(sides[3]))
    show_gloss = bool(glosses[0].strip() or glosses[1].strip())
    notes = (uses[0] or keys[0], uses[1] or keys[1])
    word_size = 34 if compact else 46
    gloss_size = 22 if compact else 28
    probe = ImageDraw.Draw(image)
    half = WIDTH // 2
    label_w = (half - 18) - 36 - 16
    label_h = max(_label_block(probe, notes[0], label_w)[2], _label_block(probe, notes[1], label_w)[2])
    after_rule = (12 + gloss_size + 16) if show_gloss else 16
    bar_y = top + 18 + word_size + 6 + after_rule
    bottom = (bar_y + label_h + 26) if label_h else bar_y + 20
    image = _soft_panel(image, (24, top, WIDTH - 24, bottom))
    draw = ImageDraw.Draw(image)
    _key_column(draw, left, glosses[0] if show_gloss else "", notes[0], WARM, 36, half - 18, top + 18, live == 0, bottom - 14, label_h, live < 0 or live == 0, word_size, gloss_size)
    _key_column(draw, right, glosses[1] if show_gloss else "", notes[1], POP, half + 18, WIDTH - 36, top + 18, live == 1, bottom - 14, label_h, live < 0 or live == 1, word_size, gloss_size)
    mark = _font(16, bold=True, kind="ui")
    _center(draw, "vs", mark, half - 28, 56, top + 18 + (word_size - mark.size) / 2, (186, 120, 42))
    return image, bottom


def _key_column(draw, word: str, gloss: str, note: str, color, left: int, right: int, y: int, live: bool = False, floor: int = 0, label_h: int = 0, speak: bool = True, word_size: int = 46, gloss_size: int = 28) -> None:
    width = right - left
    if live:
        limit = floor if floor > y else y + 220
        draw.rounded_rectangle((left - 8, y - 10, right + 8, limit), radius=22, fill=(255, 246, 236))
    ink = color if speak else (168, 156, 144)
    word_font = _font(word_size, bold=True, kind="ui")
    gloss_font = _font(gloss_size, bold=True, kind="serif")
    _center(draw, word.upper(), word_font, left, width, y, ink)
    rule = y + word_font.size + 6
    label = draw.textlength(word.upper(), font=word_font)
    rule_w = min(width - 48, max(96, label))
    rule_x = left + (width - rule_w) / 2
    draw.line((rule_x, rule, rule_x + rule_w, rule), fill=ink, width=5)
    cursor = rule + 12
    if gloss:
        _center(draw, gloss, gloss_font, left, width, cursor, ink)
        cursor += gloss_font.size + 16
    else:
        cursor += 4
    _use_bar(draw, note, left + 8, width - 16, cursor, label_h, color)


def _draw_direction_pair(image: Image.Image, sides, left: str, right: str) -> tuple[Image.Image, int]:
    left_gloss = _plain_gloss(sides[2])
    right_gloss = _plain_gloss(sides[3])
    top = 318
    bottom = 640
    image = _soft_panel(image, (24, top, WIDTH - 24, bottom))
    draw = ImageDraw.Draw(image)
    word_font = _font(52, bold=True, kind="ui")
    gloss_font = _font(28, bold=True, kind="serif")
    left_color = _situation_color(left)
    right_color = _situation_color(right)
    left_w = draw.textlength(left, font=word_font)
    right_w = draw.textlength(right, font=word_font)
    left_x = 56
    right_x = WIDTH - 56 - right_w
    word_y = top + 36
    _word_with_line(draw, left, word_font, left_x, word_y, left_color, 5)
    _word_with_line(draw, right, word_font, right_x, word_y, right_color, 5)
    _gloss_under(draw, left_gloss, gloss_font, left_x, left_w, word_y + word_font.size + 16, left_color)
    _gloss_under(draw, right_gloss, gloss_font, right_x, right_w, word_y + word_font.size + 16, right_color)
    you_y = top + 250
    you_box = (WIDTH // 2 - 70, you_y - 32, WIDTH // 2 + 70, you_y + 32)
    draw.rounded_rectangle(you_box, radius=18, fill=(255, 248, 236), outline=INK, width=3)
    _center(draw, "you", _font(28, bold=True, kind="ui"), you_box[0], you_box[2] - you_box[0], you_y - 16, INK)
    _direction_arrow(draw, left, left_x + left_w + 18, you_box[0] - 16, you_y, left_color, toward_center=True)
    _direction_arrow(draw, right, you_box[2] + 16, right_x - 18, you_y, right_color, toward_center=False)
    return image, bottom


def _direction_arrow(draw, word: str, start: float, end: float, y: int, color, toward_center: bool) -> None:
    """Toward you points at the center. Away points out from it."""
    key = word.casefold()
    if key not in {"venire", "andare"}:
        return
    comes = key == "venire"
    if toward_center:
        tip_at_end = comes
    else:
        tip_at_end = not comes
    origin, tip = (start, end) if tip_at_end else (end, start)
    draw.line((origin, y, tip, y), fill=color, width=8)
    direction = 1 if tip > origin else -1
    draw.polygon([(tip, y), (tip - 22 * direction, y - 14), (tip - 22 * direction, y + 14)], fill=color)
    label = "toward you" if comes else "away"
    font = _font(22, bold=True, kind="ui")
    used = draw.textlength(label, font=font)
    label_x = (start + end) / 2 - used / 2
    draw.text((label_x, y - font.size - 12), label, font=font, fill=color)


def _present_past_frames(lesson, folder, header, sides, rows, plan, gender: str) -> list[dict]:
    """Today and yesterday, or yesterday and tomorrow. A named chart ends on the last form."""
    report("Drawing past and future." if _chart_kind(lesson) == "pf" else "Drawing present and past.")
    frames: list[dict] = []
    stage, place = words_stage(folder)
    chart = _chart_kind(lesson)
    beat = 0
    if not chart:
        beat = _push_talk(frames, lesson, folder, header, stage, place, 0, "Wait", plan.hook, gender, 3.4, False)
    cast = guests_for_lines(f"{lesson.topic}|{chart or 'present-past'}", len(rows) * 2)
    slot = 0
    for person_index, row in enumerate(rows):
        report(f"Drawing person {person_index + 1} of {len(rows)}.")
        lines = _person_lines(row, chart, sides)
        for spoken in (0, 1):
            guest = cast[slot]
            slot += 1
            shown = lines[:1] if person_index == 0 and spoken == 0 else lines
            active = [row]
            image = _paint_chart_page(header, sides, rows, shown, active, guest, stage, 0 if shown is not lines else spoken, chart)
            beat = _push_example(frames, lesson, folder, image, beat, _say([lines[spoken][1]]), "female", place, guest)
    if chart:
        return frames
    question = "The moment is already over. Which sentence fits?"
    options = (rows[0][0], rows[0][1]) if rows else ("", "")
    return _close_with_choice(frames, lesson, folder, header, stage, place, beat, plan, gender, question, options, 1, False)


def _chart_kind(lesson) -> str:
    """pp is past versus present. pf is past versus future."""
    setting = str(getattr(lesson, "setting", ""))
    if "compare=pf" in setting:
        return "pf"
    if "compare=pp" in setting:
        return "pp"
    return ""


def _paint_pp_title(image: Image.Image, chart: str = "pp") -> None:
    """The tense title sits on a solid plate so the photo behind it cannot hide the words."""
    title = "Present to future" if chart == "pf" else "Past vs present"
    _paint_title_plate(image, title)


def _paint_title_plate(image: Image.Image, title: str, top: int = 226) -> int:
    """A quiet heading. A pair splits around a small vs, so a long title does not crowd the card."""
    text = " ".join(str(title).split())
    if not text:
        return top
    parts = re.split(r"\s+vs\.?\s+", text, maxsplit=1, flags=re.IGNORECASE)
    draw = ImageDraw.Draw(image)
    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
        return _paint_vs_heading(image, draw, parts[0].strip(), parts[1].strip(), top)
    return _paint_plain_heading(image, draw, text, top)


def _paint_vs_heading(image: Image.Image, draw, left: str, right: str, top: int) -> int:
    """The two names, with vs between them when they fit, or stacked when they do not."""
    size = 34
    word = _font(size, bold=True, kind="ui")
    mark = _font(18, bold=True, kind="ui")
    while size >= 24:
        word = _font(size, bold=True, kind="ui")
        mark = _font(max(16, size - 14), bold=True, kind="ui")
        gap = 18
        a = draw.textlength(left.upper(), font=word)
        b = draw.textlength("VS", font=mark)
        c = draw.textlength(right.upper(), font=word)
        if a + b + c + gap * 2 <= WIDTH - 180:
            return _heading_pill(image, draw, [(left.upper(), word, INK), ("VS", mark, (186, 120, 42)), (right.upper(), word, INK)], top, gap)
        size -= 2
    word = _font(30, bold=True, kind="ui")
    mark = _font(16, bold=True, kind="ui")
    lines = [(left.upper(), word, INK), ("VS", mark, (186, 120, 42)), (right.upper(), word, INK)]
    width = max(draw.textlength(text, font=font) for text, font, _color in lines) + 72
    width = min(WIDTH - 120, width)
    height = sum(font.size + 6 for _text, font, _color in lines) + 22
    _paste_pill(image, top, width, height)
    cursor = top + 12
    x = (WIDTH - width) / 2
    ink = ImageDraw.Draw(image)
    for text, font, color in lines:
        _center(ink, text, font, int(x), int(width), int(cursor), color)
        cursor += font.size + 6
    return int(top + height)


def _heading_pill(image: Image.Image, draw, pieces: list[tuple], top: int, gap: int) -> int:
    """One centered line inside a pill that hugs the words."""
    height = max(font.size for _text, font, _color in pieces) + 28
    total = sum(draw.textlength(text, font=font) for text, font, _color in pieces) + gap * (len(pieces) - 1)
    width = min(WIDTH - 80, total + 56)
    _paste_pill(image, top, width, height)
    x = (WIDTH - total) / 2
    y = top + 12
    ink = ImageDraw.Draw(image)
    for text, font, color in pieces:
        ink.text((x, y + (height - 28 - font.size) / 2), text, font=font, fill=color)
        x += ink.textlength(text, font=font) + gap
    return int(top + height)


def _paint_plain_heading(image: Image.Image, draw, text: str, top: int) -> int:
    font = _font(32, bold=True, kind="ui")
    lines = _wrap(draw, text, font, WIDTH - 220)[:2] or [text]
    width = min(WIDTH - 120, max(draw.textlength(line, font=font) for line in lines) + 64)
    height = len(lines) * (font.size + 6) + 22
    _paste_pill(image, top, width, height)
    cursor = top + 12
    x = (WIDTH - width) / 2
    ink = ImageDraw.Draw(image)
    for line in lines:
        _center(ink, line, font, int(x), int(width), int(cursor), INK)
        cursor += font.size + 6
    return int(top + height)


def _paste_pill(image: Image.Image, top: int, width: float, height: int) -> None:
    """A small cream pill, only as wide as the heading."""
    left = (WIDTH - width) / 2
    plate = image.convert("RGBA")
    shadow = Image.new("RGBA", plate.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (left + 2, top + 4, left + width + 2, top + height + 4),
        radius=22,
        fill=(28, 18, 12, 80),
    )
    plate = Image.alpha_composite(plate, shadow.filter(ImageFilter.GaussianBlur(5)))
    ImageDraw.Draw(plate).rounded_rectangle(
        (left, top, left + width, top + height),
        radius=22,
        fill=(255, 248, 236, 255),
    )
    image.paste(plate.convert("RGB"))


def _paint_chart_page(header, sides, rows, blocks, active_rows, guest: str, page: Image.Image, spoken: int, chart: str = "") -> Image.Image:
    image = page.copy()
    _draw_board_title(image, header.strip() or "Lesson")
    if chart:
        _paint_pp_title(image, chart)
    image, chart_bottom = _draw_fixed_chart(image, sides, rows, active_rows, chart)
    return _paint_lines(image, blocks, guest, chart_bottom, spoken)


def _six_forms(root: str, rows) -> list[str]:
    """The six present branches. The infinitive supplies them when the card has fewer lines."""
    name = " ".join(str(root).split()).casefold()
    if len(name) > 3 and name.endswith(("are", "ere", "ire")):
        return list(_present_forms(name))[:6]
    seen: list[str] = []
    for row in rows:
        word = _verb_token(row[0])
        if word and word.casefold() not in {item.casefold() for item in seen}:
            seen.append(word)
    return seen[:6]


def _verb_token(text: str) -> str:
    words = " ".join(str(text).split()).split()
    return words[-1] if words else ""


def _chart_branches(root: str, rows) -> list[tuple[str, str]]:
    """Six forks from this verb. Lui and lei share one form. A repeated form, such as sono, keeps both people."""
    forms = _six_forms(root, rows) or ["lavoro", "lavori", "lavora", "lavoriamo", "lavorate", "lavorano"]
    defaults = ("io", "tu", "lui / lei", "noi", "voi", "loro")
    found: list[list[str]] = [[] for _ in forms]
    taken = [False] * len(forms)
    for row in rows:
        form = _verb_token(row[0]).casefold()
        who = _who_token(row[0])
        if not who:
            continue
        slot = next((index for index, name in enumerate(forms) if name.casefold() == form and not taken[index]), None)
        if slot is None:
            slot = next((index for index, name in enumerate(forms) if name.casefold() == form), None)
        else:
            taken[slot] = True
        if slot is None or who in found[slot]:
            continue
        found[slot].append(who)
    branches: list[tuple[str, str]] = []
    for slot, form in enumerate(forms):
        people = found[slot]
        who = " / ".join(people) if people else defaults[slot] if slot < len(defaults) else ""
        branches.append((who, form[:1].upper() + form[1:]))
    return branches


def _branch_hot(who: str, form: str, active_rows, side: int = 0) -> bool:
    """The lit branch is this person, so two identical forms such as sono stay apart."""
    forms = {_verb_token(row[side]).casefold() for row in active_rows}
    if form.casefold() not in forms:
        return False
    people = {_who_token(row[0]) for row in active_rows if _who_token(row[0])}
    if not people:
        return True
    names = {part.strip() for part in who.split("/") if part.strip()}
    return bool(names & people)


def _who_token(text: str) -> str:
    words = " ".join(str(text).split()).split()
    if len(words) < 2:
        return ""
    return words[0].strip(".,!?").lower()


def _shown_word(word: str) -> str:
    text = " ".join(str(word).split())
    return text[:1].upper() + text[1:] if text else text


def _word_with_line(draw: ImageDraw.ImageDraw, text: str, font, x: float, y: float, color, weight: int = 4) -> None:
    draw.text((x, y), text, font=font, fill=color)
    width = draw.textlength(text, font=font)
    rule = y + font.size + 3
    draw.line((x, rule, x + width, rule), fill=color, width=weight)


def _draw_fixed_chart(image: Image.Image, sides, rows, active_rows, chart: str = "") -> tuple[Image.Image, int]:
    """Present forks toward one past word. Future keeps a separate form on each branch."""
    if chart == "pf":
        return _draw_future_chart(image, sides, rows, active_rows)
    root = _shown_word(sides[0] or "Lavorare")
    past = _shown_word(sides[1] or "Lavorato")
    branches = _chart_branches(root, rows)
    form_side = 0
    count = max(len(branches), 1)
    top = 324
    row_h = 78
    pad_y = 32
    bottom = top + pad_y * 2 + row_h * count
    image = _soft_panel(image, (24, top, WIDTH - 24, bottom))
    draw = ImageDraw.Draw(image)
    end_font = _font(48, bold=True, kind="ui")
    who_font = _font(32, kind="serif")
    form_font = _font(42, bold=True, kind="ui")
    root_w = draw.textlength(root, font=end_font)
    past_w = draw.textlength(past, font=end_font)
    who_widths = [draw.textlength(who, font=who_font) for who, _form in branches]
    form_widths = [draw.textlength(form, font=form_font) for _who, form in branches]
    max_who = max(who_widths) if who_widths else 0
    max_form = max(form_widths) if form_widths else 0
    side_pad = 46
    content = root_w + max_who + max_form + past_w + 56
    spare = max(36, WIDTH - side_pad * 2 - content)
    left_fan = spare * 0.42
    root_x = side_pad
    fan_left = root_x + root_w + 16
    join_left = fan_left + left_fan
    who_right = join_left + 14 + max_who
    form_x = who_right + 34
    past_x = WIDTH - side_pad - past_w
    fan_right = min(form_x + max_form + 18, past_x - 36)
    mid = top + pad_y + (row_h * count) / 2
    present_quiet = (168, 98, 86)
    past_quiet = (92, 126, 184)
    present_hot = (158, 28, 32)
    for index, (who, form) in enumerate(branches):
        if _branch_hot(who, form, active_rows, form_side):
            continue
        _draw_branch(
            draw, index, who, form, who_widths[index], form_widths[index],
            top, pad_y, row_h, fan_left, join_left, who_right, form_x, fan_right, past_x, mid,
            who_font, form_font, (108, 78, 52), (62, 46, 38), present_quiet, past_quiet, 4, False,
        )
    for index, (who, form) in enumerate(branches):
        if not _branch_hot(who, form, active_rows, form_side):
            continue
        _draw_branch(
            draw, index, who, form, who_widths[index], form_widths[index],
            top, pad_y, row_h, fan_left, join_left, who_right, form_x, fan_right, past_x, mid,
            who_font, form_font, present_hot, present_hot, present_hot, POP, 6, True,
        )
    _word_with_line(draw, root, end_font, root_x, mid - end_font.size / 2, present_hot, 5)
    _word_with_line(draw, past, end_font, past_x, mid - end_font.size / 2, POP, 5)
    gloss_font = _font(26, bold=True, kind="serif")
    gloss_y = mid + end_font.size / 2 + 16
    _gloss_under(draw, _card_gloss(root, sides[2], "now", root), gloss_font, root_x, root_w, gloss_y, present_hot)
    _gloss_under(draw, _card_gloss(past, sides[3], "past", root), gloss_font, past_x, past_w, gloss_y, POP)
    return image, bottom


def _draw_future_chart(image: Image.Image, sides, rows, active_rows) -> tuple[Image.Image, int]:
    """lavorare forks to io lavoro. Each of those ends on its own future, not one shared word."""
    root = _shown_word(sides[0] or "Lavorare")
    branches = _chart_branches(root, rows)
    futures = list(_future_forms(" ".join(root.split()).casefold()))
    endings = []
    for index, _branch in enumerate(branches):
        word = futures[index] if index < len(futures) else ""
        endings.append(word[:1].upper() + word[1:] if word else "")
    count = max(len(branches), 1)
    top = 324
    row_h = 78
    pad_y = 32
    bottom = top + pad_y * 2 + row_h * count
    image = _soft_panel(image, (24, top, WIDTH - 24, bottom))
    draw = ImageDraw.Draw(image)
    end_font = _font(42, bold=True, kind="ui")
    who_font = _font(28, kind="serif")
    form_font = _font(36, bold=True, kind="ui")
    next_font = _font(34, bold=True, kind="ui")
    root_w = draw.textlength(root, font=end_font)
    who_widths = [draw.textlength(who, font=who_font) for who, _form in branches]
    form_widths = [draw.textlength(form, font=form_font) for _who, form in branches]
    next_widths = [draw.textlength(word, font=next_font) for word in endings]
    max_who = max(who_widths) if who_widths else 0
    max_form = max(form_widths) if form_widths else 0
    max_next = max(next_widths) if next_widths else 0
    side_pad = 28
    root_x = side_pad
    fan_left = root_x + root_w + 12
    next_x = WIDTH - side_pad - max_next
    room = next_x - fan_left - max_who - max_form - 70
    left_fan = max(28, min(90, room * 0.45))
    join_left = fan_left + left_fan
    who_right = join_left + 10 + max_who
    form_x = who_right + 22
    mid = top + pad_y + (row_h * count) / 2
    quiet = (108, 78, 52)
    future_quiet = (92, 126, 184)
    present_hot = (158, 28, 32)
    for index, (who, form) in enumerate(branches):
        _draw_future_branch(
            draw, index, who, form, endings[index], who_widths[index], form_widths[index],
            top, pad_y, row_h, fan_left, join_left, who_right, form_x, next_x, mid,
            who_font, form_font, next_font, quiet, future_quiet, 4, False,
        )
    for index, (who, form) in enumerate(branches):
        if not _person_hot(who, active_rows):
            continue
        _draw_future_branch(
            draw, index, who, form, endings[index], who_widths[index], form_widths[index],
            top, pad_y, row_h, fan_left, join_left, who_right, form_x, next_x, mid,
            who_font, form_font, next_font, present_hot, POP, 6, True,
        )
    _word_with_line(draw, root, end_font, root_x, mid - end_font.size / 2, present_hot, 5)
    gloss_font = _font(26, bold=True, kind="serif")
    _gloss_under(draw, _card_gloss(root, sides[2], "now", root), gloss_font, root_x, root_w, mid + end_font.size / 2 + 12, present_hot)
    return image, bottom


def _person_hot(who: str, active_rows) -> bool:
    """The lit row is this person. Lui and lei still share one future."""
    people = set()
    for row in active_rows:
        for side in (0, 1):
            token = _who_token(row[side])
            if token:
                people.add(token)
    if not people:
        return False
    names = {part.strip() for part in who.split("/") if part.strip()}
    return bool(names & people)


def _draw_future_branch(
    draw, index, who, form, future, who_w, form_w, top, pad_y, row_h,
    fan_left, join_left, who_right, form_x, next_x, mid,
    who_font, form_font, next_font, form_color, future_color, weight, hot,
) -> None:
    """One row stays open: io lavoro reaches lavorerò, and does not meet the others."""
    cy = top + pad_y + index * row_h + row_h / 2
    if hot:
        draw.rounded_rectangle(
            (join_left - 6, cy - row_h / 2 + 6, next_x + draw.textlength(future, font=next_font) + 8, cy + row_h / 2 - 4),
            radius=12,
            fill=(255, 244, 236),
        )
    who_x = who_right - who_w
    draw.line((fan_left, mid, join_left, cy), fill=form_color, width=weight)
    draw.line((join_left, cy, who_x - 8, cy), fill=form_color, width=weight)
    draw.text((who_x, cy - who_font.size / 2), who, font=who_font, fill=form_color)
    draw.line((who_right + 8, cy, form_x - 8, cy), fill=form_color, width=weight)
    _word_with_line(draw, form, form_font, form_x, cy - form_font.size / 2, form_color)
    form_end = form_x + form_w + 8
    if future and next_x > form_end + 8:
        draw.line((form_end, cy, next_x - 10, cy), fill=future_color, width=weight)
    if future:
        _word_with_line(draw, future, next_font, next_x, cy - next_font.size / 2, future_color)


def _plain_gloss(text: str) -> str:
    cleaned = " ".join(str(text).split())
    if cleaned.casefold().startswith("to "):
        cleaned = cleaned[3:]
    return cleaned


def _gloss_under(draw: ImageDraw.ImageDraw, text: str, font, x: float, width: float, y: float, color) -> None:
    """The English meaning, centered under the Italian word."""
    if not text:
        return
    used = draw.textlength(text, font=font)
    draw.text((x + (width - used) / 2, y), text, font=font, fill=color)


def _draw_branch(
    draw, index, who, form, who_w, form_w, top, pad_y, row_h,
    fan_left, join_left, who_right, form_x, fan_right, past_x, mid,
    who_font, form_font, who_color, form_color, left_line, right_line, weight, hot,
) -> None:
    cy = top + pad_y + index * row_h + row_h / 2
    if hot:
        draw.rounded_rectangle(
            (join_left - 6, cy - row_h / 2 + 6, form_x + form_w + 10, cy + row_h / 2 - 4),
            radius=12,
            fill=(255, 244, 236),
        )
    who_x = who_right - who_w
    draw.line((fan_left, mid, join_left, cy), fill=left_line, width=weight)
    draw.line((join_left, cy, who_x - 8, cy), fill=left_line, width=weight)
    draw.text((who_x, cy - who_font.size / 2), who, font=who_font, fill=who_color)
    draw.line((who_right + 8, cy, form_x - 10, cy), fill=left_line, width=weight)
    _word_with_line(draw, form, form_font, form_x, cy - form_font.size / 2, form_color)
    draw.line((form_x + form_w + 10, cy, fan_right, cy), fill=right_line, width=weight)
    draw.line((fan_right, cy, past_x - 16, mid), fill=right_line, width=weight)


def _paint_lines(image: Image.Image, blocks: list[tuple[str, str, tuple[int, int, int]]], guest: str, ceiling: int, spoken: int) -> Image.Image:
    """Today and yesterday stay together. One woman says today. Another woman says yesterday."""
    en_font = _font(32, kind="serif")
    it_font = _font(44, bold=True, kind="ui")
    pad = 24
    line_gap = 6
    between = 18
    block_h = en_font.size + line_gap + it_font.size
    total = block_h * len(blocks) + between * max(0, len(blocks) - 1)
    card_h = total + pad * 2
    floor = HEIGHT - 520
    top = ceiling + 20
    if top + card_h > floor:
        top = max(ceiling + 10, floor - card_h)
    card = (64, top, WIDTH - 64, top + card_h)
    image = _soft_panel(image, card)
    draw = ImageDraw.Draw(image)
    y = top + pad
    for index, (english, italian, color) in enumerate(blocks):
        live = index == spoken
        ink = color if live else tuple(min(255, channel + 78) for channel in color)
        _center(draw, english, en_font, card[0] + 20, card[2] - card[0] - 40, y, TRANSLATION if live else GLOSS)
        _center(draw, italian, it_font, card[0] + 16, card[2] - card[0] - 32, y + en_font.size + line_gap, ink)
        if index < len(blocks) - 1:
            y += block_h + between
    return _stand_guest(image, guest, card[3] + 24)


def _stand_guest(image: Image.Image, kind: str, top: int, align: str = "center", limit: int = 500) -> Image.Image:
    """A woman stands under the two sentences."""
    path = Path(__file__).resolve().parent / "assets" / "guests" / f"{shown_guest(kind)}_rest.png"
    if not path.exists():
        return image
    with Image.open(path) as opened:
        sprite = opened.convert("RGBA")
    bounds = sprite.getbbox()
    if bounds:
        sprite = sprite.crop(bounds)
    height = max(280, min(limit, HEIGHT - top - 16))
    width = max(1, int(sprite.width * height / sprite.height))
    fitted = sprite.resize((width, height), Image.Resampling.LANCZOS)
    if align == "left":
        x = 24
    elif align == "right":
        x = WIDTH - width - 24
    else:
        x = max(0, WIDTH // 2 - width // 2)
    y = min(top, HEIGHT - height - 8)
    plate = image.convert("RGBA")
    plate.paste(fitted, (x, y), fitted)
    return plate.convert("RGB")


def _person_lines(row, chart: str = "", sides: tuple[str, str, str, str] = ("", "", "", "")) -> list[tuple[str, str, tuple[int, int, int]]]:
    """Present then past, or present then future. The English says the same thing as the Italian."""
    if chart == "pf":
        return [
            (_example_english(row[0], row[2], "today", sides), _timed_line(row[0], "oggi"), WARM),
            (_example_english(row[1], row[3], "tomorrow", sides, future=True), _timed_line(row[1], "domani"), POP),
        ]
    return [
        (_example_english(row[0], row[2], "today", sides), _timed_line(row[0], "oggi"), WARM),
        (_example_english(row[1], row[3], "yesterday", sides), _timed_line(row[1], "ieri"), POP),
    ]


_ENGLISH_WHO = {
    "io": "I",
    "tu": "you",
    "lui": "he",
    "lei": "she",
    "noi": "we",
    "voi": "you all",
    "loro": "they",
}
_BARE_PRONOUNS = {"i", "you", "he", "she", "we", "they", "you all"}


def _example_english(italian: str, stored: str, when: str, sides: tuple[str, str, str, str], future: bool = False) -> str:
    """A pronoun alone is not a translation. The English names the person, the verb, and the time."""
    text = " ".join(str(stored).split()).strip(" .!?")
    if text and text.casefold() not in _BARE_PRONOUNS:
        return _with_time(text, when)
    who = _ENGLISH_WHO.get(_who_token(italian), "")
    if not who:
        who = text[:1].upper() + text[1:] if text else "I"
    base, past = _verb_meaning(sides)
    third = _who_token(italian) in {"lui", "lei"}
    if future:
        sentence = f"{who} will {base}" if base else who
    elif when == "yesterday":
        sentence = _english_past(base, who, past) if past else who
    else:
        sentence = _english_present(base, who, third) if base else who
    sentence = _with_time(sentence, when)
    return sentence[:1].upper() + sentence[1:] if sentence else sentence


def _verb_meaning(sides: tuple[str, str, str, str]) -> tuple[str, str]:
    """The English of the infinitive, then its past. A copied Italian word is not a meaning."""
    verb = " ".join(str(sides[0]).split()).casefold()
    base = _BASE.get(verb, "")
    gloss = " ".join(str(sides[2]).split())
    if not base and gloss.casefold().startswith("to ") and len(gloss.split()) > 1:
        base = gloss.split()[1].casefold()
    past = _PAST_EN.get(base, "")
    past_gloss = " ".join(str(sides[3]).split())
    if not past and past_gloss and not _echoes_italian(past_gloss, sides[1]):
        past = past_gloss.casefold()
    if not past and base:
        past = f"{base}ed"
    return base, past


def _card_gloss(word: str, gloss: str, kind: str, infinitive: str = "") -> str:
    """The meaning under the Italian word. A repeated Italian word is replaced."""
    shown = _plain_gloss(gloss)
    if shown and not _echoes_italian(shown, word):
        return shown
    verb = " ".join((infinitive or word).split()).casefold()
    base = _BASE.get(verb, "")
    if not base and shown.casefold().startswith("to ") and len(shown.split()) > 1:
        base = shown.split()[1].casefold()
    if kind == "past":
        past = _PAST_EN.get(base, f"{base}ed" if base else "")
        return past[:1].upper() + past[1:] if past else shown
    return base[:1].upper() + base[1:] if base else shown


def _echoes_italian(gloss: str, word: str) -> bool:
    text = " ".join(str(gloss).split()).casefold()
    if not text or text == " ".join(str(word).split()).casefold():
        return True
    return " " not in text and text.endswith(("are", "ere", "ire", "ato", "uto", "ito"))


def _timed_line(text: str, when: str) -> str:
    label = " ".join(str(text).split())
    if not label:
        return when
    if when.casefold() in label.casefold():
        return label
    return f"{label} {when}"


def _with_time(text: str, when: str) -> str:
    return _timed_line(text, when)


def _paint_present_past(header, sides, rows, kind, side, row_index, pose, page) -> Image.Image:
    image = page.copy()
    _draw_board_title(image, header.strip() or "Lesson")
    if kind == "title":
        return _paint_opening(image, sides, side, pose)
    draw = ImageDraw.Draw(image)
    host_y, table_bottom = _paint_tense_chart(draw, sides, rows, row_index, side)
    return _paste_duo(image, side, host_y, pose, 176, table_bottom)


def _paint_opening(image: Image.Image, sides, speaker: str, pose: int) -> Image.Image:
    """The opening only. Italian, then the English, then the two standing back to back."""
    draw = ImageDraw.Draw(image)
    left_box = (56, 292, WIDTH // 2 - 16, 624)
    right_box = (WIDTH // 2 + 16, 292, WIDTH - 56, 624)
    paper = (255, 252, 246)
    wash = (255, 244, 236) if speaker == "male" else (232, 240, 255)
    draw.rounded_rectangle(left_box, radius=22, fill=wash if speaker == "male" else paper, outline=(214, 198, 174), width=2)
    draw.rounded_rectangle(right_box, radius=22, fill=wash if speaker == "female" else paper, outline=(214, 198, 174), width=2)
    quiet = (168, 148, 128)
    split = _ending_split(sides[0], sides[1])
    title_font = _font(54, kind="ui")
    end_font = _font(54, bold=True, kind="ui")
    _paint_heading(draw, sides[0], 64, WIDTH // 2 - 80, 318, title_font, end_font, WARM if speaker == "male" else quiet, split, 0)
    _paint_heading(draw, sides[1], WIDTH // 2 + 16, WIDTH // 2 - 80, 318, title_font, end_font, POP if speaker == "female" else quiet, split, 1)
    kicker = _font(18, bold=True)
    _tracked(draw, "present", kicker, 90, WIDTH // 2 - 150, 408, WARM if speaker == "male" else quiet, 7)
    _tracked(draw, "past", kicker, WIDTH // 2 + 40, WIDTH // 2 - 150, 408, POP if speaker == "female" else quiet, 7)
    gloss = _italic(68)
    _tracked(draw, _verb_gloss(sides[2]), gloss, 64, WIDTH // 2 - 80, 468, WARM if speaker == "male" else TRANSLATION, 5)
    _tracked(draw, _verb_gloss(sides[3]), gloss, WIDTH // 2 + 16, WIDTH // 2 - 80, 468, POP if speaker == "female" else TRANSLATION, 5)
    shift = 12 if pose else 0
    return _stand_back_to_back(image, speaker, pose, 1200, 860, 860, shift, 0)


def _chart_metrics(count: int) -> tuple[int, int, int, int, int, int]:
    """A tall card. It runs from under the title to the bottom of the page."""
    left, right, top = 116, WIDTH - 116, 248
    header = 124
    count = max(1, count)
    floor = HEIGHT - 58
    room = floor - (top + header)
    row_h = room // count if count >= 6 else min(200, room // count)
    bottom = top + header + row_h * count
    return left, right, top, bottom, header, row_h


def _paint_tense_chart(draw, sides, rows, active: int | None, side: str = "male") -> tuple[int, int]:
    """One even table. The spoken cell is marked. English stays under the Italian."""
    left, right, top, bottom, header, row_h = _chart_metrics(len(rows))
    mid = (left + right) // 2
    col_w = mid - left
    paper = (255, 252, 246)
    rule = (214, 198, 174)
    draw.rounded_rectangle((left + 6, top + 8, right + 6, bottom + 10), radius=22, fill=(196, 176, 148))
    draw.rounded_rectangle((left, top, right, bottom), radius=22, fill=paper, outline=rule, width=2)
    draw.rectangle((left + 18, top + 14, mid - 6, top + header - 2), fill=(255, 244, 238))
    draw.rectangle((mid + 6, top + 14, right - 18, top + header - 2), fill=(232, 240, 255))
    split = _ending_split(sides[0], sides[1])
    title_font = _font(42, kind="ui")
    end_font = _font(42, bold=True, kind="ui")
    _paint_heading(draw, sides[0], left, col_w, top + 22, title_font, end_font, WARM, split, 0)
    _paint_heading(draw, sides[1], mid, col_w, top + 22, title_font, end_font, POP, split, 1)
    label = _font(24, kind="serif")
    _center(draw, "present", label, left, col_w, top + 76, GLOSS)
    _center(draw, "past", label, mid, col_w, top + 76, GLOSS)
    body = _font(36, kind="ui")
    body_hot = _font(40, bold=True, kind="ui")
    gloss = _font(26, kind="serif")
    host_y = top + header + row_h // 2
    for index, (italian_left, italian_right, left_en, right_en) in enumerate(rows):
        y = top + header + index * row_h
        if active is not None and index == active:
            host_y = y + row_h // 2
            draw.rectangle((left + 12, y + 4, right - 12, y + row_h - 4), fill=(255, 248, 240))
            cell = (left + 12, y + 4, mid - 6, y + row_h - 4) if side == "male" else (mid + 6, y + 4, right - 12, y + row_h - 4)
            draw.rounded_rectangle(cell, radius=12, fill=BAND)
            accent = WARM if side == "male" else POP
            bar = (left + 14, y + 18, left + 22, y + row_h - 18) if side == "male" else (mid + 12, y + 18, mid + 20, y + row_h - 18)
            draw.rectangle(bar, fill=accent)
        italian_y = y + max(22, (row_h - 78) // 2)
        left_ink = WARM if side == "male" and index == active else INK
        right_ink = POP if side == "female" and index == active else INK
        left_face = body_hot if side == "male" and index == active else body
        right_face = body_hot if side == "female" and index == active else body
        _left_text(draw, italian_left, left_face, left + 40, italian_y, left_ink)
        _left_text(draw, italian_right, right_face, mid + 44, italian_y, right_ink)
        if left_en:
            _left_text(draw, left_en, gloss, left + 40, italian_y + 48, TRANSLATION)
        if right_en:
            _left_text(draw, right_en, gloss, mid + 44, italian_y + 48, TRANSLATION)
    draw.line((left + 18, top + header, right - 18, top + header), fill=rule, width=2)
    draw.line((mid, top + header, mid, bottom - 16), fill=rule, width=2)
    for index in range(1, len(rows)):
        y = top + header + index * row_h
        draw.line((left + 16, y, mid - 10, y), fill=rule, width=1)
        draw.line((mid + 10, y, right - 16, y), fill=rule, width=1)
    return host_y, bottom


def _paste_duo(image: Image.Image, speaker: str, center_y: int, pose: int, height: int, table_bottom: int) -> Image.Image:
    """The speaker stands beside the line. The other waits at the foot of their own column."""
    del height
    lift = (0, 8, 3)[pose] if pose < 3 else 0
    tall = 200
    quiet = 180
    rest = table_bottom - quiet // 2
    if speaker == "male":
        image = _paste_host(image, "male", 32, center_y - lift, tall, "left")
        return _paste_host(image, "female", WIDTH - 32, rest, quiet, "right")
    image = _paste_host(image, "female", WIDTH - 32, center_y - lift, tall, "right")
    return _paste_host(image, "male", 32, rest, quiet, "left")


def _stand_back_to_back(image, speaker: str, pose: int, center_y: int, male_h: int, female_h: int, shift: int, lift: int) -> Image.Image:
    """Shoulders meet at the middle. Each person faces out toward their own side."""
    del pose
    mid = WIDTH // 2
    overlap = -36
    male_y = center_y - (lift if speaker == "male" else 0)
    female_y = center_y - (lift if speaker == "female" else 0)
    male_edge = mid + overlap // 2 - (shift if speaker == "male" else 0)
    female_edge = mid - overlap // 2 + (shift if speaker == "female" else 0)
    if speaker == "female":
        image = _paste_host(image, "male", male_edge, male_y, male_h, "right", mirror=True)
        return _paste_host(image, "female", female_edge, female_y, female_h, "left", mirror=True)
    image = _paste_host(image, "female", female_edge, female_y, female_h, "left", mirror=True)
    return _paste_host(image, "male", male_edge, male_y, male_h, "right", mirror=True)


def _paste_host(
    image: Image.Image,
    gender: str,
    anchor: int,
    center_y: int,
    height: int,
    place: str,
    mirror: bool = False,
) -> Image.Image:
    name = "teacher_host_female.png" if gender == "female" else "teacher_host.png"
    path = Path(__file__).resolve().parent / "assets" / "characters" / name
    if not path.exists():
        return image
    sprite = Image.open(path).convert("RGBA")
    bounds = sprite.getbbox()
    if bounds:
        sprite = sprite.crop(bounds)
    width = max(1, int(sprite.width * height / sprite.height))
    fitted = sprite.resize((width, height), Image.Resampling.LANCZOS)
    if mirror:
        fitted = fitted.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if place == "center":
        x = anchor - width // 2
    elif place == "right":
        x = anchor - width
    else:
        x = anchor
    y = int(center_y - height / 2)
    y = max(248, min(y, HEIGHT - height - 20))
    plate = image.convert("RGBA")
    shadow = Image.new("RGBA", plate.size, (0, 0, 0, 0))
    foot = y + height - 6
    ImageDraw.Draw(shadow).ellipse((x + width // 5, foot, x + width * 4 // 5, foot + 14), fill=(120, 88, 48, 50))
    plate = Image.alpha_composite(plate, shadow.filter(ImageFilter.GaussianBlur(6)))
    plate.paste(fitted, (x, y), fitted)
    return plate.convert("RGB")


def _left_text(draw, text: str, font, x: int, y: int, fill) -> None:
    label = " ".join(str(text).split())
    if label:
        draw.text((x, y), label, font=font, fill=fill)


def _verb_gloss(text: str) -> str:
    """The English verb on its own, so the poster reads work / worked."""
    words = " ".join(str(text).split())
    if words.casefold().startswith("to "):
        words = words[3:]
    return words


def _italic(size: int) -> ImageFont.ImageFont:
    path = Path(r"C:\Windows\Fonts\georgiai.ttf")
    if path.exists():
        return ImageFont.truetype(str(path), size=size)
    return _font(size, kind="serif")


def _tracked(draw, text: str, font, x: int, width: int, y: int, fill, tracking: int) -> None:
    """Wide letter spacing, so a short English word can carry the poster."""
    label = text.strip()
    if not label:
        return
    widths = [draw.textlength(char, font=font) for char in label]
    total = sum(widths) + tracking * (len(label) - 1)
    cursor = x + max(0, (width - total) / 2)
    for char, used in zip(label, widths):
        draw.text((cursor, y), char, font=font, fill=fill)
        cursor += used + tracking


def _paint_sentence(draw, sides, row) -> None:
    left, right, left_en, right_en = row
    _paint_kicker(draw, sides[0], 330)
    _colored_block(draw, left, right, 420, WARM)
    _center(draw, left_en, _font(26, kind="serif"), 100, WIDTH - 200, 560, TRANSLATION)
    _paint_kicker(draw, sides[1], 680)
    _colored_block(draw, right, left, 770, POP)
    _center(draw, right_en, _font(26, kind="serif"), 100, WIDTH - 200, 910, TRANSLATION)


def _paint_intention(draw, sides, row) -> None:
    left, right, left_en, right_en = row
    _badge(draw, sides[2] or sides[0], 100, 360, WARM)
    _colored_block(draw, left, right, 450, WARM)
    _center(draw, left_en, _font(26, kind="serif"), 100, WIDTH - 200, 590, TRANSLATION)
    _badge(draw, sides[3] or sides[1], 100, 700, POP)
    _colored_block(draw, right, left, 790, POP)
    _center(draw, right_en, _font(26, kind="serif"), 100, WIDTH - 200, 930, TRANSLATION)


def _paint_overlap(draw, sides, row, shared: str) -> None:
    left, right, left_en, right_en = row
    _paint_note(draw, shared, 320, 28)
    _colored_block(draw, left, right, 520, WARM)
    _center(draw, left_en, _font(26, kind="serif"), 100, WIDTH - 200, 660, TRANSLATION)
    _colored_block(draw, right, left, 780, POP)
    _center(draw, right_en, _font(26, kind="serif"), 100, WIDTH - 200, 920, TRANSLATION)


def _paint_table(draw, sides, rows, shown: int) -> None:
    _paint_titles(draw, sides, 320)
    _paint_glosses(draw, sides, 400)
    body = _font(32, kind="ui")
    note = _font(22, kind="serif")
    top = 470
    visible = rows[: shown + 1]
    row_h = min(150, max(100, 900 // max(1, len(visible))))
    left_x, col_w = 88, 420
    right_x = 560
    for index, (left, right, left_en, right_en) in enumerate(visible):
        y = top + index * row_h
        if index == len(visible) - 1:
            draw.rounded_rectangle((72, y, WIDTH - 72, y + row_h - 12), radius=14, fill=BAND)
        _center(draw, left, body, left_x, col_w, y + 8, INK)
        _center(draw, right, body, right_x, col_w, y + 8, INK)
        if left_en:
            _center(draw, left_en, note, left_x, col_w, y + 52, TRANSLATION)
        if right_en:
            _center(draw, right_en, note, right_x, col_w, y + 52, TRANSLATION)


def _panel_sentence(draw, x, y, width, text, gloss, color, other, toward: bool) -> None:
    draw.rounded_rectangle((x, y, x + width, y + 520), radius=24, fill=(255, 250, 244), outline=color, width=4)
    _arrow(draw, x + width // 2, y + 70, color, toward)
    _colored_block(draw, text, other, y + 160, color, x + 16, width - 32)
    if gloss:
        _center(draw, gloss, _font(24, kind="serif"), x + 12, width - 24, y + 400, TRANSLATION)


def _arrow(draw, cx: int, cy: int, color, toward: bool) -> None:
    if toward:
        start, end = cx + 70, cx - 70
    else:
        start, end = cx - 70, cx + 70
    draw.line((start, cy, end, cy), fill=color, width=8)
    tip = end
    direction = -1 if toward else 1
    draw.polygon([(tip, cy), (tip - 22 * direction, cy - 14), (tip - 22 * direction, cy + 14)], fill=color)


def _badge(draw, text: str, x: int, y: int, color) -> None:
    font = _font(26, bold=True)
    label = text.strip() or "side"
    _center(draw, label, font, x, WIDTH - 200, y, color)


def _colored_block(draw, text, other, y, hot, x=100, width=WIDTH - 200) -> None:
    font = _font(36, kind="ui")
    other_words = {word.casefold() for word in _bare_words(other)}
    words = text.split()
    lines: list[list[str]] = []
    current: list[str] = []
    for word in words:
        trial = " ".join(current + [word])
        if current and draw.textlength(trial, font=font) > width:
            lines.append(current)
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(current)
    cursor = y
    for line in lines[:3]:
        pieces = []
        for word in line:
            bare = word.strip(".,!?").casefold()
            color = hot if bare and bare not in other_words else INK
            pieces.append((word, color))
        total = sum(draw.textlength(word + " ", font=font) for word, _color in pieces)
        start = x + max(0, (width - total) / 2)
        for word, color in pieces:
            draw.text((start, cursor), word, font=font, fill=color)
            start += draw.textlength(word + " ", font=font)
        cursor += font.size + 8


def _bare_words(text: str) -> list[str]:
    return [word.strip(".,!?") for word in text.split()]


def _paint_heading(
    draw: ImageDraw.ImageDraw,
    title: str,
    x: int,
    width: int,
    y: int,
    font,
    end_font,
    color: tuple[int, int, int],
    split: tuple[str, str, str, str] | None,
    side: int,
) -> None:
    if split is None:
        _center(draw, title, end_font, x, width, y, color)
        return
    stem, ending = (split[0], split[1]) if side == 0 else (split[2], split[3])
    stem_w = draw.textlength(stem, font=font)
    end_w = draw.textlength(ending, font=end_font)
    start = x + max(0, (width - stem_w - end_w) / 2)
    draw.text((start, y), stem, font=font, fill=INK)
    draw.text((start + stem_w, y), ending, font=end_font, fill=color)


def _paste_teacher(image: Image.Image, gender: str, card_bottom: int) -> Image.Image:
    name = "teacher_host_female.png" if gender == "female" else "teacher_host.png"
    path = Path(__file__).resolve().parent / "assets" / "characters" / name
    if not path.exists():
        return image
    sprite = Image.open(path).convert("RGBA")
    height = 280
    width = max(1, int(sprite.width * height / sprite.height))
    fitted = sprite.resize((width, height), Image.Resampling.LANCZOS)
    x = WIDTH - width - 28
    y = max(card_bottom + 8, HEIGHT - height - 48)
    if y + height > HEIGHT - 24:
        y = HEIGHT - height - 24
    plate = image.convert("RGBA")
    shadow = Image.new("RGBA", plate.size, (0, 0, 0, 0))
    foot = y + height - 6
    ImageDraw.Draw(shadow).ellipse((x + width // 5, foot, x + width * 4 // 5, foot + 16), fill=(120, 88, 48, 55))
    plate = Image.alpha_composite(plate, shadow.filter(ImageFilter.GaussianBlur(8)))
    plate.paste(fitted, (x, y), fitted)
    return plate.convert("RGB")


def _sides(lesson: Lesson) -> tuple[str, str, str, str]:
    parts = [part.strip() for part in lesson.grammar_focus.split("||")]
    if len(parts) >= 2 and parts[0] and parts[1]:
        return (
            parts[0],
            parts[1],
            parts[2] if len(parts) > 2 else "",
            parts[3] if len(parts) > 3 else "",
        )
    topic = " ".join(lesson.topic.split())
    folded = topic.casefold()
    for token in (" vs ", " versus "):
        at = folded.find(token)
        if at > 0:
            return topic[:at].strip(), topic[at + len(token) :].strip(), "", ""
    return topic, "", "", ""


def _pair_row(line: Line) -> tuple[str, str, str, str]:
    left, right = _split_pair(line.target)
    left_en, right_en = _split_pair(line.learner)
    return left, right, left_en, right_en


def _split_pair(text: str) -> tuple[str, str]:
    cleaned = " ".join(text.split())
    if "||" not in cleaned:
        return cleaned, ""
    left, right = cleaned.split("||", 1)
    return left.strip(), right.strip()


def _ending_split(left: str, right: str) -> tuple[str, str, str, str] | None:
    """lavorare / lavorato shares lavor, so are and ato can take the color."""
    one = left.strip()
    two = right.strip()
    if not one or not two:
        return None
    shared = 0
    for first, second in zip(one.casefold(), two.casefold()):
        if first != second:
            break
        shared += 1
    if shared >= 4 and len(one) - shared == 2 and len(two) - shared == 2:
        vowel = one[shared - 1].casefold()
        grown = (vowel + one[shared:].casefold(), vowel + two[shared:].casefold())
        if grown in {("are", "ato"), ("ere", "uto"), ("ire", "ito")}:
            shared -= 1
    if shared < 3 or len(one) - shared < 2 or len(two) - shared < 2:
        return None
    return one[:shared], one[shared:], two[:shared], two[shared:]


def _say(parts: list[str]) -> str:
    spoken: list[str] = []
    for part in parts:
        text = " ".join(part.split())
        if not text:
            continue
        text = text[0].upper() + text[1:]
        if text[-1] not in ".!?":
            text += "."
        spoken.append(text)
    return " ".join(spoken)
