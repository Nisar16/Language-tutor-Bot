"""Turn a vertical lesson page into a 16:9 frame.

A page with a picture keeps the words on the left and the picture on the right.
A page of text continues from the left column into the right column.
"""

from __future__ import annotations

from PIL import Image, ImageDraw

VIDEO_W = 1920
VIDEO_H = 1080


def widen_page(image: Image.Image) -> Image.Image:
    page = image.convert("RGB")
    if page.size == (VIDEO_W, VIDEO_H):
        return page
    width, height = page.size
    paper = page.getpixel((min(8, width - 1), min(8, height - 1)))
    stage = Image.new("RGB", (VIDEO_W, VIDEO_H), paper)
    photo_top = _photo_top(page, paper)
    if photo_top is not None:
        _fit_contain(stage, page.crop((0, 0, width, photo_top)), (48, 36, 1000, 1044))
        _fit_cover(stage, page.crop((0, photo_top, width, height)), (1040, 36, 1872, 1044))
        return stage
    split = _gap_split(page, paper)
    _fit_contain(stage, page.crop((0, 0, width, split)), (40, 28, 940, 1052))
    _fit_contain(stage, page.crop((0, split, width, height)), (980, 28, 1880, 1052))
    return stage


def _photo_top(page: Image.Image, paper: tuple[int, int, int]) -> int | None:
    """The start of a large picture sitting under the words."""
    width, height = page.size
    step = 8
    busy: list[bool] = []
    for y in range(0, height, step):
        row = [page.getpixel((x, y)) for x in range(0, width, 12)]
        distance = sum(_distance(pixel, paper) for pixel in row) / max(1, len(row))
        busy.append(distance > 34)
    start = None
    best: tuple[int, int] | None = None
    for index, flag in enumerate(busy):
        if flag and start is None:
            start = index
        if start is not None and (not flag or index == len(busy) - 1):
            end = index if not flag else index + 1
            if best is None or end - start > best[1] - best[0]:
                best = (start, end)
            start = None
    if best is None:
        return None
    top = best[0] * step
    run = (best[1] - best[0]) * step
    if top < height * 0.22 or run < height * 0.28 or best[1] * step < height * 0.85:
        return None
    return top


def _gap_split(page: Image.Image, paper: tuple[int, int, int]) -> int:
    width, height = page.size
    goal = height // 2
    nearest = goal
    nearest_gap = height
    for y in range(int(height * 0.32), int(height * 0.68), 6):
        row = [page.getpixel((x, y)) for x in range(0, width, 10)]
        quiet = sum(_distance(pixel, paper) < 22 for pixel in row) / max(1, len(row))
        if quiet > 0.86 and abs(y - goal) < nearest_gap:
            nearest = y
            nearest_gap = abs(y - goal)
    return nearest


def _fit_contain(stage: Image.Image, source: Image.Image, box: tuple[int, int, int, int]) -> None:
    left, top, right, bottom = box
    if source.width < 2 or source.height < 2:
        return
    scale = min((right - left) / source.width, (bottom - top) / source.height)
    resized = source.resize((max(1, round(source.width * scale)), max(1, round(source.height * scale))), Image.Resampling.LANCZOS)
    x = left + ((right - left) - resized.width) // 2
    y = top + ((bottom - top) - resized.height) // 2
    stage.paste(resized, (x, y))


def _fit_cover(stage: Image.Image, source: Image.Image, box: tuple[int, int, int, int]) -> None:
    left, top, right, bottom = box
    box_w = right - left
    box_h = bottom - top
    if source.width < 2 or source.height < 2:
        return
    scale = max(box_w / source.width, box_h / source.height)
    resized = source.resize((max(1, round(source.width * scale)), max(1, round(source.height * scale))), Image.Resampling.LANCZOS)
    crop_x = max(0, (resized.width - box_w) // 2)
    crop_y = max(0, (resized.height - box_h) // 5)
    fitted = resized.crop((crop_x, crop_y, crop_x + box_w, crop_y + box_h))
    mask = Image.new("L", fitted.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, fitted.width, fitted.height), radius=28, fill=255)
    stage.paste(fitted, (left, top), mask)


def _distance(pixel: tuple[int, int, int], paper: tuple[int, int, int]) -> float:
    return abs(pixel[0] - paper[0]) + abs(pixel[1] - paper[1]) + abs(pixel[2] - paper[2])
