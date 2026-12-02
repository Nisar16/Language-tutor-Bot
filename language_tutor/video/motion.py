"""Move the people while a line is spoken.

The speaker's mouth opens with the voice. A close-up stays on that person.
A shared shot keeps both of them, and they lean toward a price or a drink
when the line is about it. The listener nods once. The camera cuts; it does
not zoom through the line.
"""

from __future__ import annotations

import array
import math
import subprocess
import wave
from pathlib import Path
from tempfile import NamedTemporaryFile

from dataclasses import replace

from language_tutor.render.cartoon import paint_3d, paint_cartoon, paint_cinematic
from language_tutor.render.overlays import draw_hook, draw_price, price_euros
from language_tutor.schema import Lesson, Shot
from language_tutor.video.assemble import LEAD_IN, _run, _tool

_PAINT = {
    "3d": paint_3d,
    "2d_cartoon": paint_cartoon,
    "cinematic": paint_cinematic,
}
_FPS = 30
# Quiet and loud mouth shapes. The talking picture is already a little open,
# so a quiet moment returns toward closed instead of pasting a new face.
_MOUTH = {
    "learner_talk": (0.45, 1.0),
    "teacher_talk": (0.0, 0.62),
}


def animate_segment(
    lesson: Lesson,
    shot: Shot,
    style: str,
    voice: str,
    audio: Path | None,
    seconds: float,
    destination: Path,
    width: int,
    height: int,
    direction: dict | None = None,
) -> None:
    paint = _PAINT.get(style)
    if paint is None:
        raise RuntimeError(f"This look cannot be animated: {style}.")
    count = max(1, int(round(seconds * _FPS)))
    levels = speech_levels(audio, count, _FPS, LEAD_IN) if audio is not None else [0.0] * count
    speaker = _speaker(shot.speaker)
    command = _encoder(audio, seconds, destination, width, height)
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert process.stdin is not None
    try:
        for index, level in enumerate(levels):
            frame = _frame(paint, lesson, shot, voice, speaker, level, index / _FPS, seconds, direction)
            rgb = frame.convert("RGB")
            if rgb.size != (width, height):
                rgb = rgb.resize((width, height))
            process.stdin.write(rgb.tobytes())
    finally:
        process.stdin.close()
    error = process.stderr.read() if process.stderr is not None else b""
    code = process.wait()
    if code != 0:
        detail = error.decode("utf-8", errors="replace").strip().splitlines()
        message = detail[-1][:200] if detail else "ffmpeg failed"
        raise RuntimeError(message)


def speech_levels(path: Path, count: int, fps: int, lead: float) -> list[float]:
    pcm, rate = _pcm(path)
    if not pcm or rate <= 0:
        return [0.0] * count
    hop = max(1, int(rate / fps))
    raw: list[float] = []
    for index in range(count):
        start = int((index / fps - lead) * rate)
        if start < 0:
            raw.append(0.0)
            continue
        end = min(len(pcm), start + hop)
        if end <= start:
            raw.append(0.0)
            continue
        energy = sum(sample * sample for sample in pcm[start:end]) / (end - start)
        raw.append(math.sqrt(energy))
    peak = sorted(raw)[min(len(raw) - 1, int(len(raw) * 0.9))]
    if peak <= 1:
        return [0.0] * count
    smoothed: list[float] = []
    previous = 0.0
    for value in raw:
        target = min(1.0, value / peak)
        follow = 0.62 if target > previous else 0.34
        previous = previous + (target - previous) * follow
        smoothed.append(previous)
    return smoothed


def _frame(paint, lesson: Lesson, shot: Shot, voice: str, speaker: str, level: float, time: float, seconds: float, direction: dict | None):
    plan = direction or {}
    camera = str(plan.get("camera") or "two")
    quiet = 4 if camera == "close" else 8
    learner_bob = int(round(math.sin(time * 2.4) * quiet))
    teacher_bob = int(round(math.sin(time * 2.1 + 1.3) * (quiet - 1)))
    learner_x = _lean(plan, "learner", speaker, time)
    teacher_x = _lean(plan, "teacher", speaker, time)
    learner_bob += _nod(plan, "learner", time, seconds)
    teacher_bob += _nod(plan, "teacher", time, seconds)
    mouths = {}
    shown = shot
    skip_card = False
    if shot.kind == "establish" or camera == "wide":
        shown = replace(shot, kind="dialogue", speaker="", on_screen_text="") if shot.kind == "establish" else shot
        if shot.kind == "establish":
            voice = ""
            speaker = ""
            skip_card = True
            camera = "wide"
    if speaker == "learner":
        mouths["learner"] = _openness("learner_talk", level)
    elif speaker == "teacher":
        mouths["teacher"] = _openness("teacher_talk", level)
    image = paint(
        lesson,
        shown,
        voice,
        shifts={"learner": (learner_x, learner_bob), "teacher": (teacher_x, teacher_bob)},
        mouths=mouths,
        skip_card=skip_card,
        camera=camera,
    )
    if shot.kind == "establish":
        draw_hook(image)
        draw_price(image, 70, x=760, y=220)
        return image
    euros = price_euros(voice) if camera != "close" else None
    if euros is not None:
        draw_price(image, euros)
    return image


def _lean(plan: dict, role: str, speaker: str, time: float) -> int:
    """Lean toward the other person, or toward the thing this line is about."""
    if not speaker:
        return 0
    gaze = plan.get("speaker_gaze" if role == speaker else "listener_gaze") or "listener"
    if gaze == "object":
        amount = int(round(18 * min(1.0, time / 0.4)))
        return amount if role == "learner" else -amount
    if role != speaker:
        return 0
    amount = 16 if plan.get("camera") == "close" else 8
    return amount if role == "learner" else -amount


def _nod(plan: dict, role: str, time: float, seconds: float) -> int:
    """The listener nods once while the other person is speaking. The speaker does not nod along."""
    if plan.get("listener") != role:
        return 0
    start = min(0.35, seconds * 0.2)
    if not start <= time <= start + 0.45:
        return 0
    return int(round(-7 * math.sin((time - start) / 0.45 * math.pi)))


def _openness(pose: str, level: float) -> float:
    closed, wide = _MOUTH.get(pose, (0.35, 1.0))
    return closed + (wide - closed) * max(0.0, min(1.0, level))


def _speaker(name: str | None) -> str:
    if name == "learner":
        return "learner"
    if name in {"teacher", "local"}:
        return "teacher"
    return ""


def _pcm(path: Path) -> tuple[array.array, int]:
    with NamedTemporaryFile(suffix=".wav", delete=False) as handle:
        wav_path = Path(handle.name)
    try:
        _run(
            [
                _tool("ffmpeg"),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(path),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(wav_path),
            ]
        )
        with wave.open(str(wav_path), "rb") as wav:
            rate = wav.getframerate()
            samples = array.array("h")
            samples.frombytes(wav.readframes(wav.getnframes()))
        return samples, rate
    finally:
        wav_path.unlink(missing_ok=True)


def _encoder(audio: Path | None, seconds: float, destination: Path, width: int, height: int) -> list[str]:
    command = [
        _tool("ffmpeg"),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(_FPS),
        "-i",
        "pipe:0",
    ]
    if audio is None:
        command.extend(
            [
                "-f",
                "lavfi",
                "-t",
                f"{seconds:.2f}",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
            ]
        )
    else:
        command.extend(["-i", str(audio)])
    command.extend(
        [
            "-t",
            f"{seconds:.2f}",
            "-vf",
            "format=yuv420p,fps=30",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-tune",
            "stillimage",
            "-pix_fmt",
            "yuv420p",
            "-r",
            "30",
            "-fps_mode",
            "cfr",
            "-video_track_timescale",
            "30000",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-ar",
            "48000",
            "-ac",
            "2",
        ]
    )
    if audio is not None:
        insert = command.index("-c:v")
        command[insert:insert] = ["-af", f"adelay={int(LEAD_IN * 1000)}:all=1,apad=whole_dur={seconds:.2f}"]
    else:
        command.insert(command.index("-c:v"), "-shortest")
    command.append(str(destination))
    return command
