"""Four cartoon women. One of them smiles at the viewer during an example.

The teacher still says the word being taught. The example is said by a woman
chosen from the same mix as before. The smile stays still.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

from PIL import Image

GUESTS = ("girl", "boy", "child_girl", "child_boy")
POSES = ("rest", "wave")
_HEIGHT = 460
# The old names stay so the mix still rotates. Each name is a different woman.
_WOMAN_PICTURE = {
    "girl": "girl",
    "boy": "woman_b",
    "child_girl": "woman_c",
    "child_boy": "woman_d",
}


def shown_guest(kind: str) -> str:
    """The picture on screen. Each speaker is a different woman."""
    return _WOMAN_PICTURE.get(kind, kind)


def pick_guest(seed: str) -> str:
    """The same example keeps one speaker. Another example can choose another."""
    number = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16)
    return GUESTS[number % len(GUESTS)]


def guests_for_lines(seed: str, count: int) -> list[str]:
    """A stable mix of speakers. Neighboring lines do not share a voice."""
    if count <= 0:
        return []
    number = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16)
    start = number % len(GUESTS)
    order = list(GUESTS[start:] + GUESTS[:start])
    if (number >> 8) % 2:
        order.reverse()
    return [order[index % len(order)] for index in range(count)]


def seat_guest(image: Image.Image, kind: str, pose: str = "rest", overhang: tuple[int, int] = (30, 8)) -> None:
    """Stand the person on the lower right of the photograph."""
    sprite = _sprite(kind, pose)
    _paste_guest(image, sprite, image.width - sprite.width + overhang[0], image.height - sprite.height + overhang[1])


def seat_guest_beside(image: Image.Image, kind: str, card: tuple[int, int, int, int]) -> None:
    """Stand the person in the open side of an example card."""
    sprite = _sprite(kind, "rest")
    _left, top, right, _bottom = card
    room = image.height - top - 28
    height = max(420, min(760, room))
    width = max(1, round(sprite.width * height / sprite.height))
    fitted = sprite.resize((width, height), Image.Resampling.LANCZOS)
    x = right - width + 18
    y = image.height - height - 42
    if y < top - 24:
        y = top - 24
    _paste_guest(image, fitted, x, y)


def _paste_guest(image: Image.Image, sprite: Image.Image, x: int, y: int) -> None:
    plate = image.convert("RGBA")
    plate.paste(sprite, (x, y), sprite)
    image.paste(plate.convert("RGB"))


@lru_cache(maxsize=8)
def _sprite(kind: str, pose: str) -> Image.Image:
    chosen = pose if pose in POSES else "rest"
    folder = Path(__file__).resolve().parent / "assets" / "guests"
    path = folder / f"{shown_guest(kind)}_{chosen}.png"
    if not path.exists():
        path = folder / f"{shown_guest(kind)}_rest.png"
    image = Image.open(path).convert("RGBA")
    width = round(image.width * (_HEIGHT / image.height))
    return image.resize((width, _HEIGHT), Image.Resampling.LANCZOS)
