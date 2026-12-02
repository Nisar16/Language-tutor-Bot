"""Join each picture to the line spoken over it.

A silent picture, such as the opening, stays up for the time already planned.
A spoken picture stays up for the speech, with a short quiet moment before the
voice and a short breath after it, so the cut does not clip the last word.
While a finished word is spoken, the marker keeps writing the next word.
The voice of that next word starts when its letters are finished.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from language_tutor.progress import report

LEAD_IN = 0.15
HOLD_AFTER = 0.45
QUICK_TEMPO = 1.25
ITALIAN_TEMPO = 1.65
QUICK_LEAD = 0.04
QUICK_HOLD = 0.08
_WIDTH = 1080
_HEIGHT = 1920


def render_video(
    frames: list[dict],
    voice: dict,
    folder: Path,
    topic: str,
    width: int = _WIDTH,
    height: int = _HEIGHT,
    encode_segment=None,
    join_segments=None,
    probe=None,
    encode_sequence=None,
    encode_paced=None,
) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    encode = encode_segment or _ffmpeg_segment
    sequence = encode_sequence or _ffmpeg_sequence
    paced = encode_paced or _ffmpeg_paced
    join = join_segments or _ffmpeg_join
    measure = probe or probe_seconds
    clips = {
        (int(clip["shot_id"]), int(clip.get("beat", 1))): clip
        for clip in voice.get("clips", [])
    }
    shots: list[dict] = []
    notes: list[str] = []
    with TemporaryDirectory() as temp_name:
        temp = Path(temp_name)
        parts: list[Path] = []
        cursor = 0
        piece = 0
        while cursor < len(frames):
            frame = frames[cursor]
            shot_id = int(frame["shot_id"])
            beat = int(frame.get("beat", 1))
            piece += 1
            phrase = str(frame.get("phrase", "")).strip()
            if phrase:
                group = [frame]
                cursor += 1
                while cursor < len(frames):
                    nxt = frames[cursor]
                    same = int(nxt["shot_id"]) == shot_id and str(nxt.get("phrase", "")).strip() == phrase
                    if not same:
                        break
                    group.append(nxt)
                    cursor += 1
                report(f"Cutting picture {piece} of {len(frames)}.")
                part = temp / f"shot-{shot_id:02d}-beat-{beat:02d}-phrase.mp4"
                row = _cut_phrase(group, clips, measure, notes, paced, part, width, height)
                parts.append(part)
                shots.append(row)
                continue
            if frame.get("writing"):
                chain = _word_chain(frames, cursor, clips, measure, notes)
                if chain is not None:
                    groups, cursor = chain
                    images, durations, cues, rows = _pace_words(groups)
                    report(f"Cutting picture {piece} of {len(frames)}.")
                    part = temp / f"shot-{shot_id:02d}-beat-{beat:02d}-write.mp4"
                    paced(images, durations, cues, part, width, height)
                    parts.append(part)
                    shots.extend(rows)
                    continue
                run: list[dict] = []
                while cursor < len(frames):
                    item = frames[cursor]
                    same = int(item["shot_id"]) == shot_id and int(item.get("beat", 1)) == beat
                    if not item.get("writing") or not same:
                        break
                    run.append(item)
                    cursor += 1
                seconds = round(sum(float(item.get("duration_sec") or 0.1) for item in run), 2)
                report(f"Cutting picture {piece} of {len(frames)}.")
                part = temp / f"shot-{shot_id:02d}-beat-{beat:02d}-write.mp4"
                sequence(
                    [Path(item["path"]) for item in run],
                    [float(item.get("duration_sec") or 0.1) for item in run],
                    part,
                    width,
                    height,
                )
                parts.append(part)
                shots.append(
                    {
                        "shot_id": shot_id,
                        "beat": beat,
                        "seconds": seconds,
                        "voice": "",
                        "speaker": "",
                    }
                )
                continue
            if frame.get("blink"):
                run = [frame]
                cursor += 1
                while cursor < len(frames):
                    item = frames[cursor]
                    same = int(item["shot_id"]) == shot_id and int(item.get("beat", 1)) == beat and item.get("blink")
                    if not same:
                        break
                    run.append(item)
                    cursor += 1
                report(f"Cutting picture {piece} of {len(frames)}.")
                part = temp / f"shot-{shot_id:02d}-beat-{beat:02d}-blink.mp4"
                row = _cut_gesture(run, clips, measure, notes, paced, part, width, height)
                parts.append(part)
                shots.append(row)
                continue
            if frame.get("slide"):
                run = [frame]
                cursor += 1
                while cursor < len(frames):
                    item = frames[cursor]
                    same = (
                        item.get("slide")
                        and int(item["shot_id"]) == shot_id
                        and int(item.get("beat", 1)) == beat
                    )
                    if not same:
                        break
                    run.append(item)
                    cursor += 1
                report(f"Cutting picture {piece} of {len(frames)}.")
                part = temp / f"shot-{shot_id:02d}-beat-{beat:02d}-slide.mp4"
                sequence(
                    [Path(item["path"]) for item in run],
                    [float(item.get("duration_sec") or 0.06) for item in run],
                    part,
                    width,
                    height,
                )
                parts.append(part)
                shots.append(
                    {
                        "shot_id": shot_id,
                        "beat": beat,
                        "seconds": round(sum(float(item.get("duration_sec") or 0.06) for item in run), 2),
                        "voice": "",
                        "speaker": "",
                    }
                )
                continue
            if frame.get("timer"):
                run = [frame]
                cursor += 1
                while cursor < len(frames):
                    item = frames[cursor]
                    same = int(item["shot_id"]) == shot_id and int(item.get("beat", 1)) == beat and item.get("timer")
                    if not same:
                        break
                    run.append(item)
                    cursor += 1
                durations = [float(item.get("duration_sec") or 1) for item in run]
                report(f"Cutting picture {piece} of {len(frames)}.")
                part = temp / f"shot-{shot_id:02d}-beat-{beat:02d}-timer.mp4"
                sequence(
                    [Path(item["path"]) for item in run],
                    durations,
                    part,
                    width,
                    height,
                )
                parts.append(part)
                shots.append(
                    {
                        "shot_id": shot_id,
                        "beat": beat,
                        "seconds": round(sum(durations), 2),
                        "voice": "",
                        "speaker": "",
                    }
                )
                continue
            if frame.get("gesture"):
                run = [frame]
                cursor += 1
                while cursor < len(frames):
                    item = frames[cursor]
                    same = int(item["shot_id"]) == shot_id and int(item.get("beat", 1)) == beat and item.get("gesture")
                    if not same:
                        break
                    run.append(item)
                    cursor += 1
                report(f"Cutting picture {piece} of {len(frames)}.")
                part = temp / f"shot-{shot_id:02d}-beat-{beat:02d}-gesture.mp4"
                row = _cut_gesture(run, clips, measure, notes, paced, part, width, height)
                parts.append(part)
                shots.append(row)
                continue
            clip = clips.get((shot_id, beat))
            audio = Path(clip["path"]) if clip and str(clip.get("path", "")).strip() else None
            spoken = _spoken_seconds(audio, measure) if audio is not None else None
            if audio is not None and spoken is None:
                notes.append(f"Shot {shot_id} had no readable voice clip, so it stays silent.")
                audio = None
            tempo = _speech_tempo(frame, clip, spoken)
            seconds = picture_length(
                float(frame.get("duration_sec") or 2.5),
                spoken,
                tempo=tempo,
                flash=bool(frame.get("flash")),
            )
            report(f"Cutting picture {piece} of {len(frames)}.")
            part = temp / f"shot-{shot_id:02d}-beat-{beat:02d}.mp4"
            if tempo > 1 and encode is _ffmpeg_segment:
                encode(Path(frame["path"]), audio, seconds, part, width, height, tempo=tempo)
            else:
                encode(Path(frame["path"]), audio, seconds, part, width, height)
            parts.append(part)
            shots.append(
                {
                    "shot_id": shot_id,
                    "beat": beat,
                    "seconds": seconds,
                    "voice": "" if clip is None or audio is None else str(clip.get("text", "")),
                    "speaker": "" if clip is None or audio is None else str(clip.get("speaker", "")),
                }
            )
            cursor += 1
        report("Joining the pictures.")
        destination = folder / "lesson.mp4"
        join(parts, destination)
    total = round(sum(shot["seconds"] for shot in shots), 2)
    manifest = {
        "stage": "video",
        "topic": topic,
        "path": str(destination),
        "width": width,
        "height": height,
        "seconds": total,
        "shots": shots,
        "notes": notes,
    }
    (folder / "video.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "video.txt").write_text(_video_text(manifest), encoding="utf-8")
    return manifest


def _word_chain(frames: list[dict], start: int, clips: dict, measure, notes: list[str]):
    """A run of written words on one card: letters, then the finished word."""
    shot_id = int(frames[start]["shot_id"])
    groups: list[dict] = []
    cursor = start
    while cursor < len(frames) and frames[cursor].get("writing") and int(frames[cursor]["shot_id"]) == shot_id:
        beat = int(frames[cursor].get("beat", 1))
        ink: list[tuple[Path, float]] = []
        while cursor < len(frames):
            item = frames[cursor]
            same = int(item["shot_id"]) == shot_id and int(item.get("beat", 1)) == beat
            if not item.get("writing") or not same:
                break
            ink.append((Path(item["path"]), float(item.get("duration_sec") or 0.1)))
            cursor += 1
        if cursor >= len(frames):
            return None
        spoken = frames[cursor]
        same_word = int(spoken["shot_id"]) == shot_id and int(spoken.get("beat", 1)) == beat
        if spoken.get("writing") or not same_word or not str(spoken.get("voice", "")).strip():
            return None
        clip = clips.get((shot_id, beat))
        audio = Path(clip["path"]) if clip and str(clip.get("path", "")).strip() else None
        seconds = _spoken_seconds(audio, measure) if audio is not None else None
        if audio is None or seconds is None:
            notes.append(f"Shot {shot_id} had no readable voice clip, so it stays silent.")
            return None
        groups.append(
            {
                "shot_id": shot_id,
                "beat": beat,
                "speaker": str(clip.get("speaker", "")),
                "text": str(clip.get("text", spoken.get("voice", ""))),
                "audio": audio,
                "spoken": seconds,
                "ink": ink,
                "done": Path(spoken["path"]),
            }
        )
        cursor += 1
    if not groups:
        return None
    return groups, cursor


def _pace_words(groups: list[dict]) -> tuple[list[Path], list[float], list[tuple[Path, float]], list[dict]]:
    """Write the first word, then keep writing the next word for as long as this one is spoken."""
    images: list[Path] = []
    durations: list[float] = []
    cues: list[tuple[Path, float]] = []
    rows: list[dict] = []
    clock = 0.0
    for path, dur in groups[0]["ink"]:
        images.append(path)
        durations.append(dur)
        clock += dur
    if groups[0]["ink"]:
        rows.append(_row(groups[0], round(clock, 2), ""))
    for index, word in enumerate(groups):
        audio_start = clock
        cues.append((word["audio"], audio_start))
        if index + 1 < len(groups):
            budget = word["spoken"]
            glimpse = min(0.08, budget * 0.25)
            images.append(word["done"])
            durations.append(glimpse)
            clock += glimpse
            remaining = max(0.0, budget - glimpse)
            ink = groups[index + 1]["ink"]
            natural = sum(dur for _path, dur in ink)
            if natural > 0 and remaining > 0:
                for path, dur in ink:
                    images.append(path)
                    durations.append(remaining * dur / natural)
                    clock += remaining * dur / natural
            elif remaining > 0:
                durations[-1] += remaining
                clock += remaining
            rows.append(_row(word, round(clock - audio_start, 2), word["text"]))
        else:
            hold = word["spoken"] + HOLD_AFTER
            images.append(word["done"])
            durations.append(hold)
            clock += hold
            rows.append(_row(word, round(hold, 2), word["text"]))
    return images, durations, cues, rows


def _row(word: dict, seconds: float, voice: str) -> dict:
    return {
        "shot_id": word["shot_id"],
        "beat": word["beat"],
        "seconds": seconds,
        "voice": voice,
        "speaker": word["speaker"] if voice else "",
    }


def _cut_gesture(run: list[dict], clips: dict, measure, notes: list[str], paced, part: Path, width: int, height: int) -> dict:
    """Loop the teacher's gestures for as long as the example is spoken."""
    first = run[0]
    shot_id = int(first["shot_id"])
    beat = int(first.get("beat", 1))
    clip = clips.get((shot_id, beat))
    audio = Path(clip["path"]) if clip and str(clip.get("path", "")).strip() else None
    spoken = _spoken_seconds(audio, measure) if audio is not None else None
    if audio is not None and spoken is None:
        notes.append(f"Shot {shot_id} had no readable voice clip, so it stays silent.")
        audio = None
    hold = first.get("hold_after") if "hold_after" in first else None
    seconds = picture_length(float(first.get("duration_sec") or 2.5), spoken, hold=hold)
    images: list[Path] = []
    durations: list[float] = []
    filled = 0.0
    index = 0
    while filled < seconds - 0.02:
        images.append(Path(run[index % len(run)]["path"]))
        step = min(0.32, seconds - filled)
        durations.append(step)
        filled += step
        index += 1
    cues = [(audio, LEAD_IN)] if audio is not None else []
    paced(images, durations, cues, part, width, height)
    return {
        "shot_id": shot_id,
        "beat": beat,
        "seconds": round(seconds, 2),
        "voice": "" if clip is None or audio is None else str(clip.get("text", "")),
        "speaker": "" if clip is None or audio is None else str(clip.get("speaker", "")),
    }


def _cut_phrase(group: list[dict], clips: dict, measure, notes: list[str], paced, part: Path, width: int, height: int) -> dict:
    """One spoken sentence, with each picture changing as its word is said."""
    first = group[0]
    shot_id = int(first["shot_id"])
    beat = int(first.get("beat", 1))
    phrase = str(first.get("phrase", "")).strip()
    clip = clips.get((shot_id, beat))
    audio = Path(clip["path"]) if clip and str(clip.get("path", "")).strip() else None
    spoken = _spoken_seconds(audio, measure) if audio is not None else None
    speaker = "" if clip is None else str(clip.get("speaker", ""))
    if audio is None or spoken is None:
        notes.append(f"Shot {shot_id} had no readable voice clip, so it stays silent.")
        durations = [0.7] * len(group)
        if paced is _ffmpeg_paced:
            paced([Path(item["path"]) for item in group], durations, [], part, width, height)
        else:
            paced([Path(item["path"]) for item in group], durations, [], part, width, height)
        return {"shot_id": shot_id, "beat": beat, "seconds": round(sum(durations), 2), "voice": "", "speaker": ""}
    tempo = QUICK_TEMPO
    words = list(clip.get("words") or [])
    if len(words) != len(group):
        words = _even_words([str(item.get("voice", "")) for item in group], spoken)
    cuts = [0.0]
    for word in words[:-1]:
        cuts.append(max(cuts[-1] + 0.08, float(word["end"]) / tempo))
    cuts.append(spoken / tempo + 0.4)
    while len(cuts) < len(group) + 1:
        cuts.append(cuts[-1] + 0.2)
    durations = [max(0.08, cuts[index + 1] - cuts[index]) for index in range(len(group))]
    cues = [(audio, 0.0)]
    if paced is _ffmpeg_paced:
        paced([Path(item["path"]) for item in group], durations, cues, part, width, height, tempo=tempo)
    else:
        paced([Path(item["path"]) for item in group], durations, cues, part, width, height)
    return {
        "shot_id": shot_id,
        "beat": beat,
        "seconds": round(sum(durations), 2),
        "voice": phrase,
        "speaker": speaker,
    }


def _even_words(tokens: list[str], seconds: float) -> list[dict]:
    weights = [max(1, len(token.strip())) for token in tokens] or [1]
    total = sum(weights)
    clock = 0.0
    words: list[dict] = []
    for token, weight in zip(tokens, weights):
        length = seconds * weight / total
        words.append({"text": token, "start": clock, "end": clock + length})
        clock += length
    return words


def _speech_tempo(frame: dict, clip: dict | None, spoken: float | None) -> float:
    if not frame.get("quick") or spoken is None:
        return 1.0
    if clip is not None and str(clip.get("language", "")) == "it":
        return ITALIAN_TEMPO
    return QUICK_TEMPO


def _atempo(tempo: float) -> str:
    filters: list[str] = []
    remaining = tempo
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    if remaining > 1.01:
        filters.append(f"atempo={remaining:.3f}")
    return ",".join(filters)


def picture_length(planned: float, spoken: float | None, quick: bool = False, tempo: float | None = None, hold: float | None = None, flash: bool = False) -> float:
    if spoken is None:
        if flash:
            return round(max(0.03, planned), 2)
        return round(max(1.2, planned), 2)
    speed = tempo if tempo and tempo > 1 else (QUICK_TEMPO if quick else 1)
    if speed > 1:
        return round(spoken / speed + QUICK_LEAD + QUICK_HOLD, 2)
    tail = HOLD_AFTER if hold is None else max(0.0, float(hold))
    return round(spoken + LEAD_IN + tail, 2)


def probe_seconds(path: Path) -> float:
    completed = _run(
        [
            _tool("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    try:
        return float(completed.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"Could not read the length of {path.name}.") from exc


def _spoken_seconds(path: Path, measure) -> float | None:
    if not path.is_file() or path.stat().st_size < 100:
        return None
    try:
        seconds = float(measure(path))
    except (RuntimeError, OSError, ValueError):
        return None
    if seconds <= 0.05:
        return None
    return seconds


def _ffmpeg_segment(
    image: Path,
    audio: Path | None,
    seconds: float,
    destination: Path,
    width: int,
    height: int,
    tempo: float = 1.0,
) -> None:
    video = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,fps=30"
    )
    command = [
        _tool("ffmpeg"),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-loop",
        "1",
        "-framerate",
        "30",
        "-i",
        str(image),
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
                "-vf",
                video,
                "-t",
                f"{seconds:.2f}",
                "-shortest",
            ]
        )
    else:
        command.extend(
            [
                "-i",
                str(audio),
                "-vf",
                video,
                "-af",
                (
                    f"{_atempo(tempo)},adelay={int(QUICK_LEAD * 1000)}:all=1,apad=whole_dur={seconds:.2f}"
                    if tempo > 1
                    else f"adelay={int(LEAD_IN * 1000)}:all=1,apad=whole_dur={seconds:.2f}"
                ),
                "-t",
                f"{seconds:.2f}",
            ]
        )
    command.extend(
        [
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
            str(destination),
        ]
    )
    _run(command)


def _ffmpeg_sequence(
    images: list[Path],
    durations: list[float],
    destination: Path,
    width: int,
    height: int,
) -> None:
    """Play the writing frames in order, then stop. No voice on this piece."""
    if not images:
        raise RuntimeError("There is no writing picture to cut.")
    listing = destination.with_suffix(".write.txt")
    rows: list[str] = []
    for image, seconds in zip(images, durations):
        rows.append(f"file '{image.resolve().as_posix()}'")
        rows.append(f"duration {max(0.04, seconds):.3f}")
    rows.append(f"file '{images[-1].resolve().as_posix()}'")
    listing.write_text("\n".join(rows) + "\n", encoding="utf-8")
    total = sum(max(0.04, seconds) for seconds in durations)
    video = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,fps=30"
    )
    try:
        _run(
            [
                _tool("ffmpeg"),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(listing),
                "-f",
                "lavfi",
                "-t",
                f"{total:.2f}",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-vf",
                video,
                "-t",
                f"{total:.2f}",
                "-shortest",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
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
                str(destination),
            ]
        )
    finally:
        listing.unlink(missing_ok=True)


def _ffmpeg_paced(
    images: list[Path],
    durations: list[float],
    cues: list[tuple[Path, float]],
    destination: Path,
    width: int,
    height: int,
    tempo: float = 1.0,
) -> None:
    """Play the writing straight through, with each word's voice starting when that word is finished."""
    if not images:
        raise RuntimeError("There is no writing picture to cut.")
    listing = destination.with_suffix(".write.txt")
    rows: list[str] = []
    for image, seconds in zip(images, durations):
        rows.append(f"file '{image.resolve().as_posix()}'")
        rows.append(f"duration {max(0.04, seconds):.3f}")
    rows.append(f"file '{images[-1].resolve().as_posix()}'")
    listing.write_text("\n".join(rows) + "\n", encoding="utf-8")
    total = sum(max(0.04, seconds) for seconds in durations)
    video = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,fps=30"
    )
    command = [
        _tool("ffmpeg"),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(listing),
    ]
    filter_parts: list[str] = []
    labels: list[str] = []
    for index, (audio, start) in enumerate(cues, start=1):
        command.extend(["-i", str(audio)])
        delay = max(0, int(round(start * 1000)))
        speed = f"{_atempo(tempo)}," if tempo > 1 else ""
        filter_parts.append(f"[{index}:a]{speed}adelay={delay}:all=1,apad=whole_dur={total:.3f}[a{index}]")
        labels.append(f"[a{index}]")
    if labels:
        mixed = "".join(labels)
        filter_parts.append(
            f"{mixed}amix=inputs={len(labels)}:normalize=0:duration=longest:dropout_transition=0[aout]"
        )
        command.extend(
            [
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "0:v",
                "-map",
                "[aout]",
            ]
        )
    else:
        command.extend(
            [
                "-f",
                "lavfi",
                "-t",
                f"{total:.2f}",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
            ]
        )
    command.extend(
        [
            "-vf",
            video,
            "-t",
            f"{total:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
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
            str(destination),
        ]
    )
    try:
        _run(command)
    finally:
        listing.unlink(missing_ok=True)


def _ffmpeg_join(parts: list[Path], destination: Path) -> None:
    listing = destination.with_suffix(".concat.txt")
    rows = [f"file '{path.resolve().as_posix()}'" for path in parts]
    listing.write_text("\n".join(rows) + "\n", encoding="utf-8")
    try:
        _run(
            [
                _tool("ffmpeg"),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(listing),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(destination),
            ]
        )
    finally:
        listing.unlink(missing_ok=True)


def _video_text(manifest: dict) -> str:
    rows = [
        manifest["topic"],
        f"{len(manifest['shots'])} pictures · {manifest['seconds']} seconds",
        "",
    ]
    for shot in manifest["shots"]:
        if shot["voice"]:
            rows.append(f"Shot {shot['shot_id']}: {shot['speaker']} · {shot['seconds']}s")
            rows.append(f"  {shot['voice']}")
        else:
            rows.append(f"Shot {shot['shot_id']}: silent · {shot['seconds']}s")
        rows.append("")
    for note in manifest["notes"]:
        rows.append(note)
    return "\n".join(rows).rstrip() + "\n"


def _tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} is not installed, so the video cannot be made.")
    return found


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "ffmpeg failed").strip().splitlines()
        message = detail[-1][:200] if detail else "ffmpeg failed"
        raise RuntimeError(message)
    return completed
