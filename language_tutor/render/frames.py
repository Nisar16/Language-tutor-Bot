"""Draw each storyboard beat as a vertical 9:16 picture.

A whiteboard page keeps the learner language on the left and the target
language on the right. A line appears on the beat when the voice says it.
Cartoon, comic, and cinematic looks keep their own pictures.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from language_tutor.dialogue.conjugation_point import row_note, scene_name, topic_is_sentence
from language_tutor.dialogue.plain_english import pair_example
from language_tutor.dialogue.word_uses import WordUse, two_uses
from language_tutor.render.cartoon import paint_3d, paint_cartoon, paint_cinematic
from language_tutor.render.guests import guests_for_lines, pick_guest, seat_guest, seat_guest_beside
from language_tutor.render.motion import play
from language_tutor.render.places import place_photo, words_stage
from language_tutor.render.things import draw_thing, thing_kind, thing_reach
from language_tutor.progress import report
from language_tutor.schema import BoardBeat, Lesson, Shot, Storyboard
from language_tutor.storyboard.shot_planner import LANGUAGE_NAMES

WIDTH = 1080
HEIGHT = 1920
# How long the marker spends on each Italian letter before the voice starts.
_WRITE_SECONDS = 0.1
_CHANNEL_MARKS: dict[str, Image.Image | None] = {}
_ACTIVE_CHANNEL = "bella"
_CHANNEL_FILES = {
    "bella": "bella_ciao.png",
    "animix": "animix_italia.png",
    "amore": "amore_studio.png",
}
# These two are pasted with the background from the channel art. Bella Ciao stays a cut-out circle.
_SOLID_CHANNELS = {"animix", "amore"}


@dataclass(frozen=True)
class Theme:
    background: tuple[int, int, int]
    panel: tuple[int, int, int]
    ink: tuple[int, int, int]
    mute: tuple[int, int, int]
    left: tuple[int, int, int]
    right: tuple[int, int, int]
    voice: tuple[int, int, int]
    rule: tuple[int, int, int]


THEMES = {
    "whiteboard": Theme((244, 239, 224), (255, 252, 245), (32, 36, 43), (96, 96, 96), (18, 78, 96), (132, 42, 42), (32, 36, 43), (196, 186, 166)),
    "2d_cartoon": Theme((255, 214, 102), (255, 248, 230), (28, 32, 48), (70, 60, 40), (20, 70, 140), (150, 40, 70), (28, 32, 48), (230, 170, 60)),
    "comic": Theme((255, 255, 255), (255, 255, 255), (12, 12, 12), (40, 40, 40), (0, 70, 140), (160, 20, 20), (12, 12, 12), (12, 12, 12)),
    "cinematic": Theme((14, 16, 22), (24, 28, 36), (236, 236, 236), (170, 170, 176), (150, 196, 220), (232, 196, 150), (236, 236, 236), (60, 64, 74)),
}


def render_frames(
    lesson: Lesson,
    storyboard: Storyboard,
    folder: Path,
    include_examples: bool = True,
    include_labels: bool = False,
    show_hand: bool = False,
    show_stick: bool = False,
    header: str = "",
    gender: str = "male",
    channel: str = "bella",
    headline: str = "",
    wide: bool = False,
) -> dict:
    use_channel(channel)
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.png"):
        old.unlink()
    theme = THEMES.get(storyboard.style, THEMES["whiteboard"])
    if lesson.mode == "past":
        from language_tutor.render.past_board import past_frames

        frames = past_frames(lesson, folder, header, gender=gender)
    elif lesson.mode == "compare":
        from language_tutor.render.compare_board import compare_frames

        frames = compare_frames(lesson, folder, header, gender=gender, wide=wide)
    elif lesson.mode == "mistakes":
        from language_tutor.render.mistake_board import mistake_frames

        frames = mistake_frames(lesson, folder, header, wide=wide)
    elif lesson.mode == "quiz":
        from language_tutor.render.quiz_board import quiz_frames

        frames = quiz_frames(lesson, folder, header, gender=gender, wide=wide)
    elif lesson.mode == "lives":
        from language_tutor.render.lives_board import lives_frames

        frames = lives_frames(lesson, folder, header, wide=wide)
    elif lesson.mode == "dialogue":
        from language_tutor.render.dialogue_board import dialogue_frames

        frames = dialogue_frames(lesson, storyboard, folder, header, gender=gender, headline=headline, wide=wide)
    elif storyboard.style == "whiteboard" and lesson.mode == "words":
        frames = _word_list_frames(lesson, folder, include_examples, include_labels, show_hand, header, wide=wide)
    elif storyboard.style == "whiteboard" and lesson.mode == "conjugation":
        frames = _conjugation_frames(lesson, folder, header, include_examples, wide=wide)
    else:
        frames = []
        total = len(storyboard.shots)
        for index, shot in enumerate(storyboard.shots, start=1):
            report(f"Drawing picture {index} of {total}.")
            frames.extend(
                _shot_frames(lesson, storyboard, shot, theme, folder, include_examples, show_hand, show_stick, header)
            )
    if headline.strip() and lesson.mode not in {"dialogue", "lives"}:
        for frame in frames:
            path = Path(str(frame.get("path", "")))
            if path.exists():
                stamped = stamp_headline(Image.open(path).convert("RGB"), headline)
                stamped.save(path)
    if wide and lesson.mode not in {"dialogue", "quiz", "conjugation", "lives", "mistakes", "words"}:
        from language_tutor.render.stage import widen_page

        for frame in frames:
            path = Path(str(frame.get("path", "")))
            if path.exists():
                widen_page(Image.open(path).convert("RGB")).save(path)
    manifest = {
        "stage": "frames",
        "topic": lesson.topic,
        "style": storyboard.style,
        "width": 1920 if wide else WIDTH,
        "height": 1080 if wide else HEIGHT,
        "frames": frames,
    }
    (folder / "frames.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "frames.txt").write_text(_render_text(manifest), encoding="utf-8")
    return manifest


def _word_list_frames(
    lesson: Lesson,
    folder: Path,
    include_examples: bool,
    include_labels: bool,
    show_hand: bool,
    header: str = "",
    wide: bool = False,
) -> list[dict]:
    lines = [line for line in lesson.lines if line.learner.strip() or line.target.strip()]
    frames: list[dict] = []
    beat = 0
    stage, place = words_stage(folder)
    photo = place_photo(place) if wide else None
    pages = _wide_page_breaks([(item.learner.strip(), item.target.strip()) for item in lines]) if wide else [(0, len(lines))]
    line_guests = [] if include_examples else guests_for_lines(lesson.topic, len(lines))
    for count, line in enumerate(lines, start=1):
        report(f"Drawing word {count} of {len(lines)}.")
        rows = [
            (item.learner.strip(), item.target.strip() if index < count else "")
            for index, item in enumerate(lines)
        ]
        uses = two_uses(line.target, line.example, lesson.level) if include_examples else None
        tongue = lesson.target_language.upper()[:2] or "IT"
        if wide:
            start, end, page_no = _page_span(pages, count - 1)
            label = f"{page_no} of {len(pages)}" if len(pages) > 1 else ""
            shown = rows[start:count] if page_no > 1 else rows[start:end]
            image, panel_bottom = _paint_wide_word_sheet(
                lesson,
                shown,
                line,
                header=header,
                photo=photo,
                with_marker=show_hand,
                page_label=label,
                from_top=page_no > 1,
            )
        else:
            image, panel_bottom = _paint_word_sheet(
                lesson,
                rows,
                line,
                header=header,
                with_marker=show_hand,
                show_card=False,
                page=stage,
                tuck=uses is not None,
                center=not include_examples,
                reserve_label=include_labels and not include_examples,
            )
        label = _where_you_use(line.learning_point, line.target) if include_labels else ""
        reason = label if include_labels and not include_examples else (_directed_reason(line.learning_point, line.target) if include_examples else "")
        example = " ".join(line.example.split()) if include_examples else ""
        split = panel_bottom + (24 if uses is not None else 48)
        if not wide and include_examples and uses is not None:
            image = _branches_on_sheet(image, uses, line.target, split, active=-1, page=stage, gloss=line.learner, tongue=tongue)
        elif not wide and include_examples:
            image = _one_branch_on_sheet(image, line, example, split, page=stage, tongue=tongue, show_label=include_labels)
        elif not wide and label:
            _paint_use_label(image, label, panel_bottom)
        guest = ""
        if not include_examples:
            guest = line_guests[count - 1]
            seat_guest(image, guest, "rest", overhang=(-48, -28) if wide else (30, 8))
        path = folder / f"words-beat-{count:02d}.png"
        image.save(path)
        beat += 1
        frames.append(
            {
                "shot_id": 1,
                "beat": beat,
                "kind": "word",
                "at_sec": round(0.4 + (beat - 1) * 1.6, 1),
                "duration_sec": 1.6,
                "voice": line.target.strip() or line.learner.strip(),
                "language": lesson.target_language if line.target.strip() else lesson.learner_language,
                "path": str(path),
                "teaches": line.target.strip(),
                "shows_meaning": line.learner.strip(),
                "shows_reason": reason,
                "shows_example": example,
                "place": place,
                "guest": guest,
            }
        )
        if not include_examples:
            continue
        if wide:
            spoken_bits = [use.italian for use in uses] if uses is not None else []
            if uses is None:
                spoken = _spoken_example(example, line.target)
                if spoken:
                    spoken_bits = [spoken]
            for index, spoken in enumerate(spoken_bits, start=1):
                beat += 1
                guest = pick_guest(f"{lesson.topic}|{line.target}|{spoken}")
                stem = f"words-beat-{count:02d}-say" if len(spoken_bits) == 1 else f"words-beat-{count:02d}-use-{index}"
                _guest_takes(
                    frames,
                    folder,
                    image,
                    guest,
                    spoken,
                    stem,
                    beat,
                    line,
                    reason,
                    example,
                    place,
                    lesson.target_language,
                    overhang=(-48, -28),
                )
            continue
        if uses is None:
            spoken = _spoken_example(example, line.target)
            if spoken:
                beat += 1
                guest = pick_guest(f"{lesson.topic}|{line.target}|{spoken}")
                _guest_takes(
                    frames,
                    folder,
                    image,
                    guest,
                    spoken,
                    f"words-beat-{count:02d}-say",
                    beat,
                    line,
                    reason,
                    example,
                    place,
                    lesson.target_language,
                )
            continue
        report(f"Opening the two uses of {line.target.strip()}.")
        spoken_pages = []
        guests = []
        for index in range(len(uses)):
            page_image = _branches_on_sheet(image, uses, line.target, split, active=index, page=stage, gloss=line.learner, tongue=tongue)
            guest = pick_guest(f"{lesson.topic}|{line.target}|{uses[index].italian}")
            seat_guest(page_image, guest, "rest")
            spoken_pages.append(page_image)
            guests.append(guest)
        for use_index, use in enumerate(uses):
            if use_index > 0:
                beat += 1
                _append_motion(
                    frames,
                    folder,
                    count,
                    beat,
                    spoken_pages[use_index - 1],
                    spoken_pages[use_index],
                    "fade",
                    line,
                    reason,
                    example,
                    "bridge",
                    8,
                    0.04,
                    split,
                )
            beat += 1
            _guest_takes(
                frames,
                folder,
                _branches_on_sheet(image, uses, line.target, split, active=use_index, page=stage, gloss=line.learner, tongue=tongue),
                guests[use_index],
                use.italian,
                f"words-beat-{count:02d}-use-{use_index + 1}",
                beat,
                line,
                reason,
                example,
                place,
                lesson.target_language,
            )
    return frames


def _guest_takes(
    frames: list[dict],
    folder: Path,
    image: Image.Image,
    guest: str,
    spoken: str,
    stem: str,
    beat: int,
    line,
    reason: str,
    example: str,
    place: str,
    language: str,
    overhang: tuple[int, int] = (30, 8),
) -> None:
    """The person stays in one smile while the example is spoken."""
    shot = image.copy()
    seat_guest(shot, guest, "rest", overhang=overhang)
    path = folder / f"{stem}.png"
    shot.save(path)
    frames.append(
        {
            "shot_id": 1,
            "beat": beat,
            "kind": "word",
            "at_sec": 0.0,
            "duration_sec": 2.2,
            "voice": spoken,
            "language": language,
            "path": str(path),
            "teaches": line.target.strip(),
            "shows_meaning": line.learner.strip(),
            "shows_reason": reason,
            "shows_example": example,
            "place": place,
            "guest": guest,
        }
    )


def _spoken_example(example: str, target: str) -> str:
    """The Italian example under a single meaning. English stays on screen."""
    spoken = " ".join(example.partition("||")[0].split())
    if not spoken:
        return ""

    def key(text: str) -> str:
        return "".join(char for char in text.casefold() if char.isalnum())

    if key(spoken) == key(target):
        return ""
    return spoken


def _append_motion(
    frames: list[dict],
    folder: Path,
    count: int,
    beat: int,
    base: Image.Image,
    cover: Image.Image,
    motion: str,
    line,
    reason: str,
    example: str,
    name: str,
    steps: int,
    duration: float,
    split: int,
) -> None:
    for step in range(steps):
        path = folder / f"words-beat-{count:02d}-{name}-{step:02d}.png"
        play(motion, base, cover, step, steps, split).save(path)
        frames.append(
            {
                "shot_id": 1,
                "beat": beat,
                "kind": "slide",
                "at_sec": 0.0,
                "duration_sec": duration,
                "voice": "",
                "path": str(path),
                "slide": True,
                "teaches": line.target.strip(),
                "shows_meaning": line.learner.strip(),
                "shows_reason": reason,
                "shows_example": example,
            }
        )


def _table_metrics(
    draw: ImageDraw.ImageDraw,
    rows: list[tuple[str, str]],
    count: int,
    col_w: int,
    tuck: bool,
    center: bool,
    reserve_label: bool = False,
) -> tuple[int, list[int], list[int], int]:
    """Column titles, the top of each row, how tall that row is, and the body size.

    A long sentence wraps. The next row starts after that wrap, so the highlights do not meet.
    """
    wrap_w = max(40, col_w - 28)
    if center:
        top_limit = 310
        room = HEIGHT - (260 if reserve_label else 120) - top_limit
        body_size = 84 if count <= 3 else 68 if count <= 5 else 56 if count <= 8 else 46
        floor = 32
    else:
        top_limit = 250
        room = (900 if tuck else 1280) - (328 if tuck else 360)
        body_size = 54 if count <= 6 else 44 if count <= 8 else 36
        floor = 26
    body_size = _fit_body(draw, rows, wrap_w, body_size, floor)
    header_size = 48 if body_size >= 56 else 36
    spans = _row_spans(draw, rows, wrap_w, body_size)
    gap = 22
    while count > 1 and _stack(spans, gap, header_size) > room and gap > 12:
        gap -= 2
    while _stack(spans, gap, header_size) > room and body_size > floor:
        body_size -= 2
        header_size = 48 if body_size >= 56 else 36
        spans = _row_spans(draw, rows, wrap_w, body_size)
    block = _stack(spans, gap, header_size)
    if center:
        panel_top = top_limit + max(0, room - block) // 2
        header_y = panel_top + 36
    else:
        header_y = 250
    first_y = header_y + header_size + 28
    slots: list[int] = []
    cursor = first_y
    for span in spans:
        slots.append(cursor)
        cursor += span + gap
    return header_y, slots, spans, body_size


def _row_spans(draw: ImageDraw.ImageDraw, rows: list[tuple[str, str]], wrap_w: int, body_size: int, pad: int = 24) -> list[int]:
    font = _font(body_size, bold=True, kind="serif")
    line_box = font.size + pad
    spans: list[int] = []
    for left, right in rows:
        lines = 1
        for text in (left, right):
            if text.strip():
                lines = max(lines, min(3, len(_wrap(draw, text, font, wrap_w))))
        spans.append(lines * line_box + 8)
    return spans or [line_box]


def _stack(spans: list[int], gap: int, header_size: int) -> int:
    gaps = gap * max(0, len(spans) - 1)
    return header_size + 28 + sum(spans) + gaps + 48


def _fit_body(draw: ImageDraw.ImageDraw, rows: list[tuple[str, str]], col_w: int, body_size: int, floor: int) -> int:
    while body_size > floor:
        font = _font(body_size, kind="serif")
        widest = 0.0
        for left, right in rows:
            for text in (left, right):
                if text:
                    widest = max(widest, draw.textlength(text, font=font))
        if widest <= col_w - 16:
            return body_size
        body_size -= 2
    return body_size


def _paint_word_sheet(
    lesson: Lesson,
    rows: list[tuple[str, str]],
    line,
    header: str = "",
    with_marker: bool = False,
    show_card: bool = True,
    page: Image.Image | None = None,
    tuck: bool = False,
    center: bool = False,
    reserve_label: bool = False,
) -> tuple[Image.Image, int]:
    """Two columns for the list, and a card that says why the current phrase is used."""
    image = page.copy() if page is not None else _board_page()
    _draw_board_title(image, header.strip() or lesson.topic)
    draw = ImageDraw.Draw(image)
    count = max(1, len(rows))
    margin_x = 72 if center else 84
    gutter = 56 if center else 68
    col_w = (WIDTH - margin_x * 2 - gutter) // 2
    left_x = margin_x
    right_x = margin_x + col_w + gutter
    header_y, slots, spans, body_size = _table_metrics(draw, rows, count, col_w, tuck, center, reserve_label)
    body_font = _font(body_size, kind="serif")
    header_font = _font(42 if center and body_size >= 56 else 36 if body_size >= 44 else 30, bold=True)
    wrap_w = max(40, col_w - 28)
    line_step = _font(body_size, bold=True, kind="serif").size + 24
    panel_bottom = slots[-1] + spans[-1] + 8
    image = _soft_panel(image, (left_x - 36, header_y - 28, right_x + col_w + 36, panel_bottom))
    draw = ImageDraw.Draw(image)
    left_name = LANGUAGE_NAMES.get(lesson.learner_language, lesson.learner_language).upper()
    right_name = LANGUAGE_NAMES.get(lesson.target_language, lesson.target_language).upper()
    _draw_column_heading(draw, left_name, header_font, left_x, col_w, header_y, (48, 52, 58))
    _draw_column_heading(draw, right_name, header_font, right_x, col_w, header_y, (166, 54, 48))
    mid = left_x + col_w + gutter // 2
    draw.line((mid, header_y + header_font.size + 16, mid, panel_bottom - 20), fill=(206, 188, 160), width=2)
    spoken = max((index for index, row in enumerate(rows) if row[1].strip()), default=-1)
    ink = (52, 42, 36)
    marker_tip: tuple[int, int] | None = None
    for index, (left, right) in enumerate(rows):
        cursor = slots[index]
        left_lines = _wrap(draw, left, body_font, wrap_w)[:3] if left else []
        right_lines = _wrap(draw, right, body_font, wrap_w)[:3] if right else []
        active = index == spoken
        mark = _font(body_size, bold=True, kind="serif")
        for offset, text in enumerate(left_lines):
            _center(
                draw,
                text,
                mark if active else body_font,
                left_x,
                col_w,
                cursor + offset * line_step,
                (146, 42, 28) if active else ink,
            )
        for offset, text in enumerate(right_lines):
            y = cursor + offset * line_step
            if active:
                _center_chip(draw, text, mark, right_x, col_w, y, (146, 42, 28))
            else:
                _center(draw, text, body_font, right_x, col_w, y, ink)
        if right_lines and index == spoken:
            used = draw.textlength(right_lines[0], font=body_font)
            marker_tip = (int(right_x + (col_w - used) / 2 + used + 8), int(cursor + body_size * 0.7))
    reason = _directed_reason(line.learning_point, line.target)
    example = " ".join(line.example.split())
    if show_card and (reason or example):
        card_top = min(1400, panel_bottom + 36)
        _paint_word_card(image, reason, example, line.target, line.learner, card_top)
    if with_marker and marker_tip is not None:
        _draw_marker_hand(image, marker_tip[0], marker_tip[1])
    return image, panel_bottom


def _wide_page_breaks(rows: list[tuple[str, str]]) -> list[tuple[int, int]]:
    """Each slide holds only the rows that fit. The rest starts the next slide."""
    if not rows:
        return [(0, 0)]
    probe = ImageDraw.Draw(Image.new("RGB", (1920, 1080), (255, 255, 255)))
    col_w = (1000 - 72 - 32) // 2
    wrap_w = max(40, col_w - 28)
    room = 1008 - 252
    body = _fit_body(probe, rows, wrap_w, 36, 28)
    spans = _row_spans(probe, rows, wrap_w, body, 12)
    pages: list[tuple[int, int]] = []
    start = 0
    while start < len(rows):
        end = start + 1
        while end < len(rows) and _wide_stack(spans[start:end + 1], 12, 34) <= room:
            end += 1
        pages.append((start, end))
        start = end
    return pages


def _page_span(pages: list[tuple[int, int]], index: int) -> tuple[int, int, int]:
    for number, (start, end) in enumerate(pages, start=1):
        if start <= index < end:
            return start, end, number
    start, end = pages[-1]
    return start, end, len(pages)


def _paint_wide_word_sheet(
    lesson: Lesson,
    rows: list[tuple[str, str]],
    line,
    header: str = "",
    photo: Image.Image | None = None,
    with_marker: bool = False,
    page_label: str = "",
    from_top: bool = False,
) -> tuple[Image.Image, int]:
    """The word list stays on the left. The place fills the right."""
    from language_tutor.render.dialogue_board import _scene_band

    image = Image.new("RGB", (1920, 1080), (255, 248, 240))
    _draw_board_title(image, header.strip() or lesson.topic)
    image = _scene_band(image, photo, (1056, 228, 1864, 1024))
    draw = ImageDraw.Draw(image)
    count = max(1, len(rows))
    left_x = 72
    gutter = 32
    table_right = 1000
    col_w = (table_right - left_x - gutter) // 2
    right_x = left_x + col_w + gutter
    header_y, slots, spans, body_size, line_step = _wide_table_metrics(draw, rows, count, col_w, from_top)
    body_font = _font(body_size, kind="serif")
    header_font = _font(32 if body_size >= 32 else 24, bold=True)
    wrap_w = max(40, col_w - 28)
    panel_bottom = min(1016, slots[-1] + spans[-1] + 16)
    image = _soft_panel(image, (left_x - 28, header_y - 20, right_x + col_w + 28, panel_bottom))
    draw = ImageDraw.Draw(image)
    if page_label:
        mark = _font(22, bold=True)
        used = draw.textlength(page_label, font=mark)
        draw.text((right_x + col_w - used - 36, 188), page_label, font=mark, fill=(146, 42, 28))
    left_name = LANGUAGE_NAMES.get(lesson.learner_language, lesson.learner_language).upper()
    right_name = LANGUAGE_NAMES.get(lesson.target_language, lesson.target_language).upper()
    _draw_column_heading(draw, left_name, header_font, left_x, col_w, header_y, (48, 52, 58))
    _draw_column_heading(draw, right_name, header_font, right_x, col_w, header_y, (166, 54, 48))
    mid = left_x + col_w + gutter // 2
    draw.line((mid, header_y + header_font.size + 16, mid, panel_bottom - 16), fill=(206, 188, 160), width=2)
    spoken = max((index for index, row in enumerate(rows) if row[1].strip()), default=-1)
    ink = (52, 42, 36)
    marker_tip: tuple[int, int] | None = None
    for index, (left, right) in enumerate(rows):
        cursor = slots[index]
        left_lines = _wrap(draw, left, body_font, wrap_w)[:2] if left else []
        right_lines = _wrap(draw, right, body_font, wrap_w)[:2] if right else []
        active = index == spoken
        mark = _font(body_size, bold=True, kind="serif")
        for offset, text in enumerate(left_lines):
            _center(
                draw,
                text,
                mark if active else body_font,
                left_x,
                col_w,
                cursor + offset * line_step,
                (146, 42, 28) if active else ink,
            )
        for offset, text in enumerate(right_lines):
            y = cursor + offset * line_step
            if active:
                _center_chip(draw, text, mark, right_x, col_w, y, (146, 42, 28))
            else:
                _center(draw, text, body_font, right_x, col_w, y, ink)
        if right_lines and index == spoken:
            used = draw.textlength(right_lines[0], font=body_font)
            marker_tip = (int(right_x + (col_w - used) / 2 + used + 8), int(cursor + body_size * 0.7))
    if with_marker and marker_tip is not None:
        _draw_marker_hand(image, marker_tip[0], marker_tip[1])
    return image, panel_bottom


def _wide_table_metrics(
    draw: ImageDraw.ImageDraw,
    rows: list[tuple[str, str]],
    count: int,
    col_w: int,
    from_top: bool = False,
) -> tuple[int, list[int], list[int], int, int]:
    """Fit the whole list in the left column of a 16:9 frame."""
    wrap_w = max(40, col_w - 28)
    top = 252
    room = 1008 - top
    body_size = 46 if count <= 4 else 38 if count <= 7 else 30 if count <= 12 else 24
    floor = 16
    pad = 12
    gap = 14
    body_size = _fit_body(draw, rows, wrap_w, body_size, floor)
    header_size = 34 if body_size >= 32 else 24
    spans = _row_spans(draw, rows, wrap_w, body_size, pad)
    while count > 1 and _wide_stack(spans, gap, header_size) > room and gap > 4:
        gap -= 2
    while _wide_stack(spans, gap, header_size) > room and body_size > floor:
        body_size -= 2
        header_size = 34 if body_size >= 32 else 24
        spans = _row_spans(draw, rows, wrap_w, body_size, pad)
    while _wide_stack(spans, gap, header_size) > room and pad > 4:
        pad -= 2
        spans = _row_spans(draw, rows, wrap_w, body_size, pad)
    block = _wide_stack(spans, gap, header_size)
    header_y = top if from_top else top + max(0, room - block) // 2
    line_step = _font(body_size, bold=True, kind="serif").size + pad
    first_y = header_y + header_size + 18
    slots: list[int] = []
    cursor = first_y
    for span in spans:
        slots.append(cursor)
        cursor += span + gap
    return header_y, slots, spans, body_size, line_step


def _wide_stack(spans: list[int], gap: int, header_size: int) -> int:
    gaps = gap * max(0, len(spans) - 1)
    return header_size + 18 + sum(spans) + gaps + 12


def _directed_reason(text: str, target: str) -> str:
    """One short line: the word, then the point, without the longer warning."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return ""
    folded = cleaned.casefold()
    for marker in (", preventing", ", so you", ", so the", "; "):
        at = folded.find(marker)
        if at > 12:
            cleaned = cleaned[:at]
            folded = cleaned.casefold()
            break
    word = " ".join(target.split())
    purpose = cleaned
    for lead, keep in ((f"say {word} to ", ""), (f"say {word} when ", "when "), (f"say {word} ", "")):
        if purpose.casefold().startswith(lead.casefold()):
            purpose = keep + purpose[len(lead) :]
            break
    else:
        for mark in (". ", "! ", "? "):
            if mark in purpose:
                purpose = purpose.split(mark, 1)[0]
                break
    kept: list[str] = []
    for piece in purpose.split():
        if len(kept) >= 6:
            break
        kept.append(piece)
    while kept and _mark_key(kept[-1]) in {"a", "an", "the", "or", "and", "to", "of", "after", "before", "while", "from", "with", "for"}:
        kept.pop()
    body = " ".join(kept).strip(" ,;:.")
    if not body:
        body = " ".join(purpose.split()[:4])
    if word and _mark_key(word) not in _mark_key(body):
        body = f"{word}: {body}"
    body = body[:1].upper() + body[1:]
    if not body.endswith("."):
        body += "."
    return body


def _mark_key(text: str) -> str:
    return "".join(char for char in text.casefold() if char.isalnum())


def _mark_keys(*parts: str) -> set[str]:
    keys: set[str] = set()
    for part in parts:
        for token in part.replace("||", " ").split():
            key = _mark_key(token)
            if len(key) >= 3 or (key and len(part.split()) == 1):
                keys.add(key)
    return keys


def _gloss_keys(*parts: str) -> set[str]:
    """English words that translate the one being taught, including a short word like so."""
    skip = {"a", "an", "the", "to", "of", "and", "or", "is", "it", "be", "do", "we", "in", "on", "at"}
    keys: set[str] = set()
    for part in parts:
        for token in part.replace("/", " ").replace("||", " ").split():
            key = _mark_key(token)
            if len(key) >= 2 and key not in skip:
                keys.add(key)
    return keys


def _center_chip(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    x: int,
    width: int,
    y: int,
    fill: tuple[int, int, int],
) -> None:
    used = draw.textlength(text, font=font)
    left = x + max(0, (width - used) / 2)
    draw.rounded_rectangle(
        (left - 10, y - 6, left + used + 10, y + font.size + 8),
        radius=12,
        fill=(255, 214, 150),
    )
    draw.text((left, y), text, font=font, fill=fill)


def _draw_marked(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    bold: ImageFont.ImageFont,
    x: int,
    y: int,
    width: int,
    ink: tuple[int, int, int],
    keys: set[str],
) -> int:
    """Left-aligned words. The taught word sits on a warm chip."""
    cursor_x = x
    cursor_y = y
    line_h = max(font.size, bold.size) + 12
    for word in text.split():
        hit = _mark_key(word) in keys
        face = bold if hit else font
        gap = draw.textlength(" ", font=font)
        word_w = draw.textlength(word, font=face)
        if cursor_x > x and cursor_x + word_w > x + width:
            cursor_x = x
            cursor_y += line_h
        if hit:
            draw.rounded_rectangle(
                (cursor_x - 6, cursor_y - 4, cursor_x + word_w + 8, cursor_y + face.size + 6),
                radius=10,
                fill=(255, 214, 150),
            )
            draw.text((cursor_x, cursor_y), word, font=face, fill=(146, 42, 28))
        else:
            draw.text((cursor_x, cursor_y), word, font=face, fill=ink)
        cursor_x += word_w + gap
    return cursor_y + line_h


def _paint_word_card(
    image: Image.Image,
    reason: str,
    example: str,
    target: str,
    gloss: str,
    top: int = 1240,
) -> None:
    box = (72, max(1240, top), WIDTH - 72, 1840)
    image.paste(_soft_panel(image.copy(), box).crop(box), box)
    draw = ImageDraw.Draw(image)
    ink = (42, 34, 28)
    quiet = (78, 64, 54)
    label_font = _font(22, bold=True)
    body_font = _font(32, kind="serif")
    bold_font = _font(32, bold=True, kind="serif")
    y = box[1] + 40
    if reason:
        draw.text((108, y), "WHY", font=label_font, fill=(166, 54, 48))
        y += 40
        y = _draw_marked(draw, reason, body_font, bold_font, 108, y, WIDTH - 220, ink, _mark_keys(target))
        y += 16
    if example:
        italian, _, english = example.partition("||")
        italian = italian.strip() or example.strip()
        english = english.strip()
        kind = thing_kind(italian, english, gloss)
        text_w = WIDTH - 390 if kind else WIDTH - 220
        draw.text((108, y), "EXAMPLE", font=label_font, fill=(20, 96, 230))
        y += 40
        y = _draw_marked(draw, italian, body_font, bold_font, 108, y, text_w, ink, _mark_keys(target))
        if english:
            y += 6
            _draw_marked(draw, english, body_font, bold_font, 108, y, text_w, quiet, _mark_keys(gloss))
        if kind:
            draw_thing(draw, kind, WIDTH - 188, box[1] + (box[3] - box[1]) // 2, 0.78)


def _paint_use_label(image: Image.Image, label: str, top: int) -> None:
    """The short use label under the table, with no example card."""
    draw = ImageDraw.Draw(image)
    bar_w = 720
    left = (WIDTH - bar_w) // 2
    _meaning_bar(draw, label, left, top + 28, bar_w, "even")


def _one_branch_on_sheet(
    sheet: Image.Image,
    line,
    example: str,
    split: int,
    page: Image.Image | None = None,
    tongue: str = "IT",
    show_label: bool = True,
) -> Image.Image:
    """One meaning: a where-you-use label, then the example, like Possibility or Wish."""
    image = sheet.copy()
    board = page if page is not None else _board_page()
    image.paste(board.crop((0, split, WIDTH, HEIGHT)), (0, split))
    draw = ImageDraw.Draw(image)
    center = WIDTH // 2
    gold = (214, 140, 48)
    fork_top = split + 6
    fork_bottom = split + 72
    draw.line((center, fork_top, center, fork_bottom), fill=gold, width=12)
    draw.ellipse((center - 12, fork_bottom - 12, center + 12, fork_bottom + 12), fill=gold)
    label = _where_you_use(line.learning_point, line.target) if show_label else ""
    bar_w = 880
    left = (WIDTH - bar_w) // 2
    label_bottom = fork_bottom
    if label:
        label_bottom = _meaning_bar(draw, label, left, fork_bottom + 16, bar_w, "even")
    if tongue == "IT":
        italian, english = pair_example(example, line.target, line.learner)
    else:
        italian, _, english = " ".join(example.split()).partition("||")
        italian, english = italian.strip(), english.strip()
    use = WordUse(label.title() if label else line.learner, italian, english)
    card_top = label_bottom + 18
    room = max(180, HEIGHT - 500 - card_top)
    _paint_branch_card(image, use, line.target, left, card_top, bar_w, room, "even", line.learner, tongue=tongue)
    return image


def _where_you_use(text: str, target: str) -> str:
    """The label on the card. A short catch stays in capitals. A full rule is kept whole."""
    first = text.splitlines()[0] if text.strip() else ""
    purpose = " ".join(first.split())
    if not purpose:
        return ""
    for mark in (". ", "! ", "? ", ", "):
        if mark in purpose:
            purpose = purpose.split(mark, 1)[0]
            break
    folded = purpose.casefold()
    at = folded.find(" instead ")
    if at > 0:
        purpose = purpose[:at]
    word = " ".join(target.split())
    for lead in (
        f"say {word} to ",
        f"say {word} when ",
        f"say {word} ",
        "you say this when ",
        "you say this to ",
        "you say this ",
        "a beginner says this for ",
        "a beginner says this ",
        "beginners say this for ",
        "beginners say this ",
    ):
        if purpose.casefold().startswith(lead.casefold()):
            purpose = purpose[len(lead) :]
            break
    skip = {"beginner", "beginners", "learner", "learners", "student", "students", "say", "says", "saying", "this"}
    kept: list[str] = []
    for piece in purpose.split():
        if _mark_key(piece) in skip:
            continue
        if len(kept) >= 8:
            break
        kept.append(piece)
    while kept and _mark_key(kept[-1]) in {"a", "an", "the", "or", "and", "to", "of", "after", "before", "while", "from", "with", "for"}:
        kept.pop()
    label = " ".join(kept).strip(" ,;:.")
    if len(label.split()) <= 3:
        return label.upper()
    return label


def _branches_on_sheet(
    sheet: Image.Image,
    uses: tuple[WordUse, WordUse],
    target: str,
    split: int,
    active: int,
    page: Image.Image | None = None,
    gloss: str = "",
    tongue: str = "IT",
) -> Image.Image:
    """Keep the word list and grow the two meanings underneath it."""
    image = sheet.copy()
    board = page if page is not None else _board_page()
    image.paste(board.crop((0, split, WIDTH, HEIGHT)), (0, split))
    _paint_lower_branches(image, uses, target, split, active, gloss, tongue)
    return image


def _paint_lower_branches(
    image: Image.Image,
    uses: tuple[WordUse, WordUse],
    target: str,
    split: int,
    active: int,
    gloss: str = "",
    tongue: str = "IT",
) -> None:
    draw = ImageDraw.Draw(image)
    gap = 22
    margin = 56
    col_w = (WIDTH - margin * 2 - gap) // 2
    centers = (margin + col_w // 2, margin + col_w + gap + col_w // 2)
    fork_top = split + 6
    fork_bottom = split + 54
    _draw_fork(draw, WIDTH // 2, fork_top, centers[0], centers[1], fork_bottom, active)
    label_top = fork_bottom + 16
    label_bottom = label_top
    for index, use in enumerate(uses):
        label_bottom = _meaning_bar(
            draw,
            use.label.upper(),
            margin + index * (col_w + gap),
            label_top,
            col_w,
            _example_tone(active, index),
        )
    card_top = label_bottom + 18
    room = max(180, HEIGHT - 500 - card_top)
    fitted = [_example_block(draw, use, target, col_w, room, gloss) for use in uses]
    shared = max(fit.height for fit in fitted)
    for index, use in enumerate(uses):
        left = margin + index * (col_w + gap)
        _paint_branch_card(
            image,
            use,
            target,
            left,
            card_top,
            col_w,
            room,
            _example_tone(active, index),
            gloss,
            fitted[index],
            shared,
            tongue,
        )


def _example_tone(active: int, index: int) -> str:
    """Both uses stay equal until one example is the one being spoken."""
    if active < 0:
        return "even"
    return "now" if index == active else "wait"


def _meaning_bar(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: int,
    y: int,
    width: int,
    tone: str,
) -> int:
    size = 42
    font = _font(size, bold=True)
    while size > 26 and draw.textlength(text, font=font) > width - 36:
        size -= 2
        font = _font(size, bold=True)
    height = font.size + 30
    if tone == "wait":
        fill, ink = (236, 228, 214), (150, 132, 112)
    else:
        fill, ink = (255, 214, 150), (146, 42, 28)
    draw.rounded_rectangle((x, y, x + width, y + height), radius=18, fill=fill)
    if tone == "now":
        draw.rounded_rectangle((x, y, x + width, y + height), radius=18, outline=(166, 54, 48), width=6)
    _center(draw, text, font, x, width, y + 12, ink)
    return y + height


def _draw_fork(
    draw: ImageDraw.ImageDraw,
    cx: int,
    top: int,
    left_x: int,
    right_x: int,
    bottom: int,
    active: int,
) -> None:
    gold = (214, 140, 48)
    pale = (196, 176, 148)
    draw.line((cx, top, cx, top + 36), fill=gold, width=12)
    _branch(draw, (cx, top + 36), (left_x, bottom), gold if active in (-1, 0) else pale, 16 if active in (-1, 0) else 8)
    _branch(draw, (cx, top + 36), (right_x, bottom), gold if active in (-1, 1) else pale, 16 if active in (-1, 1) else 8)
    for x, side in ((left_x, 0), (right_x, 1)):
        speaking = active in (-1, side)
        radius = 12 if speaking else 7
        draw.ellipse((x - radius, bottom - radius, x + radius, bottom + radius), fill=gold if speaking else pale)


def _branch(
    draw: ImageDraw.ImageDraw,
    start: tuple[int, int],
    end: tuple[int, int],
    color: tuple[int, int, int],
    width: int,
) -> None:
    x0, y0 = start
    x1, y1 = end
    points = []
    for index in range(25):
        t = index / 24
        x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * x0 + t ** 2 * x1
        y = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * ((y0 + y1) / 2) + t ** 2 * y1
        points.append((x, y))
    draw.line(points, fill=color, width=width)


@dataclass(frozen=True)
class _ExampleFit:
    size: int
    text_w: int
    tag_w: int
    icon: bool
    height: int


def _example_block(
    draw: ImageDraw.ImageDraw,
    use: WordUse,
    target: str,
    width: int,
    max_height: int,
    gloss: str,
) -> _ExampleFit:
    """The largest type that keeps both lines inside the room, and the card height that holds them."""
    mark = _mark_keys(target)
    meaning = use.label if len(use.label.split()) <= 2 else ""
    gloss_mark = _gloss_keys(gloss, meaning)
    kind = thing_kind(use.italian, use.english, use.label)
    tag_font = _font(16, bold=True)
    tag_w = int(max(draw.textlength("IT", font=tag_font), draw.textlength("EN", font=tag_font))) + 22
    full_w = max(60, width - 48 - tag_w - 16)
    icon_w = max(60, width - 156 - tag_w - 16)
    limit = max(150, max_height)

    def content(size: int, text_w: int) -> int | None:
        body = _font(size, kind="serif")
        bold = _font(size, bold=True, kind="serif")
        if _widest_word(draw, use.italian, body, bold, mark) > text_w:
            return None
        if use.english.strip() and _widest_word(draw, use.english, body, bold, gloss_mark) > text_w:
            return None
        used = _marked_height(draw, use.italian, body, bold, text_w, mark)
        if use.english.strip():
            used += 10 + _marked_height(draw, use.english, body, bold, text_w, gloss_mark)
        return 24 + used + 32

    for size in (32, 30, 28, 26, 24, 22, 20, 18):
        if kind:
            icon_height = content(size, icon_w)
            if icon_height is not None and icon_height <= limit:
                return _ExampleFit(size, icon_w, tag_w, True, icon_height)
        plain_height = content(size, full_w)
        if plain_height is not None and plain_height <= limit:
            return _ExampleFit(size, full_w, tag_w, False, plain_height)
    return _ExampleFit(18, full_w, tag_w, False, limit)


def _marked_height(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    bold: ImageFont.ImageFont,
    width: int,
    keys: set[str],
) -> int:
    """The height _draw_marked will use, including a line that has to wrap."""
    words = text.split()
    if not words:
        return 0
    cursor_x = 0
    lines = 1
    line_h = max(font.size, bold.size) + 12
    space = draw.textlength(" ", font=font)
    for word in words:
        face = bold if _mark_key(word) in keys else font
        word_w = draw.textlength(word, font=face)
        if cursor_x > 0 and cursor_x + word_w > width:
            cursor_x = 0
            lines += 1
        cursor_x += word_w + space
    return lines * line_h


def _widest_word(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    bold: ImageFont.ImageFont,
    keys: set[str],
) -> float:
    widest = 0.0
    for word in text.split():
        face = bold if _mark_key(word) in keys else font
        widest = max(widest, draw.textlength(word, font=face))
    return widest


def _line_language(draw: ImageDraw.ImageDraw, name: str, x: int, y: int, line_size: int, tone: str) -> None:
    """A small IT or EN tag beside the matching line."""
    font = _font(16, bold=True)
    pad = 7
    word_w = draw.textlength(name, font=font)
    chip_h = font.size + 8
    top = y + max(0, (line_size - chip_h) // 2)
    if tone == "wait":
        fill, ink = (232, 224, 210), (140, 124, 108)
    elif name != "EN":
        fill, ink = (255, 214, 150), (146, 42, 28)
    else:
        fill, ink = (214, 232, 250), (8, 42, 108)
    draw.rounded_rectangle((x, top, x + word_w + pad * 2, top + chip_h), radius=8, fill=fill)
    draw.text((x + pad, top + 3), name, font=font, fill=ink)


def _place_thing(image: Image.Image, box: tuple[int, int, int, int], kind: str) -> None:
    """Draw the object inside the card, including its handle or rays."""
    if not kind:
        return
    left, top, right, bottom = box
    width = right - left
    height = bottom - top
    reach = thing_reach(kind)
    pad = 16
    scale = min(0.52, max(0.2, (height - pad * 2) / (2 * reach)))
    half = reach * scale
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw_thing(ImageDraw.Draw(layer), kind, width - pad - half, height / 2, scale)
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle((1, 1, width - 2, height - 2), radius=30, fill=255)
    red, green, blue, alpha = layer.split()
    layer = Image.merge("RGBA", (red, green, blue, ImageChops.multiply(alpha, mask)))
    base = image.crop(box).convert("RGBA")
    image.paste(Image.alpha_composite(base, layer).convert("RGB"), (left, top))


def _paint_branch_card(
    image: Image.Image,
    use: WordUse,
    target: str,
    left: int,
    top: int,
    width: int,
    max_height: int,
    tone: str = "even",
    gloss: str = "",
    fit: _ExampleFit | None = None,
    box_height: int | None = None,
    tongue: str = "IT",
) -> int:
    """Draw the example. The card grows with the English line and stays inside max_height."""
    draw = ImageDraw.Draw(image)
    if fit is None:
        fit = _example_block(draw, use, target, width, max_height, gloss)
    height = min(max_height, max(fit.height, box_height or fit.height))
    box = (left, top, left + width, top + height)
    image.paste(_soft_panel(image.copy(), box).crop(box), box)
    draw = ImageDraw.Draw(image)
    mark = set() if tone == "wait" else _mark_keys(target)
    meaning = use.label if len(use.label.split()) <= 2 else ""
    gloss_mark = set() if tone == "wait" else _gloss_keys(gloss, meaning)
    if fit.icon:
        _place_thing(image, box, thing_kind(use.italian, use.english, use.label))
    if tone == "wait":
        veil = Image.new("RGBA", image.size, (0, 0, 0, 0))
        ImageDraw.Draw(veil).rounded_rectangle(box, radius=32, fill=(255, 252, 247, 168))
        image.paste(Image.alpha_composite(image.convert("RGBA"), veil).convert("RGB"), (0, 0))
        draw = ImageDraw.Draw(image)
    if tone == "now":
        outline, edge = (166, 54, 48), 8
    elif tone == "wait":
        outline, edge = (214, 196, 168), 2
    else:
        outline, edge = (214, 140, 48), 4
    draw.rounded_rectangle(box, radius=32, outline=outline, width=edge)
    body = _font(fit.size, kind="serif")
    bold = _font(fit.size, bold=True, kind="serif")
    ink = (150, 132, 112) if tone == "wait" else (42, 34, 28)
    plate = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pen = ImageDraw.Draw(plate)
    y = 24
    _line_language(pen, tongue, 24, y, body.size, tone)
    y = _draw_marked(pen, use.italian, body, bold, 24 + fit.tag_w, y, fit.text_w, ink, mark)
    if use.english.strip():
        y += 10
        _line_language(pen, "EN", 24, y, body.size, tone)
        _draw_marked(pen, use.english, body, bold, 24 + fit.tag_w, y, fit.text_w, ink, gloss_mark)
    image.paste(Image.alpha_composite(image.crop(box).convert("RGBA"), plate).convert("RGB"), (left, top))
    return height


def _conjugation_frames(
    lesson: Lesson,
    folder: Path,
    header: str = "",
    include_examples: bool = False,
    wide: bool = False,
) -> list[dict]:
    """One verb at the top, then each person. An example appears only for the current person."""
    picked = list(lesson.lines) if topic_is_sentence(lesson.topic) else [line for line in lesson.lines if _is_person_form(line.target)]
    forms = [
        (
            line.learner.strip(),
            _with_person(line.target.strip().rstrip(".!?"), index, lesson.target_language),
            *_example_pair(line.example),
            *row_note(line.learning_point),
        )
        for index, line in enumerate(picked)
    ]
    if not forms:
        forms = [
            (
                line.learner.strip(),
                _with_person(line.target.strip(), index, lesson.target_language),
                "",
                "",
                *row_note(line.learning_point),
            )
            for index, line in enumerate(lesson.lines)
            if line.learner.strip() or line.target.strip()
        ]
    frames: list[dict] = []
    beat = 0
    stage, place = words_stage(folder)
    scene = scene_name(lesson.setting)
    for count, (english, italian, sample_it, sample_en, chip, mark) in enumerate(forms, start=1):
        report(f"Drawing form {count} of {len(forms)}.")
        rows = [
            (meaning, form if index < count else "")
            for index, (meaning, form, _sample_it, _sample_en, _chip, _mark) in enumerate(forms)
        ]
        pair = (sample_it, sample_en) if include_examples and (sample_it or sample_en) else ("", "")
        spoken = italian.replace("/", " o ")
        tongue = lesson.target_language
        steps = [(spoken, tongue, ("", ""), "", "")]
        if pair != ("", ""):
            guest = pick_guest(f"{lesson.topic}|{italian}|{sample_it}")
            steps.append((sample_it or sample_en, tongue if sample_it else lesson.learner_language, pair, italian, guest))
        for voice, language, shown, _form, guest in steps:
            beat += 1
            image, card = _paint_conjugation(
                lesson,
                rows,
                header,
                example=shown,
                reserve_example=include_examples,
                page=None if wide else stage,
                chip=chip,
                mark=mark,
                scene=scene,
                wide=wide,
                place=place,
            )
            if guest and card is not None:
                frame_image = image.copy()
                seat_guest_beside(frame_image, guest, card)
            else:
                frame_image = image
            path = folder / f"verb-beat-{beat:02d}.png"
            frame_image.save(path)
            frames.append(
                {
                    "shot_id": 1,
                    "beat": beat,
                    "kind": "word",
                    "at_sec": round(0.4 + (beat - 1) * 1.6, 1),
                    "duration_sec": 2.2 if guest else 1.6,
                    "voice": voice,
                    "language": language,
                    "path": str(path),
                    "place": place,
                    "guest": guest,
                }
            )
    return frames


def _example_pair(example: str) -> tuple[str, str]:
    """An example is the Italian sentence, then ||, then the English."""
    text = " ".join(example.split())
    if "||" not in text:
        return "", ""
    italian, english = text.split("||", 1)
    italian = italian.strip()
    english = english.strip()
    if not italian:
        return "", ""
    return italian, english


def _cell_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> list[str]:
    """One line when the cell fits. A full sentence wraps inside the column."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    if draw.textlength(cleaned, font=font) <= width - 12:
        return [cleaned]
    return _wrap(draw, cleaned, font, width - 12)[:3]


def _is_person_form(target: str) -> bool:
    """A table row is a person and a form, such as 'io vedo', not a full sentence."""
    text = target.strip()
    if not text or text[-1] in ".!?":
        return False
    return len(text.split()) <= 4


def _with_person(form: str, index: int, language: str) -> str:
    """A bare form such as 'lavoro' is spoken and shown as 'io lavoro'."""
    from language_tutor.dialogue.prompts import PERSONS

    text = " ".join(form.split())
    if not text:
        return text
    labels = tuple(part.strip() for part in PERSONS.get(language, "").split(",") if part.strip())
    known = {label.casefold() for label in labels}
    for label in labels:
        known.update(piece.casefold() for piece in label.split("/"))
    head = text.split(maxsplit=1)[0].casefold()
    if head in known or index >= len(labels):
        return text
    return f"{labels[index]} {text}"


def _paint_conjugation(
    lesson: Lesson,
    rows: list[tuple[str, str]],
    header: str,
    example: tuple[str, str] = ("", ""),
    reserve_example: bool = False,
    page: Image.Image | None = None,
    chip: str = "",
    mark: str = "",
    scene: str = "",
    wide: bool = False,
    place: str = "",
) -> tuple[Image.Image, tuple[int, int, int, int] | None]:
    """The infinitive and its meaning sit above the person columns."""
    if wide:
        image = _board_page(1920, 1080)
    else:
        image = page.copy() if page is not None else _board_page()
    _draw_board_title(image, header.strip())
    draw = ImageDraw.Draw(image)
    count = max(1, len([row for row in rows if any(row)]))
    box = (64, 250, 1100, 1020) if wide else None
    left_x, right_x, col_w, _label_y, header_font, body_size, body_font, _slots = _fit_columns(
        draw, rows, count, box
    )
    verb = " ".join(lesson.topic.split())
    gloss = _short_gloss(lesson.grammar_focus)
    span = right_x + col_w - left_x
    verb_size = 76 if len(verb) <= 18 else 58 if len(verb) <= 40 else 42
    verb_font = _font(verb_size, kind="serif")
    while verb_size > 32 and draw.textlength(verb, font=verb_font) > span - 24:
        verb_size -= 2
        verb_font = _font(verb_size, kind="serif")
    if draw.textlength(verb, font=verb_font) <= span - 24:
        verb_lines = [verb]
    else:
        verb_lines = _wrap(draw, verb, verb_font, span - 24)[:3]
    gloss_font = _font(34, kind="serif")
    top = 210 if wide else 248
    gloss_y = top + len(verb_lines) * (verb_size + 4) + 4
    label_y = gloss_y + (gloss_font.size + 34 if gloss else 18)
    first = label_y + header_font.size + 28
    if wide:
        last = int(image.size[1] * (0.62 if reserve_example else 0.90))
    else:
        last = int(HEIGHT * (0.62 if reserve_example else 0.82))
    if count == 1:
        slots = [first]
        step = float(body_size + 40)
    else:
        step = (last - first) / (count - 1)
        while body_size > 34 and step < body_size + 34:
            body_size -= 2
            body_font = _font(body_size, kind="serif")
        slots = [int(first + index * step) for index in range(count)]
    panel_bottom = slots[-1] + body_size + 36
    image = _soft_panel(image, (left_x - 36, top - 24, right_x + col_w + 36, panel_bottom))
    draw = ImageDraw.Draw(image)
    ink = (52, 42, 36)
    for offset, line in enumerate(verb_lines):
        _center(draw, line, verb_font, left_x, span, top + offset * (verb_size + 4), ink)
    if gloss:
        _center(draw, gloss, gloss_font, left_x, span, gloss_y, (122, 96, 70))
        rule_y = gloss_y + gloss_font.size + 14
        mid = left_x + span / 2
        draw.line((mid - 32, rule_y, mid + 32, rule_y), fill=(186, 146, 88), width=3)
    left_name = LANGUAGE_NAMES.get(lesson.learner_language, lesson.learner_language).upper()
    right_name = LANGUAGE_NAMES.get(lesson.target_language, lesson.target_language).upper()
    _draw_column_heading(draw, left_name, header_font, left_x, col_w, label_y, (48, 52, 58))
    _draw_column_heading(draw, right_name, header_font, right_x, col_w, label_y, (166, 54, 48))
    gutter = left_x + col_w + (right_x - left_x - col_w) // 2
    draw.line((gutter, label_y + header_font.size + 20, gutter, slots[-1] + body_size), fill=(206, 188, 160), width=2)
    spoken = max((index for index, row in enumerate(rows) if row[1].strip()), default=-1)
    pop = (20, 96, 230)
    line_h = body_size + 6
    for index, (left, right) in enumerate(rows):
        cursor = slots[index]
        left_lines = _cell_lines(draw, left, body_font, col_w)
        right_lines = _cell_lines(draw, right, body_font, col_w)
        for offset, line in enumerate(left_lines):
            _center(draw, line, body_font, left_x, col_w, cursor + offset * line_h, ink)
        for offset, line in enumerate(right_lines):
            color = pop if index == spoken else ink
            if index == spoken and mark and len(right_lines) == 1:
                _center_mark(draw, line, body_font, right_x, col_w, cursor, color, mark)
            else:
                _center(draw, line, body_font, right_x, col_w, cursor + offset * line_h, color)
        if index == spoken and chip and len(right_lines) <= 1:
            _row_chip(draw, chip, right_x, col_w, cursor)
        if index < len(slots) - 1:
            block = max(len(left_lines), len(right_lines), 1) * line_h
            rule_y = cursor + block + 8
            draw.line((left_x + 8, rule_y, right_x + col_w - 8, rule_y), fill=(226, 214, 196), width=2)
    sample_it, sample_en = example
    card = None
    if sample_it.strip() or sample_en.strip():
        image, card = _paint_example_card(
            image,
            sample_it.strip(),
            sample_en.strip(),
            left_x - 36,
            right_x + col_w + 36,
            panel_bottom,
            body_size,
            scene,
            chip,
        )
    if wide and place:
        from language_tutor.render.places import place_photo
        from language_tutor.render.stage import _fit_cover

        _fit_cover(image, place_photo(place), (1148, 230, 1868, 1020))
    return image, card


def _paint_example_card(
    image: Image.Image,
    italian: str,
    english: str,
    left: int,
    right: int,
    table_bottom: int,
    body_size: int,
    scene: str = "",
    fact: str = "",
) -> tuple[Image.Image, tuple[int, int, int, int]]:
    """The example sits under the table. The row fact is on the card. The person form stays in the row."""
    draw = ImageDraw.Draw(image)
    beside = 250
    text_right = right - beside
    width = text_right - left - 56
    label_font = _font(20, bold=True)
    fact_font = _font(28, bold=True)
    italian_font = _font(min(44, max(34, body_size - 6)), kind="serif")
    english_font = _font(min(34, max(28, body_size - 18)), kind="serif")
    italian_lines = _wrap(draw, italian, italian_font, width)[:2] if italian else []
    english_lines = _wrap(draw, english, english_font, width)[:2] if english else []
    block = 32 + label_font.size + 18
    if fact:
        block += fact_font.size + 16
    block += len(italian_lines) * (italian_font.size + 6)
    if english_lines:
        block += 8 + len(english_lines) * (english_font.size + 4)
    block += 26
    top = table_bottom + 22
    bottom = min(HEIGHT - 100, top + block)
    image = _soft_panel(image, (left, top, right, bottom))
    draw = ImageDraw.Draw(image)
    mute = (122, 96, 70)
    pop = (20, 96, 230)
    span = text_right - left
    cursor = top + 22
    _draw_column_heading(draw, (scene or "Example").upper(), label_font, left, span, cursor, mute)
    cursor += label_font.size + 18
    if fact:
        _row_chip(draw, fact, left, span, cursor + fact_font.size + 8)
        cursor += fact_font.size + 16
    for line in italian_lines:
        _center(draw, line, italian_font, left, span, cursor, pop)
        cursor += italian_font.size + 6
    if english_lines:
        cursor += 6
    for line in english_lines:
        _center(draw, line, english_font, left, span, cursor, mute)
        cursor += english_font.size + 4
    return image, (left, top, right, bottom)


_HOST: Image.Image | None = None


def _host_sprite() -> Image.Image:
    global _HOST
    if _HOST is None:
        path = Path(__file__).resolve().parent / "assets" / "characters" / "teacher_host.png"
        _HOST = Image.open(path).convert("RGBA")
    return _HOST


def _with_teacher(page: Image.Image, card: tuple[int, int, int, int]) -> Image.Image:
    """The teacher stands still beside the example and looks out at the viewer."""
    image = page.copy()
    sprite = _host_sprite()
    _left, top, right, _bottom = card
    room = HEIGHT - top - 28
    height = max(420, min(760, room))
    width = max(1, int(sprite.width * height / sprite.height))
    fitted = sprite.resize((width, height), Image.Resampling.LANCZOS)
    x = right - width + 18
    y = HEIGHT - height - 42
    if y < top - 24:
        y = top - 24
    plate = image.convert("RGBA")
    shadow = Image.new("RGBA", plate.size, (0, 0, 0, 0))
    foot = y + height - 8
    ImageDraw.Draw(shadow).ellipse((x + width // 5, foot, x + width * 4 // 5, foot + 22), fill=(120, 88, 48, 70))
    shadow = shadow.filter(ImageFilter.GaussianBlur(8))
    plate = Image.alpha_composite(plate, shadow)
    plate.paste(fitted, (x, y), fitted)
    return plate.convert("RGB")


def _short_gloss(text: str) -> str:
    """A meaning such as 'see'. A copied instruction or a full grammar sentence stays off this line."""
    cleaned = " ".join(text.split())
    if not cleaned or len(cleaned) > 32 or cleaned[-1] in ".!?":
        return ""
    if cleaned.casefold() in {"one sentence", "the short meaning", "short meaning", "why this line matters", "the meaning in one to three words"}:
        return ""
    return cleaned


def _shot_frames(
    lesson: Lesson,
    storyboard: Storyboard,
    shot: Shot,
    theme: Theme,
    folder: Path,
    include_examples: bool = True,
    show_hand: bool = False,
    show_stick: bool = False,
    header: str = "",
) -> list[dict]:
    beats = [beat for beat in shot.beats if include_examples or beat.kind != "example"]
    if not beats:
        image = _paint(
            lesson,
            storyboard.style,
            theme,
            shot,
            voice=shot.spoken,
            rows=[(shot.on_screen_text, "")] if shot.on_screen_text.strip() else [],
            header=header,
        )
        path = folder / f"shot-{shot.shot_id:02d}.png"
        image.save(path)
        return [
            {
                "shot_id": shot.shot_id,
                "beat": 1,
                "kind": shot.kind,
                "at_sec": 0.0,
                "duration_sec": shot.duration_sec,
                "voice": shot.spoken,
                "path": str(path),
            }
        ]

    shown: list[BoardBeat] = []
    frames: list[dict] = []
    stick = show_stick and storyboard.style == "whiteboard"
    marker = show_hand and not stick and storyboard.style == "whiteboard"
    beat_no = 0
    for index, beat in enumerate(beats, start=1):
        shown.append(beat)
        rows = _pair_rows(shown)
        fit = _pair_rows(beats)
        end = beats[index].at_sec if index < len(beats) else shot.duration_sec
        if stick and beat.target.strip():
            words = _written_words(fit, len(rows) - 1)
            phrase = beat.target.strip()
            for word, end_at in words:
                beat_no += 1
                image = _paint(
                    lesson,
                    storyboard.style,
                    theme,
                    shot,
                    voice=word,
                    rows=rows,
                    fit_rows=fit,
                    with_stick=True,
                    highlight_end=end_at,
                    header=header,
                )
                path = folder / f"shot-{shot.shot_id:02d}-beat-{beat_no:02d}.png"
                image.save(path)
                frames.append(
                    {
                        "shot_id": shot.shot_id,
                        "beat": beat_no,
                        "kind": beat.kind,
                        "at_sec": beat.at_sec,
                        "duration_sec": round(max(0.4, end - beat.at_sec), 1),
                        "voice": word,
                        "phrase": phrase,
                        "quick": True,
                        "path": str(path),
                    }
                )
            continue
        if marker and beat.target.strip():
            words = _written_words(fit, len(rows) - 1)
            total = words[-1][1] if words else 0
            step = 1 if total <= 40 else 2
            previous = 0
            for word, end_at in words:
                beat_no += 1
                shared = {"shot_id": shot.shot_id, "beat": beat_no, "at_sec": beat.at_sec}
                counts = list(range(previous + step, end_at, step))
                for stroke, count in enumerate(counts, start=1):
                    image = _paint(
                        lesson,
                        storyboard.style,
                        theme,
                        shot,
                        voice="",
                        rows=rows,
                        fit_rows=fit,
                        with_marker=True,
                        reveal=count,
                        header=header,
                    )
                    path = folder / f"shot-{shot.shot_id:02d}-beat-{beat_no:02d}-ink-{stroke:03d}.png"
                    image.save(path)
                    frames.append(
                        {
                            **shared,
                            "kind": "write",
                            "duration_sec": round(_WRITE_SECONDS * step, 2),
                            "voice": "",
                            "writing": True,
                            "path": str(path),
                        }
                    )
                image = _paint(
                    lesson,
                    storyboard.style,
                    theme,
                    shot,
                    voice=word,
                    rows=rows,
                    fit_rows=fit,
                    with_marker=True,
                    reveal=end_at,
                    header=header,
                )
                path = folder / f"shot-{shot.shot_id:02d}-beat-{beat_no:02d}.png"
                image.save(path)
                frames.append(
                    {
                        **shared,
                        "kind": beat.kind,
                        "duration_sec": round(max(0.4, end - beat.at_sec), 1),
                        "voice": word,
                        "path": str(path),
                    }
                )
                previous = end_at
            continue
        beat_no += 1
        image = _paint(
            lesson,
            storyboard.style,
            theme,
            shot,
            voice=beat.voice,
            rows=rows,
            fit_rows=fit,
            with_marker=marker,
            reveal=0 if marker and not beat.target.strip() else None,
            with_stick=stick,
            header=header,
        )
        path = folder / f"shot-{shot.shot_id:02d}-beat-{beat_no:02d}.png"
        image.save(path)
        frames.append(
            {
                "shot_id": shot.shot_id,
                "beat": beat_no,
                "kind": beat.kind,
                "at_sec": beat.at_sec,
                "duration_sec": round(max(0.4, end - beat.at_sec), 1),
                "voice": beat.voice,
                "quick": stick and bool(beat.voice.strip()),
                "path": str(path),
            }
        )
    return frames


def _pair_rows(beats: list[BoardBeat]) -> list[tuple[str, str]]:
    rows: list[list[str]] = []
    for beat in beats:
        left = beat.learner.strip()
        right = beat.target.strip()
        if beat.kind == "meaning" and left and rows and not rows[-1][0] and rows[-1][1]:
            rows[-1][0] = left
            continue
        if beat.kind == "focus" and right and rows and rows[-1][0] and not rows[-1][1]:
            rows[-1][1] = right
            continue
        if left and right:
            rows.append([left, right])
        elif right:
            rows.append(["", right])
        elif left:
            rows.append([left, ""])
    return [(left, right) for left, right in rows]


def _paint(
    lesson: Lesson,
    style: str,
    theme: Theme,
    shot: Shot,
    voice: str,
    rows: list[tuple[str, str]],
    fit_rows: list[tuple[str, str]] | None = None,
    with_marker: bool = False,
    reveal: int | None = None,
    with_stick: bool = False,
    highlight_end: int | None = None,
    header: str = "",
) -> Image.Image:
    if style == "whiteboard":
        return _paint_sheet(
            lesson,
            rows,
            with_marker=with_marker,
            fit_rows=fit_rows,
            reveal=reveal,
            with_stick=with_stick,
            highlight_end=highlight_end,
            header=header,
        )
    if style == "2d_cartoon":
        return paint_cartoon(lesson, shot, voice)
    if style == "3d":
        return paint_3d(lesson, shot, voice)
    if style == "cinematic":
        return paint_cinematic(lesson, shot, voice)
    image = Image.new("RGB", (WIDTH, HEIGHT), theme.background)
    draw = ImageDraw.Draw(image)
    if style == "comic":
        draw.rectangle((28, 28, WIDTH - 28, HEIGHT - 28), outline=theme.ink, width=10)
    if style == "cinematic":
        draw.rectangle((0, 0, WIDTH, 120), fill=(0, 0, 0))
        draw.rectangle((0, HEIGHT - 120, WIDTH, HEIGHT), fill=(0, 0, 0))
    title_font = _font(48, bold=True)
    draw.text((72, 64), lesson.topic, font=title_font, fill=theme.ink)
    body = [line for pair in rows for line in pair if line.strip()]
    _column(draw, body, 72, 180, WIDTH - 144, theme.ink, theme.ink, body[-1] if body else "")
    if voice.strip():
        bar_top = HEIGHT - 180
        draw.rectangle((48, bar_top, WIDTH - 48, HEIGHT - 48), fill=theme.panel, outline=theme.rule, width=2)
        draw.text((72, bar_top + 18), "Voice", font=_font(26, bold=True), fill=theme.mute)
        _column(draw, [voice.strip()], 72, bar_top + 58, WIDTH - 160, theme.voice, theme.voice, voice.strip(), size=34, bottom=HEIGHT - 56)
    return image


def _paint_sheet(
    lesson: Lesson,
    rows: list[tuple[str, str]],
    center_words: bool = False,
    show_topic: bool = True,
    with_marker: bool = False,
    fit_rows: list[tuple[str, str]] | None = None,
    reveal: int | None = None,
    with_stick: bool = False,
    highlight_end: int | None = None,
    header: str = "",
) -> Image.Image:
    if not center_words:
        return _paint_sentences(
            lesson,
            rows,
            fit_rows or rows,
            with_marker=with_marker,
            reveal=reveal,
            with_stick=with_stick,
            highlight_end=highlight_end,
            header=header,
        )
    image = _board_page()
    _draw_board_title(image, header.strip() or lesson.topic)
    draw = ImageDraw.Draw(image)
    left_name = LANGUAGE_NAMES.get(lesson.learner_language, lesson.learner_language).upper()
    right_name = LANGUAGE_NAMES.get(lesson.target_language, lesson.target_language).upper()
    count = max(1, len([row for row in rows if any(row)]))
    left_x, right_x, col_w, header_y, header_font, body_size, body_font, slots = _fit_columns(
        draw, rows, count
    )
    image = _soft_panel(
        image,
        (left_x - 36, header_y - 28, right_x + col_w + 36, slots[-1] + body_size + 48),
    )
    draw = ImageDraw.Draw(image)
    _draw_column_heading(draw, left_name, header_font, left_x, col_w, header_y, (48, 52, 58))
    _draw_column_heading(draw, right_name, header_font, right_x, col_w, header_y, (166, 54, 48))
    gutter = left_x + col_w + (right_x - left_x - col_w) // 2
    draw.line((gutter, header_y + header_font.size + 22, gutter, slots[-1] + body_size + 8), fill=(206, 188, 160), width=2)
    spoken = max((index for index, row in enumerate(rows) if row[1].strip()), default=-1)
    ink = (52, 42, 36)
    pop = (20, 96, 230)

    marker_tip: tuple[int, int] | None = None
    for index, (left, right) in enumerate(rows):
        cursor = slots[index]
        left_lines = _wrap(draw, left, body_font, col_w) if left else []
        right_lines = _wrap(draw, right, body_font, col_w) if right else []
        for offset, line in enumerate(left_lines):
            _center(draw, line, body_font, left_x, col_w, cursor + offset * (body_size + 8), ink)
        for offset, line in enumerate(right_lines):
            _center(
                draw,
                line,
                body_font,
                right_x,
                col_w,
                cursor + offset * (body_size + 8),
                pop if index == spoken else ink,
            )
        if index < len(slots) - 1:
            rule_y = cursor + body_size + 18
            draw.line((left_x + 8, rule_y, right_x + col_w - 8, rule_y), fill=(226, 214, 196), width=2)
        if right_lines:
            used = draw.textlength(right_lines[0], font=body_font)
            text_x = right_x + (col_w - used) / 2
            marker_tip = (int(text_x + used + 10), int(cursor + body_size * 0.62))
    if with_marker and marker_tip is not None:
        _draw_marker_hand(image, marker_tip[0], marker_tip[1])
    return image


def _paint_sentences(
    lesson: Lesson,
    rows: list[tuple[str, str]],
    fit_rows: list[tuple[str, str]],
    with_marker: bool = False,
    reveal: int | None = None,
    with_stick: bool = False,
    highlight_end: int | None = None,
    header: str = "",
) -> Image.Image:
    """Size the two columns to the sentences on this card.

    A short line stays large. A long line wraps inside a wide column and the
    shorter side sits level with it. The card is measured from every line that
    will appear, so the first beat does not jump when the translation arrives.
    When the marker is on, it stays on the language being taught and fills that
    line from left to right.
    """
    card = _card_layout(fit_rows or rows)
    image = _board_page()
    _draw_board_title(image, header.strip() or lesson.topic)
    image = _seat_card(image, card)
    draw = ImageDraw.Draw(image)
    left_name = LANGUAGE_NAMES.get(lesson.learner_language, lesson.learner_language).upper()
    right_name = LANGUAGE_NAMES.get(lesson.target_language, lesson.target_language).upper()
    _draw_column_heading(draw, left_name, card["header_font"], card["left_x"], card["col_w"], card["top"], (48, 52, 58))
    _draw_column_heading(draw, right_name, card["header_font"], card["right_x"], card["col_w"], card["top"], (166, 54, 48))
    rule = (206, 188, 160)
    gutter = card["left_x"] + card["col_w"] + (card["right_x"] - (card["left_x"] + card["col_w"])) // 2
    text_bottom = card["cursors"][-1] + card["heights"][-1]
    draw.line((gutter, card["top"] + card["header_size"] + 18, gutter, text_bottom), fill=rule, width=2)
    visible = list(rows)
    active = max(0, len(visible) - 1)
    marker_tip: tuple[int, int] | None = None
    stick_at: tuple[int, int, str] | None = None
    line_h = card["body_size"] + card["line_gap"]
    for index, (left_lines, right_lines) in enumerate(card["wrapped"]):
        height = card["heights"][index]
        cursor = card["cursors"][index]
        shown = visible[index] if index < len(visible) else ("", "")
        if shown[0].strip():
            _draw_side(draw, left_lines, card["body_font"], card["left_x"], card["col_w"], cursor, height, line_h)
        if with_stick and right_lines:
            stick_at = _draw_highlighted(
                draw,
                right_lines,
                card["body_font"],
                card["right_x"],
                card["col_w"],
                cursor,
                height,
                line_h,
                highlight_end if index == active else None,
            )
        elif (writing := with_marker and index == active and right_lines and (reveal is not None or shown[1].strip())):
            count = sum(len(line) for line in right_lines) if reveal is None else max(0, reveal)
            marker_tip = _draw_inked(
                draw, right_lines, card["body_font"], card["right_x"], card["col_w"], cursor, height, line_h, count
            )
        elif shown[1].strip():
            _draw_side(draw, right_lines, card["body_font"], card["right_x"], card["col_w"], cursor, height, line_h)
    if with_stick and stick_at is not None:
        _draw_marker_hand(image, stick_at[0], stick_at[1], 0.26, "stick-up")
    elif with_marker and marker_tip is not None:
        _draw_marker_hand(image, marker_tip[0], marker_tip[1], 0.34, "marker")
    return image


def _card_layout(fit_rows: list[tuple[str, str]], pointer_lane: int = 0) -> dict:
    """Lay the two columns out as one centered card."""
    measured = fit_rows or [("", "")]
    margin = 72
    gutter = 48
    right_margin = margin + pointer_lane
    col_w = (WIDTH - margin - right_margin - gutter) // 2
    left_x = margin
    right_x = margin + col_w + gutter
    probe = ImageDraw.Draw(Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255)))
    body_size = 92
    body_font = _font(body_size, kind="serif")
    line_gap = 16
    wrapped: list[tuple[list[str], list[str]]] = []
    for limit in (1, 2, 3):
        found = False
        trial = 92
        while trial >= 42:
            body_font = _font(trial, kind="serif")
            line_gap = max(16, trial // 4)
            wrapped = [
                (
                    _wrap_even(probe, left, body_font, col_w - 8) if left else [],
                    _wrap_even(probe, right, body_font, col_w - 8) if right else [],
                )
                for left, right in measured
            ]
            longest = max((len(side) for pair in wrapped for side in pair), default=1)
            block = sum(
                max(len(left_lines), len(right_lines), 1) * (trial + line_gap)
                for left_lines, right_lines in wrapped
            )
            if longest <= limit and block <= int(HEIGHT * 0.46):
                body_size = trial
                found = True
                break
            trial -= 2
        if found:
            break
    if not found:
        body_size = 42
    header_size = max(40, int(body_size * 0.5))
    header_h = header_size + 36
    row_gap = 40
    block = header_h + 24
    heights: list[int] = []
    for left_lines, right_lines in wrapped:
        height = max(len(left_lines), len(right_lines), 1) * (body_size + line_gap)
        heights.append(height)
        block += height + row_gap
    top = max(230, (HEIGHT - block) // 2)
    cursor = top + header_h
    cursors: list[int] = []
    for height in heights:
        cursors.append(cursor)
        cursor += height + row_gap
    return {
        "left_x": left_x,
        "right_x": right_x,
        "col_w": col_w,
        "body_size": body_size,
        "body_font": body_font,
        "line_gap": line_gap,
        "header_font": _font(header_size, bold=True),
        "header_size": header_size,
        "top": top,
        "wrapped": wrapped,
        "heights": heights,
        "cursors": cursors,
    }


def _written_words(
    fit_rows: list[tuple[str, str]],
    row_index: int,
    pointer_lane: int = 0,
) -> list[tuple[str, int]]:
    """Each Italian word and how many letters are on the board when that word is finished."""
    card = _card_layout(fit_rows, pointer_lane)
    if row_index < 0 or row_index >= len(card["wrapped"]):
        return []
    words: list[tuple[str, int]] = []
    count = 0
    for line in card["wrapped"][row_index][1]:
        parts = line.split(" ")
        for index, token in enumerate(parts):
            if token:
                count += len(token)
                words.append((token, count))
            if index < len(parts) - 1:
                count += 1
    return words


def _draw_highlighted(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font: ImageFont.ImageFont,
    x: int,
    width: int,
    top: int,
    height: int,
    line_h: int,
    highlight_end: int | None,
) -> tuple[int, int, str] | None:
    """Draw the whole line. The spoken word turns blue, without growing into its neighbours."""
    text_h = len(lines) * line_h
    y0 = top + max(0, (height - text_h) / 2)
    count = 0
    tip: tuple[int, int, str] | None = None
    ink = (52, 42, 36)
    pop = (20, 96, 230)
    for offset, line in enumerate(lines):
        full_w = draw.textlength(line, font=font)
        text_x = x + max(0, (width - full_w) / 2)
        line_y = y0 + offset * line_h
        parts = line.split(" ")
        consumed = 0
        for index, token in enumerate(parts):
            if token:
                token_end = count + len(token)
                prefix_w = draw.textlength(line[:consumed], font=font)
                spoken = highlight_end is not None and token_end == highlight_end
                token_w = draw.textlength(token, font=font)
                draw.text(
                    (text_x + prefix_w, line_y),
                    token,
                    font=font,
                    fill=pop if spoken else ink,
                )
                if spoken:
                    block_bottom = y0 + len(lines) * line_h
                    tip = (
                        int(text_x + prefix_w + token_w / 2),
                        int(block_bottom + 86),
                        "under",
                    )
                count = token_end
                consumed += len(token)
            if index < len(parts) - 1:
                count += 1
                consumed += 1
    return tip


def _draw_side(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font: ImageFont.ImageFont,
    x: int,
    width: int,
    top: int,
    height: int,
    line_h: int,
) -> None:
    text_h = len(lines) * line_h
    y = top + max(0, (height - text_h) / 2)
    for offset, line in enumerate(lines):
        _center(draw, line, font, x, width, y + offset * line_h, (52, 42, 36))


def _fit_columns(
    draw: ImageDraw.ImageDraw,
    rows: list[tuple[str, str]],
    count: int,
    box: tuple[int, int, int, int] | None = None,
) -> tuple[int, int, int, int, ImageFont.ImageFont, int, ImageFont.ImageFont, list[int]]:
    """Size the two word columns so they fill the page without crowding it."""
    if box is None:
        margin_x = 84
        gutter = 68
        col_w = (WIDTH - margin_x * 2 - gutter) // 2
        left_x = margin_x
        right_x = margin_x + col_w + gutter
        first_y = int(HEIGHT * 0.25)
        last_y = int(HEIGHT * 0.78)
        header_y = int(HEIGHT * 0.155)
    else:
        left, top, right, bottom = box
        gutter = 40
        col_w = (right - left - gutter) // 2
        left_x = left
        right_x = left + col_w + gutter
        first_y = top
        last_y = bottom
        header_y = top
    if count == 1:
        slots = [(first_y + last_y) // 2]
    else:
        step = (last_y - first_y) / (count - 1)
        slots = [int(first_y + index * step) for index in range(count)]
    body_size = 60 if count <= 8 else 50 if count <= 12 else 40
    body_font = _font(body_size, kind="serif")
    while body_size > 32:
        body_font = _font(body_size, kind="serif")
        widest = 0.0
        for left, right in rows:
            for text in (left, right):
                if text:
                    widest = max(widest, draw.textlength(text, font=body_font))
        if widest <= col_w - 16:
            break
        body_size -= 2
    header_size = 48 if body_size >= 52 else 40
    return left_x, right_x, col_w, header_y, _font(header_size, bold=True), body_size, body_font, slots


_HAND: tuple[Image.Image, tuple[int, int]] | None = None


def _writing_hand() -> tuple[Image.Image, tuple[int, int]]:
    return _pointer_photo("marker")


def _pointer_photo(kind: str) -> tuple[Image.Image, tuple[int, int]]:
    global _HAND
    if kind == "marker":
        if _HAND is None:
            path = Path(__file__).resolve().parent / "assets" / "hand_marker.png"
            photo = Image.open(path).convert("RGBA")
            _HAND = (photo, _marker_tip(photo))
        return _HAND
    path = Path(__file__).resolve().parent / "assets" / "hand_stick.png"
    photo = Image.open(path).convert("RGBA")
    if kind == "stick-up":
        return _point_up(photo, _stick_tip(photo))
    return photo, _stick_tip(photo)


def _marker_tip(photo: Image.Image) -> tuple[int, int]:
    pixels = photo.load()
    width, height = photo.size
    best: tuple[float, int, int] | None = None
    for y in range(height):
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            if alpha > 170 and red > 185 and 45 < green < 175 and blue < 95:
                score = x + y * 0.4
                if best is None or score < best[0]:
                    best = (score, x, y)
    if best is None:
        return (0, 0)
    return (best[1], best[2])


def _point_up(photo: Image.Image, tip: tuple[int, int]) -> tuple[Image.Image, tuple[int, int]]:
    """Turn the stick so it points upward and the hand hangs below the word."""
    center_x = photo.width / 2
    center_y = photo.height / 2
    angle = math.degrees(math.atan2(tip[1] - center_y, tip[0] - center_x))
    turned = photo.rotate(angle + 90, expand=True, resample=Image.Resampling.BICUBIC)
    return turned, _stick_tip(turned)


def _stick_tip(photo: Image.Image) -> tuple[int, int]:
    pixels = photo.load()
    width, height = photo.size
    best: tuple[float, int, int] | None = None
    for y in range(height):
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            wood = alpha > 200 and 55 < red < 175 and green < red - 8 and blue < green
            if wood:
                score = x + y * 0.35
                if best is None or score < best[0]:
                    best = (score, x, y)
    if best is None:
        return (0, 0)
    return (best[1], best[2])


def _place(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    x: int,
    width: int,
    y: int,
    centered: bool,
) -> None:
    if centered:
        _center(draw, text, font, x, width, y, (28, 28, 28))
    else:
        draw.text((x, y), text, font=font, fill=(28, 28, 28))


def _draw_inked(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font: ImageFont.ImageFont,
    x: int,
    width: int,
    top: int,
    height: int,
    line_h: int,
    count: int,
) -> tuple[int, int]:
    """Draw the letters written so far, in the place the finished line will sit."""
    text_h = len(lines) * line_h
    y = top + max(0, (height - text_h) / 2)
    remaining = max(0, count)
    tip = (x, int(y + font.size * 0.55))
    for offset, line in enumerate(lines):
        used = draw.textlength(line, font=font)
        text_x = x + max(0, (width - used) / 2)
        line_y = y + offset * line_h
        if remaining <= 0:
            return (int(text_x - 6), int(line_y + font.size * 0.55))
        shown = line if remaining >= len(line) else line[:remaining]
        draw.text((text_x, line_y), shown, font=font, fill=(28, 28, 28))
        shown_w = draw.textlength(shown, font=font)
        tip = (int(text_x + shown_w - 2), int(line_y + font.size * 0.55))
        remaining -= len(line)
        if remaining <= 0:
            return tip
    return tip


_SCALED_HAND: dict[tuple[str, float], tuple[Image.Image, Image.Image, int, int, float]] = {}


def _draw_marker_hand(
    image: Image.Image,
    tip_x: int,
    tip_y: int,
    height_ratio: float = 0.44,
    kind: str = "marker",
) -> None:
    cached = _SCALED_HAND.get((kind, height_ratio))
    if cached is None:
        photo, (origin_x, origin_y) = _pointer_photo(kind)
        target_height = int(HEIGHT * height_ratio)
        scale = target_height / photo.height
        resized = photo.resize(
            (max(1, int(photo.width * scale)), target_height),
            Image.Resampling.LANCZOS,
        )
        shadow = Image.new("RGBA", resized.size, (0, 0, 0, 0))
        shade = resized.getchannel("A").point(lambda value: int(value * 0.32))
        shadow.putalpha(shade)
        shadow = shadow.filter(ImageFilter.GaussianBlur(14))
        cached = (resized, shadow, origin_x, origin_y, scale)
        _SCALED_HAND[(kind, height_ratio)] = cached
    resized, shadow, origin_x, origin_y, scale = cached
    paste_x = int(tip_x - origin_x * scale)
    paste_y = int(tip_y - origin_y * scale)
    paste_x = max(16, min(paste_x, image.width - resized.width - 16))
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    layer.paste(shadow, (paste_x + 16, paste_y + 22), shadow)
    layer.paste(resized, (paste_x, paste_y), resized)
    image.paste(Image.alpha_composite(image.convert("RGBA"), layer).convert("RGB"))


def _center(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    x: int,
    width: int,
    y: int,
    fill: tuple[int, int, int],
) -> None:
    used = draw.textlength(text, font=font)
    draw.text((x + max(0, (width - used) / 2), y), text, font=font, fill=fill)


def _center_mark(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    x: int,
    width: int,
    y: int,
    fill: tuple[int, int, int],
    mark: str,
) -> None:
    """Center the form and put a gold chip on the letters that make this verb its own."""
    folded = text.casefold()
    at = folded.find(mark.casefold())
    if at < 0:
        _center(draw, text, font, x, width, y, fill)
        return
    before, mid, after = text[:at], text[at : at + len(mark)], text[at + len(mark) :]
    total = draw.textlength(text, font=font)
    cursor = x + max(0, (width - total) / 2)
    if before:
        draw.text((cursor, y), before, font=font, fill=fill)
        cursor += draw.textlength(before, font=font)
    mid_w = draw.textlength(mid, font=font)
    draw.rounded_rectangle((cursor - 4, y - 4, cursor + mid_w + 4, y + font.size + 4), radius=8, fill=(255, 214, 150))
    draw.text((cursor, y), mid, font=font, fill=(146, 42, 28))
    cursor += mid_w
    if after:
        draw.text((cursor, y), after, font=font, fill=fill)


def _row_chip(draw: ImageDraw.ImageDraw, text: str, x: int, width: int, y: int) -> None:
    """The two or three words that say why this row is on the screen."""
    size = 22
    font = _font(size, bold=True)
    while size > 16 and draw.textlength(text.upper(), font=font) > width - 28:
        size -= 2
        font = _font(size, bold=True)
    label = text.upper()
    used = draw.textlength(label, font=font)
    left = x + max(0, (width - used) / 2)
    top = y - font.size - 12
    draw.rounded_rectangle((left - 10, top - 3, left + used + 10, top + font.size + 5), radius=10, fill=(255, 214, 150))
    draw.text((left, top), label, font=font, fill=(146, 42, 28))


def _column(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    x: int,
    y: int,
    width: int,
    color: tuple[int, int, int],
    ink: tuple[int, int, int],
    focus: str,
    size: int = 42,
    bottom: int = HEIGHT - 240,
) -> None:
    cursor = y
    font = _font(size)
    bold = _font(size + 6, bold=True)
    for line in lines:
        face = bold if focus and line == focus else font
        fill = color if focus and line == focus else ink
        for wrapped in _wrap(draw, line, face, width):
            if cursor > bottom:
                return
            draw.text((x, cursor), wrapped, font=face, fill=fill)
            cursor += size + 16
        cursor += 18


def _wrap_even(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> list[str]:
    """Break a sentence into lines of similar length, not a leftover word."""
    words = text.split()
    if not words:
        return []
    if draw.textlength(text, font=font) <= width:
        return [text]
    for lines in (2, 3, 4):
        cuts = _even_cuts(draw, words, font, width, lines)
        if cuts:
            return cuts
    return _wrap(draw, text, font, width)


def _even_cuts(draw, words: list[str], font, width: int, lines: int) -> list[str] | None:
    if lines == 1:
        text = " ".join(words)
        return [text] if draw.textlength(text, font=font) <= width else None
    best: tuple[float, list[str]] | None = None
    for index in range(1, len(words)):
        head = " ".join(words[:index])
        if draw.textlength(head, font=font) > width:
            break
        tail = _even_cuts(draw, words[index:], font, width, lines - 1)
        if not tail:
            continue
        widths = [draw.textlength(head, font=font)] + [draw.textlength(row, font=font) for row in tail]
        score = max(widths) - min(widths)
        if best is None or score < best[0]:
            best = (score, [head, *tail])
    return None if best is None else best[1]


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> list[str]:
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


def _board_page(width: int = WIDTH, height: int = HEIGHT) -> Image.Image:
    """A warm sheet with a quiet frame, so the board is not a blank white page."""
    image = Image.new("RGB", (width, height), (246, 240, 228))
    shade = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ink = ImageDraw.Draw(shade)
    ink.rectangle((0, 0, width, height), fill=(168, 142, 108, 150))
    ink.rectangle((70, 70, width - 70, height - 70), fill=(0, 0, 0, 0))
    shade = shade.filter(ImageFilter.GaussianBlur(26))
    image = Image.alpha_composite(image.convert("RGBA"), shade).convert("RGB")
    draw = ImageDraw.Draw(image)
    draw.rectangle((36, 36, width - 36, height - 36), outline=(176, 152, 118), width=3)
    draw.rectangle((48, 48, width - 48, height - 48), outline=(214, 198, 174), width=1)
    return image


def use_channel(name: str) -> None:
    """Pick the logo for the pictures in this run."""
    global _ACTIVE_CHANNEL
    _ACTIVE_CHANNEL = name if name in _CHANNEL_FILES else "bella"


def _channel_mark() -> Image.Image | None:
    """The chosen channel badge. A flat corner field is removed once."""
    key = _ACTIVE_CHANNEL if _ACTIVE_CHANNEL in _CHANNEL_FILES else "bella"
    if key in _CHANNEL_MARKS:
        return _CHANNEL_MARKS[key]
    path = Path(__file__).resolve().parent / "assets" / _CHANNEL_FILES[key]
    if not path.exists():
        _CHANNEL_MARKS[key] = None
        return None
    source = Image.open(path).convert("RGBA")
    if key not in _SOLID_CHANNELS and source.getchannel("A").getextrema() == (255, 255):
        pixels = source.load()
        corner = pixels[0, 0]
        width, height = source.size
        for y in range(height):
            for x in range(width):
                red, green, blue, alpha = pixels[x, y]
                distance = abs(red - corner[0]) + abs(green - corner[1]) + abs(blue - corner[2])
                if distance < 36:
                    pixels[x, y] = (red, green, blue, 0)
    _CHANNEL_MARKS[key] = source
    return source


def _paste_channel_logo(image: Image.Image) -> tuple[int, int, int] | None:
    """A readable channel badge in the top band. The lesson card stays below it."""
    mark = _channel_mark()
    if mark is None:
        return None
    slot = 156
    x, y = 58, 62
    scale = min(slot / mark.width, slot / mark.height)
    fitted_w = max(1, int(mark.width * scale))
    fitted_h = max(1, int(mark.height * scale))
    fitted = mark.resize((fitted_w, fitted_h), Image.Resampling.LANCZOS)
    paste_x = x + (slot - fitted_w) // 2
    paste_y = y + (slot - fitted_h) // 2
    plate = image.convert("RGBA")
    shadow = Image.new("RGBA", plate.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((x + 10, y + 12, x + slot - 8, y + slot + 2), fill=(90, 64, 36, 70))
    plate = Image.alpha_composite(plate, shadow.filter(ImageFilter.GaussianBlur(7)))
    if _ACTIVE_CHANNEL in _SOLID_CHANNELS:
        plate.paste(fitted.convert("RGB"), (paste_x, paste_y))
    else:
        plate.paste(fitted, (paste_x, paste_y), fitted)
    image.paste(plate.convert("RGB"))
    return x, y, slot


def _draw_subscribe(image: Image.Image) -> tuple[int, int, int, int]:
    """A red Subscribe chip in the top-right, clear of the lesson card."""
    width, height = 228, 56
    x = image.size[0] - 52 - width
    y = 112
    plate = image.convert("RGBA")
    shadow = Image.new("RGBA", plate.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (x + 4, y + 6, x + width + 4, y + height + 8),
        radius=28,
        fill=(120, 24, 24, 70),
    )
    plate = Image.alpha_composite(plate, shadow.filter(ImageFilter.GaussianBlur(6)))
    draw = ImageDraw.Draw(plate)
    draw.rounded_rectangle((x, y, x + width, y + height), radius=28, fill=(220, 32, 32, 255))
    label = "SUBSCRIBE"
    font = _font(22, bold=True)
    text_w = draw.textlength(label, font=font)
    draw.text((x + (width - text_w) / 2, y + (height - font.size) / 2 - 1), label, font=font, fill=(255, 255, 255, 255))
    image.paste(plate.convert("RGB"))
    return x, y, width, height


def stamp_headline(image: Image.Image, text: str) -> Image.Image:
    """A large title under the logo. The lesson already drawn on the page starts below it."""
    words = " ".join(str(text).split())
    if not words:
        return image
    page = image.convert("RGB")
    # Below the logo. The word title sits just under it, so the whole title moves with the lesson.
    cut = 218
    draw = ImageDraw.Draw(page)
    lines, font = _headline_lines(draw, words, WIDTH - 140)
    block = len(lines) * (font.size + 8) + 28
    gap = block + 36
    lower_h = HEIGHT - cut
    avail = max(640, lower_h - gap)
    gap = lower_h - avail
    lower = page.crop((0, cut, WIDTH, HEIGHT)).resize((WIDTH, avail), Image.Resampling.LANCZOS)
    strip = page.crop((0, max(0, cut - 24), WIDTH, cut))
    # The badge ends on this strip. Cover it so its tip is not stretched through the headline.
    sample = strip.getpixel((min(WIDTH - 1, 300), max(0, strip.height // 2)))
    ImageDraw.Draw(strip).rectangle((52, 0, 240, strip.height), fill=sample)
    page.paste(strip.resize((WIDTH, gap), Image.Resampling.LANCZOS), (0, cut))
    page.paste(lower, (0, cut + gap))
    _paint_headline(page, lines, font, cut, gap)
    return page


def _headline_lines(draw: ImageDraw.ImageDraw, text: str, width: int) -> tuple[list[str], ImageFont.ImageFont]:
    """The biggest bold line that still fits under the header."""
    size = 92
    font = _font(size, bold=True, kind="serif")
    while size > 42:
        font = _font(size, bold=True, kind="serif")
        if draw.textlength(text, font=font) <= width:
            return [text], font
        lines = _wrap(draw, text, font, width)
        if len(lines) <= 2:
            return lines, font
        size -= 4
    font = _font(42, bold=True, kind="serif")
    return _wrap(draw, text, font, width)[:2], font


def _paint_headline(image: Image.Image, lines: list[str], font: ImageFont.ImageFont, top: int, gap: int) -> None:
    """Big serif words, a soft shadow, and a gold rule."""
    plate = image.convert("RGBA")
    shadow = Image.new("RGBA", plate.size, (0, 0, 0, 0))
    shade = ImageDraw.Draw(shadow)
    ink = ImageDraw.Draw(plate)
    block = len(lines) * (font.size + 8)
    cursor = top + max(12, (gap - block - 18) // 2)
    for line in lines:
        used = ink.textlength(line, font=font)
        x = (WIDTH - used) / 2
        shade.text((x + 4, cursor + 6), line, font=font, fill=(90, 48, 24, 90))
        cursor += font.size + 8
    plate = Image.alpha_composite(plate, shadow.filter(ImageFilter.GaussianBlur(3)))
    draw = ImageDraw.Draw(plate)
    cursor = top + max(12, (gap - block - 18) // 2)
    for line in lines:
        used = draw.textlength(line, font=font)
        x = (WIDTH - used) / 2
        draw.text((x, cursor), line, font=font, fill=(92, 28, 36, 255))
        cursor += font.size + 8
    rule_w = 168
    rule_y = cursor + 8
    rule_x = (WIDTH - rule_w) / 2
    draw.line((rule_x, rule_y, rule_x + rule_w, rule_y), fill=(186, 120, 42, 255), width=8)
    image.paste(plate.convert("RGB"))


def _draw_board_title(image: Image.Image, topic: str) -> None:
    logo = _paste_channel_logo(image)
    chip = _draw_subscribe(image)
    label = " ".join(topic.split()).upper()
    if not label:
        return
    draw = ImageDraw.Draw(image)
    left = 64
    if logo is not None:
        left = logo[0] + logo[2] + 20
    right = chip[0] - 16
    band = max(160, right - left)
    size = 28
    tracking = 6
    font = _font(size, bold=True)
    total = _tracked_width(draw, label, font, tracking)
    while total > band and size > 16:
        size -= 2
        tracking = max(2, tracking - 1)
        font = _font(size, bold=True)
        total = _tracked_width(draw, label, font, tracking)
    if logo is not None:
        y = logo[1] + (logo[2] - font.size) / 2
    else:
        y = 118
    _tracked(draw, label, font, left + max(0, (band - total) / 2), y, (122, 96, 70), tracking)
    rule_y = y + font.size + 10
    draw.line((left + 8, rule_y, left + min(band, total + 16), rule_y), fill=(186, 146, 88), width=3)


def _seat_card(image: Image.Image, card: dict) -> Image.Image:
    """A soft panel behind the two language columns."""
    bottom = card["cursors"][-1] + card["heights"][-1]
    return _soft_panel(
        image,
        (
            card["left_x"] - 40,
            card["top"] - 32,
            card["right_x"] + card["col_w"] + 40,
            bottom + 40,
        ),
    )


def _soft_panel(image: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (box[0] + 6, box[1] + 12, box[2] + 6, box[3] + 16),
        radius=32,
        fill=(120, 88, 48, 55),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    page = Image.alpha_composite(image.convert("RGBA"), shadow)
    ImageDraw.Draw(page).rounded_rectangle(box, radius=32, fill=(255, 251, 244, 255), outline=(214, 196, 168, 255), width=2)
    return page.convert("RGB")


def _draw_column_heading(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    x: int,
    width: int,
    y: int,
    color: tuple[int, int, int],
) -> None:
    tracking = 5
    total = _tracked_width(draw, text, font, tracking)
    _tracked(draw, text, font, x + (width - total) / 2, y, color, tracking)
    rule = min(132, max(72, int(total)))
    rule_y = y + font.size + 12
    draw.line((x + (width - rule) / 2, rule_y, x + (width + rule) / 2, rule_y), fill=color, width=3)


def _tracked_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, tracking: int) -> float:
    if not text:
        return 0
    return sum(draw.textlength(char, font=font) for char in text) + tracking * (len(text) - 1)


def _tracked(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    x: float,
    y: float,
    fill: tuple[int, int, int],
    tracking: int,
) -> None:
    cursor = x
    for char in text:
        draw.text((cursor, y), char, font=font, fill=fill)
        cursor += draw.textlength(char, font=font) + tracking


def _font(size: int, bold: bool = False, kind: str = "ui") -> ImageFont.ImageFont:
    if kind == "serif":
        names = ("georgiab.ttf", "georgia.ttf") if bold else ("georgia.ttf", "segoeui.ttf")
    else:
        names = ("calibrib.ttf", "segoeuib.ttf", "arialbd.ttf") if bold else ("calibri.ttf", "segoeui.ttf", "arial.ttf")
    windows = Path(r"C:\Windows\Fonts")
    for name in names:
        path = windows / name
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def _render_text(manifest: dict) -> str:
    lines = [
        manifest["topic"],
        f"{manifest['width']}x{manifest['height']} · {manifest['style']}",
        f"Frames: {len(manifest['frames'])}",
        "",
    ]
    for frame in manifest["frames"]:
        lines.append(
            f"Shot {frame['shot_id']} beat {frame['beat']} · {frame['kind']} · {frame['duration_sec']}s"
        )
        if frame["voice"]:
            lines.append(f"  Voice: {frame['voice']}")
        lines.append(f"  {Path(frame['path']).name}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
