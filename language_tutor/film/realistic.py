"""Shaded people and rooms, drawn on the processor from the same scene plan.

The machine has no discrete graphics chip worth using, and no licensed body
scan. Each person is one mesh of lit volumes: the same face, hair, and clothes
in the wide shot, the close-up, the side, and the back. The room is the same
furniture seen from another camera, not a new picture.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from language_tutor.film.world import blink_at, camera_at, gaze_at, phase_at, prop_at, skeleton, smile_at
from language_tutor.render.overlays import draw_bilingual

_LIGHT = np.array([-0.25, 0.72, 0.65], dtype=np.float64)
_LIGHT /= np.linalg.norm(_LIGHT)
_HALF = _LIGHT + np.array([0.0, 0.0, 1.0])
_HALF /= np.linalg.norm(_HALF)
_PLATES: dict[tuple, tuple[np.ndarray, np.ndarray]] = {}


def render_frame(
    scene: dict,
    time: float,
    mouth_open: float = 0.0,
    mouth_width: float = 1.0,
    italian: str = "",
    english: str = "",
    size: tuple[int, int] = (1080, 1920),
    viseme: str = "rest",
) -> Image.Image:
    out_w, out_h = size
    scale = 1.0 if out_w <= 640 else 0.5
    width, height = max(180, int(out_w * scale)), max(320, int(out_h * scale))
    camera_name = camera_at(scene, time)
    plate, depths = _room(scene, camera_name, width, height)
    rgb = plate.copy()
    zbuf = depths.copy()
    cam = _camera(scene, time, camera_name, width, height)
    prop = prop_at(scene, time)
    visitor = skeleton(scene, time, "visitor")
    server = skeleton(scene, time, "server")
    _person(rgb, zbuf, cam, scene, time, server, prop, viseme if _talking(scene, time, "server") else "rest", mouth_open, mouth_width)
    _person(rgb, zbuf, cam, scene, time, visitor, prop, viseme if _talking(scene, time, "visitor") else "rest", mouth_open, mouth_width)
    _prop(rgb, zbuf, cam, scene, time, prop)
    image = Image.fromarray(rgb)
    if (width, height) != (out_w, out_h):
        image = image.resize((out_w, out_h), Image.Resampling.LANCZOS)
    if italian.strip() and size == (1080, 1920):
        draw_bilingual(image, italian, english)
    return image


def _talking(scene, time, who) -> bool:
    from language_tutor.film.world import span_at

    span = span_at(scene, time)
    if span is None:
        return False
    role = "learner" if who == "visitor" else "teacher"
    return span.get("speaker") == role


class _Cam:
    def __init__(self, eye, look, focal, width, height):
        forward = np.asarray(look, dtype=np.float64) - np.asarray(eye, dtype=np.float64)
        forward /= np.linalg.norm(forward)
        right = np.cross(forward, np.array([0.0, 1.0, 0.0]))
        right /= np.linalg.norm(right)
        up = np.cross(right, forward)
        self.eye = np.asarray(eye, dtype=np.float64)
        self.forward = forward
        self.right = right
        self.up = up
        self.focal = float(focal)
        self.w = width
        self.h = height

    def project(self, point) -> tuple[float, float, float]:
        rel = np.asarray(point, dtype=np.float64) - self.eye
        cz = float(np.dot(rel, self.forward))
        cz = max(cz, 8.0)
        sx = self.w * 0.5 + self.focal * float(np.dot(rel, self.right)) / cz
        sy = self.h * 0.5 - self.focal * float(np.dot(rel, self.up)) / cz
        return sx, sy, cz


def _camera(scene, time, name, width, height) -> _Cam:
    focal = 1680.0 * width / 1080.0
    if name == "wide":
        return _Cam((540, 1140, 2900), (540, 880, 700), focal * 1.45, width, height)
    who = "server" if name == "close_server" else "visitor"
    head = _joint(skeleton(scene, time, who), "head", 760 if who == "visitor" else 360)
    eye = head + np.array([0.0, 30.0, 620.0])
    return _Cam(eye, head, focal * 1.15, width, height)


def _world(x, image_y, z) -> np.ndarray:
    return np.array([float(x), 1920.0 - float(image_y), float(z)], dtype=np.float64)


def _joint(body, name, z) -> np.ndarray:
    point = body[name]
    return _world(point[0], point[1], z)


def _yaw(body) -> float:
    view = body.get("view") or "front"
    if view == "back":
        return math.pi
    if view == "side":
        return 1.15 * (1 if body.get("facing", 1) >= 0 else -1)
    return 0.22 if body["who"] == "visitor" else -0.28


def _rot(offset, yaw) -> np.ndarray:
    c, s = math.cos(yaw), math.sin(yaw)
    x, y, z = offset
    return np.array([x * c + z * s, y, -x * s + z * c], dtype=np.float64)


def _person(rgb, zbuf, cam, scene, time, body, prop, viseme, mouth_open, mouth_width) -> None:
    cast = scene["layout"]["cast"][body["who"]]
    phase = phase_at(scene, time)
    root_z = 1560.0 if body["who"] == "visitor" else 780.0
    yaw = _yaw(body)
    skin = np.array(cast["skin"], dtype=np.float64)
    _shadow(rgb, zbuf, cam, body, root_z)
    _capsule(rgb, zbuf, cam, _joint(body, "hip", root_z) + np.array([-28, -20, 0]), _joint(body, "foot_l", root_z), 26, cast["pants"], 8, 0.02, 0.25)
    _capsule(rgb, zbuf, cam, _joint(body, "hip", root_z) + np.array([28, -20, 0]), _joint(body, "foot_r", root_z), 26, cast["pants"], 8, 0.02, 0.25)
    _splat(rgb, zbuf, cam, _joint(body, "foot_l", root_z) + np.array([0, -8, 10]), 22, 12, 16, cast["shoes"], 16, 0.08, 0.2)
    _splat(rgb, zbuf, cam, _joint(body, "foot_r", root_z) + np.array([0, -8, 10]), 22, 12, 16, cast["shoes"], 16, 0.08, 0.2)
    hip = _joint(body, "hip", root_z)
    chest = (_joint(body, "shoulder_l", root_z) + _joint(body, "shoulder_r", root_z)) * 0.5
    _capsule(rgb, zbuf, cam, hip, chest, 58 if cast["gender"] == "male" else 50, cast["shirt"], 6, 0.04, 0.3)
    if cast.get("vest"):
        _capsule(rgb, zbuf, cam, hip + np.array([0, 30, 18]), chest + np.array([0, -10, 22]), 36, cast["vest"], 10, 0.05, 0.25)
    if cast.get("apron"):
        _capsule(rgb, zbuf, cam, hip + np.array([0, 40, 24]), chest + np.array([0, -30, 28]), 40, cast["apron"], 8, 0.03, 0.3)
        if body.get("view") == "back":
            knot = chest + _rot((0, -20, -30), yaw)
            _splat(rgb, zbuf, cam, knot + np.array([-16, 0, 0]), 14, 10, 8, cast["apron"], 12, 0.04, 0.3)
            _splat(rgb, zbuf, cam, knot + np.array([16, 0, 0]), 14, 10, 8, cast["apron"], 12, 0.04, 0.3)
    _limb(rgb, zbuf, cam, body, "l", root_z, cast, prop, phase)
    _limb(rgb, zbuf, cam, body, "r", root_z, cast, prop, phase)
    head = _joint(body, "head", root_z)
    _head(rgb, zbuf, cam, scene, time, body, cast, head, yaw, viseme, mouth_open, mouth_width)
    neck = (head + chest) * 0.5
    _capsule(rgb, zbuf, cam, chest + np.array([0, 10, 0]), head + np.array([0, -36, 0]), 16, skin, 4, 0.12, 0.45)


def _limb(rgb, zbuf, cam, body, side, root_z, cast, prop, phase) -> None:
    shoulder = _joint(body, f"shoulder_{side}", root_z + 10)
    hand_xy = body[f"hand_{side}"]
    hand_z = _hand_z(body, side, root_z, prop, phase)
    hand = _world(hand_xy[0], hand_xy[1], hand_z)
    elbow_xy = body.get(f"elbow_{side}")
    if elbow_xy:
        elbow = _world(elbow_xy[0], elbow_xy[1], (root_z + hand_z) * 0.5)
    else:
        elbow = (shoulder + hand) * 0.5 + np.array([0.0, -10.0, 20.0])
    sleeve = cast["shirt"]
    skin = cast["skin"]
    _capsule(rgb, zbuf, cam, shoulder, elbow, 16, sleeve, 4, 0.05, 0.28)
    forearm = skin if body.get("forearms") else sleeve
    _capsule(rgb, zbuf, cam, elbow, hand, 13, forearm, 4, 0.08 if forearm == skin else 0.04, 0.35)
    _splat(rgb, zbuf, cam, hand, 15, 12, 11, skin, 14, 0.14, 0.45)
    _fingers(rgb, zbuf, cam, hand, skin, prop, side, body)


def _hand_z(body, side, root_z, prop, phase) -> float:
    if body.get("view") == "back":
        return root_z - 80
    if body.get("forearms"):
        return 1280.0
    if phase in {"hold", "place"} and body["who"] == "visitor" and side == "r":
        return root_z - 40
    if phase in {"handoff", "done"} and body["who"] == "visitor":
        return 1320.0
    if phase in {"pour", "attend", "show", "handoff"} and body["who"] == "server" and side == "r":
        return 1180.0
    return root_z + 40


def _fingers(rgb, zbuf, cam, hand, skin, prop, side, body) -> None:
    target = _world(prop["xy"][0], prop["xy"][1], hand[2])
    direction = target - hand
    length = float(np.linalg.norm(direction))
    if length < 8 or length > 90:
        return
    direction = direction / length * 18.0
    for spread in (-7, 0, 7):
        start = hand + np.array([spread, -1.0, 4.0])
        _capsule(rgb, zbuf, cam, start, start + direction, 3.2, skin, 2, 0.1, 0.4)


def _head(rgb, zbuf, cam, scene, time, body, cast, head, yaw, viseme, mouth_open, mouth_width) -> None:
    skin = np.array(cast["skin"], dtype=np.float64)
    hair = np.array(cast["hair"], dtype=np.float64)
    female = cast["gender"] == "female"
    rx = 52 if female else 58
    hair_center = head + _rot((0, 10, -16), yaw)
    _splat(rgb, zbuf, cam, hair_center, rx + 8, rx + 18, rx + 4, hair, 20, 0.18, 0.25)
    if cast.get("hair_style") == "ponytail":
        tie = head + _rot((6, -30, -36), yaw)
        _capsule(rgb, zbuf, cam, tie, tie + np.array([0, -120, -10]), 11, hair, 4, 0.12, 0.3)
    _splat(rgb, zbuf, cam, head, rx, rx + 8, rx - 4, skin, 10, 0.16, 0.55)
    _splat(rgb, zbuf, cam, head + _rot((-rx + 4, -4, 0), yaw), 12, 16, 8, skin, 8, 0.08, 0.4)
    _splat(rgb, zbuf, cam, head + _rot((rx - 4, -4, 0), yaw), 12, 16, 8, skin, 8, 0.08, 0.4)
    if body.get("view") == "back":
        return
    show_face = abs(yaw) < 1.4
    profile = not show_face
    gaze = gaze_at(scene, time, body["who"])
    blink = blink_at(scene, time, body["who"])
    smile = smile_at(scene, time, body["who"])
    openness = {"AA": 0.9, "OH": 0.72, "EE": 0.28, "OO": 0.4, "MBP": 0.0, "FV": 0.12, "SS": 0.16, "L": 0.34, "rest": 0.04}.get(viseme, mouth_open)
    width = {"EE": 1.35, "SS": 1.2, "MBP": 0.7, "OO": 0.55, "OH": 0.75}.get(viseme, mouth_width)
    eye_y = 6 - gaze[1] * 4
    sides = (-1, 1) if show_face else (1 if yaw > 0 else -1,)
    for side in sides:
        eye = head + _rot((side * 20, eye_y, 46), yaw)
        lid = 1.0 - blink
        _splat(rgb, zbuf, cam, eye, 6.5, max(1.6, 5.2 * lid), 5, (246, 244, 240), 8, 0.35, 0.4)
        if lid > 0.35:
            iris = eye + _rot((gaze[0] * 2, gaze[1] * 1.4, 4), yaw)
            _splat(rgb, zbuf, cam, iris, 3.1, 3.1, 2.4, (72, 48, 34), 6, 0.2, 0.3)
            _splat(rgb, zbuf, cam, iris + _rot((0, 0, 1.6), yaw), 1.5, 1.5, 1.4, (22, 16, 14), 4, 0.05, 0.2)
            _splat(rgb, zbuf, cam, iris + _rot((-1.2, 1.2, 2.2), yaw), 0.8, 0.8, 0.8, (255, 255, 255), 2, 0.0, 0.2)
        if blink > 0.45:
            _splat(rgb, zbuf, cam, eye + np.array([0, 2, 1]), 9, 5, 4, skin, 6, 0.1, 0.4)
        brow = eye + _rot((0, 14, 2), yaw)
        _splat(rgb, zbuf, cam, brow, 10, 2.4, 3, hair, 4, 0.05, 0.2)
    nose = head + _rot((0 if show_face else (10 if yaw > 0 else -10), -6, 54), yaw)
    _splat(rgb, zbuf, cam, nose, 5.5, 8, 6, skin, 8, 0.22, 0.5)
    mouth = head + _rot((0, -28 + smile * 4, 46), yaw)
    lip = skin * 0.62 + np.array([130.0, 42.0, 48.0]) * 0.38
    _splat(rgb, zbuf, cam, mouth, 9 * width, 2.2 + openness * 7, 4, lip, 6, 0.22, 0.45)
    if openness > 0.22:
        _splat(rgb, zbuf, cam, mouth + _rot((0, -1, 2), yaw), 5.5 * width, max(1.5, openness * 5), 2, (72, 32, 36), 4, 0.05, 0.3)
    if profile:
        return


def _shadow(rgb, zbuf, cam, body, root_z) -> None:
    mid = (_joint(body, "foot_l", root_z) + _joint(body, "foot_r", root_z)) * 0.5
    mid[1] = 150
    _splat(rgb, zbuf, cam, mid, 70, 16, 36, (120, 90, 70), 4, 0.0, 1.0)


def _prop(rgb, zbuf, cam, scene, time, prop) -> None:
    point = _world(prop["xy"][0], prop["xy"][1], 1240 if prop.get("owner") != "visitor" else 1480)
    if prop.get("owner") == "visitor" and phase_at(scene, time) in {"hold", "place"}:
        point[2] = 1500
    kind = prop.get("id")
    if kind == "cup":
        _cup(rgb, zbuf, cam, point, prop)
    elif kind == "jacket":
        _jacket(rgb, zbuf, cam, point)
    elif kind == "key":
        _key(rgb, zbuf, cam, point)
    elif kind == "ticket":
        _card(rgb, zbuf, cam, point, (244, 232, 196))
    else:
        _card(rgb, zbuf, cam, point, (210, 180, 120))
    if prop.get("pen"):
        hand = _joint(skeleton(scene, time, "server"), "hand_r", 900)
        _capsule(rgb, zbuf, cam, hand, hand + np.array([-10, -30, 8]), 3, (36, 74, 140), 2, 0.3, 0.2)
    if prop.get("pitcher"):
        jug = _world(prop["pitcher"][0], prop["pitcher"][1], 1100)
        _pitcher(rgb, zbuf, cam, jug, point, float(prop.get("tilt") or 0))
    if prop.get("steam"):
        _steam(rgb, zbuf, cam, point, time, float(prop["steam"]))


def _cup(rgb, zbuf, cam, point, prop) -> None:
    _splat(rgb, zbuf, cam, point + np.array([0, 10, 0]), 20, 28, 20, (236, 236, 234), 8, 0.45, 0.25)
    _splat(rgb, zbuf, cam, point + np.array([0, 36, 0]), 22, 7, 22, (248, 248, 246), 6, 0.5, 0.2)
    if prop.get("fill", 0) > 0.05:
        _splat(rgb, zbuf, cam, point + np.array([0, 34, 2]), 16, 4, 16, (92, 58, 36), 4, 0.1, 0.3)
    _splat(rgb, zbuf, cam, point + np.array([24, 16, 0]), 6, 10, 4, (220, 220, 218), 4, 0.4, 0.2)


def _pitcher(rgb, zbuf, cam, jug, cup, tilt) -> None:
    _splat(rgb, zbuf, cam, jug, 18, 28, 16, (186, 192, 198), 10, 0.7, 0.15)
    spout = jug + np.array([-30 * max(tilt, 0.2), 8, 10])
    _capsule(rgb, zbuf, cam, jug + np.array([8, 6, 0]), spout, 4, (170, 176, 182), 2, 0.6, 0.15)
    if tilt > 0.35:
        _capsule(rgb, zbuf, cam, spout, cup + np.array([0, 40, 0]), 2.2, (230, 236, 240), 3, 0.2, 0.4)


def _steam(rgb, zbuf, cam, cup, time, amount) -> None:
    for index in range(3):
        rise = (time * 40 + index * 28) % 70
        puff = cup + np.array([index * 8 - 8, 70 + rise, 6])
        _splat(rgb, zbuf, cam, puff, 8 + index, 6, 8, (min(255, 210 + 30 * amount),) * 3, 3, 0.0, 0.8)


def _jacket(rgb, zbuf, cam, point) -> None:
    cloth = (28, 44, 92)
    _capsule(rgb, zbuf, cam, point + np.array([0, 80, 0]), point + np.array([0, 40, 0]), 3, (90, 90, 94), 2, 0.4, 0.2)
    _splat(rgb, zbuf, cam, point + np.array([0, 10, 0]), 30, 46, 10, cloth, 6, 0.08, 0.35)
    _splat(rgb, zbuf, cam, point + np.array([-34, 6, 4]), 12, 28, 8, cloth, 4, 0.06, 0.35)
    _splat(rgb, zbuf, cam, point + np.array([34, 6, 4]), 12, 28, 8, cloth, 4, 0.06, 0.35)


def _key(rgb, zbuf, cam, point) -> None:
    _splat(rgb, zbuf, cam, point, 10, 10, 3, (212, 176, 72), 6, 0.65, 0.2)
    _capsule(rgb, zbuf, cam, point + np.array([8, 0, 0]), point + np.array([36, 0, 0]), 3, (212, 176, 72), 2, 0.6, 0.2)


def _card(rgb, zbuf, cam, point, color) -> None:
    _splat(rgb, zbuf, cam, point, 26, 16, 2, color, 6, 0.15, 0.3)
    _splat(rgb, zbuf, cam, point + np.array([0, 2, 2]), 14, 2, 1, (40, 40, 40), 2, 0.0, 0.2)


def _capsule(rgb, zbuf, cam, start, end, radius, color, samples, shine, wrap) -> None:
    ax, ay, az = cam.project(start)
    bx, by, bz = cam.project(end)
    if az < 8 or bz < 8:
        return
    ra = cam.focal * radius / az
    rb = cam.focal * radius / bz
    pad = max(ra, rb) + 2
    x0 = max(0, int(min(ax, bx) - pad))
    x1 = min(rgb.shape[1], int(max(ax, bx) + pad) + 1)
    y0 = max(0, int(min(ay, by) - pad))
    y1 = min(rgb.shape[0], int(max(ay, by) + pad) + 1)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return
    ys, xs = np.ogrid[y0:y1, x0:x1]
    abx = bx - ax
    aby = by - ay
    ab2 = abx * abx + aby * aby
    if ab2 < 1.0:
        _splat(rgb, zbuf, cam, start, radius, radius, radius, color, 12, shine, wrap)
        return
    along = np.clip(((xs - ax) * abx + (ys - ay) * aby) / ab2, 0.0, 1.0)
    cx = ax + along * abx
    cy = ay + along * aby
    dist = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
    rad = ra + (rb - ra) * along
    mask = dist <= rad
    if not np.any(mask):
        return
    unit = dist / np.maximum(rad, 1e-3)
    nz = np.sqrt(np.maximum(1.0 - unit * unit, 0.0))
    dx = (xs - cx) / np.maximum(rad, 1e-3)
    ny = -(ys - cy) / np.maximum(rad, 1e-3)
    ndotl = np.clip(dx * _LIGHT[0] + ny * _LIGHT[1] + nz * _LIGHT[2], 0.0, 1.0)
    shade = wrap + (1.0 - wrap) * ndotl + (1.0 - nz) ** 2 * 0.12
    ndoth = np.clip(dx * _HALF[0] + ny * _HALF[1] + nz * _HALF[2], 0.0, 1.0)
    spec = (ndoth ** 16) * shine
    base = np.asarray(color, dtype=np.float64)
    lit = base * shade[..., None] + 255.0 * spec[..., None]
    depth = az + (bz - az) * along - nz * radius
    view = zbuf[y0:y1, x0:x1]
    closer = mask & (depth < view)
    patch = rgb[y0:y1, x0:x1]
    patch[closer] = np.clip(lit, 0, 255).astype(np.uint8)[closer]
    view[closer] = depth[closer]


def _splat(rgb, zbuf, cam, center, rx, ry, rz, color, gloss, shine, wrap) -> None:
    sx, sy, cz = cam.project(center)
    px = cam.focal * rx / cz
    py = cam.focal * ry / cz
    if px < 0.8 or py < 0.8 or cz > 6000:
        return
    x0 = max(0, int(sx - px))
    x1 = min(rgb.shape[1], int(sx + px) + 1)
    y0 = max(0, int(sy - py))
    y1 = min(rgb.shape[0], int(sy + py) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    ys, xs = np.ogrid[y0:y1, x0:x1]
    dx = (xs - sx) / px
    dy = (ys - sy) / py
    r2 = dx * dx + dy * dy
    mask = r2 <= 1.0
    if not np.any(mask):
        return
    nz = np.sqrt(np.maximum(1.0 - r2, 0.0))
    ny = -dy
    ndotl = np.clip(dx * _LIGHT[0] + ny * _LIGHT[1] + nz * _LIGHT[2], 0.0, 1.0)
    shade = wrap + (1.0 - wrap) * ndotl
    rim = (1.0 - nz) ** 2 * 0.18
    ndoth = np.clip(dx * _HALF[0] + ny * _HALF[1] + nz * _HALF[2], 0.0, 1.0)
    spec = (ndoth ** gloss) * shine
    base = np.asarray(color, dtype=np.float64)
    lit = base * (shade + rim)[..., None] + 255.0 * spec[..., None]
    depth = cz - nz * rz
    view = zbuf[y0:y1, x0:x1]
    closer = mask & (depth < view)
    patch = rgb[y0:y1, x0:x1]
    patch[closer] = np.clip(lit, 0, 255).astype(np.uint8)[closer]
    view[closer] = depth[closer]


def _room(scene, camera_name, width, height):
    key = (camera_name, width, height, scene.get("setting", ""), scene.get("topic", ""), scene["kind"])
    cached = _PLATES.get(key)
    if cached is not None:
        return cached
    cam = _camera(scene, 0.2 if camera_name == "wide" else _mark_time(scene, camera_name), camera_name, width, height)
    rgb = np.zeros((height, width, 3), dtype=np.uint8)
    zbuf = np.full((height, width), 1e9, dtype=np.float32)
    mods = _modules(scene)
    wall, floor, wood, tile_a, tile_b = _palette(scene)
    _backdrop(rgb, wall)
    _quad(rgb, zbuf, cam, [(40, 1670, 180), (400, 1670, 180), (400, 1160, 180), (40, 1160, 180)], (168, 198, 214))
    _quad(rgb, zbuf, cam, [(70, 1500, 200), (360, 1500, 200), (360, 1000, 200), (70, 1000, 200)], (214, 196, 150))
    _quad(rgb, zbuf, cam, [(0, 160, 1700), (1080, 160, 1700), (1080, 160, 400), (0, 160, 400)], floor)
    _quad(rgb, zbuf, cam, [(70, 880, 1320), (1020, 880, 1320), (1000, 880, 900), (90, 880, 900)], (226, 226, 222))
    _quad(rgb, zbuf, cam, [(80, 620, 1320), (1010, 620, 1320), (1010, 880, 1320), (80, 880, 1320)], wood)
    _tiles(rgb, zbuf, cam, tile_a, tile_b)
    if "machine" in mods:
        _box(rgb, zbuf, cam, (860, 1020, 230), (180, 340, 90), (58, 62, 68))
        _splat(rgb, zbuf, cam, np.array([950.0, 1240.0, 330.0]), 36, 36, 12, (190, 194, 198), 8, 0.8, 0.15)
    if "cups" in mods:
        for index, color in enumerate(((220, 230, 232), (186, 214, 208), (230, 220, 200))):
            _splat(rgb, zbuf, cam, np.array([840.0 + index * 70, 1510.0, 250.0]), 22, 16, 16, color, 6, 0.3, 0.3)
    if "pastry" in mods:
        _box(rgb, zbuf, cam, (860, 460, 640), (190, 300, 80), (176, 190, 196))
    if "rack" in mods:
        _box(rgb, zbuf, cam, (740, 1400, 240), (300, 16, 16), (70, 70, 74))
        for index in range(3):
            _jacket(rgb, zbuf, cam, np.array([800.0 + index * 90, 1180.0, 260.0]))
    if "board" in mods:
        _box(rgb, zbuf, cam, (430, 1420, 190), (270, 200, 20), (42, 48, 44))
    if "luggage" in mods:
        _box(rgb, zbuf, cam, (900, 280, 700), (90, 120, 60), (92, 78, 64))
    if "plant" in mods:
        _splat(rgb, zbuf, cam, np.array([140.0, 1500.0, 320.0]), 34, 18, 34, (64, 120, 72), 6, 0.05, 0.4)
    if "cabinet" in mods:
        _box(rgb, zbuf, cam, (800, 980, 230), (220, 380, 60), (186, 198, 196))
    if "chart" in mods:
        _box(rgb, zbuf, cam, (440, 1400, 190), (240, 200, 12), (236, 240, 242))
    if "shelf" in mods:
        _box(rgb, zbuf, cam, (760, 1360, 210), (260, 18, 36), (120, 90, 60))
    if "bell" in mods:
        _splat(rgb, zbuf, cam, np.array([860.0, 930.0, 520.0]), 18, 12, 18, (196, 154, 48), 8, 0.7, 0.2)
    for x in (220.0, 540.0, 820.0):
        _splat(rgb, zbuf, cam, np.array([x, 1780.0, 520.0]), 28, 14, 28, (236, 226, 196), 6, 0.35, 0.35)
    _PLATES[key] = (rgb, zbuf)
    return rgb, zbuf


def _mark_time(scene, camera_name) -> float:
    marks = scene.get("marks") or {}
    if camera_name == "close_server" and "close_server" in marks:
        return marks["close_server"][0] + 0.2
    if camera_name == "close_visitor" and "close_visitor" in marks:
        return marks["close_visitor"][0] + 0.2
    return 0.4


def _modules(scene) -> set[str]:
    text = f"{scene.get('setting', '')} {scene.get('topic', '')} {scene['layout'].get('features', '')}".casefold()
    found = {"window", "counter", "lights", "floor"}
    groups = (
        (("caff", "cafe", "coffee", "espresso", "bar", "ristorante"), ("machine", "cups", "pastry")),
        (("jacket", "giacca", "cloth", "boutique", "wardrobe", "shop"), ("rack", "mirror")),
        (("station", "train", "ticket", "biglietto", "binario", "stazione"), ("board", "luggage")),
        (("hotel", "albergo", "reception", "chiave"), ("plant", "bell")),
        (("doctor", "clinic", "medic", "ospedale", "ambulatorio"), ("cabinet", "chart")),
    )
    for words, extra in groups:
        if any(word in text for word in words):
            found.update(extra)
            return found
    found.update(("shelf", "plant"))
    return found


def _palette(scene):
    text = f"{scene.get('setting', '')} {scene.get('topic', '')}".casefold()
    if any(word in text for word in ("caff", "cafe", "coffee", "espresso", "bar")):
        return (236, 214, 186), (196, 140, 96), (118, 74, 46), (36, 98, 168), (228, 184, 62)
    if any(word in text for word in ("jacket", "giacca", "cloth", "shop", "boutique")):
        return (226, 218, 206), (168, 132, 96), (110, 78, 54), (214, 206, 196), (186, 170, 150)
    if any(word in text for word in ("station", "train", "ticket", "biglietto")):
        return (206, 204, 196), (150, 116, 86), (96, 70, 48), (48, 78, 120), (220, 208, 170)
    if any(word in text for word in ("doctor", "clinic", "medic", "ospedale")):
        return (214, 224, 222), (186, 188, 186), (150, 156, 154), (180, 196, 194), (210, 216, 214)
    if any(word in text for word in ("hotel", "albergo")):
        return (232, 220, 200), (150, 112, 78), (92, 62, 40), (120, 96, 72), (196, 168, 120)
    seed = sum(ord(char) for char in text) % 24
    return (214 + seed, 208 + seed // 2, 198), (170, 140, 110), (120, 90, 64), (140, 130, 120), (180, 170, 150)


def _backdrop(rgb, color) -> None:
    height = rgb.shape[0]
    column = np.linspace(1.0, 0.72, height, dtype=np.float64)[:, None]
    base = np.asarray(color, dtype=np.float64)
    rgb[:] = np.clip(base * column[..., None], 0, 255).astype(np.uint8)


def _quad(rgb, zbuf, cam, corners, color) -> None:
    projected = []
    depth = 0.0
    for x, y, z in corners:
        sx, sy, cz = cam.project(np.array([x, y, z], dtype=np.float64))
        projected.append((sx, sy))
        depth += cz
    depth /= len(corners)
    _fill(rgb, zbuf, projected, color, depth)


def _box(rgb, zbuf, cam, origin, size, color) -> None:
    x, y, z = origin
    w, h, d = size
    shade = tuple(max(0, int(channel * 0.72)) for channel in color)
    top = tuple(min(255, int(channel * 1.12)) for channel in color)
    _quad(rgb, zbuf, cam, [(x, y, z + d), (x + w, y, z + d), (x + w, y + h, z + d), (x, y + h, z + d)], color)
    _quad(rgb, zbuf, cam, [(x, y, z), (x + w, y, z), (x + w, y, z + d), (x, y, z + d)], shade)
    _quad(rgb, zbuf, cam, [(x, y + h, z), (x + w, y + h, z), (x + w, y + h, z + d), (x, y + h, z + d)], top)


def _tiles(rgb, zbuf, cam, first, second) -> None:
    x = 90
    index = 0
    while x < 1000:
        color = first if index % 2 == 0 else second
        _quad(rgb, zbuf, cam, [(x, 800, 1310), (x + 42, 800, 1310), (x + 42, 860, 1310), (x, 860, 1310)], color)
        x += 46
        index += 1


def _fill(rgb, zbuf, corners, color, depth) -> None:
    points = np.asarray(corners, dtype=np.float64)
    if len(points) < 3:
        return
    min_y = max(0, int(np.min(points[:, 1])))
    max_y = min(rgb.shape[0] - 1, int(np.max(points[:, 1])))
    color_px = np.clip(np.asarray(color, dtype=np.int16), 0, 255).astype(np.uint8)
    for y in range(min_y, max_y + 1):
        hits = []
        for start, end in zip(points, np.roll(points, -1, axis=0)):
            y0, y1 = start[1], end[1]
            if (y0 <= y < y1) or (y1 <= y < y0):
                if y1 == y0:
                    continue
                hits.append(start[0] + (end[0] - start[0]) * (y - y0) / (y1 - y0))
        if len(hits) < 2:
            continue
        left = max(0, int(min(hits)))
        right = min(rgb.shape[1], int(max(hits)) + 1)
        if right <= left:
            continue
        band = zbuf[y, left:right]
        closer = depth < band
        rgb[y, left:right][closer] = color_px
        band[closer] = depth
