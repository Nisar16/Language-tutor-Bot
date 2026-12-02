"""Page moves shared by the word slides.

Each word picks one move and keeps it, so a redraw of the same word matches
and the words in one lesson do not all move the same way.
"""

from __future__ import annotations

import random

from PIL import Image, ImageDraw

WIDTH = 1080
HEIGHT = 1920
_GOLD = (186, 146, 88)
_MOTIONS = ("rise", "drop", "arrive", "fade", "open")
_BRIDGES = ("fade", "open")


def pick_motion(seed_text: str, choices: tuple[str, ...] = _MOTIONS) -> str:
    names = choices or _MOTIONS
    return random.Random(seed_text.strip().casefold()).choice(names)


def bridge_motion(seed_text: str) -> str:
    return pick_motion(f"{seed_text} next", _BRIDGES)


def play(
    name: str,
    base: Image.Image,
    cover: Image.Image,
    step: int,
    steps: int,
    split: int = 1200,
) -> Image.Image:
    if name in {"grow", "spread"}:
        return _PLAY[name](base, cover, step, steps, split)
    return _PLAY[name](base, cover, step, steps)


def _eased(step: int, steps: int) -> float:
    progress = step / max(1, steps - 1)
    if progress < 0.5:
        return 2 * progress * progress
    return 1 - ((-2 * progress + 2) ** 2) / 2


def _base(base: Image.Image, amount: float) -> Image.Image:
    shade = Image.new("RGB", base.size, (232, 222, 206))
    return Image.blend(base, shade, amount)


def _rise(base: Image.Image, cover: Image.Image, step: int, steps: int) -> Image.Image:
    eased = _eased(step, steps)
    offset = int(round(HEIGHT * (1 - eased)))
    image = _base(base, 0.22 * eased)
    if offset < HEIGHT:
        image.paste(cover, (0, offset))
        if 8 < offset < HEIGHT - 4:
            ImageDraw.Draw(image).line((0, offset, WIDTH, offset), fill=_GOLD, width=4)
    return image


def _drop(base: Image.Image, cover: Image.Image, step: int, steps: int) -> Image.Image:
    eased = _eased(step, steps)
    offset = int(round(-HEIGHT * (1 - eased)))
    image = _base(base, 0.22 * eased)
    image.paste(cover, (0, offset))
    edge = offset + HEIGHT
    if 8 < edge < HEIGHT - 4:
        ImageDraw.Draw(image).line((0, edge, WIDTH, edge), fill=_GOLD, width=4)
    return image


def _arrive(base: Image.Image, cover: Image.Image, step: int, steps: int) -> Image.Image:
    eased = _eased(step, steps)
    offset = int(round(WIDTH * (1 - eased)))
    image = _base(base, 0.22 * eased)
    if offset < WIDTH:
        image.paste(cover, (offset, 0))
        if offset > 8:
            ImageDraw.Draw(image).line((offset, 0, offset, HEIGHT), fill=_GOLD, width=4)
    return image


def _fade(base: Image.Image, cover: Image.Image, step: int, steps: int) -> Image.Image:
    return Image.blend(base, cover, _eased(step, steps))


def _open(base: Image.Image, cover: Image.Image, step: int, steps: int) -> Image.Image:
    eased = _eased(step, steps)
    image = _base(base, 0.12 * eased)
    half = int(round((WIDTH / 2) * eased))
    if half <= 0:
        return image
    mid = WIDTH // 2
    image.paste(cover.crop((mid - half, 0, mid + half, HEIGHT)), (mid - half, 0))
    return image


def _grow(base: Image.Image, cover: Image.Image, step: int, steps: int, split: int) -> Image.Image:
    """Open the lower panel downward. Everything above it stays on the page."""
    eased = _eased(step, steps)
    image = base.copy()
    reveal = int(round((HEIGHT - split) * eased))
    if reveal <= 0:
        return image
    image.paste(cover.crop((0, split, WIDTH, split + reveal)), (0, split))
    edge = split + reveal
    if split + 8 < edge < HEIGHT - 8:
        ImageDraw.Draw(image).line((64, edge, WIDTH - 64, edge), fill=_GOLD, width=4)
    return image


def _spread(base: Image.Image, cover: Image.Image, step: int, steps: int, split: int) -> Image.Image:
    """Open the lower panel from the middle. The word list above does not move."""
    eased = _eased(step, steps)
    image = base.copy()
    half = int(round((WIDTH / 2) * eased))
    if half <= 0:
        return image
    mid = WIDTH // 2
    image.paste(cover.crop((mid - half, split, mid + half, HEIGHT)), (mid - half, split))
    return image


_PLAY = {
    "rise": _rise,
    "drop": _drop,
    "arrive": _arrive,
    "fade": _fade,
    "open": _open,
    "grow": _grow,
    "spread": _spread,
}
