"""One quiz question, then its answer.

The ask card never marks the right choice. A small object moves with the
question: sound bars while listening, a clock for grammar, a pin for a real
scene. The words stay still. The reason is written, not spoken.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

from language_tutor.dialogue.quiz_cards import QuizView, commentary_translation, listening_translation, quiz_kind, read_card
from language_tutor.progress import report
from language_tutor.render.compare_board import _stand_guest
from language_tutor.render.frames import HEIGHT, WIDTH, _center, _draw_board_title, _font, _soft_panel, _wrap
from language_tutor.render.guests import guests_for_lines
from language_tutor.render.places import place_photo, words_stage
from language_tutor.render.stage import _fit_contain, _fit_cover
from language_tutor.schema import Lesson

INK = (52, 42, 36)
MUTED = (120, 108, 96)
RIGHT = (28, 110, 62)
RIGHT_PAPER = (226, 244, 232)
GOLD = (255, 214, 150)
GOLD_INK = (146, 42, 28)
PAPER = (255, 252, 248)
DIM = (168, 160, 150)
PULSE = (0.86, 1.0, 1.16, 1.08, 1.0)
_BARS = ((12, 28, 16), (26, 14, 30), (18, 32, 12), (30, 18, 24), (14, 22, 32))
_TONES = {
    "vocabulary": ((255, 214, 150), (146, 42, 28), "spark"),
    "completion": ((255, 226, 176), (140, 72, 16), "slot"),
    "grammar": ((214, 228, 244), (28, 72, 132), "clock"),
    "natural": ((255, 214, 196), (148, 52, 36), "quote"),
    "situation": ((214, 232, 210), (28, 96, 58), "pin"),
    "listening": ((255, 214, 150), (146, 42, 28), "bars"),
}


def quiz_frames(lesson: Lesson, folder: Path, header: str = "", gender: str = "female", wide: bool = False) -> list[dict]:
    """Ask every question, then reveal that question's answer."""
    folder.mkdir(parents=True, exist_ok=True)
    kind = quiz_kind(lesson.setting)
    stage, place = words_stage(folder)
    frames: list[dict] = []
    beat = 0
    title = " ".join(lesson.grammar_focus.split()) or kind
    voice_gender = "male" if str(gender).strip().lower() == "male" else "female"
    guests = guests_for_lines(f"{lesson.topic}|quiz", len(lesson.lines)) if kind in {"vocabulary", "completion", "natural", "grammar", "situation", "listening"} else []
    for index, line in enumerate(lesson.lines, start=1):
        report(f"Drawing question {index} of {len(lesson.lines)}.")
        card = read_card(line, kind, lesson.learner_language, lesson.target_language)
        tone = _tone(card)
        guest = guests[index - 1] if guests else ""
        if kind == "listening":
            for _play in range(2):
                heard = _paint(stage, header, title, index, len(lesson.lines), card, False, tone, 1.0, _play, guest, known=lesson.learner_language, subject=lesson.topic, wide=wide, place=place)
                _store(
                    frames, folder, heard, beat,
                    card.piece, lesson.target_language, place, "ask", "bars", voice_gender, guest,
                    hold_after=0.0,
                )
                beat += 1
        else:
            for step, scale in enumerate(PULSE):
                ask = _paint(stage, header, title, index, len(lesson.lines), card, False, tone, scale, step, guest, known=lesson.learner_language, subject=lesson.topic, wide=wide, place=place)
                beat = _store(
                    frames, folder, ask, beat,
                    card.ask_voice if step == 0 else "",
                    card.ask_language, place, "ask", tone[2], voice_gender, guest,
                    hold_after=0.0 if kind in {"vocabulary", "completion", "natural", "grammar"} else None,
                )
            beat += 1
        if kind in {"vocabulary", "completion", "natural", "grammar", "situation", "listening"}:
            ticks, span, speed = 8, 0.25, 7.0
            for step in range(ticks):
                second = 2 if step < 4 else 1
                left = 1 - step / ticks
                held = _paint(
                    stage, header, title, index, len(lesson.lines), card, False, tone, 1.0, step, guest, second, left, speed,
                    known=lesson.learner_language, subject=lesson.topic, wide=wide, place=place,
                )
                _store(
                    frames, folder, held, beat,
                    "", card.ask_language, place, "", tone[2], voice_gender, guest,
                    duration=span, gesture=False, timer=True,
                )
            beat += 1
        if kind == "vocabulary":
            answer_voice = next((text for letter, text in card.options if letter == card.letter), "")
            answer_language = lesson.learner_language
        else:
            answer_voice = card.answer_voice
            answer_language = lesson.target_language
        for step, scale in enumerate(PULSE):
            answer = _paint(stage, header, title, index, len(lesson.lines), card, True, tone, scale, step, guest, known=lesson.learner_language, subject=lesson.topic, wide=wide, place=place)
            beat = _store(
                frames, folder, answer, beat,
                answer_voice if step == 0 else "",
                answer_language, place, "answer", tone[2], voice_gender, guest,
            )
        beat += 1
    return frames


def _tone(card: QuizView) -> tuple[tuple[int, int, int], tuple[int, int, int], str]:
    """The mood of this question. A sentence in context borrows the quote mark."""
    chip, ink, mark = _TONES.get(card.kind, _TONES["vocabulary"])
    if card.kind == "vocabulary" and card.question_type == "meaning_in_context":
        return chip, ink, "quote"
    return chip, ink, mark


def _store(frames, folder, image, beat, voice, language, place, delivery, mark, gender, guest: str = "", duration: float = 3.2, gesture: bool = True, timer: bool = False, hold_after: float | None = None) -> int:
    path = folder / f"quiz-beat-{beat:02d}-{len(frames):02d}.png"
    image.save(path)
    frames.append(
        {
            "shot_id": 1,
            "beat": beat,
            "kind": "quiz",
            "at_sec": 0.3,
            "duration_sec": duration,
            "voice": voice,
            "language": language,
            "path": str(path),
            "gesture": gesture,
            "timer": timer,
            "speaker_gender": gender,
            "place": place,
            "guest": guest,
            "delivery": delivery if voice else "",
            "teaches": "",
            "revealed": delivery == "answer",
            "mark": mark,
        }
    )
    if hold_after is not None:
        frames[-1]["hold_after"] = hold_after
    return beat


def _paint(page, header: str, title: str, index: int, total: int, card: QuizView, revealed: bool, tone, scale: float, step: int, guest: str = "", timer: int = 0, timer_left: float = 1.0, timer_speed: float = 2.0, known: str = "en", subject: str = "", wide: bool = False, place: str = "") -> Image.Image:
    hosted = bool(guest) or card.kind in {"completion", "natural", "grammar", "situation", "listening"}
    image = Image.new("RGB", (WIDTH, HEIGHT), (255, 248, 236)) if wide else (page.copy() if hosted else _paper(page))
    if not wide:
        _draw_board_title(image, header.strip() or "Lesson")
    draw = ImageDraw.Draw(image)
    chip, ink, mark = tone
    right = 80
    topic = _topic_mark(subject)
    origin = 12 if wide else (_stack_top(card, True, bool(topic)) if hosted else 248)
    heading = _quiz_heading(draw, topic, f"{index}/{total}  {title}", origin, chip, ink)
    icon_y = heading + 44
    if not timer:
        _object(draw, mark, WIDTH // 2, icon_y, scale, step, ink, revealed)
    focus = card.kind == "vocabulary" and card.question_type == "meaning_in_context" and bool(card.context)
    gap = card.kind == "completion"
    natural = card.kind == "natural"
    grammar = card.kind == "grammar"
    situation = card.kind == "situation"
    listening = card.kind == "listening"
    if focus or gap or natural or grammar or situation or listening:
        cursor = icon_y + 48
    else:
        cursor = _question(draw, card.question, icon_y + 56, left=56, right=right, plate=hosted)
    if listening:
        cursor = _listening_hook(draw, cursor, tone[1], known)
        cursor = _listening_question(draw, card.question, cursor + 12, right, tone[1])
        if revealed and card.piece:
            cursor = _listening_heard(draw, card.piece, cursor + 16, right)
            english = _listening_english(card)
            if english:
                cursor = _english_line(draw, english, cursor + 10)
    elif natural:
        cursor = _natural_card(draw, card, cursor, right, tone[1])
    elif grammar and "___" in card.piece:
        correct = next((text for letter, text in card.options if letter == card.letter), "")
        cursor = _gap_sentence(draw, card.piece, correct, card.context or card.question, revealed, cursor, right, tone[1])
    elif grammar:
        cursor = _natural_card(draw, card, cursor, right, tone[1])
    elif situation:
        cursor = _natural_card(draw, card, cursor, right, tone[1])
    else:
        cursor = _prompt(draw, image, card, revealed, cursor + (8 if focus or gap else 28), tone, scale, right=right, plate=hosted)
    if (gap or grammar) and card.example_learner:
        cursor = _english_line(ImageDraw.Draw(image), card.example_learner, cursor + 16)
    cursor = _options(image, card, revealed, cursor + (40 if focus or gap or natural or grammar or situation or listening else 28), right=right, calm=focus or gap or natural or grammar or situation or listening, columns=2 if wide else 1)
    bottom = cursor
    if revealed and card.kind in {"natural", "situation"}:
        english = card.example_learner
        if card.kind == "situation" and not english and card.reason and not commentary_translation(card.reason):
            english = card.reason
        if english:
            bottom = _english_line(ImageDraw.Draw(image), english, cursor + 16, limit=2)
    elif revealed and card.kind == "grammar" and (card.spoken or card.reason or card.example_learner):
        correct = next((text for letter, text in card.options if letter == card.letter), "")
        already = card.kind == "grammar" and ("___" in card.piece or _same_line(card.spoken, correct))
        bottom = _natural_answer(ImageDraw.Draw(image), card, cursor + 16, lead=not already)
    elif revealed and card.reason and card.kind != "listening":
        bottom = _reason(ImageDraw.Draw(image), card.reason, cursor + 24)
        if card.kind == "vocabulary" and card.example_learner:
            same = _same_line(card.example_target, card.context)
            if same:
                bottom = _english_line(ImageDraw.Draw(image), card.example_learner, bottom + 16)
            elif card.example_target:
                bottom = _vocab_example(ImageDraw.Draw(image), card.example_target, card.example_learner, bottom + 16)
        elif card.extensions and not (card.kind == "completion" and card.example_learner):
            _extensions(ImageDraw.Draw(image), card.extensions, bottom + 16)
            bottom += 110
    if wide:
        return _present_wide(image, place, header, "" if timer else guest, timer, timer_left, ink, timer_speed)
    if guest and not timer:
        bob = 0 if revealed else int((scale - 1.0) * 12)
        room = HEIGHT - bottom - 24
        image = _stand_guest(image, guest, bottom + 28 - bob, "right", max(220, min(340, room)))
    if timer:
        draw = ImageDraw.Draw(image)
        _clock(draw, WIDTH // 2, HEIGHT - 210, timer, timer_left, ink, timer_speed)
    return image


def _present_wide(content: Image.Image, place: str, header: str, guest: str, timer: int, timer_left: float, ink, speed: float) -> Image.Image:
    """A wide quiz: the question on a card, the place beside it, the host in the picture."""
    stage = Image.new("RGB", (1920, 1080), (232, 220, 204))
    draw = ImageDraw.Draw(stage)
    draw.rectangle((0, 0, 1920, 236), fill=(255, 248, 236))
    _draw_board_title(stage, header.strip() or "Lesson")
    card_box = (36, 252, 1148, 1052)
    photo_box = (1180, 252, 1884, 1052)
    draw.rounded_rectangle(card_box, radius=28, fill=(255, 248, 236), outline=(214, 196, 168), width=2)
    if place:
        _fit_cover(stage, place_photo(place), photo_box)
    crop = _tight(content)
    _fit_contain(stage, crop, (56, 272, 1128, 1032))
    if timer:
        draw = ImageDraw.Draw(stage)
        _clock(draw, 1520, 860, timer, timer_left, ink, speed)
    elif guest:
        stage = _host(stage, guest, photo_box)
    return stage


def _tight(content: Image.Image) -> Image.Image:
    """The cards only, without the empty paper under them."""
    paper = (255, 248, 236)
    width, height = content.size
    min_x, min_y, max_x, max_y = width, height, 0, 0
    step = 4
    for y in range(0, height, step):
        for x in range(0, width, step):
            pixel = content.getpixel((x, y))
            if abs(pixel[0] - paper[0]) + abs(pixel[1] - paper[1]) + abs(pixel[2] - paper[2]) > 18:
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x)
                max_y = max(max_y, y)
    if max_x <= min_x or max_y <= min_y:
        return content.crop((0, 0, width, min(height, 900)))
    pad = 18
    box = (
        max(0, min_x - pad),
        max(0, min_y - pad),
        min(width, max_x + pad + step),
        min(height, max_y + pad + step),
    )
    return content.crop(box)


def _host(image: Image.Image, kind: str, box: tuple[int, int, int, int]) -> Image.Image:
    """The host stands in the picture, clear of the question card."""
    from language_tutor.render.guests import shown_guest

    path = Path(__file__).resolve().parent / "assets" / "guests" / f"{shown_guest(kind)}_rest.png"
    if not path.exists():
        return image
    with Image.open(path) as opened:
        sprite = opened.convert("RGBA")
    bounds = sprite.getbbox()
    if bounds:
        sprite = sprite.crop(bounds)
    left, top, right, bottom = box
    height = min(470, bottom - top - 90)
    width = max(1, int(sprite.width * height / sprite.height))
    if width > (right - left) * 0.58:
        width = int((right - left) * 0.58)
        height = max(1, int(sprite.height * width / sprite.width))
    fitted = sprite.resize((width, height), Image.Resampling.LANCZOS)
    x = right - width - 28
    y = bottom - height - 36
    if y < top:
        y = top
    plate = image.convert("RGBA")
    plate.paste(fitted, (x, y), fitted)
    return plate.convert("RGB")


def _stack_top(card: QuizView, revealed: bool, topic: bool = False) -> int:
    """Keep the question in the middle, with the photograph above and below it."""
    height = 150 + 70 + 90
    if topic:
        height += 56
    if card.kind == "completion":
        height += 200
    if card.kind == "natural":
        height += 220
        if revealed and card.example_learner:
            height += 90
    if card.kind == "situation":
        height += 280
        if revealed and (card.example_learner or card.reason):
            height += 90
    if card.kind == "listening":
        height += 260
        if revealed:
            height += 260
    if card.kind == "grammar":
        height += 220
        if card.example_learner:
            height += 80
        if revealed:
            correct = next((text for letter, text in card.options if letter == card.letter), "")
            already = "___" in card.piece or _same_line(card.spoken, correct)
            height += 160 if already else 280
    if card.context:
        height += 36
    height += max(1, len(card.options)) * 86
    if revealed and card.reason and card.kind not in {"natural", "situation"}:
        height += 96
        if card.kind == "completion" and card.example_learner:
            height += 150
        elif card.example_target:
            height += 176
        elif card.extensions:
            height += 96
    room_top = 280
    room_bottom = HEIGHT - 460
    return room_top + max(0, (room_bottom - room_top - height) // 2)


def _paper(page: Image.Image) -> Image.Image:
    """The photograph stays at the top. The question sits on paper so it can be read."""
    image = page.convert("RGBA")
    veil = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(veil).rectangle((0, 220, WIDTH, image.size[1]), fill=(255, 248, 236, 242))
    return Image.alpha_composite(image, veil).convert("RGB")


def _topic_mark(topic: str) -> str:
    """A short label for the subject of this quiz, such as GYM."""
    words = " ".join(str(topic).replace("[", " ").replace("]", " ").replace("|", " ").split())
    if not words:
        return ""
    if len(words.split()) <= 4 and len(words) <= 32:
        return words.upper()
    return words


def _quiz_heading(draw, topic: str, progress: str, y: int, fill, ink) -> int:
    """The subject, then which question this is."""
    topic_font = _font(34, bold=True)
    progress_font = _font(24, bold=True)
    topic_rows = _wrap(draw, topic, topic_font, WIDTH - 240)[:2] if topic else []
    topic_width = max((int(draw.textlength(row, font=topic_font)) for row in topic_rows), default=0)
    progress_width = int(draw.textlength(progress, font=progress_font))
    width = min(WIDTH - 140, max(topic_width, progress_width) + 64)
    left = (WIDTH - width) // 2
    height = 18 + progress_font.size
    if topic_rows:
        height += len(topic_rows) * (topic_font.size + 4) + 6
    draw.rounded_rectangle((left, y, left + width, y + height), radius=26, fill=fill)
    cursor = y + 10
    for row in topic_rows:
        _center(draw, row, topic_font, left, width, cursor, ink)
        cursor += topic_font.size + 4
    if topic_rows:
        cursor += 2
    _center(draw, progress, progress_font, left, width, cursor, ink)
    return y + height


def _question(draw, text: str, y: int, left: int = 80, right: int = 80, plate: bool = False) -> int:
    font = _font(40, bold=True)
    width = WIDTH - left - right
    rows = _wrap(draw, text, font, width)[:3] or [""]
    ink = INK
    if plate:
        height = len(rows) * (font.size + 8) + 24
        draw.rounded_rectangle((left - 12, y - 12, WIDTH - right + 12, y + height), radius=22, fill=PAPER)
    cursor = y
    for row in rows:
        _center(draw, row, font, left, width, cursor, ink)
        cursor += font.size + 8
    return cursor


def _prompt(draw, image, card: QuizView, revealed: bool, y: int, tone, scale: float, right: int = 80, plate: bool = False) -> int:
    if card.kind == "listening" and not revealed:
        return y
    if card.kind == "listening" and revealed:
        font = _font(36, bold=True)
        rows = _wrap(draw, card.piece, font, WIDTH - 180)[:2] or [""]
        cursor = y
        for row in rows:
            _center(draw, row, font, 90, WIDTH - 180, cursor, RIGHT)
            cursor += font.size + 6
        return cursor
    if card.kind == "vocabulary" and card.question_type == "meaning_in_context" and card.context:
        return _focus_sentence(draw, card.context, card.piece, card.question, y, right, tone[1])
    if card.kind == "vocabulary":
        font = _font(58, bold=True)
        word_w = WIDTH - 56 - right
        if plate:
            draw.rounded_rectangle(
                (44, y - 10, WIDTH - right + 12, y + font.size + 22),
                radius=22,
                fill=(255, 246, 220),
                outline=(214, 176, 120),
                width=3,
            )
        _center(draw, card.piece, font, 56, word_w, y, tone[1])
        return y + font.size + 18
    if card.kind == "completion":
        correct = next((text for letter, text in card.options if letter == card.letter), "")
        return _gap_sentence(draw, card.piece, correct, card.context or card.question, revealed, y, right, tone[1])
    if card.kind == "grammar":
        shown = card.spoken if revealed else card.piece.replace("___", "______")
        font = _font(38, bold=True)
        rows = _wrap(draw, shown, font, WIDTH - 200)[:3] or [""]
        height = 28 + len(rows) * (font.size + 8)
        outline = tone[1] if not revealed else RIGHT
        width = 3 if scale > 1.05 and not revealed else 2
        draw.rounded_rectangle((64, y, WIDTH - 64, y + height), radius=22, fill=PAPER, outline=outline, width=width)
        cursor = y + 14
        for row in rows:
            _center(draw, row, font, 80, WIDTH - 160, cursor, RIGHT if revealed else INK)
            cursor += font.size + 8
        return y + height
    return y


_LISTENING_HOOK = {
    "en": "Test your listening",
    "fr": "Teste ton écoute",
    "es": "Prueba tu oído",
    "de": "Teste dein Hören",
    "it": "Prova l'ascolto",
}


def _listening_hook(draw, y: int, ink, language: str) -> int:
    """One line that tells the viewer this is a listening test."""
    label = _LISTENING_HOOK.get(language, _LISTENING_HOOK["en"])
    font = _font(34, bold=True)
    width = min(WIDTH - 160, int(draw.textlength(label, font=font)) + 72)
    left = (WIDTH - width) // 2
    height = 68
    draw.rounded_rectangle((left, y, left + width, y + height), radius=24, fill=(255, 214, 150), outline=ink, width=5)
    _center(draw, label, font, left, width, y + 14, ink)
    return y + height


def _listening_question(draw, text: str, y: int, right: int, marked) -> int:
    """The question, large enough to read after the sentence has been heard."""
    left = 56
    width = WIDTH - left - right
    font = _font(42, bold=True)
    rows = _wrap(draw, text, font, width - 72)[:3] or [""]
    height = 32 + len(rows) * (font.size + 12)
    draw.rounded_rectangle((left, y, WIDTH - right + 12, y + height), radius=26, fill=(255, 246, 220), outline=marked, width=5)
    cursor = y + 16
    for row in rows:
        _center(draw, row, font, left, width, cursor, INK)
        cursor += font.size + 12
    return y + height


def _listening_english(card: QuizView) -> str:
    """The whole learner-language sentence under the line that was heard."""
    spoken = card.piece.strip()
    correct = next((text for letter, text in card.options if letter == card.letter), "")
    reason = card.reason.strip()
    if listening_translation(reason, spoken, correct):
        return reason
    if listening_translation(correct, spoken):
        return correct
    return ""


def _listening_heard(draw, text: str, y: int, right: int) -> int:
    """The sentence, shown only with the answer."""
    left = 56
    width = WIDTH - left - right
    font = _font(44, bold=True)
    rows = _wrap(draw, text, font, width - 72)[:3] or [""]
    height = 28 + len(rows) * (font.size + 10)
    draw.rounded_rectangle((left, y, WIDTH - right + 12, y + height), radius=24, fill=RIGHT_PAPER, outline=RIGHT, width=5)
    cursor = y + 14
    for row in rows:
        _center(draw, row, font, left, width, cursor, RIGHT)
        cursor += font.size + 10
    return y + height


def _situation_card(draw, card: QuizView, y: int, right: int, marked) -> int:
    """The scene is the large line the voice says. The question under it stays written."""
    left = 56
    width = WIDTH - left - right
    scene_font = _font(46, bold=True)
    ask_font = _font(32, bold=True)
    scene_rows = _wrap(draw, card.context, scene_font, width - 80)[:3] if card.context else []
    ask_rows = _wrap(draw, card.question, ask_font, width - 80)[:2] or [""]
    scene_h = len(scene_rows) * (scene_font.size + 12)
    ask_h = len(ask_rows) * (ask_font.size + 10)
    height = 32 + scene_h + (18 if scene_rows else 0) + ask_h + 12
    draw.rounded_rectangle((left, y, WIDTH - right + 12, y + height), radius=26, fill=(255, 246, 220), outline=marked, width=5)
    line_y = y + 18
    for row in scene_rows:
        _center(draw, row, scene_font, left, width, line_y, INK)
        line_y += scene_font.size + 12
    if scene_rows:
        line_y += 6
        draw.line((left + 56, line_y, WIDTH - right - 44, line_y), fill=(214, 176, 120), width=3)
        line_y += 14
    for row in ask_rows:
        _center(draw, row, ask_font, left, width, line_y, (72, 52, 36))
        line_y += ask_font.size + 10
    return y + height


def _natural_card(draw, card: QuizView, y: int, right: int, marked) -> int:
    """The situation and the question. The answer stays in the choices."""
    if card.kind == "situation":
        return _situation_card(draw, card, y, right, marked)
    left = 56
    width = WIDTH - left - right
    caption = _font(26, bold=True)
    font = _font(36, bold=True)
    notes = _wrap(draw, card.context, caption, width - 72)[:2] if card.context else []
    rows = _wrap(draw, card.question, font, width - 72)[:3] or [""]
    note_h = len(notes) * (caption.size + 6)
    height = 28 + note_h + (10 if notes else 0) + len(rows) * (font.size + 12)
    draw.rounded_rectangle(
        (left, y, WIDTH - right + 12, y + height),
        radius=24,
        fill=(255, 246, 220),
        outline=marked,
        width=4,
    )
    line_y = y + 16
    for note in notes:
        _center(draw, note, caption, left, width, line_y, MUTED)
        line_y += caption.size + 6
    if notes:
        line_y += 8
    for row in rows:
        _center(draw, row, font, left, width, line_y, INK)
        line_y += font.size + 12
    return y + height


def _natural_answer(draw, card: QuizView, y: int, lead: bool = True) -> int:
    """The line people say, its translation, the usage note, and one more example."""
    left = 56
    width = WIDTH - left - 80
    bottom = y
    if lead and card.spoken:
        font = _font(36, bold=True)
        rows = _wrap(draw, card.spoken, font, width - 48)[:2] or [""]
        height = 24 + len(rows) * (font.size + 8)
        draw.rounded_rectangle((left, y, left + width, y + height), radius=18, fill=RIGHT_PAPER, outline=RIGHT, width=4)
        cursor = y + 12
        for row in rows:
            _center(draw, row, font, left, width, cursor, RIGHT)
            cursor += font.size + 8
        bottom = y + height
    english = card.example_learner
    if card.kind == "situation" and not english and card.reason and not commentary_translation(card.reason):
        english = card.reason
    if english and card.kind != "grammar":
        bottom = _english_line(draw, english, bottom + 12)
    if card.reason and not (card.kind == "situation" and card.reason == english):
        bottom = _reason(draw, card.reason, bottom + 12)
    if card.usage_note:
        font = _font(26, bold=True)
        rows = _wrap(draw, card.usage_note, font, width - 48)[:2] or [""]
        note_h = 16 + len(rows) * (font.size + 8)
        top = bottom + 10
        draw.rounded_rectangle((left, top, left + width, top + note_h), radius=14, fill=(255, 252, 248))
        cursor = top + 8
        for row in rows:
            _center(draw, row, font, left, width, cursor, MUTED)
            cursor += font.size + 8
        bottom = top + note_h
    if card.extra_target and card.kind != "grammar":
        bottom = _vocab_example(draw, card.extra_target, card.extra_learner, bottom + 12)
    return bottom


def _gap_sentence(draw, sentence: str, correct: str, question: str, revealed: bool, y: int, right: int, marked) -> int:
    """The unfinished sentence is the question. The right word fills the blank."""
    left = 56
    width = WIDTH - left - right
    caption = _font(26, bold=True)
    font = _font(40, bold=True)
    notes = _wrap(draw, question, caption, width - 72)[:2] or [""]
    filler = correct.strip() or "____"
    rows = _wrap(draw, sentence.replace("___", filler, 1), font, width - 72)[:3] or [""]
    line_h = font.size + 22
    note_h = len(notes) * (caption.size + 6)
    height = 28 + note_h + 12 + len(rows) * line_h
    draw.rounded_rectangle(
        (left, y, WIDTH - right + 12, y + height),
        radius=24,
        fill=(255, 246, 220),
        outline=RIGHT if revealed else marked,
        width=4,
    )
    line_y = y + 16
    for note in notes:
        _center(draw, note, caption, left, width, line_y, MUTED)
        line_y += caption.size + 6
    line_y += 10
    for row in rows:
        _paint_gap(draw, row, filler, revealed, font, left, width, line_y, marked)
        line_y += line_h
    return y + height


def _paint_gap(draw, line: str, filler: str, revealed: bool, font, left: int, width: int, y: int, marked) -> None:
    """One row, with the missing piece drawn as a blank or as the filled word."""
    found = line.find(filler) if filler else -1
    if found < 0:
        _center(draw, line, font, left, width, y, INK)
        return
    before, after = line[:found], line[found + len(filler):]
    word = filler if revealed else ""
    text_w = draw.textlength(word, font=font) if word else 0
    pill_w = max(96, int(text_w) + 36)
    before_w = draw.textlength(before, font=font) if before else 0
    after_w = draw.textlength(after, font=font) if after else 0
    x = left + max(0, (width - before_w - pill_w - after_w) / 2)
    if before:
        draw.text((x, y), before, font=font, fill=INK)
    x += before_w
    top = y - 4
    bottom = y + font.size + 10
    draw.rounded_rectangle(
        (x, top, x + pill_w, bottom),
        radius=12,
        fill=RIGHT_PAPER if revealed else (255, 252, 248),
        outline=RIGHT if revealed else marked,
        width=3,
    )
    if word:
        _center(draw, word, font, int(x), pill_w, y, RIGHT)
    else:
        mid = (top + bottom) / 2 + 6
        draw.line((x + 18, mid, x + pill_w - 18, mid), fill=marked, width=4)
    if after:
        draw.text((x + pill_w, y), after, font=font, fill=INK)


def _focus_sentence(draw, sentence: str, word: str, question: str, y: int, right: int, marked) -> int:
    """The sentence is the thing to read. The question stays quiet above it."""
    left = 56
    width = WIDTH - left - right
    caption = _font(26, bold=True)
    font = _font(42, bold=True)
    notes = _wrap(draw, question, caption, width - 72)[:2] or [""]
    rows = _wrap(draw, sentence, font, width - 72)[:3] or [""]
    line_h = font.size + 18
    note_h = len(notes) * (caption.size + 6)
    height = 28 + note_h + 10 + len(rows) * line_h
    draw.rounded_rectangle(
        (left, y, WIDTH - right + 12, y + height),
        radius=24,
        fill=(255, 246, 220),
        outline=marked,
        width=4,
    )
    line_y = y + 16
    for note in notes:
        _center(draw, note, caption, left, width, line_y, MUTED)
        line_y += caption.size + 6
    line_y += 8
    for row in rows:
        _paint_marked(draw, row, word, font, left, width, line_y, INK, marked)
        line_y += line_h
    return y + height


def _paint_marked(draw, line: str, word: str, font, left: int, width: int, y: int, plain, marked) -> None:
    """Center one row and mark the word the viewer has to understand."""
    key = " ".join(word.casefold().split())
    found = line.casefold().find(key) if key else -1
    if found < 0:
        parts = [(line, False)]
    else:
        parts = [
            (line[:found], False),
            (line[found:found + len(key)], True),
            (line[found + len(key):], False),
        ]
    widths = [draw.textlength(text, font=font) if text else 0 for text, _hot in parts]
    x = left + max(0, (width - sum(widths)) / 2)
    for (text, hot), text_width in zip(parts, widths):
        if not text:
            continue
        draw.text((x, y), text, font=font, fill=marked if hot else plain)
        if hot:
            box = draw.textbbox((x, y), text, font=font)
            draw.line((box[0], box[3] + 4, box[2], box[3] + 4), fill=marked, width=4)
        x += text_width


def _options(image, card: QuizView, revealed: bool, y: int, right: int = 72, calm: bool = False, columns: int = 1) -> int:
    if columns > 1 and len(card.options) > 1:
        return _option_grid(image, card, revealed, y, right)
    return _option_list(image, card, revealed, y, right, calm)


def _option_grid(image, card: QuizView, revealed: bool, y: int, right: int) -> int:
    """Two choices on a row, so a wide card can show the question and the answer together."""
    draw = ImageDraw.Draw(image)
    font = _font(30, bold=True)
    left = 56
    gap = 16
    width = WIDTH - left - right
    cell = (width - gap) // 2
    cursor = y
    options = list(card.options)
    for start in range(0, len(options), 2):
        pair = options[start : start + 2]
        heights = []
        wrapped = []
        for _letter, text in pair:
            rows = _wrap(draw, text, font, cell - 110)[:2] or [""]
            wrapped.append(rows)
            heights.append(28 + len(rows) * (font.size + 6))
        height = max(heights)
        for offset, ((letter, _text), rows) in enumerate(zip(pair, wrapped)):
            edge = left + offset * (cell + gap)
            chosen = revealed and letter == card.letter
            dim = revealed and not chosen
            box = (edge, cursor, edge + cell, cursor + height)
            if chosen:
                draw.rounded_rectangle(box, radius=22, fill=RIGHT_PAPER, outline=RIGHT, width=4)
            elif dim:
                draw.rounded_rectangle(box, radius=22, fill=(236, 232, 226), outline=(196, 186, 172), width=2)
            else:
                draw.rounded_rectangle(box, radius=22, fill=PAPER, outline=(214, 196, 170), width=2)
            ink = RIGHT if chosen else ((92, 84, 76) if dim else INK)
            draw.rounded_rectangle((edge + 16, cursor + 16, edge + 64, cursor + 64), radius=14, fill=RIGHT if chosen else GOLD)
            if chosen:
                _check(draw, edge + 40, cursor + 40)
            else:
                mark_font = _font(26, bold=True)
                _center(draw, letter, mark_font, edge + 16, 48, cursor + 18, GOLD_INK)
            text_y = cursor + 16
            for row in rows:
                draw.text((edge + 84, text_y), row, font=font, fill=ink)
                text_y += font.size + 6
        cursor += height + 14
    return cursor


def _option_list(image, card: QuizView, revealed: bool, y: int, right: int = 72, calm: bool = False) -> int:
    draw = ImageDraw.Draw(image)
    font = _font(30, bold=True)
    cursor = y
    left = 56
    width = WIDTH - left - right
    for letter, text in card.options:
        chosen = revealed and letter == card.letter
        dim = revealed and not chosen
        rows = _wrap(draw, text, font, width - 110)[:2] or [""]
        height = 28 + len(rows) * (font.size + 6)
        box = (left, cursor, left + width, cursor + height)
        if chosen:
            draw.rounded_rectangle(box, radius=22, fill=RIGHT_PAPER, outline=RIGHT, width=4)
        elif dim:
            draw.rounded_rectangle(box, radius=22, fill=(236, 232, 226), outline=(196, 186, 172), width=2)
        elif card.kind in {"vocabulary", "completion", "natural", "grammar", "situation"}:
            edge = (214, 206, 194) if calm else (186, 168, 142)
            draw.rounded_rectangle(box, radius=22, fill=PAPER, outline=edge, width=2 if calm else 3)
        else:
            image.paste(_soft_panel(image, box).crop(box), box[:2])
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle(box, radius=22, outline=(214, 196, 170), width=2)
        ink = RIGHT if chosen else ((92, 84, 76) if dim else INK)
        draw.rounded_rectangle((left + 16, cursor + 16, left + 64, cursor + 64), radius=14, fill=RIGHT if chosen else GOLD)
        if chosen:
            _check(draw, left + 40, cursor + 40)
        else:
            mark_font = _font(26, bold=True)
            _center(draw, letter, mark_font, left + 16, 48, cursor + 18, GOLD_INK)
        text_y = cursor + 16
        for row in rows:
            draw.text((left + 84, text_y), row, font=font, fill=ink)
            text_y += font.size + 6
        cursor += height + 14
    return cursor


def _reason(draw, text: str, y: int) -> int:
    font = _font(28, bold=True, kind="serif")
    rows = _wrap(draw, text, font, WIDTH - 200)[:2]
    if not rows:
        return y
    height = 24 + len(rows) * (font.size + 6)
    left = 80
    draw.rounded_rectangle((left, y, WIDTH - left, y + height), radius=18, fill=GOLD, outline=(196, 140, 64), width=2)
    cursor = y + 12
    for row in rows:
        _center(draw, row, font, left, WIDTH - left * 2, cursor, GOLD_INK)
        cursor += font.size + 6
    return y + height


def _same_line(left: str, right: str) -> bool:
    def norm(text: str) -> str:
        return " ".join(text.casefold().strip(" .!?").split())
    return bool(left and right and norm(left) == norm(right))


def _english_line(draw, translation: str, y: int, limit: int = 3) -> int:
    """The sentence's translation, on its own fitted band."""
    left = 56
    width = WIDTH - left - 80
    font = _font(32, bold=True)
    rows = _wrap(draw, translation, font, width - 64)[:limit] or [""]
    height = 28 + len(rows) * (font.size + 10)
    draw.rounded_rectangle(
        (left, y, left + width, y + height),
        radius=18,
        fill=(255, 246, 220),
        outline=(214, 176, 120),
        width=3,
    )
    cursor = y + 14
    for row in rows:
        _center(draw, row, font, left, width, cursor, (110, 42, 24))
        cursor += font.size + 10
    return y + height


def _vocab_example(draw, sentence: str, translation: str, y: int) -> int:
    """The sentence and its learner-language line, sized to the words."""
    left = 56
    width = WIDTH - left - 80
    font = _font(32, bold=True)
    gloss_font = _font(30, bold=True)
    rows = _wrap(draw, sentence, font, width - 56)[:2] or [""]
    gloss = _wrap(draw, translation, gloss_font, width - 80)[:2] if translation else []
    sentence_h = len(rows) * (font.size + 8)
    band = (18 + len(gloss) * (gloss_font.size + 8)) if gloss else 0
    height = 18 + sentence_h + (12 if gloss else 0) + band + 16
    draw.rounded_rectangle((left, y, left + width, y + height), radius=18, fill=PAPER, outline=(186, 168, 142), width=3)
    cursor = y + 16
    for row in rows:
        _center(draw, row, font, left, width, cursor, INK)
        cursor += font.size + 8
    if gloss:
        band_top = cursor + 8
        draw.rounded_rectangle(
            (left + 14, band_top, left + width - 14, band_top + band),
            radius=14,
            fill=(255, 246, 220),
            outline=(214, 176, 120),
            width=2,
        )
        line_y = band_top + 8
        for row in gloss:
            _center(draw, row, gloss_font, left + 14, width - 28, line_y, (110, 42, 24))
            line_y += gloss_font.size + 8
    return y + height


def _extensions(draw, rows: tuple[str, ...], y: int) -> None:
    font = _font(26, bold=True)
    shown = list(rows[:3])
    height = 16 + len(shown) * (font.size + 8)
    draw.rounded_rectangle((80, y, WIDTH - 80, y + height), radius=16, fill=PAPER)
    cursor = y + 8
    for row in shown:
        _center(draw, row, font, 90, WIDTH - 180, cursor, INK)
        cursor += font.size + 8


def _check(draw, cx: int, cy: int) -> None:
    draw.line((cx - 12, cy, cx - 4, cy + 10), fill=PAPER, width=5)
    draw.line((cx - 4, cy + 10, cx + 14, cy - 10), fill=PAPER, width=5)


def _clock(draw, cx: int, cy: int, second: int, left: float, ink, speed: float = 2.0) -> None:
    """A clock at the bottom. The hand moves quickly through three seconds."""
    radius = 92
    face = (cx - radius, cy - radius, cx + radius, cy + radius)
    draw.ellipse((cx - radius - 10, cy - radius - 10, cx + radius + 10, cy + radius + 10), fill=(255, 246, 220), outline=ink, width=6)
    draw.ellipse(face, fill=(255, 252, 246), outline=ink, width=5)
    for mark in range(12):
        angle = math.radians(-90 + mark * 30)
        inner = radius - (16 if mark % 3 == 0 else 10)
        draw.line(
            (cx + math.cos(angle) * inner, cy + math.sin(angle) * inner, cx + math.cos(angle) * (radius - 6), cy + math.sin(angle) * (radius - 6)),
            fill=ink,
            width=4 if mark % 3 == 0 else 2,
        )
    sweep = (1 - max(0.0, min(1.0, left))) * 360
    hand = math.radians(-90 + sweep * speed)
    draw.line((cx, cy, cx + math.cos(hand) * 58, cy + math.sin(hand) * 58), fill=ink, width=6)
    draw.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill=ink)
    font = _font(36, bold=True)
    _center(draw, str(second), font, cx - 40, 80, cy + 18, ink)


def _object(draw, mark: str, cx: int, cy: int, scale: float, step: int, ink, revealed: bool) -> None:
    """A fixed slot. Only the mark inside it moves, so the question does not jump."""
    draw.ellipse((cx - 36, cy - 36, cx + 36, cy + 36), fill=GOLD if mark != "clock" else (214, 228, 244))
    if mark == "bars":
        heights = (18, 18, 18) if revealed else _BARS[step % len(_BARS)]
        for offset, height in zip((-16, 0, 16), heights):
            top = cy - height // 2
            draw.rounded_rectangle((cx + offset - 4, top, cx + offset + 4, top + height), radius=3, fill=ink)
        return
    if mark == "clock":
        radius = 18
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=ink, width=3)
        angle = math.radians(-90 + (0 if revealed else step * 24))
        draw.line((cx, cy, cx + math.cos(angle) * 12, cy + math.sin(angle) * 12), fill=ink, width=3)
        return
    if mark == "pin":
        bob = 0 if revealed else int((scale - 1) * 10)
        draw.ellipse((cx - 12, cy - 16 + bob, cx + 12, cy + 8 + bob), fill=ink)
        draw.polygon([(cx - 8, cy + 2 + bob), (cx + 8, cy + 2 + bob), (cx, cy + 18 + bob)], fill=ink)
        return
    if mark == "quote":
        _quote(draw, cx, cy, scale if not revealed else 1.0, ink)
        return
    if mark == "slot":
        glow = 1.0 if revealed else scale
        half = int(22 * glow)
        draw.rounded_rectangle((cx - half, cy - 6, cx + half, cy + 6), radius=6, fill=ink)
        return
    reach = int(16 * (1.0 if revealed else scale))
    points = []
    for index in range(8):
        angle = math.radians(-90 + index * 45)
        radius = reach if index % 2 == 0 else reach * 0.38
        points.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
    draw.polygon(points, fill=ink)


def _quote(draw, cx: int, cy: int, scale: float, ink) -> None:
    radius = max(4, int(6 * scale))
    for dx in (-14, 8):
        draw.ellipse((cx + dx, cy - radius, cx + dx + radius * 2, cy + radius), fill=ink)
        draw.ellipse((cx + dx + 10, cy - radius, cx + dx + 10 + radius * 2, cy + radius), fill=ink)
