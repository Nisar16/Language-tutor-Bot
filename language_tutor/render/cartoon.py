"""Character frames.

The same teacher and learner pictures are reused every time, so a face does
not change from one frame to the next. A clothing lesson stands in the shop.
Any other lesson keeps the saved room for that style.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from language_tutor.schema import Lesson, Shot
from language_tutor.storyboard.shot_planner import LANGUAGE_NAMES

WIDTH = 1080
HEIGHT = 1920
_ASSETS = Path(__file__).resolve().parent / "assets" / "characters"


@lru_cache(maxsize=4)
def _cast(folder: str) -> dict[str, Image.Image]:
    pictures: dict[str, Image.Image] = {}
    names = (
        ("teacher", "teacher.png"),
        ("learner", "learner.png"),
        ("teacher_talk", "teacher_talk.png"),
        ("learner_talk", "learner_talk.png"),
        ("teacher_listen", "teacher_listen.png"),
        ("learner_listen", "learner_listen.png"),
        ("room", "room.png"),
    )
    for key, filename in names:
        path = Path(folder) / filename
        if path.exists():
            pictures[key] = Image.open(path).convert("RGBA" if key != "room" else "RGB")
    return pictures


def paint_cartoon(lesson: Lesson, shot: Shot, voice: str) -> Image.Image:
    return _paint_scene(lesson, shot, voice, _ASSETS, solid_card=False)


def paint_3d(lesson: Lesson, shot: Shot, voice: str) -> Image.Image:
    return _paint_scene(lesson, shot, voice, _ASSETS / "3d", solid_card=True)


def paint_cinematic(lesson: Lesson, shot: Shot, voice: str) -> Image.Image:
    return _paint_scene(lesson, shot, voice, _ASSETS / "cinematic", solid_card=True, film=True)


_CLOTHING = ("cloth", "jacket", "boutique", "coat", "giacca", "wardrobe", "suit", "negozio")


def _scene_plate(folder: Path, lesson: Lesson) -> Image.Image:
    text = f"{lesson.setting} {lesson.topic}".lower()
    if any(word in text for word in _CLOTHING):
        shop = folder / "room_shop.png"
        if shop.exists():
            return Image.open(shop).convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    room = folder / "room.png"
    if room.exists():
        return Image.open(room).convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    return Image.new("RGB", (WIDTH, HEIGHT), (244, 228, 206))


def _paint_scene(lesson: Lesson, shot: Shot, voice: str, folder: Path, solid_card: bool, film: bool = False) -> Image.Image:
    image = _scene_plate(folder, lesson)
    title, lines = _card_copy(lesson, shot, voice)
    caption = shot.kind in {"dialogue", "qa"}
    faces, looks, spans = _paste_people(image, lesson, shot, str(folder), lift=caption)
    if caption and len(spans) >= 2:
        who = "learner" if shot.speaker == "learner" else "teacher"
        image = _two_shot(image, spans, spans.get(who))
    elif caption and shot.speaker:
        who = "learner" if shot.speaker == "learner" else "teacher"
        focus = faces.get(who)
        if focus is not None:
            image = _zoom_toward(image, focus[0], focus[1], 1.2, looks.get(who, "center"))
    if film:
        image = _film_grade(image)
    if caption:
        _draw_caption(image, title, lines)
    else:
        _draw_card(image, title, lines, solid_card)
    return image


def _pick_pose(cast: dict[str, Image.Image], role: str, speaking: bool) -> Image.Image | None:
    if speaking and f"{role}_talk" in cast:
        return cast[f"{role}_talk"]
    if f"{role}_listen" in cast:
        return cast[f"{role}_listen"]
    if f"{role}_talk" in cast:
        return cast[f"{role}_talk"]
    return cast.get(role)


def _paste_people(
    image: Image.Image, lesson: Lesson, shot: Shot, folder: str, lift: bool = False
) -> tuple[dict[str, tuple[int, int]], dict[str, str], dict[str, tuple[int, int]]]:
    cast = _cast(folder)
    roles = {character.role for character in lesson.characters}
    speakers = {line.speaker for line in lesson.lines}
    show_learner = "learner" in roles or "learner" in speakers or lesson.mode in {"dialogue", "qa"}
    # Same floor for the title shot and the lines, so nobody jumps when the caption appears.
    shared_ground = lift or lesson.mode in {"dialogue", "qa"}
    body = 1240 if show_learner else 1360
    floor = HEIGHT - 200 if shared_ground else HEIGHT - 36
    faces: dict[str, tuple[int, int]] = {}
    spans: dict[str, tuple[int, int]] = {}
    looks: dict[str, str] = {}
    learner = _pick_pose(cast, "learner", shot.speaker == "learner") if show_learner else None
    teacher = _pick_pose(cast, "teacher", shot.speaker in {"teacher", "local"})
    if learner is not None and teacher is not None:
        gap = 64
        learner_body = body
        teacher_body = body
        # The speaker stands a small step closer, so both stay in frame and the speaker is easier to see.
        if shot.speaker == "learner":
            learner_body = int(body * 1.06)
        elif shot.speaker in {"teacher", "local"}:
            teacher_body = int(body * 1.06)
        left_w = max(1, int(learner.width * learner_body / learner.height))
        right_w = max(1, int(teacher.width * teacher_body / teacher.height))
        origin = max(20, min(WIDTH - left_w - gap - right_w - 20, (WIDTH - left_w - gap - right_w) // 2 + 24))
        faces["learner"], spans["learner"] = _place(image, learner, origin, floor, learner_body, anchor="left", face_ratio=0.16)
        faces["teacher"], spans["teacher"] = _place(image, teacher, origin + left_w + gap + right_w, floor, teacher_body, anchor="right", face_ratio=0.14)
        looks["learner"] = "right"
        looks["teacher"] = "left"
        return faces, looks, spans
    if teacher is not None:
        posed = teacher.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        faces["teacher"], spans["teacher"] = _place(image, posed, WIDTH - 80, floor, body, anchor="right", face_ratio=0.13)
        looks["teacher"] = "right"
    if learner is not None:
        faces["learner"], spans["learner"] = _place(image, learner, 72, floor, body, anchor="left", face_ratio=0.18)
        looks["learner"] = "right"
    return faces, looks, spans


def _film_grade(image: Image.Image) -> Image.Image:
    mask = Image.new("L", (WIDTH, HEIGHT), 0)
    pen = ImageDraw.Draw(mask)
    pen.ellipse((-120, -80, WIDTH + 120, HEIGHT + 40), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(90))
    edge = mask.point(lambda value: int((255 - value) * 0.42))
    shade = Image.new("RGB", (WIDTH, HEIGHT), (18, 14, 10))
    image.paste(shade, mask=edge)
    return image


def _two_shot(image: Image.Image, boxes: dict[str, tuple[int, int, int, int]], speaker_box: tuple[int, int, int, int] | None) -> Image.Image:
    """Keep both people whole. Nudge the frame toward the speaker without cutting the other one out."""
    x0 = min(box[0] for box in boxes.values()) - 32
    y0 = min(box[1] for box in boxes.values()) - 40
    x1 = max(box[2] for box in boxes.values()) + 32
    y1 = max(box[3] for box in boxes.values()) + 20
    if speaker_box is not None:
        focus = (speaker_box[0] + speaker_box[2]) / 2
        center = (x0 + x1) / 2
        nudge = (focus - center) * 0.12
        x0 += nudge
        x1 += nudge
    pair_w = max(1, x1 - x0)
    pair_h = max(1, y1 - y0)
    scale = min(1.16, WIDTH / pair_w, HEIGHT / pair_h)
    if scale <= 1.02:
        return image
    enlarged = image.resize((int(WIDTH * scale), int(HEIGHT * scale)), Image.Resampling.LANCZOS)
    left = int((x0 + x1) / 2 * scale - WIDTH / 2)
    top = int((y0 + y1) / 2 * scale - HEIGHT / 2)
    left = max(0, min(left, enlarged.width - WIDTH))
    top = max(0, min(top, enlarged.height - HEIGHT))
    return enlarged.crop((left, top, left + WIDTH, top + HEIGHT))


def _zoom_toward(image: Image.Image, focus_x: int, focus_y: int, scale: float, look: str) -> Image.Image:
    if scale <= 1.02:
        return image
    enlarged = image.resize((int(WIDTH * scale), int(HEIGHT * scale)), Image.Resampling.LANCZOS)
    bias = {"right": 0.42, "left": 0.58}.get(look, 0.5)
    left = int(focus_x * scale) - int(WIDTH * bias)
    top = int(focus_y * scale) - int(HEIGHT * 0.32)
    left = max(0, min(left, enlarged.width - WIDTH))
    top = max(0, min(top, enlarged.height - HEIGHT))
    return enlarged.crop((left, top, left + WIDTH, top + HEIGHT))


def _place(
    image: Image.Image,
    person: Image.Image,
    x: int,
    floor_y: int,
    height: int,
    anchor: str,
    face_ratio: float = 0.14,
) -> tuple[tuple[int, int], tuple[int, int]]:
    scale = height / person.height
    width = max(1, int(person.width * scale))
    resized = person.resize((width, height), Image.Resampling.LANCZOS)
    paste_x = x - width if anchor == "right" else x
    paste_y = floor_y - height
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shadow)
    foot = paste_x + width // 2
    reach = int(width * 0.38)
    # The shop window is on the right, so the contact shadow sits under the shoes and leans left.
    draw.ellipse((foot - reach, floor_y - 4, foot + int(reach * 0.45), floor_y + 8), fill=(92, 61, 36, 78))
    shadow = shadow.filter(ImageFilter.GaussianBlur(4))
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    layer.paste(resized, (paste_x, paste_y), resized)
    image.paste(Image.alpha_composite(Image.alpha_composite(image.convert("RGBA"), shadow), layer).convert("RGB"))
    return (paste_x + width // 2, paste_y + int(height * face_ratio)), (paste_x, paste_y, paste_x + width, floor_y)


def _card_copy(lesson: Lesson, shot: Shot, voice: str) -> tuple[str, list[str]]:
    if shot.kind == "quiz":
        questions = [row.strip() for row in shot.on_screen_text.splitlines() if row.strip()]
        answers = [row.strip() for row in shot.answer_text.splitlines() if row.strip()]
        lines = []
        for index, question in enumerate(questions[:2]):
            lines.append(question)
            if index < len(answers):
                lines.append(answers[index])
        return "Quiz", lines
    if shot.kind == "recap":
        lines = [f"{line.target}  ·  {line.learner}" for line in lesson.lines[:8] if line.target.strip()]
        return "The words", lines
    if shot.kind == "establish":
        text = " ".join(shot.on_screen_text.split())
        if text and len(text) <= 36:
            return text, []
    rows = [row.strip() for row in shot.on_screen_text.splitlines() if row.strip()]
    if rows:
        return rows[0], rows[1:3]
    if voice.strip():
        return voice.strip(), []
    language = LANGUAGE_NAMES.get(lesson.target_language, lesson.target_language)
    return language, ["A few useful words"]


def _draw_card(image: Image.Image, title: str, lines: list[str], solid_card: bool = False) -> None:
    draw = ImageDraw.Draw(image)
    title_size = 58 if len(title) <= 18 else 42 if len(title) <= 42 else 34
    body_size = 32 if len(lines) <= 3 else 26
    title_font = _font(title_size, bold=True)
    body_font = _font(body_size)
    card_width = 560
    title_lines = _wrap(draw, title, title_font, card_width - 72) or [title]
    wrapped: list[str] = []
    for line in lines:
        wrapped.extend(_wrap(draw, line, body_font, card_width - 72) or [line])
    block = len(title_lines) * (title_size + 10) + 18 + len(wrapped) * (body_size + 12)
    width = card_width
    height = min(820, max(200, block + 96))
    x, y = 56, 120
    plate = Image.new("RGBA", image.size, (0, 0, 0, 0))
    pen = ImageDraw.Draw(plate)
    if solid_card:
        shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
        shade = ImageDraw.Draw(shadow)
        shade.rounded_rectangle((x + 16, y + 22, x + width + 16, y + height + 22), radius=32, fill=(40, 28, 16, 70))
        shadow = shadow.filter(ImageFilter.GaussianBlur(10))
        plate = Image.alpha_composite(plate, shadow)
        pen = ImageDraw.Draw(plate)
        pen.rounded_rectangle((x, y, x + width, y + height), radius=30, fill=(255, 252, 247, 242))
        pen.rounded_rectangle((x, y, x + width, y + 18), radius=12, fill=(255, 255, 255, 90))
    else:
        pen.rounded_rectangle((x, y, x + width, y + height), radius=28, fill=(255, 250, 242, 235), outline=(90, 70, 50, 180), width=3)
    image.paste(Image.alpha_composite(image.convert("RGBA"), plate).convert("RGB"))
    draw = ImageDraw.Draw(image)
    cursor = y + 32
    for line in title_lines:
        _center(draw, line, title_font, x + 28, width - 56, cursor, (32, 28, 26))
        cursor += title_size + 8
    cursor += 14
    for line in wrapped:
        _center(draw, line, body_font, x + 28, width - 56, cursor, (90, 78, 68))
        cursor += body_size + 16


def _draw_caption(image: Image.Image, title: str, lines: list[str]) -> None:
    draw = ImageDraw.Draw(image)
    title_size = 46 if len(title) <= 42 else 38
    body_size = 32
    title_font = _font(title_size, bold=True)
    body_font = _font(body_size)
    width = WIDTH - 96
    title_lines = _wrap(draw, title, title_font, width - 64) or [title]
    wrapped: list[str] = []
    for line in lines:
        wrapped.extend(_wrap(draw, line, body_font, width - 64) or [line])
    block = len(title_lines) * (title_size + 8) + len(wrapped) * (body_size + 8)
    height = block + 56
    x = 48
    y = HEIGHT - height - 42
    plate = Image.new("RGBA", image.size, (0, 0, 0, 0))
    pen = ImageDraw.Draw(plate)
    pen.rounded_rectangle((x, y, x + width, y + height), radius=22, fill=(16, 16, 18, 188))
    image.paste(Image.alpha_composite(image.convert("RGBA"), plate).convert("RGB"))
    draw = ImageDraw.Draw(image)
    cursor = y + 24
    for line in title_lines:
        _center(draw, line, title_font, x + 32, width - 64, cursor, (255, 255, 255))
        cursor += title_size + 8
    cursor += 4
    for line in wrapped:
        _center(draw, line, body_font, x + 32, width - 64, cursor, (214, 214, 214))
        cursor += body_size + 8


def _center(draw, text, font, x, width, y, fill) -> None:
    used = draw.textlength(text, font=font)
    draw.text((x + max(0, (width - used) / 2), y), text, font=font, fill=fill)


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


def cast_notes() -> dict:
    path = _ASSETS / "cast.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
