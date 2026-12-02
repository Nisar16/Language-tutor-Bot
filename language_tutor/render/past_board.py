"""Whiteboard steps for the everyday past.

Each card shows one move: the ending, the helping verb, or the finished sentence.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from language_tutor.dialogue.past_lesson import CHOICE_CAPTION, ENDING_CAPTION
from language_tutor.progress import report
from language_tutor.render.frames import (
    HEIGHT,
    WIDTH,
    _board_page,
    _center,
    _draw_board_title,
    _font,
    _soft_panel,
    _wrap,
)
from language_tutor.schema import Lesson, Line

INK = (52, 42, 36)
POP = (20, 96, 230)
GLOSS = (122, 96, 70)
WARM = (166, 54, 48)
PANEL = (88, 268, WIDTH - 88, 1760)

_LABELS = {
    "example": "THE EXAMPLE",
}

_PRESENT = (
    ("Io", "ho", "sono"),
    ("Tu", "hai", "sei"),
    ("Lui/Lei", "ha", "è"),
    ("Noi", "abbiamo", "siamo"),
    ("Voi", "avete", "siete"),
    ("Loro", "hanno", "sono"),
)


def past_frames(lesson: Lesson, folder: Path, header: str = "", gender: str = "male") -> list[dict]:
    frames: list[dict] = []
    chart = _board_chart(lesson)
    total = len(lesson.lines)
    for line in lesson.lines:
        report(f"Drawing step {line.index} of {total}.")
        kind = line.learning_point.strip()
        if kind == "title":
            frames.extend(_title_frames(lesson, line, header, folder, total, gender))
            continue
        if kind == "chart":
            frames.extend(_chart_frames(lesson, line, header, chart, folder, total, gender))
            continue
        if kind == "example":
            frames.extend(_example_frames(lesson, line, header, chart, folder, total, gender))
            continue
        for lit in (True, False):
            image = _paint_step(line, header, chart, total, lit, gender)
            suffix = "-on" if lit else "-off"
            path = folder / f"past-beat-{line.index:02d}{suffix}.png"
            image.save(path)
            speaks = lit and (line.say_in or "target") == "learner"
            frames.append(
                {
                    "shot_id": line.index,
                    "beat": 1,
                    "kind": "past",
                    "at_sec": 0.4,
                    "duration_sec": line.duration_sec,
                    "voice": line.learner.strip() if speaks else "",
                    "language": lesson.learner_language,
                    "path": str(path),
                    "blink": True,
                }
            )
    return frames


def _title_frames(lesson: Lesson, line: Line, header: str, folder: Path, total: int, gender: str) -> list[dict]:
    """The title pops in, then stays while the opening line is said."""
    frames = []
    scales = ((1, 0.62, 0.06), (2, 0.84, 0.05), (3, 1.0, 1.5))
    for beat, scale, duration in scales:
        image = _paint_title(lesson, header, line, total, scale, gender)
        path = folder / f"past-beat-{line.index:02d}-pop-{beat}.png"
        image.save(path)
        frames.append(
            {
                "shot_id": line.index,
                "beat": beat,
                "kind": "past",
                "at_sec": 0.0,
                "duration_sec": duration,
                "voice": line.learner.strip() if beat == 3 else "",
                "language": lesson.learner_language,
                "path": str(path),
            }
        )
    return frames


def _example_frames(
    lesson: Lesson,
    line: Line,
    header: str,
    chart: list,
    folder: Path,
    total: int,
    gender: str,
) -> list[dict]:
    """The ending change, then the same past for all six people."""
    frames = []
    for lit in (True, False):
        image = _paint_step(line, header, chart, total, lit, gender)
        suffix = "-on" if lit else "-off"
        path = folder / f"past-beat-{line.index:02d}{suffix}.png"
        image.save(path)
        speaks = lit and (line.say_in or "target") == "learner"
        frames.append(
            {
                "shot_id": line.index,
                "beat": 1,
                "kind": "past",
                "at_sec": 0.4,
                "duration_sec": line.duration_sec,
                "voice": line.learner.strip() if speaks else "",
                "language": lesson.learner_language,
                "path": str(path),
                "blink": True,
            }
        )
    spoken = _forms_line(line)
    for row in range(6):
        image = _paint_step(line, header, chart, total, True, gender, "forms", row)
        path = folder / f"past-beat-{line.index:02d}-forms-{row}.png"
        image.save(path)
        frames.append(
            {
                "shot_id": line.index,
                "beat": 2,
                "kind": "past",
                "at_sec": 0.2,
                "duration_sec": 2.4,
                "voice": spoken if row == 0 else "",
                "language": lesson.learner_language,
                "path": str(path),
                "blink": True,
            }
        )
    return frames


def _chart_frames(
    lesson: Lesson,
    line: Line,
    header: str,
    chart: list,
    folder: Path,
    total: int,
    gender: str,
) -> list[dict]:
    """One beat. Essere and avere light up, and the line is only the choice."""
    from language_tutor.dialogue.past_lesson import CHART_BEATS

    frames = []
    for beat, (focus, speech) in enumerate(CHART_BEATS, start=1):
        for lit in (True, False):
            image = _paint_step(line, header, chart, total, lit, gender, focus)
            suffix = "on" if lit else "off"
            path = folder / f"past-beat-{line.index:02d}-b{beat}-{suffix}.png"
            image.save(path)
            frames.append(
                {
                    "shot_id": line.index,
                    "beat": beat,
                    "kind": "past",
                    "at_sec": 0.2,
                    "duration_sec": 2.4,
                    "voice": speech if lit else "",
                    "language": lesson.learner_language,
                    "path": str(path),
                    "blink": True,
                }
            )
    return frames


_SHOWN = (
    ("-ARE", "-ATO", [("parlare", "parlato")]),
    ("-ERE", "-UTO", [("credere", "creduto")]),
    ("-IRE", "-ITO", [("dormire", "dormito")]),
)


def _paint_step(
    line: Line,
    header: str,
    chart: list,
    total: int,
    lit: bool,
    gender: str,
    focus: str = "",
    active: int | None = None,
) -> Image.Image:
    """The ending table stays up. An example shows only that verb becoming its past form."""
    image, draw = _open(header, line, total)
    kind = line.learning_point.strip()
    ending = ""
    focus_verb = ""
    if kind == "example":
        parts = _bars(line.example)
        ending = parts[0].lower() if parts else ""
        focus_verb = parts[2] if len(parts) > 2 else ""
    shown = chart if chart else list(_SHOWN)
    step1_bottom, step1_point = _paint_rule_table(draw, shown, 328, kind, ending, lit, focus_verb)
    step2_top = step1_bottom + 16
    step2_bottom, step2_point = _paint_helper_table(draw, step2_top, kind, "", lit, focus)
    word_point = None
    host_y = step1_point[1]
    host_x = None
    if kind == "replace":
        _bottom_caption(draw, ENDING_CAPTION)
    elif kind == "chart":
        host_y = (step1_bottom + 16 + step2_bottom) / 2
        _bottom_caption(draw, CHOICE_CAPTION)
    elif kind == "example" and focus == "forms":
        host_y = _paint_paradigm(draw, line, step2_bottom + 14, active)
    elif kind == "example":
        word_point = _paint_word_change(draw, line, step2_bottom + 16)
        host_y = step2_bottom + 150
        host_x = word_point[0] + 24
    if kind == "replace":
        aim = step1_point
    elif kind == "chart":
        aim = step2_point
    elif focus == "forms" and active is not None:
        aim = (834, int(host_y), "left")
    elif focus == "forms":
        aim = None
    else:
        aim = word_point or step2_point
    image = _paste_static(image, gender, int(host_y), host_x)
    if aim is not None and lit:
        direction = aim[2] if len(aim) > 2 else "left"
        _point_beside(image, aim[0], aim[1], direction)
    return image


def _paint_title(lesson: Lesson, header: str, line: Line, total: int, scale: float, gender: str = "female") -> Image.Image:
    image = _board_page()
    _draw_board_title(image, header.strip() or "Lesson")
    image = _soft_panel(image, PANEL)
    draw = ImageDraw.Draw(image)
    size = max(36, int(92 * scale))
    font = _font(size, kind="serif")
    _center(draw, "Present to past", font, 80, WIDTH - 160, 700 - size // 2, INK)
    if scale >= 1:
        rule = _font(32, kind="serif")
        _center(draw, "First the ending. Then choose essere or avere.", rule, 80, WIDTH - 160, 700 + size // 2 + 28, INK)
        chip_y = 700 + size // 2 + 100
        for index, (old, new) in enumerate((("-ARE", "-ATO"), ("-ERE", "-UTO"), ("-IRE", "-ITO"))):
            _title_chip(draw, f"{old}  →  {new}", 150 + index * 270, chip_y)
        _paint_title_samples(draw, lesson, chip_y + 78)
    mark = f"{line.index} of {total}"
    mark_font = _font(22, bold=True)
    draw.text((WIDTH - 130 - draw.textlength(mark, font=mark_font), 300), mark, font=mark_font, fill=GLOSS)
    return _paste_static(image, gender, 1080)


def _paint_title_samples(draw: ImageDraw.ImageDraw, lesson: Lesson, top: int) -> None:
    """One ending change for each type, with no helper in front of the past form."""
    samples: list[tuple[str, str]] = []
    for line in lesson.lines:
        if line.learning_point != "example":
            continue
        parts = _bars(line.example)
        if len(parts) < 4:
            continue
        samples.append((parts[2], parts[3]))
    font = _font(36, bold=True)
    y = top
    for infinitive, participle in samples:
        left = f"{infinitive}   →   "
        left_w = draw.textlength(left, font=font)
        rest_w = draw.textlength(participle, font=font)
        x = int((WIDTH - left_w - rest_w) / 2)
        draw.text((x, y), left, font=font, fill=INK)
        draw.text((x + int(left_w), y), participle, font=font, fill=POP)
        y += 52


def _title_chip(draw: ImageDraw.ImageDraw, text: str, x: int, y: int) -> None:
    font = _font(22, bold=True)
    width = int(draw.textlength(text, font=font)) + 28
    draw.rounded_rectangle((x, y, x + width, y + 48), radius=16, fill=(255, 246, 230), outline=(186, 146, 88), width=2)
    draw.text((x + 14, y + 10), text, font=font, fill=INK)


def _open(header: str, line: Line, total: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = _board_page()
    _draw_board_title(image, header.strip() or "Lesson")
    image = _soft_panel(image, PANEL)
    draw = ImageDraw.Draw(image)
    _center(draw, "PRESENT TO PAST", _font(26, bold=True), 80, WIDTH - 280, 300, INK)
    mark = f"{line.index} of {total}"
    mark_font = _font(22, bold=True)
    mark_w = draw.textlength(mark, font=mark_font)
    draw.text((WIDTH - 130 - mark_w, 300), mark, font=mark_font, fill=GLOSS)
    return image, draw


def _headline(draw: ImageDraw.ImageDraw, text: str) -> None:
    font = _font(30, kind="serif")
    rows = _wrap(draw, text, font, 860)[:2]
    y = 348
    for row in rows:
        _center(draw, row, font, 80, WIDTH - 160, y, INK)
        y += font.size + 6


def _paint_replace(draw: ImageDraw.ImageDraw, top: int) -> None:
    rows = (("are", "ato"), ("ere", "uto"), ("ire", "ito"))
    y = top
    arrow = _font(36, bold=True)
    word = _font(36, kind="serif")
    for old, new in rows:
        _center_runs(
            draw,
            [(old, word, INK), ("  →  ", arrow, GLOSS), (new, word, POP)],
            y,
        )
        y += 64


def _paint_choice(draw: ImageDraw.ImageDraw, top: int) -> None:
    _choice_box(draw, "HO", "most verbs", POP, 150, top)
    _choice_box(draw, "SONO", "when you move", WARM, WIDTH / 2 + 20, top)


def _choice_box(draw: ImageDraw.ImageDraw, title: str, note: str, color: tuple[int, int, int], x: float, y: int) -> None:
    width = 360
    draw.rounded_rectangle((x, y, x + width, y + 220), radius=24, outline=color, width=4)
    _center(draw, title, _font(48, kind="serif"), int(x), width, y + 40, color)
    _center(draw, note, _font(30, kind="serif"), int(x), width, y + 120, GLOSS)


def _paint_pair(draw: ImageDraw.ImageDraw, line: Line, top: int) -> None:
    parts = _bars(line.example)
    left = parts[:3]
    right = parts[3:6]
    _center(draw, "Choose ho or sono.", _font(32, kind="serif"), 80, WIDTH - 160, top, INK)
    _example_box(draw, "MOST VERBS", left, POP, 120, top + 56)
    _example_box(draw, "WHEN YOU MOVE", right, WARM, WIDTH / 2 + 10, top + 56)


def _example_box(
    draw: ImageDraw.ImageDraw,
    title: str,
    parts: list[str],
    color: tuple[int, int, int],
    x: float,
    y: int,
) -> None:
    infinitive = parts[0] if parts else ""
    sentence = parts[1] if len(parts) > 1 else ""
    gloss = parts[2] if len(parts) > 2 else ""
    width = 400
    draw.rounded_rectangle((x, y, x + width, y + 340), radius=24, outline=color, width=4)
    _center(draw, title, _font(22, bold=True), int(x), width, y + 24, color)
    _center(draw, infinitive, _font(32, kind="serif"), int(x), width, y + 80, INK)
    _center(draw, sentence, _fit(draw, sentence, width - 36, 40), int(x), width, y + 160, color)
    _center(draw, gloss.rstrip("."), _font(28, kind="serif"), int(x), width, y + 240, GLOSS)


def _board_chart(lesson: Lesson) -> list[tuple[str, str, list[tuple[str, str]]]]:
    if lesson.lines and lesson.lines[0].learning_point.strip() == "rules":
        return _chart_rows(lesson.lines[0].example)
    return _chart_from_examples(lesson)


def _chart_from_examples(lesson: Lesson) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """The example column uses the same verbs the lesson explains."""
    picked: dict[str, list[tuple[str, str]]] = {"are": [], "ere": [], "ire": []}
    endings = {"are": "ato", "ere": "uto", "ire": "ito"}
    for line in lesson.lines:
        if line.learning_point.strip() != "example":
            continue
        parts = _bars(line.example)
        if len(parts) < 3:
            continue
        ending = parts[0].lower()
        if ending not in picked:
            continue
        infinitive = parts[2]
        given = parts[3] if len(parts) > 3 else ""
        pair = (infinitive, _bare_participle(infinitive, ending, given))
        if pair not in picked[ending]:
            picked[ending].append(pair)
    rows = []
    for ending in ("are", "ere", "ire"):
        if picked[ending]:
            rows.append((f"-{ending.upper()}", f"-{endings[ending].upper()}", picked[ending]))
    return rows


def _chart_rows(example: str) -> list[tuple[str, str, list[tuple[str, str]]]]:
    parts = _bars(example)
    rows = []
    for index in range(0, len(parts) - 3, 4):
        old, new, verb, done = parts[index : index + 4]
        rows.append((f"-{old}", f"-{new}", [(verb, done)]))
    return rows


def _paint_name(draw: ImageDraw.ImageDraw, line: Line) -> None:
    font = _fit(draw, line.target, 860, 78, kind="serif")
    _center(draw, line.target, font, 110, WIDTH - 220, 640, POP)
    gloss = _font(36, kind="serif")
    rows = _wrap(draw, line.learner.strip(), gloss, 760)[:3]
    y = 640 + font.size + 40
    for row in rows:
        _center(draw, row, gloss, 140, WIDTH - 280, y, GLOSS)
        y += gloss.size + 12


def _paint_formula(draw: ImageDraw.ImageDraw, line: Line) -> None:
    parts = _bars(line.example)
    left = _slashes(parts[0]) if parts else ["AVERE", "ESSERE"]
    right = _slashes(parts[1]) if len(parts) > 1 else ["PAST FORM"]
    box_w, box_h = 390, 460
    gap = 70
    total = box_w * 2 + gap
    x = (WIDTH - total) / 2
    y = 430
    _slot(draw, (x, y, x + box_w, y + box_h), left, WARM)
    plus = _font(64, kind="serif")
    plus_w = draw.textlength("+", font=plus)
    draw.text((x + box_w + (gap - plus_w) / 2, y + box_h / 2 - 40), "+", font=plus, fill=INK)
    _slot(draw, (x + box_w + gap, y, x + total, y + box_h), right, POP)
    gloss = _font(32, kind="serif")
    rows = _wrap(draw, line.learner.strip(), gloss, 820)[:2]
    cursor = y + box_h + 48
    for row in rows:
        _center(draw, row, gloss, 120, WIDTH - 240, cursor, INK)
        cursor += gloss.size + 10


def _slot(draw: ImageDraw.ImageDraw, box: tuple, lines: list[str], color: tuple[int, int, int]) -> None:
    draw.rounded_rectangle(box, radius=28, outline=color, width=4)
    x0, y0, x1, _y1 = box
    width = x1 - x0
    title = lines[0] if lines else ""
    body = lines[1:] if len(lines) > 1 else []
    title_font = _font(22, bold=True)
    _center(draw, title, title_font, int(x0), int(width), int(y0) + 36, color)
    cursor = int(y0) + 120
    for row in body:
        small = row.casefold() == "or"
        face = _font(28 if small else 48, kind="serif")
        fill = GLOSS if small else INK
        _center(draw, row, face, int(x0), int(width), cursor, fill)
        cursor += face.size + (18 if small else 28)


def _paint_verb(draw: ImageDraw.ImageDraw, line: Line) -> None:
    font = _fit(draw, line.target, 880, 96, kind="serif")
    gloss = line.learner.strip()
    gloss_font = _font(40, kind="serif")
    top = 700 if gloss else 760
    _center(draw, line.target, font, 100, WIDTH - 200, top, POP)
    if gloss:
        _center(draw, gloss, gloss_font, 100, WIDTH - 200, top + font.size + 28, GLOSS)


def _paint_change(draw: ImageDraw.ImageDraw, line: Line, origin: int = 430) -> None:
    parts = _bars(line.example)
    infinitive = parts[0] if parts else line.target
    participle = parts[1] if len(parts) > 1 else line.target
    old = parts[2] if len(parts) > 2 else ""
    new = parts[3] if len(parts) > 3 else ""
    tucked = origin > 500
    verb_size = 48 if tucked else 64
    verb_font = _fit(draw, infinitive, 860, verb_size, kind="serif")
    _center(draw, infinitive, verb_font, 100, WIDTH - 200, origin, INK)
    if old and new:
        stem = infinitive[: -len(old)] if infinitive.endswith(old) else infinitive
        _swap_row(draw, stem, f"-{old.upper()}", origin + (110 if tucked else 190), WARM, 46 if tucked else 58)
        _arrow_down(draw, origin + (200 if tucked else 330))
        _swap_row(draw, stem, f"-{new.upper()}", origin + (280 if tucked else 430), POP, 46 if tucked else 58)
        done = _fit(draw, participle, 860, 60 if tucked else 78, kind="serif")
        _center(draw, participle, done, 100, WIDTH - 200, origin + (400 if tucked else 610), POP)
        return
    _arrow_down(draw, origin + 190)
    done = _fit(draw, participle, 860, 84, kind="serif")
    _center(draw, participle, done, 100, WIDTH - 200, origin + 330, POP)


def _swap_row(
    draw: ImageDraw.ImageDraw,
    stem: str,
    ending: str,
    y: int,
    ending_fill: tuple[int, int, int],
    size: int = 58,
) -> None:
    stem_font = _font(size, kind="serif")
    end_font = _font(size, bold=True, kind="serif")
    _center_runs(
        draw,
        [(stem, stem_font, INK), (ending, end_font, ending_fill)],
        y,
    )


def _paint_join(draw: ImageDraw.ImageDraw, line: Line, origin: int = 430) -> None:
    parts = _bars(line.example)
    infinitive = parts[0] if parts else ""
    helper = parts[1] if len(parts) > 1 else ""
    participle = parts[2] if len(parts) > 2 else ""
    extra = parts[3] if len(parts) > 3 else ""
    note = "" if extra.lower() in {"are", "ere", "ire"} else extra
    cursor = origin
    if infinitive:
        face = _fit(draw, infinitive, 860, 48, kind="serif")
        _center(draw, infinitive, face, 100, WIDTH - 200, cursor, GLOSS)
        cursor += face.size + 36
    if helper and participle:
        _pair(draw, helper, participle, cursor, WARM if helper == "sono" else POP)
        cursor += 150
    sentence = _fit(draw, line.target, 900, 72, kind="serif")
    _center(draw, line.target, sentence, 90, WIDTH - 180, cursor, POP)
    cursor += sentence.size + 24
    if line.learner.strip():
        gloss = _font(36, kind="serif")
        _center(draw, line.learner.strip(), gloss, 100, WIDTH - 200, cursor, GLOSS)
        cursor += gloss.size + 28
    if note:
        note_font = _font(30, kind="serif")
        _center(draw, note, note_font, 100, WIDTH - 200, cursor, WARM)


def _pair(draw: ImageDraw.ImageDraw, left: str, right: str, y: int, left_fill: tuple[int, int, int]) -> None:
    font = _font(48, kind="serif")
    plus = _font(48, kind="serif")
    left_w = draw.textlength(left, font=font) + 64
    right_w = draw.textlength(right, font=font) + 64
    plus_w = draw.textlength("+", font=plus)
    gap = 28
    total = left_w + gap + plus_w + gap + right_w
    x = (WIDTH - total) / 2
    _chip(draw, left, x, y, left_w, font, left_fill)
    draw.text((x + left_w + gap, y + 18), "+", font=plus, fill=INK)
    _chip(draw, right, x + left_w + gap + plus_w + gap, y, right_w, font, POP)


def _chip(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: float,
    y: int,
    width: float,
    font,
    fill: tuple[int, int, int],
) -> None:
    draw.rounded_rectangle((x, y, x + width, y + 96), radius=22, outline=fill, width=3)
    _center(draw, text, font, int(x), int(width), y + 22, fill)


def _example_marks(line: Line) -> tuple[str, str]:
    parts = _bars(line.example)
    ending = parts[0].lower() if parts else ""
    helper = parts[1].lower() if len(parts) > 1 else ""
    return ending, helper


def _paint_present(draw: ImageDraw.ImageDraw, top: int, helper: str, lit: bool) -> int:
    """The present of avere and essere. One io form blinks with the example."""
    headers = ("Present", "Avere (to have)", "Essere (to be)")
    widths = (230, 340, 340)
    table_w = sum(widths)
    left = (WIDTH - table_w) / 2
    head_font = _font(22, bold=True)
    body = _font(32, kind="ui")
    row_h = 62
    head_h = 54
    bottom = top + head_h + row_h * len(_PRESENT)
    band = (226, 236, 255)
    draw.rounded_rectangle((left, top, left + table_w, bottom), radius=22, outline=(214, 196, 168), width=2)
    if lit and helper in {"ho", "sono"}:
        cell_left = left + widths[0]
        cell_width = widths[1] if helper == "ho" else widths[2]
        if helper == "sono":
            cell_left += widths[1]
        band_top = top + head_h
        draw.rectangle(
            (cell_left + 8, band_top + 8, cell_left + cell_width - 8, band_top + row_h - 8),
            fill=band,
            outline=band,
        )
    draw.line((left + 16, top + head_h, left + table_w - 16, top + head_h), fill=(186, 146, 88), width=3)
    cursor_x = left
    for index, title in enumerate(headers):
        color = GLOSS
        if lit and index == 1 and helper == "ho":
            color = POP
        if lit and index == 2 and helper == "sono":
            color = WARM
        _center(draw, title, head_font, int(cursor_x), widths[index], top + 14, color)
        cursor_x += widths[index]
    cursor_x = left
    for index in range(len(widths) - 1):
        cursor_x += widths[index]
        draw.line((cursor_x, top + 12, cursor_x, bottom - 12), fill=(226, 214, 196), width=2)
    for row_index, (person, have, be) in enumerate(_PRESENT):
        y = top + head_h + row_index * row_h + 12
        draw.text((left + 36, y), person, font=body, fill=INK)
        have_fill = POP if lit and row_index == 0 and helper == "ho" else INK
        be_fill = WARM if lit and row_index == 0 and helper == "sono" else INK
        _center(draw, have, body, int(left + widths[0]), widths[1], y, have_fill)
        _center(draw, be, body, int(left + widths[0] + widths[1]), widths[2], y, be_fill)
    return bottom


def _paint_rule_table(
    draw: ImageDraw.ImageDraw,
    rows: list,
    top: int,
    kind: str,
    ending: str,
    lit: bool,
    focus_verb: str = "",
) -> tuple[int, tuple[int, int]]:
    """Present infinitive, past ending, and the verbs this lesson will explain."""
    draw.text((100, top), "STEP 1", font=_font(22, bold=True), fill=POP if lit and kind == "replace" else GLOSS)
    top += 30
    headers = ("Present infinitive", "Past ending", "Example")
    widths = (210, 160, 354)
    table_w = sum(widths)
    left = 96
    head_font = _font(20, bold=True)
    head_h = 44
    most = max((len(row[2]) for row in rows), default=1)
    row_h = 78 if most < 2 else 100
    count = max(1, len(rows))
    bottom = top + head_h + row_h * count
    band = (226, 236, 255)
    active = {"are": 0, "ere": 1, "ire": 2}.get(ending, -1)
    whole = lit and kind == "replace"
    draw.rounded_rectangle((left, top, left + table_w, bottom), radius=16, outline=(214, 196, 168), width=2)
    if whole:
        draw.rectangle((left + 3, top + head_h + 2, left + table_w - 3, bottom - 3), fill=band)
    elif lit and 0 <= active < count:
        y0 = top + head_h + active * row_h
        draw.rectangle((left + 3, y0 + 2, left + table_w - 3, y0 + row_h - 2), fill=band)
    draw.line((left + 12, top + head_h, left + table_w - 12, top + head_h), fill=(186, 146, 88), width=2)
    cursor = left
    for index, title in enumerate(headers):
        _center(draw, title, head_font, int(cursor), widths[index], top + 8, GLOSS)
        cursor += widths[index]
    cursor = left
    for index in range(len(widths) - 1):
        cursor += widths[index]
        draw.line((cursor, top + 8, cursor, bottom - 8), fill=(226, 214, 196), width=2)
    end_font = _font(28, bold=True)
    sample_font = _font(22, kind="serif")
    end_sample = _font(22, bold=True, kind="serif")
    arrow_font = _font(20, bold=True)
    for index, row in enumerate(rows):
        old, new, samples = row
        y = top + head_h + index * row_h
        text_y = y + (row_h - end_font.size) / 2
        hot = whole or (lit and index == active)
        _center(draw, old, end_font, int(left), widths[0], int(text_y), WARM if hot else INK)
        _center(draw, new, end_font, int(left + widths[0]), widths[1], int(text_y), POP if hot else INK)
        if not samples:
            continue
        line_h = sample_font.size + 6
        block = line_h * len(samples)
        sample_y = y + (row_h - block) / 2
        ending_letters = old.lstrip("-").lower()
        new_letters = new.lstrip("-").lower()
        for verb, done in samples:
            named = not focus_verb or verb.lower() == focus_verb.lower()
            show = hot and named
            stem = verb[: -len(ending_letters)] if ending_letters and verb.lower().endswith(ending_letters) else verb
            past_stem = done[: -len(new_letters)] if new_letters and done.lower().endswith(new_letters) else done
            _center_in(
                draw,
                [
                    (stem, sample_font, INK),
                    (ending_letters, end_sample, WARM if show else INK),
                    (" → ", arrow_font, GLOSS),
                    (past_stem, sample_font, INK),
                    (new_letters, end_sample, POP if show else INK),
                ],
                left + widths[0] + widths[1],
                widths[2],
                sample_y,
            )
            sample_y += line_h
    target = active if 0 <= active < count else 0
    if whole or active < 0:
        point_y = (top + head_h + bottom) / 2
    else:
        point_y = top + head_h + target * row_h + row_h / 2
    point = (int(left + table_w + 14), int(point_y))
    return bottom, point


def _form_spot(form: str) -> tuple[int, int] | None:
    """The row and column of one present form, such as hai or è."""
    for row, (_person, have, be) in enumerate(_PRESENT):
        if form == have:
            return row, 1
        if form == be:
            return row, 2
    return None


def _paint_helper_table(
    draw: ImageDraw.ImageDraw,
    top: int,
    kind: str,
    helper: str,
    lit: bool,
    focus: str = "",
) -> tuple[int, tuple]:
    """The whole present chart. The spoken beat lights avere and essere, then the present column."""
    draw.text((96, top), "STEP 2", font=_font(22, bold=True), fill=POP if lit and kind == "chart" else GLOSS)
    table_top = top + 32
    headers = ("Present", "Avere (to have)", "Essere (to be)")
    widths = (180, 272, 272)
    table_w = sum(widths)
    left = 96
    head_font = _font(20, bold=True)
    body = _font(30, kind="ui")
    head_h = 44
    row_h = 58
    bottom = table_top + head_h + row_h * len(_PRESENT)
    band = (226, 236, 255)
    spot = _form_spot(helper) if kind == "example" else None
    draw.rounded_rectangle((left, table_top, left + table_w, bottom), radius=16, outline=(214, 196, 168), width=2)
    if lit and kind == "chart" and focus == "helpers":
        draw.rectangle((left + widths[0] + 2, table_top + 3, left + table_w - 3, bottom - 3), fill=band)
    elif lit and kind == "chart" and focus == "present":
        y0 = table_top + head_h
        draw.rectangle((left + widths[0] + 4, y0 + 2, left + widths[0] + widths[1] - 4, y0 + row_h - 2), fill=band)
        draw.rectangle((left + widths[0] + widths[1] + 4, y0 + 2, left + table_w - 4, y0 + row_h - 2), fill=band)
    elif lit and spot is not None:
        row_index, col = spot
        cell_left = left + (widths[0] if col == 1 else widths[0] + widths[1])
        y0 = table_top + head_h + row_index * row_h
        draw.rectangle((cell_left + 4, y0 + 2, cell_left + widths[col] - 4, y0 + row_h - 2), fill=band)
    io_top = table_top + head_h
    draw.line((left + 10, io_top, left + table_w - 10, io_top), fill=(186, 146, 88), width=2)
    cursor = left
    for index, title in enumerate(headers):
        color = GLOSS
        if lit and kind == "chart" and focus == "helpers" and index > 0:
            color = POP if index == 1 else WARM
        if lit and kind == "chart" and focus == "present" and index > 0:
            color = POP if index == 1 else WARM
        if lit and spot is not None and index == spot[1]:
            color = WARM if spot[1] == 2 else POP
        _center(draw, title, head_font, int(cursor), widths[index], table_top + 7, color)
        cursor += widths[index]
    cursor = left
    for index in range(len(widths) - 1):
        cursor += widths[index]
        draw.line((cursor, table_top + 6, cursor, bottom - 6), fill=(226, 214, 196), width=2)
    for row_index, (person, have, be) in enumerate(_PRESENT):
        y = table_top + head_h + row_index * row_h + 6
        person_fill = INK
        draw.text((left + 18, y), person, font=body, fill=person_fill)
        have_fill = INK
        be_fill = INK
        if lit and kind == "chart" and focus == "present" and row_index == 0:
            have_fill = POP
            be_fill = WARM
        if lit and spot is not None and row_index == spot[0]:
            if spot[1] == 1:
                have_fill = POP
            else:
                be_fill = WARM
        _center(draw, have, body, int(left + widths[0]), widths[1], y, have_fill)
        _center(draw, be, body, int(left + widths[0] + widths[1]), widths[2], y, be_fill)
    if kind == "chart" and focus == "present":
        point = (int(left + table_w + 14), int(table_top + head_h + row_h / 2), "left")
    elif kind == "chart" and focus == "helpers":
        point = (int(left + table_w + 14), int(table_top + head_h / 2), "left")
    elif spot is not None:
        row_index, _col = spot
        point = (int(left + table_w + 14), int(table_top + head_h + row_index * row_h + row_h / 2), "left")
    else:
        point = (int(left + table_w + 14), int(io_top + row_h / 2), "left")
    return bottom, point


def _host_path(gender: str) -> Path:
    name = "teacher_host_female.png" if gender == "female" else "teacher_host.png"
    return Path(__file__).resolve().parent / "assets" / "characters" / name


def _host_span() -> tuple[int, int, int]:
    """Width, height, and left edge of the teacher in the right-hand lane."""
    height = 240
    width = max(1, int(864 * height / 1152))
    return width, height, WIDTH - width - 16


def _paste_static(image: Image.Image, gender: str, center_y: int, left: int | None = None) -> Image.Image:
    """Stand level with the part being explained. No gesture."""
    sprite = Image.open(_host_path(gender)).convert("RGBA")
    width, height, lane = _host_span()
    fitted = sprite.resize((width, height), Image.Resampling.LANCZOS)
    x = lane if left is None else min(left, lane)
    y = int(center_y - height / 2)
    y = max(320, min(y, 1748 - height))
    plate = image.convert("RGBA")
    shadow = Image.new("RGBA", plate.size, (0, 0, 0, 0))
    foot = y + height - 6
    ImageDraw.Draw(shadow).ellipse((x + width // 5, foot, x + width * 4 // 5, foot + 16), fill=(120, 88, 48, 55))
    plate = Image.alpha_composite(plate, shadow.filter(ImageFilter.GaussianBlur(8)))
    plate.paste(fitted, (x, y), fitted)
    return plate.convert("RGB")


def _point_beside(image: Image.Image, tip_x: int, tip_y: int, direction: str = "left") -> None:
    """A short arrow sits in the margin and points at the spot. It does not cover the words."""
    draw = ImageDraw.Draw(image)
    y = tip_y
    if direction == "right":
        x = max(36, tip_x)
        draw.polygon([(x, y), (x - 28, y - 16), (x - 28, y + 16)], fill=POP)
        draw.line((x - 26, y, max(8, x - 74), y), fill=POP, width=8)
        return
    _width, _height, lane = _host_span()
    x = min(tip_x + 8, lane - 48)
    draw.polygon([(x, y), (x + 22, y - 13), (x + 22, y + 13)], fill=POP)
    draw.line((x + 20, y, min(lane - 12, x + 44), y), fill=POP, width=8)


def _paint_word_change(draw: ImageDraw.ImageDraw, line: Line, top: int) -> tuple[int, int]:
    """The infinitive, then the past form. The helper is not written on this card."""
    parts = _bars(line.example)
    ending = parts[0].lower() if parts else ""
    infinitive = parts[2] if len(parts) > 2 else ""
    new = {"are": "ato", "ere": "uto", "ire": "ito"}.get(ending, "")
    stem = infinitive[: -len(ending)] if ending and infinitive.endswith(ending) else infinitive
    gloss = parts[4] if len(parts) > 4 else ""
    meaning = parts[5].rstrip(".") if len(parts) > 5 else ""
    note = _font(28, kind="serif")
    point = _paint_split_word(draw, stem, ending, 108, top, 56, WARM)
    if gloss:
        draw.text((108, top + 62), gloss, font=note, fill=GLOSS)
    draw.text((108, top + 96), "↓", font=_font(30, bold=True), fill=GLOSS)
    _paint_split_word(draw, stem, new, 108, top + 132, 60, POP)
    if meaning:
        draw.text((108, top + 200), meaning, font=note, fill=GLOSS)
    return point


def _paint_split_word(
    draw: ImageDraw.ImageDraw,
    stem: str,
    ending: str,
    x: int,
    y: int,
    size: int,
    end_fill: tuple[int, int, int],
) -> tuple[int, int]:
    stem_font = _font(size, kind="serif")
    end_font = _font(size, bold=True, kind="serif")
    draw.text((x, y), stem, font=stem_font, fill=INK)
    stem_w = draw.textlength(stem, font=stem_font)
    draw.text((x + stem_w, y), ending, font=end_font, fill=end_fill)
    end_w = draw.textlength(ending, font=end_font)
    return (int(x + stem_w + end_w + 12), int(y + size * 0.55))


def _paint_sample(draw: ImageDraw.ImageDraw, line: Line, top: int) -> None:
    parts = _bars(line.example)
    infinitive = parts[2] if len(parts) > 2 else ""
    sentence = parts[3] if len(parts) > 3 else line.target
    gloss = parts[4] if len(parts) > 4 else ""
    helper = parts[1].lower() if len(parts) > 1 else "ho"
    color = WARM if helper == "sono" else POP
    _center(draw, infinitive, _font(36, kind="serif"), 80, WIDTH - 160, top, INK)
    _center(draw, sentence, _fit(draw, sentence, 860, 64), 80, WIDTH - 160, top + 56, color)
    if gloss:
        _center(draw, gloss.rstrip("."), _font(32, kind="serif"), 80, WIDTH - 160, top + 140, GLOSS)


def _paint_endings(
    draw: ImageDraw.ImageDraw,
    rows: list[tuple[str, str, list[tuple[str, str]]]],
    active: int,
    compact: bool = False,
    mini: bool = False,
    lit: bool = True,
    origin: int | None = None,
) -> int:
    """The three types stay on the page. One row blinks while that example is said."""
    rows = [row for row in rows if row[0]]
    if not rows:
        return 430
    if not lit:
        active = -1
    headers = ("Ending", "Past", "Example") if mini else ("Present infinitive", "Past ending", "Example")
    if mini:
        widths = (220, 180, 340)
    elif compact:
        widths = (230, 190, 360)
    else:
        widths = (250, 210, 390)
    table_w = sum(widths)
    left = (WIDTH - table_w) / 2
    head_font = _font(18 if mini or compact else 22, bold=True)
    head_lines = [_wrap(draw, text, head_font, widths[index] - 16)[:2] for index, text in enumerate(headers)]
    head_h = 16 + max(len(lines) for lines in head_lines) * (head_font.size + 4)
    row_h = 52 if mini else (78 if compact else 100)
    if origin is None:
        top = 390 if mini else (410 if compact else 400)
    else:
        top = origin
    bottom = top + head_h + row_h * len(rows)
    band = (226, 236, 255)
    draw.rounded_rectangle((left, top, left + table_w, bottom), radius=22, outline=(214, 196, 168), width=2)
    if 0 <= active < len(rows):
        band_top = top + head_h + active * row_h
        draw.rectangle((left + 6, band_top + 6, left + table_w - 6, band_top + row_h - 6), fill=band, outline=band)
    draw.line((left + 18, top + head_h, left + table_w - 18, top + head_h), fill=(186, 146, 88), width=3)
    for index in range(len(rows) - 1):
        rule_y = top + head_h + (index + 1) * row_h
        draw.line((left + 18, rule_y, left + table_w - 18, rule_y), fill=(226, 214, 196), width=2)
    cursor_x = left
    for index in range(len(widths) - 1):
        cursor_x += widths[index]
        draw.line((cursor_x, top + 16, cursor_x, bottom - 16), fill=(226, 214, 196), width=2)
    cursor_x = left
    for index, lines in enumerate(head_lines):
        y = top + 16
        for line_text in lines:
            _center(draw, line_text, head_font, int(cursor_x), widths[index], y, GLOSS)
            y += head_font.size + 4
        cursor_x += widths[index]
    small = mini or compact
    end_font = _font(26 if mini else (30 if compact else 40), bold=True)
    sample_font = _font(20 if mini else (24 if compact else 32), kind="serif")
    arrow_font = _font(20 if mini else (24 if compact else 32), bold=True)
    for index, (old, new, samples) in enumerate(rows):
        y = top + head_h + index * row_h
        fill = POP if index == active else INK
        text_y = y + (row_h - end_font.size) / 2
        _center(draw, old, end_font, int(left), widths[0], int(text_y), WARM if index == active else INK)
        _center(draw, new, end_font, int(left + widths[0]), widths[1], int(text_y), fill)
        if samples:
            verb, done = samples[0]
            _center_in(
                draw,
                [(verb, sample_font, fill), ("  →  ", arrow_font, GLOSS), (done, sample_font, fill)],
                left + widths[0] + widths[1],
                widths[2],
                text_y + (2 if small else 4),
            )
    return bottom


def _highlighted_row(endings: list[Line], current: Line) -> int:
    """Ending cards follow their own row. A worked example lights the row for its ending."""
    if current.learning_point.strip() == "ending":
        return next((index for index, line in enumerate(endings) if line.index == current.index), 0)
    key = next((part.lower() for part in _bars(current.example) if part.lower() in {"are", "ere", "ire"}), "")
    for index, line in enumerate(endings):
        head = (_bars(line.example)[0] if _bars(line.example) else "").lower()
        if head == key:
            return index
    return 0


def _rule_row(line: Line) -> tuple[str, str, list[tuple[str, str]]]:
    parts = _bars(line.example)
    old = parts[0] if parts else ""
    new = parts[1] if len(parts) > 1 else ""
    rest = parts[2:]
    samples = [(rest[index], rest[index + 1]) for index in range(0, len(rest) - 1, 2)]
    return (f"-{old}" if old else "", f"-{new}" if new else "", samples)


def _center_in(
    draw: ImageDraw.ImageDraw,
    runs: list[tuple[str, object, tuple[int, int, int]]],
    x: float,
    width: int,
    y: float,
) -> None:
    widths = [draw.textlength(text, font=font) for text, font, _fill in runs]
    cursor = x + max(0, (width - sum(widths)) / 2)
    for (text, font, fill), used in zip(runs, widths):
        draw.text((cursor, y), text, font=font, fill=fill)
        cursor += used


def _paint_helpers(draw: ImageDraw.ImageDraw, line: Line) -> None:
    rows = [_cells(part) for part in _bars(line.example)]
    rows = [row for row in rows if len(row) >= 3]
    if not rows:
        return
    head = _font(26, bold=True)
    body = _font(34, kind="serif")
    row_h = 78
    top = 430
    columns = (180, 470, 760)
    _center(draw, "AVERE", head, columns[1] - 80, 200, top, POP)
    _center(draw, "ESSERE", head, columns[2] - 90, 220, top, WARM)
    for index, (person, have, be) in enumerate(rows):
        y = top + 70 + index * row_h
        person_fill = POP if index == 0 else INK
        draw.text((columns[0], y), person, font=body, fill=person_fill)
        _center(draw, have, body, columns[1] - 40, 160, y, POP if index == 0 else INK)
        _center(draw, be, body, columns[2] - 40, 180, y, WARM if index == 0 else INK)


def _paint_arrow(draw: ImageDraw.ImageDraw, line: Line) -> None:
    parts = _bars(line.example)
    present = parts[0] if parts else ""
    present_gloss = parts[1] if len(parts) > 1 else ""
    past = parts[2] if len(parts) > 2 else line.target
    past_gloss = parts[3] if len(parts) > 3 else line.learner
    _moment(draw, "NOW", present, present_gloss, 460, INK)
    _arrow_down(draw, 760)
    _moment(draw, "PAST", past, past_gloss, 900, POP)


def _moment(draw: ImageDraw.ImageDraw, tag: str, phrase: str, gloss: str, y: int, fill: tuple[int, int, int]) -> None:
    _center(draw, tag, _font(22, bold=True), 120, WIDTH - 240, y, GLOSS)
    face = _fit(draw, phrase, 900, 64, kind="serif")
    _center(draw, phrase, face, 90, WIDTH - 180, y + 42, fill)
    if gloss:
        _center(draw, gloss, _font(32, kind="serif"), 120, WIDTH - 240, y + 42 + face.size + 12, GLOSS)


def _paint_agree(draw: ImageDraw.ImageDraw, line: Line) -> None:
    parts = _bars(line.example)
    pairs = [(parts[i], parts[i + 1]) for i in range(0, len(parts) - 1, 2)]
    if not pairs:
        return
    italian = _font(46, kind="serif")
    label = _font(32, kind="serif")
    widest = max(draw.textlength(form, font=italian) for form, _who in pairs)
    left = 170
    label_x = left + widest + 56
    row_h = 120
    top = 480
    for index, (form, who) in enumerate(pairs):
        y = top + index * row_h
        draw.text((left, y), form, font=italian, fill=POP)
        draw.text((label_x, y + 10), who, font=label, fill=GLOSS)


def _bottom_caption(draw: ImageDraw.ImageDraw, text: str) -> None:
    """The spoken rule sits low on the card, clear of the teacher."""
    font = _font(32, kind="serif")
    if ", " in text and len(text) > 40:
        head, tail = text.split(", ", 1)
        rows = [f"{head},", tail]
    else:
        rows = _wrap(draw, text, font, 640)[:2]
    line_h = font.size + 8
    height = 28 + len(rows) * line_h
    left, right = 96, 800
    bottom = 1536
    top = bottom - height
    draw.rounded_rectangle((left, top, right, bottom), radius=20, fill=(255, 248, 236), outline=(186, 146, 88), width=2)
    draw.rectangle((left + 12, top + 16, left + 20, bottom - 16), fill=POP)
    y = top + 14
    for row in rows:
        draw.text((left + 40, y), row, font=font, fill=INK)
        y += line_h


def _bare_participle(infinitive: str, ending: str, given: str = "") -> str:
    """The past word only, such as lavorato. A full sentence is never copied into the table."""
    new = {"are": "ato", "ere": "uto", "ire": "ito"}.get(ending.lower(), "")
    if ending and infinitive.lower().endswith(ending.lower()) and new:
        return f"{infinitive[: -len(ending)]}{new}"
    words = [word.strip(".,") for word in given.split() if word.strip(".,")]
    for word in reversed(words):
        low = word.lower()
        if low.endswith(("ato", "uto", "ito")):
            return low
        if low.endswith(("ati", "uti", "iti")):
            return f"{low[:-1]}o"
    return words[-1].lower() if words else infinitive


def _english_for(past: str, who: str) -> str:
    """I worked becomes You worked. The English stays on the card."""
    text = past.strip().rstrip(".")
    if text.lower().startswith("i "):
        text = text[2:]
    if text:
        text = f"{text[:1].lower()}{text[1:]}"
    return f"{who} {text}".strip()


def _forms_line(line: Line) -> str:
    """One short line while the six forms are on screen. It does not list them."""
    parts = _bars(line.example)
    ending = parts[0].lower() if parts else ""
    helper = parts[1].lower() if len(parts) > 1 else "ho"
    infinitive = parts[2] if len(parts) > 2 else ""
    given = parts[3] if len(parts) > 3 else ""
    participle = _bare_participle(infinitive, ending, given)
    if not participle:
        return "All six."
    lead = "Sono" if helper in {"sono", "sei", "è", "siamo", "siete"} else "Ho"
    return f"{lead} {participle}. Same for every person."


def _paint_paradigm(draw: ImageDraw.ImageDraw, line: Line, top: int, active: int | None = None) -> float:
    """All six forms, under the two steps. Each row is only person + past word."""
    parts = _bars(line.example)
    ending = parts[0].lower() if parts else ""
    helper = parts[1].lower() if len(parts) > 1 else "ho"
    infinitive = parts[2] if len(parts) > 2 else line.target
    given = parts[3] if len(parts) > 3 else ""
    participle = _bare_participle(infinitive, ending, given)
    meaning = parts[5].strip() if len(parts) > 5 else ""
    essere = helper in {"sono", "sei", "è", "siamo", "siete"}
    plural = f"{participle[:-1]}i" if essere and participle.endswith("o") else participle
    if essere:
        people = (
            ("Io", "sono", participle, "I"),
            ("Tu", "sei", participle, "You"),
            ("Lui", "è", participle, "He"),
            ("Noi", "siamo", plural, "We"),
            ("Voi", "siete", plural, "You all"),
            ("Loro", "sono", plural, "They"),
        )
        color = WARM
    else:
        people = (
            ("Io", "ho", participle, "I"),
            ("Tu", "hai", participle, "You"),
            ("Lui/Lei", "ha", participle, "He/she"),
            ("Noi", "abbiamo", participle, "We"),
            ("Voi", "avete", participle, "You all"),
            ("Loro", "hanno", participle, "They"),
        )
        color = POP
    _center_runs(
        draw,
        [
            (infinitive, _font(30, kind="serif"), INK),
            ("  →  ", _font(26, bold=True), GLOSS),
            (participle, _font(30, kind="serif"), color),
        ],
        top,
    )
    table_top = top + 46
    left = 96
    widths = (140, 330, 254)
    table_w = sum(widths)
    row_h = 50
    bottom = table_top + row_h * len(people)
    person_font = _font(26, kind="serif")
    form_font = _font(26, kind="ui")
    english_font = _font(22, kind="serif")
    draw.rounded_rectangle((left, table_top, left + table_w, bottom), radius=16, outline=(214, 196, 168), width=2)
    for index, (person, form, word, who) in enumerate(people):
        y = table_top + index * row_h
        if index:
            draw.line((left + 14, y, left + table_w - 14, y), fill=(236, 226, 210), width=2)
        hot = active == index
        if hot:
            draw.rectangle((left + 4, y + 2, left + table_w - 4, y + row_h - 2), fill=(226, 236, 255))
        text_y = y + (row_h - person_font.size) / 2
        _center(draw, person, person_font, left, widths[0], int(text_y), POP if hot else INK)
        _center_in(
            draw,
            [(f"{form} ", form_font, color), (word, form_font, INK)],
            left + widths[0],
            widths[1],
            y + (row_h - form_font.size) / 2,
        )
        english = _english_for(meaning, who) if meaning else ""
        if english:
            _center(draw, english, english_font, left + widths[0] + widths[1], widths[2], int(y + (row_h - english_font.size) / 2), GLOSS)
    if active is not None and 0 <= active < len(people):
        return table_top + active * row_h + row_h / 2
    return table_top + (row_h * len(people)) / 2


def _caption(draw: ImageDraw.ImageDraw, text: str) -> None:
    cleaned = " ".join(text.split())
    if not cleaned:
        return
    font = _font(30, kind="serif")
    rows = _wrap(draw, cleaned, font, 820)[:3]
    y = 1610
    for row in rows:
        _center(draw, row, font, 120, WIDTH - 240, y, INK)
        y += font.size + 8


def _arrow_down(draw: ImageDraw.ImageDraw, y: int) -> None:
    x = WIDTH / 2
    draw.line((x, y, x, y + 42), fill=GLOSS, width=4)
    draw.polygon([(x - 14, y + 34), (x + 14, y + 34), (x, y + 54)], fill=GLOSS)


def _center_baseline(
    draw: ImageDraw.ImageDraw,
    runs: list[tuple[str, object, tuple[int, int, int]]],
    baseline: int,
) -> None:
    widths = [draw.textlength(text, font=font) for text, font, _fill in runs]
    x = (WIDTH - sum(widths)) / 2
    for (text, font, fill), width in zip(runs, widths):
        ascent = font.getmetrics()[0] if hasattr(font, "getmetrics") else font.size
        draw.text((x, baseline - ascent), text, font=font, fill=fill)
        x += width


def _center_runs(draw: ImageDraw.ImageDraw, runs: list[tuple[str, object, tuple[int, int, int]]], y: int) -> None:
    widths = [draw.textlength(text, font=font) for text, font, _fill in runs]
    x = (WIDTH - sum(widths)) / 2
    for (text, font, fill), width in zip(runs, widths):
        draw.text((x, y), text, font=font, fill=fill)
        x += width


def _fit(draw, text: str, max_width: int, start: int, kind: str = "serif"):
    size = start
    font = _font(size, kind=kind)
    while size > 28 and draw.textlength(text, font=font) > max_width:
        size -= 2
        font = _font(size, kind=kind)
    return font


def _bars(text: str) -> list[str]:
    return [part.strip() for part in text.split("||")]


def _slashes(text: str) -> list[str]:
    return [part.strip() for part in text.split("/") if part.strip()]


def _cells(text: str) -> list[str]:
    return [part.strip() for part in text.split("|")]
