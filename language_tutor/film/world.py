"""One continuous place, with people and objects that stay where they were put.

A café, a shop, and a ticket window share the same idea. Each layout names
where the counter is, who stands on which side, and which object the scene
owns. The ritual then moves that object from the spoken beats: a first
question is a close-up, a later action that needs the counter stays wide,
and a handover is the last thank-you rather than a line in the middle.
"""

from __future__ import annotations

import math

from language_tutor.direction.scene import scene_kind

_PRICE = ("quanto costa", "how much", "prezzo", "price", "costa", "euro", "euros")


def layout_kind(setting: str, topic: str = "") -> str:
    found = scene_kind(setting, topic)
    return {
        "cup": "cafe",
        "menu": "cafe",
        "bill": "cafe",
        "jacket": "shop",
        "ticket": "station",
        "platform": "station",
        "key": "counter",
        "map": "station",
    }.get(found, "counter")


def server_voice(language: str, role: str, setting: str = "", topic: str = "") -> str | None:
    """The café server is the woman behind the counter. Other counters keep the default voice."""
    if language == "it" and role in {"local", "teacher"} and layout_kind(setting, topic) == "cafe":
        return "it-IT-ElsaNeural"
    return None


def compile_scene(setting: str, topic: str, beats: list[dict], jobs: list[dict]) -> dict:
    kind = layout_kind(setting, topic)
    layout = _layout(kind)
    named = scene_kind(setting, topic)
    if named == "key":
        layout["prop"] = "key"
        layout["start"] = (700, 980)
        layout["server_hand"] = (640, 1000)
        layout["hold"] = (430, 1140)
    by_shot = {int(beat.get("shot_id", 0)): beat for beat in beats}
    spans = []
    clock = 0.0
    for job in jobs:
        seconds = float(job["seconds"])
        shot_id = int(job["shot_id"])
        beat = by_shot.get(shot_id, {})
        speaker = _who(str(job.get("speaker") or beat.get("speaker") or ""))
        spans.append(
            {
                "shot_id": shot_id,
                "t0": clock,
                "t1": clock + seconds,
                "seconds": seconds,
                "speaker": speaker,
                "voice": str(job.get("voice") or ""),
                "purpose": str(beat.get("purpose") or ""),
            }
        )
        clock += seconds
    scene = {
        "kind": kind,
        "setting": setting,
        "topic": topic,
        "layout": layout,
        "spans": spans,
        "duration": clock,
        "marks": {},
    }
    scene["marks"] = _marks(scene)
    return scene


def apply_executed(beats: list[dict], scene: dict) -> None:
    """Record the camera and object phase the film actually draws."""
    mids = {}
    for span in scene["spans"]:
        mids[span["shot_id"]] = (span["t0"] + span["t1"]) / 2
    for beat in beats:
        mid = mids.get(int(beat.get("shot_id", -1)))
        if mid is None:
            continue
        name = camera_at(scene, mid)
        beat["executed_camera"] = name
        beat["camera"] = "close" if name.startswith("close") else "wide"
        beat["object_phase"] = phase_at(scene, mid)


def camera_at(scene: dict, time: float) -> str:
    marks = scene["marks"]
    if _inside(time, marks.get("close_server")):
        return "close_server"
    if _inside(time, marks.get("close_visitor")):
        return "close_visitor"
    return "wide"


def phase_at(scene: dict, time: float) -> str:
    marks = scene["marks"]
    if "handoff" in marks and time >= marks["handoff"][0]:
        return "handoff" if time <= marks["handoff"][1] else "done"
    if "attend" in marks and time >= marks["attend"][0]:
        return "attend"
    if "pour" in marks and marks["pour"][0] <= time <= marks["pour"][1]:
        return "pour"
    if "turn" in marks and marks["turn"][0] <= time < marks.get("pour", (1e9, 1e9))[0]:
        return "turn"
    if "show" in marks and time >= marks["show"][0]:
        if "offer" in marks and time >= marks["offer"][0]:
            return "handoff" if time <= marks["offer"][1] else "done"
        return "show"
    if "place" in marks and time < marks["place"][0]:
        return "hold"
    if "place" in marks and time < marks["place"][1]:
        return "place"
    return "counter"


def prop_at(scene: dict, time: float) -> dict:
    phase = phase_at(scene, time)
    if scene["kind"] == "cafe":
        return _cup(scene, time, phase)
    return _handed_item(scene, time, phase)


def lean_at(scene: dict, time: float) -> float:
    if scene["kind"] != "cafe":
        return 0.0
    marks = scene["marks"]
    if "place" not in marks or time < marks["place"][0]:
        return 0.0
    if time < marks["place"][1]:
        return _window(time, marks["place"])
    if "handoff" in marks and time > marks["handoff"][1]:
        return 0.25
    return 1.0


def turn_at(scene: dict, time: float) -> float:
    if scene["kind"] != "cafe":
        return 0.0
    marks = scene["marks"]
    if "turn" not in marks or time < marks["turn"][0]:
        return 0.0
    if time <= marks["turn"][1]:
        return _window(time, marks["turn"])
    if "pour" in marks:
        return max(0.0, 1.0 - _window(time, (marks["pour"][0], marks["pour"][0] + 0.45)))
    return 0.0


def prop_jump(scene: dict, step: float = 0.1) -> float:
    """Largest world-space step of the main object. A teleport shows up here."""
    if scene["duration"] <= 0:
        return 0.0
    worst = 0.0
    previous = None
    time = 0.0
    while time <= scene["duration"] + 1e-6:
        point = prop_at(scene, min(time, scene["duration"]))["xy"]
        if previous is not None:
            worst = max(worst, math.hypot(point[0] - previous[0], point[1] - previous[1]))
        previous = point
        time += step
    return worst


def span_at(scene: dict, time: float) -> dict | None:
    for span in scene["spans"]:
        if span["t0"] <= time < span["t1"]:
            return span
    return scene["spans"][-1] if scene["spans"] else None


def smile_at(scene: dict, time: float, who: str) -> float:
    phase = phase_at(scene, time)
    if phase in {"handoff", "done"}:
        return 0.85 if who == "visitor" else 0.6
    span = span_at(scene, time)
    role = "learner" if who == "visitor" else "teacher"
    if span and span.get("purpose") in {"thanks", "welcome"} and span.get("speaker") == role:
        return 0.65
    if who == "server" and span and span.get("purpose") in {"question", "welcome"}:
        return 0.4
    return 0.12


def gaze_at(scene: dict, time: float, who: str) -> tuple[float, float]:
    phase = phase_at(scene, time)
    if phase in {"pour", "attend"}:
        return ((-0.1, 0.7) if who == "server" else (0.35, 0.35))
    if phase == "turn" and who == "server":
        return (0.9, 0.05)
    if who == "visitor":
        return (0.42, 0.0)
    return (-0.48, 0.0)


def blink_at(scene: dict, time: float, who: str) -> float:
    offset = 0.4 if who == "visitor" else 1.8
    natural = _blink(time + offset)
    marks = scene["marks"]
    extra = 0.0
    if who == "visitor" and _inside(time, marks.get("close_visitor")):
        extra = _blink_hit(time, marks["close_visitor"][0] + 0.28)
    if who == "server" and _inside(time, marks.get("close_server")):
        extra = _blink_hit(time, marks["close_server"][0] + 0.55)
    return max(natural, extra)


def nod_at(scene: dict, time: float, who: str) -> float:
    span = span_at(scene, time)
    if span is None or not span.get("speaker"):
        return 0.0
    listener = "teacher" if span["speaker"] == "learner" else "learner"
    role = "learner" if who == "visitor" else "teacher"
    if role != listener:
        return 0.0
    start = max(0.35, span["seconds"] * 0.32)
    local = time - span["t0"]
    if local < start or local > start + 0.5:
        return 0.0
    return -18 * math.sin((local - start) / 0.5 * math.pi)


def _speaks(scene: dict, time: float, who: str) -> bool:
    span = span_at(scene, time)
    if span is None:
        return False
    role = "learner" if who == "visitor" else "teacher"
    return span.get("speaker") == role


def _wave(scene: dict, time: float, who: str) -> float:
    if not _speaks(scene, time, who):
        return 0.0
    span = span_at(scene, time)
    local = time - float(span["t0"])
    return math.sin(local * 6.4)


def skeleton(scene: dict, time: float, who: str) -> dict:
    prop = prop_at(scene, time)
    phase = phase_at(scene, time)
    nod = nod_at(scene, time, who) + math.sin(time * 2.1 + (0.0 if who == "visitor" else 1.4)) * 3
    if _speaks(scene, time, who) and phase not in {"turn", "pour"}:
        nod += math.sin(time * 7.2) * 8
    wave = _wave(scene, time, who)
    if who == "visitor":
        return _visitor(lean_at(scene, time), nod, phase, prop, wave)
    return _server(turn_at(scene, time), nod, phase, prop, wave)


def head_point(scene: dict, time: float, who: str) -> tuple[float, float]:
    return skeleton(scene, time, who)["head"]


def view_rect(scene: dict, time: float) -> tuple[float, float, float, float]:
    name = camera_at(scene, time)
    if name == "wide":
        return (0.0, 0.0, 1080.0, 1920.0)
    who = "server" if name == "close_server" else "visitor"
    head = head_point(scene, time, who)
    height = 1080.0
    width = height * (1080.0 / 1920.0)
    # Keep the other person outside the close-up. The counter stays in the frame.
    anchor = 0.34 if who == "server" else 0.62
    left = head[0] - width * anchor
    top = head[1] - height * 0.30
    counter = scene["layout"]["counter_y"]
    if top + height < counter + 60:
        top = counter + 90 - height
    left = max(-30.0, min(left, 1080.0 - width + 30.0))
    top = max(-10.0, min(top, 1920.0 - height + 10.0))
    return (left, top, width, height)


def _marks(scene: dict) -> dict:
    spoken = [span for span in scene["spans"] if span["speaker"]]
    marks: dict[str, tuple[float, float]] = {}
    visitors = [span for span in spoken if span["speaker"] == "learner"]
    servers = [span for span in spoken if span["speaker"] == "teacher"]
    questions = [span for span in servers if "?" in span["voice"] or span["purpose"] == "question"]
    if questions:
        marks["close_server"] = (questions[0]["t0"], questions[0]["t1"])
        reply = next((span for span in visitors if span["t0"] >= questions[0]["t1"] - 0.01), None)
        if reply is not None:
            marks["close_visitor"] = (reply["t0"], reply["t1"])
    if scene["kind"] == "cafe":
        _cafe_marks(marks, spoken, visitors, servers)
    else:
        _show_marks(marks, spoken)
    return marks


def _cafe_marks(marks: dict, spoken: list[dict], visitors: list[dict], servers: list[dict]) -> None:
    if visitors:
        start = visitors[0]["t0"] + 0.15
        finish = min(visitors[0]["t1"] - 0.05, start + 1.05)
        if finish <= start:
            finish = start + 0.4
        marks["place"] = (start, finish)
    made = [span for span in servers if _prepares(span["voice"])]
    if not made:
        made = [span for span in servers if span["purpose"] == "present_item" and not _priced(span["voice"]) and "?" not in span["voice"]]
    if made:
        begin = made[0]["t0"]
        length = max(1.6, made[0]["t1"] - begin)
        turn_for = min(1.7, length * 0.55)
        marks["turn"] = (begin, begin + turn_for)
        marks["pour"] = (begin + turn_for - 0.12, max(begin + turn_for + 0.45, made[0]["t1"] - 0.08))
    if len(made) > 1:
        marks["attend"] = (made[1]["t0"], made[1]["t1"])
    if spoken and spoken[-1]["purpose"] == "thanks":
        start = spoken[-1]["t0"] + 0.15
        marks["handoff"] = (start, min(spoken[-1]["t1"] - 0.05, start + 1.35))


def _show_marks(marks: dict, spoken: list[dict]) -> None:
    shown = [span for span in spoken if span["purpose"] == "present_item"]
    if shown:
        start = shown[0]["t0"]
        marks["show"] = (start, min(shown[0]["t1"], start + 0.8))
    if spoken and spoken[-1]["speaker"] == "learner":
        start = spoken[-1]["t0"] + 0.2
        marks["offer"] = (start, min(spoken[-1]["t1"] - 0.05, start + 1.1))


def _cup(scene: dict, time: float, phase: str) -> dict:
    layout = scene["layout"]
    start, rest, hold = layout["start"], layout["rest"], layout["hold"]
    marks = scene["marks"]
    item = {
        "id": "cup",
        "xy": rest,
        "owner": "counter",
        "fill": 0.0,
        "steam": 0.0,
        "pitcher": None,
        "pen": False,
        "tilt": 0.0,
    }
    poured = "pour" in marks and time > marks["pour"][1]
    if phase == "hold":
        item.update(xy=start, owner="visitor", pen=True)
    elif phase == "place":
        item.update(xy=_mix(start, rest, _window(time, marks["place"])), owner="moving", pen=True)
    elif phase == "turn":
        item.update(pen=False)
    elif phase == "pour":
        amount = _window(time, marks["pour"])
        item.update(
            fill=amount,
            steam=1.0 if amount > 0.12 else 0.0,
            pitcher=_mix(layout["pitcher_back"], layout["pitcher_pour"], min(1.0, amount + 0.35)),
            tilt=amount,
        )
    elif phase == "attend":
        item.update(
            fill=1.0,
            steam=0.35,
            pitcher=_mix(layout["pitcher_down"], layout["pitcher_low"], _window(time, (marks["attend"][0], marks["attend"][0] + 0.45))),
            tilt=0.2,
        )
    elif phase == "handoff":
        amount = _window(time, marks["handoff"])
        item.update(
            xy=_mix(rest, hold, amount),
            owner="visitor" if amount >= 0.92 else "moving",
            fill=1.0,
            pitcher=layout["pitcher_down"],
        )
    elif phase == "done":
        item.update(xy=hold, owner="visitor", fill=1.0, pitcher=layout["pitcher_down"])
    else:
        item.update(fill=1.0 if poured else 0.0, steam=0.15 if poured else 0.0, pen=not poured)
        if poured:
            item["pitcher"] = layout["pitcher_down"]
    return item


def _handed_item(scene: dict, time: float, phase: str) -> dict:
    layout = scene["layout"]
    rack, shown, held = layout["start"], layout["server_hand"], layout["hold"]
    marks = scene["marks"]
    item = {"id": layout["prop"], "xy": rack, "owner": "rest", "fill": 0.0, "steam": 0.0, "pitcher": None, "pen": False, "tilt": 0.0}
    if "show" in marks and time >= marks["show"][0]:
        item.update(xy=_mix(rack, shown, _window(time, marks["show"])), owner="server")
    if "offer" in marks and time >= marks["offer"][0]:
        amount = _window(time, marks["offer"])
        item.update(xy=_mix(shown if "show" in marks else rack, held, amount), owner="visitor" if amount >= 0.92 else "moving")
    if phase == "done":
        item.update(xy=held, owner="visitor")
    return item


def _visitor(lean: float, nod: float, phase: str, prop: dict, wave: float = 0.0) -> dict:
    shift = lean
    body = {
        "who": "visitor",
        "view": "side",
        "facing": 1,
        "back": False,
        "head": (340 + 50 * shift, 900 + 48 * shift + nod),
        "shoulder_l": (230 + 16 * shift, 990 + 8 * shift),
        "shoulder_r": (420 + 8 * shift, 988 + 8 * shift),
        "hip": (320 + 8 * shift, 1240),
        "foot_l": (250, 1760),
        "foot_r": (390, 1760),
        "hand_l": _visitor_hand("l", shift, phase, prop),
        "hand_r": _visitor_hand("r", shift, phase, prop),
    }
    if lean > 0.45 and phase not in {"handoff", "done", "hold", "place"}:
        # Both forearms lie on the counter, with the cup between them.
        body["elbow_l"] = (210, 1036)
        body["hand_l"] = (470, 1036)
        body["elbow_r"] = (430, 1092)
        body["hand_r"] = (760, 1092)
        body["forearms"] = True
    elif phase in {"hold", "counter"} and wave > 0.2:
        lift = 70 + 100 * wave
        body["elbow_r"] = (400, 1080)
        body["hand_r"] = (470, 1160 - lift)
    return body


def _visitor_hand(side: str, lean: float, phase: str, prop: dict) -> tuple[float, float]:
    cup = prop["xy"]
    if phase in {"handoff", "done"} or (prop.get("owner") == "visitor" and phase == "hold"):
        if phase in {"handoff", "done"}:
            return (cup[0] - 58, cup[1] + 22) if side == "l" else (cup[0] + 58, cup[1] + 22)
        if side == "r":
            return cup
    if phase == "place" and side == "r":
        return cup
    if lean > 0.45:
        return (360, 1032) if side == "l" else (470, 1032)
    return (240, 1260) if side == "l" else (400, 1210)


def _server(turn: float, nod: float, phase: str, prop: dict, wave: float = 0.0) -> dict:
    if phase == "pour":
        back = False
        side = True
        slide = 28.0
        facing = -1
    else:
        back = phase == "turn" and turn > 0.42
        side = not back
        slide = 112 * turn
        facing = -1
    body = {
        "who": "server",
        "view": "back" if back else "side" if side else "front",
        "facing": facing,
        "back": back,
        "head": (748 + slide, 790 + nod),
        "shoulder_l": (676 + slide, 872),
        "shoulder_r": (836 + slide, 870),
        "hip": (756 + slide, 1088),
        "foot_l": (720 + slide, 1320),
        "foot_r": (830 + slide, 1320),
        "hand_l": _server_hand("l", phase, prop, turn, back),
        "hand_r": _server_hand("r", phase, prop, turn, back),
    }
    if not back and phase in {"counter", "hold"} and wave > 0.2:
        body["elbow_l"] = (700 + slide, 960)
        body["hand_l"] = (640 + slide, 1000 - 36 * wave)
    return body


def _server_hand(side: str, phase: str, prop: dict, turn: float, back: bool = False) -> tuple[float, float]:
    if back:
        return (930, 760) if side == "l" else (1020, 690)
    if phase == "pour" and side == "r" and prop.get("pitcher"):
        return prop["pitcher"]
    if phase == "attend" and side == "r" and prop.get("pitcher"):
        return prop["pitcher"]
    if phase == "handoff" and side == "r":
        cup = prop["xy"]
        return (cup[0] + 70, cup[1] - 16)
    if phase == "turn":
        return (860, 900) if side == "l" else (940, 820)
    if phase == "show" and side == "r":
        return prop["xy"]
    if side == "r" and prop.get("pen"):
        return (830, 990)
    return (700 + 16 * turn, 1004) if side == "l" else (850, 996)


def _layout(kind: str) -> dict:
    if kind == "shop":
        return _shop()
    if kind == "station":
        return _station()
    if kind == "counter":
        return _counter()
    return _cafe()


def _cafe() -> dict:
    return {
        "prop": "cup",
        "features": "cafe",
        "counter_y": 1040,
        "start": (390, 1240),
        "rest": (520, 1036),
        "hold": (445, 1165),
        "server_hand": (650, 980),
        "pitcher_back": (900, 800),
        "pitcher_pour": (590, 930),
        "pitcher_low": (650, 970),
        "pitcher_down": (680, 1028),
        "cast": {
            "visitor": {
                "gender": "male",
                "shirt": (36, 104, 196),
                "pants": (198, 176, 136),
                "hair": (52, 34, 28),
                "skin": (214, 166, 130),
                "shoes": (96, 64, 42),
                "apron": None,
                "hair_style": "short",
            },
            "server": {
                "gender": "female",
                "shirt": (246, 244, 238),
                "pants": (48, 52, 60),
                "hair": (176, 88, 50),
                "skin": (232, 188, 160),
                "shoes": (40, 40, 44),
                "apron": (22, 128, 134),
                "hair_style": "ponytail",
            },
        },
    }


def _shop() -> dict:
    layout = _cafe()
    layout.update(
        {
            "prop": "jacket",
            "features": "shop",
            "start": (760, 780),
            "rest": (760, 780),
            "server_hand": (620, 1008),
            "hold": (430, 1120),
        }
    )
    layout["cast"] = {
        "visitor": {
            "gender": "male",
            "shirt": (232, 226, 214),
            "pants": (52, 58, 72),
            "hair": (64, 44, 32),
            "skin": (214, 166, 130),
            "shoes": (70, 48, 36),
            "apron": None,
            "hair_style": "short",
        },
        "server": {
            "gender": "male",
            "shirt": (244, 244, 246),
            "pants": (42, 46, 58),
            "hair": (36, 28, 24),
            "skin": (206, 164, 132),
            "shoes": (48, 36, 30),
            "apron": None,
            "vest": (38, 44, 58),
            "hair_style": "short",
        },
    }
    return layout


def _station() -> dict:
    layout = _cafe()
    layout.update(
        {
            "prop": "ticket",
            "features": "station",
            "start": (690, 960),
            "rest": (690, 960),
            "server_hand": (690, 960),
            "hold": (420, 1140),
        }
    )
    layout["cast"]["visitor"] = {
        "gender": "male",
        "shirt": (46, 110, 96),
        "pants": (54, 58, 66),
        "hair": (40, 32, 28),
        "skin": (214, 166, 130),
        "shoes": (60, 44, 34),
        "apron": None,
        "hair_style": "short",
    }
    layout["cast"]["server"] = {
        "gender": "male",
        "shirt": (28, 58, 112),
        "pants": (28, 36, 64),
        "hair": (30, 26, 24),
        "skin": (220, 178, 146),
        "shoes": (24, 24, 28),
        "apron": None,
        "hair_style": "short",
    }
    return layout


def _counter() -> dict:
    layout = _shop()
    layout["features"] = "counter"
    layout["prop"] = "item"
    return layout


def _priced(text: str) -> bool:
    folded = text.casefold()
    return any(word in folded for word in _PRICE)


def _prepares(text: str) -> bool:
    folded = text.casefold()
    return any(word in folded for word in ("prepar", "subito", "prepare"))


def _who(name: str) -> str:
    if name == "learner":
        return "learner"
    if name in {"teacher", "local"}:
        return "teacher"
    return ""


def _inside(time: float, span: tuple[float, float] | None) -> bool:
    return span is not None and span[0] <= time < span[1]


def _window(time: float, span: tuple[float, float] | None) -> float:
    if not span:
        return 0.0
    start, end = span
    if end <= start:
        return 1.0 if time >= start else 0.0
    amount = max(0.0, min(1.0, (time - start) / (end - start)))
    return amount * amount * (3 - 2 * amount)


def _mix(start: tuple[float, float], end: tuple[float, float], amount: float) -> tuple[float, float]:
    return (start[0] + (end[0] - start[0]) * amount, start[1] + (end[1] - start[1]) * amount)


def _blink(time: float) -> float:
    cycle = time % 3.6
    if cycle < 0.07:
        return cycle / 0.07
    if cycle < 0.15:
        return 1 - (cycle - 0.07) / 0.08
    return 0.0


def _blink_hit(time: float, at: float) -> float:
    gap = abs(time - at)
    if gap > 0.12:
        return 0.0
    return 1 - gap / 0.12
