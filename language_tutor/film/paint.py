"""Draw the scene from one camera view of the same room.

Close-ups are a tighter view of that room. They are not a different picture.
"""

from __future__ import annotations

import math

from PIL import Image, ImageDraw

from language_tutor.film.world import (
    blink_at,
    gaze_at,
    prop_at,
    skeleton,
    smile_at,
    span_at,
    view_rect,
)
from language_tutor.render.overlays import draw_bilingual

_WALL = (246, 224, 186)
_FLOOR = (214, 148, 98)
_MARBLE = (236, 236, 232)
_WOOD = (118, 74, 46)
_TILE_A = (36, 98, 168)
_TILE_B = (228, 184, 62)
_TEAL = (32, 122, 126)


class _View:
    def __init__(self, rect: tuple[float, float, float, float], size: tuple[int, int]) -> None:
        self.left, self.top, self.width, self.height = rect
        self.out_w, self.out_h = size

    def p(self, x: float, y: float) -> tuple[int, int]:
        return (
            int((x - self.left) / self.width * self.out_w),
            int((y - self.top) / self.height * self.out_h),
        )

    def s(self, length: float) -> int:
        return max(1, int(length / self.height * self.out_h))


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
    image = Image.new("RGBA", size, _WALL)
    view = _View(view_rect(scene, time), size)
    prop = prop_at(scene, time)
    visitor = skeleton(scene, time, "visitor")
    server = skeleton(scene, time, "server")
    draw = ImageDraw.Draw(image)
    _room(draw, view, scene["layout"])
    server_talks = _talking(scene, time, "server")
    visitor_talks = _talking(scene, time, "visitor")
    _person(draw, view, scene, time, server, "rest", 0.0, 1.0, arms=False, draw_head=False)
    _counter(draw, view, scene["layout"])
    _person_arms(draw, view, scene, server)
    _person(draw, view, scene, time, visitor, "rest", 0.0, 1.0, arms=True, draw_head=False)
    _objects(draw, view, scene, time, prop)
    _hands(draw, view, scene, visitor)
    _hands(draw, view, scene, server)
    if scene["layout"]["features"] == "cafe":
        _pastry(draw, view)
    _head(draw, view, scene, time, server, scene["layout"]["cast"]["server"], viseme if server_talks else "rest", mouth_open if server_talks else 0.0, mouth_width)
    _head(draw, view, scene, time, visitor, scene["layout"]["cast"]["visitor"], viseme if visitor_talks else "rest", mouth_open if visitor_talks else 0.0, mouth_width)
    rgb = image.convert("RGB")
    if italian.strip() and size == (1080, 1920):
        draw_bilingual(rgb, italian, english)
    return rgb


def _talking(scene: dict, time: float, who: str) -> bool:
    span = span_at(scene, time)
    if span is None:
        return False
    role = "learner" if who == "visitor" else "teacher"
    return span.get("speaker") == role


def _room(draw: ImageDraw.ImageDraw, view: _View, layout: dict) -> None:
    features = layout["features"]
    wall = _WALL if features != "station" else (214, 206, 190)
    if features == "counter":
        wall = (232, 214, 190)
    draw.rectangle((view.p(0, 0), view.p(1080, 1500)), fill=wall)
    _window(draw, view, features)
    _lights(draw, view)
    if features == "cafe":
        _machine(draw, view)
        _rack(draw, view)
        _board(draw, view)
    elif features == "shop":
        _clothing_rack(draw, view)
    elif features == "station":
        _board(draw, view, title=True)
        _bench(draw, view)
    elif features == "counter":
        _keys(draw, view)
    floor = view.p(0, 1480)
    floor_color = _FLOOR
    if features == "shop":
        floor_color = (168, 132, 96)
    elif features == "station":
        floor_color = (176, 170, 160)
    elif features == "counter":
        floor_color = (150, 118, 86)
    draw.rectangle((floor, view.p(1080, 1920)), fill=floor_color)


def _window(draw: ImageDraw.ImageDraw, view: _View, features: str) -> None:
    frame = (46, 120, 128) if features != "station" else (58, 74, 92)
    outer = (40, 250, 400, 760)
    draw.rounded_rectangle((*view.p(outer[0], outer[1]), *view.p(outer[2], outer[3])), radius=view.s(12), fill=frame)
    draw.rectangle((*view.p(58, 268), *view.p(382, 742)), fill=(168, 206, 224))
    draw.rectangle((*view.p(70, 520), *view.p(150, 730)), fill=(186, 154, 112))
    draw.rectangle((*view.p(160, 470), *view.p(250, 730)), fill=(150, 112, 86))
    draw.rectangle((*view.p(270, 500), *view.p(360, 730)), fill=(120, 140, 150))
    draw.rectangle((*view.p(58, 500), *view.p(382, 742)), fill=(214, 196, 150))
    plant = view.p(70, 180)
    draw.ellipse((plant[0], plant[1], plant[0] + view.s(70), plant[1] + view.s(36)), fill=(72, 130, 78))


def _lights(draw: ImageDraw.ImageDraw, view: _View) -> None:
    for x in (220, 540, 820):
        top = view.p(x, 40)
        shade = view.p(x, 150)
        draw.line((top, shade), fill=(70, 74, 70), width=view.s(4))
        radius = view.s(34)
        draw.ellipse((shade[0] - radius, shade[1], shade[0] + radius, shade[1] + view.s(28)), fill=(214, 230, 214))


def _machine(draw: ImageDraw.ImageDraw, view: _View) -> None:
    draw.rounded_rectangle((*view.p(860, 560), *view.p(1040, 900)), radius=view.s(16), fill=(48, 52, 58))
    draw.ellipse((*view.p(910, 600), *view.p(990, 680)), fill=(180, 186, 190))
    draw.rectangle((*view.p(930, 700), *view.p(970, 760)), fill=(90, 94, 98))
    draw.rectangle((*view.p(780, 500), *view.p(1040, 555)), fill=(92, 64, 48))


def _rack(draw: ImageDraw.ImageDraw, view: _View) -> None:
    draw.rectangle((*view.p(800, 360), *view.p(1040, 390)), fill=(120, 82, 52))
    for x, color in ((830, (220, 230, 232)), (900, (186, 214, 208)), (970, (230, 220, 200))):
        draw.ellipse((*view.p(x, 390), *view.p(x + 48, 450)), fill=color)


def _bench(draw: ImageDraw.ImageDraw, view: _View) -> None:
    draw.rectangle((*view.p(40, 1180), *view.p(280, 1230)), fill=(92, 64, 46))
    draw.rectangle((*view.p(60, 1230), *view.p(90, 1360)), fill=(70, 48, 34))
    draw.rectangle((*view.p(230, 1230), *view.p(260, 1360)), fill=(70, 48, 34))


def _keys(draw: ImageDraw.ImageDraw, view: _View) -> None:
    draw.rounded_rectangle((*view.p(760, 360), *view.p(1040, 700)), radius=view.s(12), fill=(92, 64, 46))
    for x in (820, 900, 980):
        hook = view.p(x, 470)
        draw.ellipse((hook[0] - view.s(8), hook[1] - view.s(8), hook[0] + view.s(8), hook[1] + view.s(8)), fill=(210, 180, 90))
        draw.line((*view.p(x, 478), *view.p(x + 16, 540)), fill=(196, 164, 70), width=view.s(4))


def _board(draw: ImageDraw.ImageDraw, view: _View, title: bool = False) -> None:
    draw.rounded_rectangle((*view.p(430, 280), *view.p(700, 520)), radius=view.s(10), fill=(42, 48, 44))
    for y in (330, 380, 430):
        draw.rectangle((*view.p(460, y), *view.p(660, y + 12)), fill=(210, 196, 150))
    if title:
        draw.rectangle((*view.p(430, 250), *view.p(700, 280)), fill=(28, 58, 112))


def _clothing_rack(draw: ImageDraw.ImageDraw, view: _View) -> None:
    draw.rectangle((*view.p(700, 520), *view.p(716, 1100)), fill=(70, 70, 74))
    draw.rectangle((*view.p(980, 520), *view.p(996, 1100)), fill=(70, 70, 74))
    draw.rectangle((*view.p(690, 520), *view.p(1010, 540)), fill=(70, 70, 74))
    for x in (760, 860, 950):
        draw.line((*view.p(x, 540), *view.p(x, 600)), fill=(90, 90, 94), width=view.s(4))
        color = (48, 64, 110) if x != 860 else (120, 40, 48)
        draw.polygon((view.p(x - 28, 600), view.p(x + 28, 600), view.p(x + 20, 820), view.p(x - 20, 820)), fill=color)


def _counter(draw: ImageDraw.ImageDraw, view: _View, layout: dict) -> None:
    top = layout["counter_y"]
    draw.rectangle((*view.p(70, top + 8), *view.p(1020, top + 250)), fill=_WOOD)
    tile = 46
    x = 86
    index = 0
    while x < 1000:
        color = _TILE_A if index % 2 == 0 else _TILE_B
        if layout["features"] == "shop":
            color = (214, 206, 196) if index % 2 == 0 else (186, 170, 150)
        if layout["features"] == "station":
            color = (48, 78, 120) if index % 2 == 0 else (220, 208, 170)
        draw.rectangle((*view.p(x, top + 28), *view.p(min(1000, x + tile - 4), top + 78)), fill=color)
        x += tile
        index += 1
    draw.rounded_rectangle((*view.p(60, top - 22), *view.p(1030, top + 16)), radius=view.s(8), fill=_MARBLE)
    draw.rectangle((*view.p(70, top - 8), *view.p(1000, top - 2)), fill=(255, 255, 255))


def _pastry(draw: ImageDraw.ImageDraw, view: _View) -> None:
    draw.rounded_rectangle((*view.p(860, 1120), *view.p(1065, 1480)), radius=view.s(12), fill=(186, 198, 204))
    draw.rectangle((*view.p(878, 1160), *view.p(1048, 1440)), fill=(255, 248, 236))
    draw.ellipse((*view.p(900, 1220), *view.p(980, 1280)), fill=(196, 140, 64))
    draw.ellipse((*view.p(960, 1300), *view.p(1030, 1360)), fill=(150, 96, 52))


def _person(draw, view, scene, time, body, viseme, mouth_open, mouth_width, arms: bool, draw_head: bool = True) -> None:
    who = body["who"]
    cast = scene["layout"]["cast"][who]
    if who == "visitor":
        _shadow(draw, view, body["foot_l"], body["foot_r"])
        _legs(draw, view, body, cast)
    _torso(draw, view, body, cast)
    _neck(draw, view, body, cast)
    if draw_head:
        _head(draw, view, scene, time, body, cast, viseme, mouth_open, mouth_width)
    if arms:
        _person_arms(draw, view, scene, body)


def _person_arms(draw, view, scene, body) -> None:
    cast = scene["layout"]["cast"][body["who"]]
    sleeve = cast["shirt"]
    skin = cast["skin"]
    for side, bend in (("l", -18), ("r", 18)):
        shoulder = body[f"shoulder_{side}"]
        hand = body[f"hand_{side}"]
        elbow = body.get(f"elbow_{side}") or ((shoulder[0] + hand[0]) / 2 + bend, (shoulder[1] + hand[1]) / 2 + 8)
        _bone(draw, view, shoulder, elbow, 18, 14, sleeve)
        _bone(draw, view, elbow, hand, 22 if body.get("forearms") else 16, 16, sleeve)
        center = view.p(*hand)
        radius = view.s(16)
        draw.ellipse((center[0] - radius, center[1] - radius, center[0] + radius, center[1] + radius), fill=skin)


def _hands(draw, view, scene, body) -> None:
    skin = scene["layout"]["cast"][body["who"]]["skin"]
    for side in ("l", "r"):
        center = view.p(*body[f"hand_{side}"])
        radius = view.s(18)
        draw.ellipse((center[0] - radius, center[1] - radius, center[0] + radius, center[1] + radius), fill=skin)


def _shadow(draw, view, foot_l, foot_r) -> None:
    left = view.p(foot_l[0] - 20, 1868)
    right = view.p(foot_r[0] + 30, 1890)
    draw.ellipse((*left, *right), fill=(186, 122, 78))


def _legs(draw, view, body, cast) -> None:
    hip = body["hip"]
    _bone(draw, view, (hip[0] - 32, hip[1]), body["foot_l"], 34, 16, cast["pants"])
    _bone(draw, view, (hip[0] + 32, hip[1]), body["foot_r"], 34, 16, cast["pants"])
    for foot in (body["foot_l"], body["foot_r"]):
        center = view.p(*foot)
        draw.ellipse((center[0] - view.s(22), center[1] - view.s(8), center[0] + view.s(26), center[1] + view.s(12)), fill=cast["shoes"])


def _torso(draw, view, body, cast) -> None:
    if body.get("forearms"):
        shape = [
            view.p(*body["shoulder_l"]),
            view.p(*body["shoulder_r"]),
            view.p(body["shoulder_r"][0] - 8, 1024),
            view.p(body["shoulder_l"][0] + 8, 1024),
        ]
        draw.polygon(shape, fill=cast["shirt"])
        return
    shape = [view.p(*body["shoulder_l"]), view.p(*body["shoulder_r"]), view.p(body["hip"][0] + 46, body["hip"][1]), view.p(body["hip"][0] - 46, body["hip"][1])]
    draw.polygon(shape, fill=cast["shirt"])
    if cast.get("vest"):
        inner = [
            view.p(body["shoulder_l"][0] + 18, body["shoulder_l"][1] + 20),
            view.p(body["shoulder_r"][0] - 18, body["shoulder_r"][1] + 20),
            view.p(body["hip"][0] + 24, body["hip"][1] - 10),
            view.p(body["hip"][0] - 24, body["hip"][1] - 10),
        ]
        draw.polygon(inner, fill=cast["vest"])
    if cast.get("apron"):
        apron = [
            view.p(body["shoulder_l"][0] + 16, body["shoulder_l"][1] + 36),
            view.p(body["shoulder_r"][0] - 10, body["shoulder_r"][1] + 36),
            view.p(body["hip"][0] + 34, body["hip"][1] + 8),
            view.p(body["hip"][0] - 34, body["hip"][1] + 8),
        ]
        draw.polygon(apron, fill=cast["apron"])
        pocket = view.p(body["hip"][0] + 36, body["hip"][1] - 36)
        draw.rectangle((pocket[0], pocket[1], pocket[0] + view.s(28), pocket[1] + view.s(22)), fill=(16, 96, 102))
        if body.get("view") == "back":
            knot = view.p((body["shoulder_l"][0] + body["shoulder_r"][0]) / 2, body["shoulder_l"][1] + 18)
            bow = view.s(16)
            draw.ellipse((knot[0] - bow * 2, knot[1] - bow, knot[0] - 2, knot[1] + bow), fill=cast["apron"])
            draw.ellipse((knot[0] + 2, knot[1] - bow, knot[0] + bow * 2, knot[1] + bow), fill=cast["apron"])
            draw.line((knot, view.p(body["hip"][0], body["hip"][1])), fill=(210, 206, 198), width=max(2, view.s(3)))
    elif not cast.get("vest"):
        placket = view.p(body["hip"][0], body["shoulder_l"][1] + 30)
        hem = view.p(body["hip"][0], body["hip"][1] - 20)
        draw.line((placket, hem), fill=(20, 70, 140), width=max(2, view.s(3)))


def _neck(draw, view, body, cast) -> None:
    head = body["head"]
    mid_x = (body["shoulder_l"][0] + body["shoulder_r"][0]) / 2
    mid_y = body["shoulder_l"][1]
    draw.polygon(
        (
            view.p(head[0] - 16, head[1] + 36),
            view.p(head[0] + 16, head[1] + 36),
            view.p(mid_x + 20, mid_y + 6),
            view.p(mid_x - 20, mid_y + 6),
        ),
        fill=cast["skin"],
    )


def _head(draw, view, scene, time, body, cast, viseme, mouth_open, mouth_width) -> None:
    center = view.p(*body["head"])
    rx = view.s(58 if cast["gender"] == "female" else 62)
    ry = view.s(70)
    hair = cast["hair"]
    if body.get("view") == "back":
        draw.ellipse((center[0] - rx - view.s(8), center[1] - ry - view.s(6), center[0] + rx + view.s(8), center[1] + ry), fill=hair)
        tail = view.p(body["head"][0], body["head"][1] + 78)
        draw.ellipse((tail[0] - view.s(18), tail[1] - view.s(10), tail[0] + view.s(18), tail[1] + view.s(64)), fill=hair)
        return
    if body.get("view") == "side":
        _side_head(draw, view, scene, time, body, cast, viseme, mouth_open, mouth_width)
        return
    if cast["hair_style"] == "ponytail":
        tie = view.p(body["head"][0] + 70, body["head"][1] + 20)
        draw.ellipse((tie[0] - view.s(22), tie[1] - view.s(16), tie[0] + view.s(46), tie[1] + view.s(70)), fill=hair)
    draw.ellipse((center[0] - rx - view.s(6), center[1] - ry - view.s(8), center[0] + rx + view.s(4), center[1] + view.s(8)), fill=hair)
    draw.ellipse((center[0] - rx, center[1] - ry + view.s(8), center[0] + rx, center[1] + ry), fill=cast["skin"])
    draw.ellipse((center[0] - rx, center[1] - ry, center[0] + rx, center[1] - view.s(8)), fill=hair)
    gaze = gaze_at(scene, time, body["who"])
    blink = blink_at(scene, time, body["who"])
    smile = smile_at(scene, time, body["who"])
    eye_y = center[1] - view.s(8)
    for side in (-1, 1):
        eye = (center[0] + side * view.s(24), eye_y)
        draw.ellipse((eye[0] - view.s(12), eye[1] - view.s(8), eye[0] + view.s(12), eye[1] + view.s(8)), fill=(248, 248, 246))
        pupil = (eye[0] + int(gaze[0] * view.s(10)), eye[1] + int(gaze[1] * view.s(8)))
        draw.ellipse((pupil[0] - view.s(5), pupil[1] - view.s(5), pupil[0] + view.s(5), pupil[1] + view.s(5)), fill=(42, 32, 28))
        lid = int(view.s(18) * blink)
        if lid:
            draw.rectangle((eye[0] - view.s(14), eye[1] - view.s(10), eye[0] + view.s(14), eye[1] - view.s(10) + lid), fill=cast["skin"])
        brow_y = eye[1] - view.s(18)
        draw.arc((eye[0] - view.s(14), brow_y, eye[0] + view.s(14), brow_y + view.s(12)), 200, 340, fill=hair, width=max(1, view.s(3)))
    _mouth(draw, view, center, viseme, smile, mouth_open, mouth_width)


def _side_head(draw, view, scene, time, body, cast, viseme, mouth_open, mouth_width) -> None:
    center = view.p(*body["head"])
    facing = 1 if body.get("facing", 1) >= 0 else -1
    hair = cast["hair"]
    ry = view.s(74)
    if cast["hair_style"] == "ponytail":
        tail = view.p(body["head"][0] - facing * 36, body["head"][1] + 24)
        draw.ellipse((tail[0] - view.s(20), tail[1] - view.s(8), tail[0] + view.s(22), tail[1] + view.s(86)), fill=hair)
        band = view.p(body["head"][0] - facing * 34, body["head"][1] + 18)
        draw.ellipse((band[0] - view.s(8), band[1] - view.s(6), band[0] + view.s(8), band[1] + view.s(6)), fill=(120, 64, 40))
    else:
        for bump, lift in ((-28, -8), (0, -18), (24, -6)):
            curl = view.p(body["head"][0] + facing * bump, body["head"][1] - 62 + lift)
            draw.ellipse((curl[0] - view.s(16), curl[1] - view.s(12), curl[0] + view.s(16), curl[1] + view.s(14)), fill=hair)
    draw.ellipse((center[0] - view.s(52), center[1] - ry - view.s(6), center[0] + view.s(44), center[1] + view.s(12)), fill=hair)
    face_x = center[0] + int(facing * view.s(8))
    draw.ellipse((face_x - view.s(38), center[1] - ry + view.s(12), face_x + view.s(34), center[1] + ry), fill=cast["skin"])
    draw.ellipse((center[0] - view.s(50), center[1] - ry, center[0] + view.s(34), center[1] - view.s(4)), fill=hair)
    ear = view.p(body["head"][0] - facing * 28, body["head"][1] + 6)
    draw.ellipse((ear[0] - view.s(8), ear[1] - view.s(12), ear[0] + view.s(8), ear[1] + view.s(14)), fill=cast["skin"])
    gaze = gaze_at(scene, time, body["who"])
    blink = blink_at(scene, time, body["who"])
    eye = (face_x + int(facing * view.s(8)), center[1] - view.s(10))
    draw.ellipse((eye[0] - view.s(11), eye[1] - view.s(9), eye[0] + view.s(11), eye[1] + view.s(9)), fill=(248, 248, 246))
    pupil = (eye[0] + int(facing * view.s(3) + gaze[0] * view.s(3)), eye[1] + int(gaze[1] * view.s(3)))
    draw.ellipse((pupil[0] - view.s(4), pupil[1] - view.s(4), pupil[0] + view.s(4), pupil[1] + view.s(4)), fill=(42, 32, 28))
    lid = int(view.s(18) * blink)
    if lid:
        draw.rectangle((eye[0] - view.s(12), eye[1] - view.s(10), eye[0] + view.s(12), eye[1] - view.s(10) + lid), fill=cast["skin"])
    brow = (eye[0], eye[1] - view.s(16))
    draw.arc((brow[0] - view.s(12), brow[1], brow[0] + view.s(12), brow[1] + view.s(10)), 200, 350, fill=hair, width=max(2, view.s(3)))
    nose = (face_x + int(facing * view.s(26)), center[1] + view.s(2))
    draw.polygon(
        (nose, (nose[0] - int(facing * view.s(12)), nose[1] + view.s(10)), (nose[0] - int(facing * view.s(2)), nose[1] + view.s(14))),
        fill=tuple(max(0, channel - 18) for channel in cast["skin"]),
    )
    if cast["gender"] == "male" and cast["hair_style"] != "ponytail":
        jaw = (face_x + int(facing * view.s(6)), center[1] + view.s(36))
        draw.ellipse((jaw[0] - view.s(22), jaw[1] - view.s(10), jaw[0] + view.s(18), jaw[1] + view.s(16)), fill=hair)
    _mouth(
        draw,
        view,
        (face_x + int(facing * view.s(6)), center[1]),
        viseme,
        smile_at(scene, time, body["who"]),
        mouth_open,
        mouth_width * 0.85,
    )


def _mouth(draw, view, center, viseme: str, smile: float, mouth_open: float, mouth_width: float) -> None:
    mouth = (center[0], center[1] + view.s(28) - int(smile * view.s(4)))
    shapes = {
        "rest": (0.05, 0.9),
        "MBP": (0.0, 0.62),
        "FV": (0.14, 0.5),
        "SS": (0.16, 1.25),
        "L": (0.38, 1.05),
        "AA": (0.95, 1.15),
        "EE": (0.34, 1.5),
        "OH": (0.78, 0.72),
        "OO": (0.42, 0.42),
    }
    openness, width = shapes.get(viseme, (mouth_open, mouth_width))
    if viseme == "rest" and mouth_open > 0:
        openness = mouth_open
        width = mouth_width
    mouth_w = max(view.s(6), int(view.s(15) * width))
    mouth_h = max(view.s(2), int(view.s(6) + openness * view.s(18)))
    if openness < 0.08:
        draw.arc(
            (mouth[0] - mouth_w, mouth[1] - view.s(6), mouth[0] + mouth_w, mouth[1] + view.s(8)),
            15,
            165,
            fill=(150, 72, 74),
            width=max(2, view.s(3)),
        )
        return
    draw.ellipse((mouth[0] - mouth_w, mouth[1] - mouth_h // 2, mouth[0] + mouth_w, mouth[1] + mouth_h // 2), fill=(92, 36, 42))
    if viseme in {"AA", "OH", "EE", "L"}:
        draw.ellipse(
            (mouth[0] - int(mouth_w * 0.72), mouth[1] - mouth_h // 2, mouth[0] + int(mouth_w * 0.72), mouth[1] - mouth_h // 2 + max(2, int(mouth_h * 0.38))),
            fill=(244, 232, 228),
        )


def _bone(draw, view, start, end, start_w: float, end_w: float, fill) -> None:
    ax, ay = start
    bx, by = end
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy) or 1
    px, py = -dy / length, dx / length
    draw.polygon(
        (
            view.p(ax + px * start_w, ay + py * start_w),
            view.p(ax - px * start_w, ay - py * start_w),
            view.p(bx - px * end_w, by - py * end_w),
            view.p(bx + px * end_w, by + py * end_w),
        ),
        fill=fill,
    )


def _objects(draw, view, scene, time, prop) -> dict:
    if prop["id"] == "cup":
        _cup(draw, view, prop)
    elif prop["id"] == "jacket":
        _jacket(draw, view, prop["xy"])
    elif prop["id"] == "ticket":
        _ticket(draw, view, prop["xy"])
    else:
        _ticket(draw, view, prop["xy"], fill=(196, 164, 96))
    if prop.get("pen"):
        hand = skeleton(scene, time, "server")["hand_r"]
        tip = view.p(hand[0] - 16, hand[1] + 28)
        base = view.p(*hand)
        draw.line((*base, *tip), fill=(36, 92, 170), width=view.s(5))
    if prop.get("pitcher"):
        _pitcher(draw, view, prop["pitcher"], prop.get("tilt") or 0.0)
    if prop.get("steam"):
        _steam(draw, view, prop["xy"], time, prop["steam"])
    return prop


def _cup(draw, view, prop) -> None:
    x, y = prop["xy"]
    top = view.p(x, y - 48)
    left = view.p(x - 22, y)
    right = view.p(x + 22, y)
    rim = view.s(24)
    draw.polygon((view.p(x - 16, y - 46), view.p(x + 16, y - 46), right, left), fill=(246, 246, 244))
    draw.ellipse((top[0] - rim, top[1] - view.s(8), top[0] + rim, top[1] + view.s(8)), fill=(252, 252, 250))
    if prop.get("fill", 0) > 0.05:
        coffee = (92, 58, 36)
        inset = int(rim * (1 - 0.45 * prop["fill"]))
        draw.ellipse((top[0] - rim + 3, top[1] - view.s(5), top[0] + rim - 3, top[1] + view.s(5)), fill=coffee)
        if inset:
            pass
    handle = view.p(x + 18, y - 24)
    draw.arc((handle[0] - view.s(6), handle[1] - view.s(12), handle[0] + view.s(16), handle[1] + view.s(16)), 300, 80, fill=(210, 210, 208), width=view.s(4))


def _pitcher(draw, view, point, tilt: float) -> None:
    x, y = point
    spout = view.p(x - 36 * tilt, y + 10 + 28 * tilt)
    body = [view.p(x - 16, y - 36), view.p(x + 18, y - 30), view.p(x + 14, y + 8), view.p(x - 14, y + 10)]
    draw.polygon(body, fill=(186, 192, 196))
    draw.line((*view.p(x + 10, y - 20), *spout), fill=(170, 176, 180), width=view.s(6))
    if tilt > 0.35:
        draw.line((*spout, *view.p(x - 20, y + 70)), fill=(230, 236, 238), width=view.s(3))


def _steam(draw, view, base, time: float, amount: float) -> None:
    for index in range(3):
        rise = (time * 36 + index * 22) % 64
        puff = view.p(base[0] + index * 8 - 8, base[1] - 70 - rise)
        radius = view.s(8 + index * 2)
        shade = int(200 + 30 * amount)
        draw.ellipse((puff[0] - radius, puff[1] - radius // 2, puff[0] + radius, puff[1] + radius // 2), fill=(shade, shade, shade))


def _jacket(draw, view, point) -> None:
    x, y = point
    cloth = (28, 44, 92)
    hook = view.p(x, y - 78)
    neck = view.p(x, y - 28)
    draw.arc((hook[0] - view.s(10), hook[1] - view.s(16), hook[0] + view.s(10), hook[1] + view.s(4)), 200, 340, fill=(80, 80, 84), width=view.s(3))
    draw.line((*hook, *neck), fill=(80, 80, 84), width=view.s(4))
    draw.polygon((view.p(x - 18, y - 30), view.p(x + 18, y - 30), view.p(x + 8, y - 8), view.p(x - 8, y - 8)), fill=(18, 28, 64))
    draw.polygon(
        (view.p(x - 28, y - 16), view.p(x + 28, y - 16), view.p(x + 22, y + 78), view.p(x - 22, y + 78)),
        fill=cloth,
    )
    draw.polygon((view.p(x - 28, y - 8), view.p(x - 58, y + 8), view.p(x - 48, y + 62), view.p(x - 16, y + 40)), fill=cloth)
    draw.polygon((view.p(x + 28, y - 8), view.p(x + 58, y + 8), view.p(x + 48, y + 62), view.p(x + 16, y + 40)), fill=cloth)


def _ticket(draw, view, point, fill=(244, 232, 196)) -> None:
    x, y = point
    draw.rounded_rectangle((*view.p(x - 28, y - 16), *view.p(x + 28, y + 18)), radius=view.s(4), fill=fill)
    draw.rectangle((*view.p(x - 16, y - 6), *view.p(x + 16, y - 1)), fill=(40, 40, 40))
