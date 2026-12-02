"""One word, then the situations it lives in.



The word pops up alone. Each following card is one expression, its meaning, and a

picture of that situation. No example sentence is shown.

"""



from __future__ import annotations



import re

from pathlib import Path



from PIL import Image, ImageDraw



from language_tutor.progress import report

from language_tutor.render.dialogue_board import _scene_band

from language_tutor.render.dialogue_scene import _CASTS, _beat_count, _open

from language_tutor.render.frames import HEIGHT, WIDTH, _center, _draw_board_title, _font, _tracked, _tracked_width, _wrap

from language_tutor.dialogue.lives_word import lock_lives_lesson, named_lives_word

from language_tutor.schema import Lesson



INK = (52, 42, 36)

GLOSS = (122, 96, 70)

CREAM = (255, 248, 236)

GOLD_INK = (146, 42, 28)

PAPER = (255, 248, 240)



# Longer phrases win, so "take a photo" is a camera and "have breakfast" is the table.

_SCENES = (

    (("have breakfast", "fare colazione", "colazione", "breakfast", "cornetto", "pranzo", "lunch"), "cafe-friends"),

    (("order a coffee", "ordering coffee", "barista"), "cafe"),

    (("cappuccino", "espresso", "caffe", "coffee"), "cafe-friends"),

    (("take a walk", "go for a walk", "una passeggiata", "passeggiata", "a walk", "camminare"), "walk"),

    (("take a photo", "take a picture", "una foto", "fotografia", "selfie", "photo", "foto"), "photo"),

    (("pass the exam", "the exam", "l'esame", "esame", "exam", "homework", "studiare", "study", "appunti", "notes", "school"), "study"),

    (("pass the salt", "the salt", "il sale"), "table"),

    (("one's turn", "skip a turn", "il turno", "turno", "card game", "gioco"), "game"),

    (("spend time", "pass the time", "il tempo"), "home"),

    (("stop by", "drop by", "come by", "your place", "da te"), "home"),

    (("put on", "mettersi", "indossare"), "home"),

    (("prendere in giro", "make fun", "tease"), "talk"),

    (("andare in giro", "in giro"), "walk"),

    (("ask a question", "a question", "domanda", "chiedere"), "talk"),

    (("be careful", "attenzione", "attento", "careful"), "help"),

    (("make a decision", "a decision", "decisione", "decision"), "office"),

    (("at work", "lavoro", "ufficio", "office", "being late", "in ritardo", "tardi"), "office"),

    (("buy a ticket", "a ticket", "biglietto", "binario", "platform"), "station"),

    (("stazione", "station", "treno", "train", "autobus", "bus"), "station-friends"),

    (("che tempo", "the weather", "pioggia", "rain", "ombrello", "umbrella", "freddo", "cold"), "weather-rain"),

    (("giacca", "vestito", "scarpe", "camicia", "jacket", "shirt", "clothes", "shopping"), "shop-friends"),

    (("a casa", "at home", "casa", "letto", "bed"), "home"),

    (("palestra", "gym", "sport"), "gym"),

    (("spiaggia", "beach", "nuotare", "mare"), "beach"),

    (("ristorante", "pizza", "cena", "dinner", "menu", "tavolo"), "restaurant-friends"),

    (("la spesa", "spesa", "supermarket", "mercato"), "supermarket"),

    (("phone call", "a call", "telefono", "chiamata", "chiamare", "phone", "call"), "phone"),

    (("compleanno", "birthday", "festa", "party"), "formal"),

)

_NEAR = {

    "cafe-friends": "cafe",

    "walk": "street",

    "photo": "street",

    "study": "office",

    "table": "home",

    "game": "home",

    "station-friends": "station",

    "shop-friends": "shop",

    "restaurant-friends": "restaurant",

}

_PLAIN = str.maketrans({"à": "a", "è": "e", "é": "e", "ì": "i", "ò": "o", "ù": "u"})





def lives_frames(lesson: Lesson, folder: Path, header: str = "", wide: bool = False) -> list[dict]:

    """The word arrives first. Then each situation, with its own picture."""

    folder.mkdir(parents=True, exist_ok=True)

    lesson = lock_lives_lesson(lesson)

    frames: list[dict] = []

    word = _word_mark(lesson.grammar_focus, lesson.topic)

    gloss = _word_gloss(lesson.grammar_focus)

    total = len(lesson.lines)

    report("Drawing the word.")

    for step, (scale, ripple, show_lives) in enumerate(((0.84, 8, False), (1.08, 36, True), (1.0, 64, True), (1.0, 26, True))):

        page = _paint_pop(header, word, gloss, total, scale, ripple, show_lives, wide)

        path = folder / f"lives-word-{step:02d}.png"

        page.save(path)

        frames.append(

            {

                "shot_id": 1,

                "beat": 0,

                "kind": "lives",

                "at_sec": 0.2,

                "duration_sec": 1.6,

                "voice": _said(word) if step == 0 else "",

                "language": lesson.target_language,

                "path": str(path),

                "gesture": True,

                "speaker_gender": "female",

                "place": "",

            }

        )

    used: set[tuple[str, int]] = set()

    for index, line in enumerate(lesson.lines):

        report(f"Drawing expression {index + 1} of {total}.")

        photo, scene = expression_photo(f"{line.target} {line.learner} {line.learning_point}", index, used)

        page = _paint(header, word, line.target, line.learner, photo, index + 1, total, wide)

        path = folder / f"lives-{index:02d}.png"

        page.save(path)

        frames.append(

            {

                "shot_id": index + 2,

                "beat": index + 1,

                "kind": "lives",

                "at_sec": 0.3,

                "duration_sec": line.duration_sec or 4.2,

                "voice": _finish(line.target),

                "language": lesson.target_language,

                "path": str(path),

                "gesture": False,

                "speaker_gender": "female",

                "place": scene,

            }

        )

    return frames





def expression_photo(text: str, index: int, used: set[tuple[str, int]] | None = None) -> tuple[Image.Image | None, str]:

    """A picture of this expression's situation, not a picture of the bare word."""

    key = _with_picture(scene_for_expression(text, index))

    count = max(1, _beat_count(key))

    beat = index % count

    seen = used if used is not None else set()

    if (key, beat) in seen:

        for step in range(count):

            candidate = (beat + step) % count

            if (key, candidate) not in seen:

                beat = candidate

                break

    seen.add((key, beat))

    photo = _open(_CASTS / f"{key}-{beat + 1}.jpg") or _open(_CASTS / f"{key}.jpg")

    return photo, key





def scene_for_expression(text: str, index: int = 0) -> str:

    """The place this expression happens in. The longest real phrase wins."""

    blob = _plain(text)

    best = ""

    score = 0

    for phrases, key in _SCENES:

        for phrase in phrases:

            if _has_phrase(blob, phrase) and len(phrase) > score:

                best = key

                score = len(phrase)

    return best or "talk"





def _plain(text: str) -> str:

    return " ".join(str(text).casefold().translate(_PLAIN).split())





def _has_phrase(blob: str, phrase: str) -> bool:

    phrase = _plain(phrase)

    if not phrase:

        return False

    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", blob) is not None





def _with_picture(key: str) -> str:

    """Use the nearest still when a situation has no file of its own."""

    if _has_still(key):

        return key

    other = _NEAR.get(key, "talk")

    return other if _has_still(other) else "talk"





def _has_still(key: str) -> bool:

    return _beat_count(key) > 0 or (_CASTS / f"{key}.jpg").is_file()





def _word_mark(focus: str, topic: str) -> str:

    named = named_lives_word(topic)

    text = named or " ".join(str(focus or topic).split("||", 1)[0].split())

    word = text.split()[0] if text else "Word"

    if len(text.split()) == 1 and len(word) <= 16:

        return word.upper()

    return word[:1].upper() + word[1:]





def _word_gloss(focus: str) -> str:

    """The plain meaning of the word, in the viewer's language."""

    if "||" not in str(focus):

        return ""

    return " ".join(str(focus).split("||", 1)[1].split())





def _said(mark: str) -> str:

    text = " ".join(str(mark).split())

    if text.isupper():

        text = text[:1] + text[1:].lower()

    return _finish(text)





def _finish(text: str) -> str:

    words = " ".join(str(text).split())

    if not words:

        return ""

    words = words[0].upper() + words[1:]

    if words[-1] not in ".!?":

        words += "."

    return words





def _paint_pop(header: str, word: str, gloss: str, total: int, scale: float, ripple: int, show_lives: bool, wide: bool = False):

    """A quiet medallion. The verb is the only heavy thing on it."""

    if wide:

        return _paint_pop_wide(header, word, gloss, total, scale, ripple, show_lives)

    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)

    plate = image.convert("RGBA")

    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))

    center_x = WIDTH // 2

    center_y = 920

    shade = ImageDraw.Draw(glow)

    for radius in range(620, 120, -36):

        near = 1 - radius / 620

        shade.ellipse(

            (center_x - radius, center_y - radius, center_x + radius, center_y + radius),

            fill=(255, 228, 206, int(10 + 28 * near)),

        )

    plate = Image.alpha_composite(plate, glow).convert("RGB")

    _draw_board_title(plate, header.strip() or "Lesson")

    draw = ImageDraw.Draw(plate)

    disc = int(214 * scale)

    reach = disc + 36 + ripple

    draw.ellipse(

        (center_x - reach, center_y - reach, center_x + reach, center_y + reach),

        outline=(214, 176, 146),

        width=2,

    )

    draw.ellipse(

        (center_x - disc, center_y - disc, center_x + disc, center_y + disc),

        fill=(255, 251, 246),

        outline=(186, 132, 96),

        width=2,

    )

    kicker = _font(18, bold=False, kind="ui")

    _tracked_center(draw, "ONE WORD", kicker, 360, (176, 122, 96), 6)

    verb = _font(max(84, int(108 * scale)), bold=False, kind="serif")

    verb_y = center_y - int(verb.size * 0.72)

    _tracked_center(draw, word, verb, verb_y, (92, 42, 36), 14)

    rule_y = verb_y + verb.size + 6

    draw.line((center_x - 36, rule_y, center_x + 36, rule_y), fill=(186, 132, 96), width=2)

    if gloss:
        meaning_size = 42
        meaning = _font(meaning_size, bold=True, kind="ui")
        max_badge_width = WIDTH - 280
        while meaning_size > 30 and draw.textlength(gloss, font=meaning) > max_badge_width - 56:
            meaning_size -= 2
            meaning = _font(meaning_size, bold=True, kind="ui")
        text_width = int(draw.textlength(gloss, font=meaning))
        badge_width = min(max_badge_width, text_width + 56)
        badge_height = meaning.size + 24
        badge_left = center_x - badge_width // 2
        badge_top = rule_y + 18
        draw.rounded_rectangle(
            (badge_left, badge_top, badge_left + badge_width, badge_top + badge_height),
            radius=badge_height // 2,
            fill=(255, 239, 224),
            outline=(214, 176, 146),
            width=2,
        )
        _center(draw, gloss, meaning, badge_left, badge_width, badge_top + 10, (92, 55, 40))

    if show_lives:

        lives = "1 life" if total == 1 else f"{total} lives"

        pill = _font(26, bold=False, kind="serif")

        pill_w = int(draw.textlength(lives, font=pill) + 56)

        left = center_x - pill_w / 2

        top = center_y + reach + 36

        draw.rounded_rectangle((left, top, left + pill_w, top + pill.size + 18), radius=22, outline=(186, 132, 96), width=2)

        _center(draw, lives, pill, int(left), pill_w, top + 8, (146, 78, 52))

    return plate





def _paint_pop_wide(header: str, word: str, gloss: str, total: int, scale: float, ripple: int, show_lives: bool):

    """The same medallion, set in the middle of a wide frame."""

    width, height = 1920, 1080

    image = Image.new("RGB", (width, height), PAPER)

    plate = image.convert("RGBA")

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    center_x = width // 2

    center_y = 560

    shade = ImageDraw.Draw(glow)

    for radius in range(420, 80, -32):

        near = 1 - radius / 420

        shade.ellipse(

            (center_x - radius, center_y - radius, center_x + radius, center_y + radius),

            fill=(255, 228, 206, int(8 + 22 * near)),

        )

    plate = Image.alpha_composite(plate, glow).convert("RGB")

    _draw_board_title(plate, header.strip() or "Lesson")

    draw = ImageDraw.Draw(plate)

    disc = int(148 * scale)

    reach = disc + 18 + min(ripple, 36)

    draw.ellipse(

        (center_x - reach, center_y - reach, center_x + reach, center_y + reach),

        outline=(214, 176, 146),

        width=2,

    )

    draw.ellipse(

        (center_x - disc, center_y - disc, center_x + disc, center_y + disc),

        fill=(255, 251, 246),

        outline=(186, 132, 96),

        width=2,

    )

    kicker = _font(18, bold=False, kind="ui")

    _tracked_center(draw, "ONE WORD", kicker, center_y - reach - 42, (176, 122, 96), 6, width)

    size = max(64, int(84 * scale))

    verb = _font(size, bold=False, kind="serif")

    while size > 42 and _tracked_width(draw, word, verb, 10) > 760:

        size -= 4

        verb = _font(size, bold=False, kind="serif")

    verb_y = center_y - int(verb.size * 0.72)

    _tracked_center(draw, word, verb, verb_y, (92, 42, 36), 10, width)

    rule_y = verb_y + verb.size + 6

    draw.line((center_x - 36, rule_y, center_x + 36, rule_y), fill=(186, 132, 96), width=2)

    if gloss:
        meaning_size = 42
        meaning = _font(meaning_size, bold=True, kind="ui")
        max_badge_width = width - 880
        while meaning_size > 30 and draw.textlength(gloss, font=meaning) > max_badge_width - 56:
            meaning_size -= 2
            meaning = _font(meaning_size, bold=True, kind="ui")
        text_width = int(draw.textlength(gloss, font=meaning))
        badge_width = min(max_badge_width, text_width + 56)
        badge_height = meaning.size + 24
        badge_left = center_x - badge_width // 2
        badge_top = rule_y + 16
        draw.rounded_rectangle(
            (badge_left, badge_top, badge_left + badge_width, badge_top + badge_height),
            radius=badge_height // 2,
            fill=(255, 239, 224),
            outline=(214, 176, 146),
            width=2,
        )
        _center(draw, gloss, meaning, badge_left, badge_width, badge_top + 10, (92, 55, 40))

    if show_lives:

        lives = "1 life" if total == 1 else f"{total} lives"

        pill = _font(26, bold=False, kind="serif")

        pill_w = int(draw.textlength(lives, font=pill) + 56)

        left = center_x - pill_w / 2

        top = min(height - pill.size - 48, center_y + reach + 28)

        draw.rounded_rectangle((left, top, left + pill_w, top + pill.size + 18), radius=22, outline=(186, 132, 96), width=2)

        _center(draw, lives, pill, int(left), pill_w, top + 8, (146, 78, 52))

    return plate





def _tracked_center(draw, text: str, font, y: int, color, tracking: int, canvas: int = WIDTH) -> None:

    width = _tracked_width(draw, text, font, tracking)

    _tracked(draw, text, font, (canvas - width) / 2, y, color, tracking)





def _italic(size: int):

    path = Path(r"C:\Windows\Fonts\georgiai.ttf")

    if path.exists():

        from PIL import ImageFont



        return ImageFont.truetype(str(path), size=size)

    return _font(size, bold=False, kind="serif")





def _paint(header, word, expression, meaning, photo, number, total, wide: bool = False):

    """The expression, what it means, and the situation. Nothing underneath the picture."""

    if wide:

        return _paint_wide(header, word, expression, meaning, photo, number, total)

    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)

    _draw_board_title(image, header.strip() or "Lesson")

    draw = ImageDraw.Draw(image)

    word_font = _font(36, bold=True, kind="ui")

    _center(draw, word, word_font, 80, WIDTH - 160, 206, INK)

    draw.line((WIDTH // 2 - 48, 256, WIDTH // 2 + 48, 256), fill=GOLD_INK, width=4)

    count = _font(22, bold=True, kind="ui")

    _center(draw, f"{number} of {total}", count, 80, WIDTH - 160, 270, GOLD_INK)

    cursor = _lines(draw, expression, 318, 48, INK, 2)

    if str(meaning).strip():

        cursor = _lines(draw, meaning, cursor + 6, 32, GLOSS, 2)

    photo_top = cursor + 28

    image = _scene_band(image, photo, (48, photo_top, WIDTH - 48, HEIGHT - 56))

    return image





def _paint_wide(header, word, expression, meaning, photo, number, total):

    """The word and its meaning stay on the left. The situation fills the right."""

    width, height = 1920, 1080

    image = Image.new("RGB", (width, height), PAPER)

    _draw_board_title(image, header.strip() or "Lesson")

    draw = ImageDraw.Draw(image)

    left, column = 88, 820

    word_font = _font(34, bold=True, kind="ui")

    count_font = _font(22, bold=True, kind="ui")

    expr_font = _font(46, bold=True, kind="ui")

    mean_font = _italic(30)

    expr_rows = _wrap(draw, " ".join(str(expression).split()), expr_font, column)[:3] or [""]

    mean_rows = _wrap(draw, " ".join(str(meaning).split()), mean_font, column)[:2] if str(meaning).strip() else []

    block = word_font.size + 22 + count_font.size + 36 + len(expr_rows) * (expr_font.size + 10)

    if mean_rows:

        block += 18 + len(mean_rows) * (mean_font.size + 8)

    cursor = 268 + max(0, (700 - block) // 2)

    _center(draw, word, word_font, left, column, cursor, INK)

    cursor += word_font.size + 14

    draw.line((left + column // 2 - 48, cursor, left + column // 2 + 48, cursor), fill=GOLD_INK, width=4)

    cursor += 16

    _center(draw, f"{number} of {total}", count_font, left, column, cursor, GOLD_INK)

    cursor += count_font.size + 28

    for row in expr_rows:

        _center(draw, row, expr_font, left, column, cursor, INK)

        cursor += expr_font.size + 10

    if mean_rows:

        cursor += 8

        for row in mean_rows:

            _center(draw, row, mean_font, left, column, cursor, GLOSS)

            cursor += mean_font.size + 8

    return _scene_band(image, photo, (980, 248, 1856, 1008))





def _lines(draw, text: str, y: int, size: int, color, limit: int) -> int:

    font = _font(size, bold=True, kind="ui" if size >= 40 else "serif")

    rows = _wrap(draw, " ".join(str(text).split()), font, WIDTH - 180)[:limit] or [""]

    cursor = y

    for row in rows:

        _center(draw, row, font, 80, WIDTH - 160, cursor, color)

        cursor += font.size + 8

    return cursor
