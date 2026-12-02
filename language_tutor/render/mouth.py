"""Open and close a painted mouth without changing the rest of the person.

openness 0 is closed. openness 1 is a wide talking shape. The boxes are the
lip area on each saved pose, measured on these pictures.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

# x, y, width, height on the sprite, tight around the lips with a little skin.
MOUTH_BOXES = {
    "3d": {
        "learner_talk": (164, 128, 30, 18),
        "learner_listen": (114, 130, 30, 14),
        "teacher_talk": (268, 150, 36, 20),
        "teacher_listen": (120, 144, 34, 14),
    },
}

_CACHE: dict[tuple[str, str, int], Image.Image] = {}


def with_mouth(sprite: Image.Image, style: str, pose: str, openness: float | None) -> Image.Image:
    if openness is None or pose not in MOUTH_BOXES.get(style, {}):
        return sprite
    level = max(0, min(8, round(float(openness) * 8)))
    key = (style, pose, level)
    cached = _CACHE.get(key)
    if cached is None:
        cached = _warp(sprite, MOUTH_BOXES[style][pose], level / 8)
        _CACHE[key] = cached
    return cached


def _warp(sprite: Image.Image, box: tuple[int, int, int, int], openness: float) -> Image.Image:
    image = sprite.copy()
    x, y, width, height = box
    x = max(0, min(x, image.width - 2))
    y = max(0, min(y, image.height - 2))
    width = max(2, min(width, image.width - x))
    height = max(2, min(height, image.height - y))
    crop = np.asarray(image.crop((x, y, x + width, y + height)), dtype=np.float32)
    patch = Image.fromarray(_open(crop, openness))
    image.paste(patch, (x, y), patch)
    return image


def _open(crop: np.ndarray, openness: float) -> np.ndarray:
    height, width, _ = crop.shape
    mid = (height - 1) / 2
    # 0.35 matches the mouth already painted on the talking pose.
    delta = (openness - 0.35) * height * 0.62
    rows = np.arange(height, dtype=np.float32)
    dist = rows - mid
    falloff = np.exp(-(dist ** 2) / (2 * (height * 0.33) ** 2))
    source = np.clip(rows - np.sign(dist) * delta * falloff, 0, height - 1)
    low = np.floor(source).astype(np.int32)
    high = np.clip(low + 1, 0, height - 1)
    blend = (source - low)[:, None, None]
    warped = crop[low] * (1 - blend) + crop[high] * blend
    xs = np.arange(width, dtype=np.float32)
    ys = rows
    cx = (width - 1) / 2
    cy = mid
    ellipse = ((xs[None, :] - cx) / (width * 0.46)) ** 2 + ((ys[:, None] - cy) / (height * 0.46)) ** 2
    mask = np.clip(1 - (ellipse - 0.55) / 0.45, 0, 1)[:, :, None]
    out = crop * (1 - mask) + warped * mask
    if delta > 0.6:
        inner = np.clip(1 - ellipse / 0.28, 0, 1)[:, :, None]
        shade = 1 - np.clip(delta / height, 0, 0.45) * 0.55 * inner
        out[:, :, :3] *= shade
    return np.clip(out, 0, 255).astype(np.uint8)
