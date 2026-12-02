"""A real photograph of one Italian place, filling the words page.

The place is chosen for the whole video, so the lesson does not jump towns.
The word list and the examples stay on their own cards, in front of it.
"""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw

WIDTH = 1080
HEIGHT = 1920

PLACES = (
    "Rome",
    "Venice",
    "Florence",
    "Pisa",
    "Amalfi",
    "Milan",
    "Cinque Terre",
    "Alberobello",
    "Lake Como",
    "Taormina",
)

_FILES = {
    "Rome": "rome.jpg",
    "Venice": "venice.jpg",
    "Florence": "florence.jpg",
    "Pisa": "pisa.jpg",
    "Amalfi": "amalfi.jpg",
    "Milan": "milan.jpg",
    "Cinque Terre": "cinque.jpg",
    "Alberobello": "alberobello.jpg",
    "Lake Como": "como.jpg",
    "Taormina": "taormina.jpg",
}


def pick_place(folder: Path) -> str:
    """One famous place for this video, and a different one the next time."""
    memory = folder / "last_place.txt"
    previous = memory.read_text(encoding="utf-8").strip() if memory.is_file() else ""
    choices = [name for name in PLACES if name != previous] or list(PLACES)
    name = random.choice(choices)
    memory.write_text(name, encoding="utf-8")
    return name


def place_photo(name: str) -> Image.Image:
    """The place photograph, uncropped, for a wide frame."""
    path = Path(__file__).resolve().parent / "assets" / "places" / _FILES[name]
    return Image.open(path).convert("RGB")


def words_stage(folder: Path) -> tuple[Image.Image, str]:
    """The photograph edge to edge, with a short band so the title stays readable."""
    name = pick_place(folder)
    image = _cover(_FILES[name]).convert("RGBA")
    veil = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(veil).rectangle((0, 0, WIDTH, 236), fill=(246, 240, 228, 188))
    image = Image.alpha_composite(image, veil)
    return image.convert("RGB"), name


def _cover(filename: str) -> Image.Image:
    path = Path(__file__).resolve().parent / "assets" / "places" / filename
    photo = Image.open(path).convert("RGB")
    scale = max(WIDTH / photo.width, HEIGHT / photo.height)
    resized = photo.resize((round(photo.width * scale), round(photo.height * scale)), Image.Resampling.LANCZOS)
    left = max(0, (resized.width - WIDTH) // 2)
    top = max(0, (resized.height - HEIGHT) // 2)
    return resized.crop((left, top, left + WIDTH, top + HEIGHT))
