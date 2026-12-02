"""Speak each pictured line.

The customer and the shopkeeper use different voices. A line in the language
being taught uses that language. A line kept in the learner's language uses that.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from language_tutor.progress import report
from language_tutor.schema import Lesson, Storyboard
from language_tutor.voice.teacher import plan

_CAST = {
    "male": {
        ("it", "learner"): "it-IT-GiuseppeMultilingualNeural",
        ("it", "local"): "it-IT-DiegoNeural",
        ("it", "teacher"): "it-IT-DiegoNeural",
        ("en", "learner"): "en-US-AndrewNeural",
        ("en", "local"): "en-US-GuyNeural",
        ("en", "teacher"): "en-US-GuyNeural",
        ("es", "learner"): "es-ES-AlvaroNeural",
        ("es", "local"): "es-ES-AlvaroNeural",
        ("fr", "learner"): "fr-FR-HenriNeural",
        ("fr", "local"): "fr-FR-HenriNeural",
        ("de", "learner"): "de-DE-ConradNeural",
        ("de", "local"): "de-DE-ConradNeural",
        ("de", "teacher"): "de-DE-ConradNeural",
    },
    "female": {
        ("it", "learner"): "it-IT-IsabellaNeural",
        ("it", "local"): "it-IT-ElsaNeural",
        ("it", "teacher"): "it-IT-ElsaNeural",
        ("en", "learner"): "en-US-AriaNeural",
        ("en", "local"): "en-US-JennyNeural",
        ("en", "teacher"): "en-US-JennyNeural",
        ("es", "learner"): "es-ES-ElviraNeural",
        ("es", "local"): "es-ES-ElviraNeural",
        ("fr", "learner"): "fr-FR-DeniseNeural",
        ("fr", "local"): "fr-FR-DeniseNeural",
        ("de", "learner"): "de-DE-KatjaNeural",
        ("de", "local"): "de-DE-KatjaNeural",
        ("de", "teacher"): "de-DE-KatjaNeural",
    },
}
_FALLBACK = {
    "male": {
        "it": "it-IT-DiegoNeural",
        "en": "en-US-GuyNeural",
        "es": "es-ES-AlvaroNeural",
        "fr": "fr-FR-HenriNeural",
        "de": "de-DE-ConradNeural",
    },
    "female": {
        "it": "it-IT-ElsaNeural",
        "en": "en-US-JennyNeural",
        "es": "es-ES-ElviraNeural",
        "fr": "fr-FR-DeniseNeural",
        "de": "de-DE-KatjaNeural",
    },
}
# The voice's own pace. Slowing it makes a short line sound read aloud.
_SPEECH_RATE = "+0%"
# A clearer narrator for the past lesson. The other modes keep their own voices.
_PAST_VOICE = {
    "female": "en-US-AvaMultilingualNeural",
    "male": "en-US-AndrewMultilingualNeural",
}


def render_voice(
    lesson: Lesson,
    storyboard: Storyboard,
    frames: list[dict],
    folder: Path,
    speak=None,
    choose_voice=None,
    gender: str = "male",
) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("shot-*.mp3"):
        old.unlink()
    shots = {shot.shot_id: shot for shot in storyboard.shots}
    lines = {line.index: line for line in lesson.lines}
    spoken = [frame for frame in frames if str(frame.get("voice", "")).strip()]
    chosen_gender = gender if gender in _CAST else "male"
    if choose_voice is None:
        def choose(language: str, role: str) -> tuple[str, str]:
            return choose_edge_voice(language, role, chosen_gender)
    else:
        choose = choose_voice
    engine = speak or edge_speak
    timed = edge_speak_timed if speak is None else None
    clips: list[dict] = []
    notes: list[str] = []
    utterances = _utterances(spoken)
    for index, (kind, group) in enumerate(utterances, start=1):
        frame = group[0]
        shot = shots.get(frame["shot_id"])
        role = _role(shot.speaker if shot is not None else "")
        text = str(frame.get("phrase", "")).strip() if kind == "phrase" else str(frame["voice"]).strip()
        language = str(frame.get("language", "")).strip() or _language(lesson, lines, shot, text)
        frame_gender = str(frame.get("speaker_gender", "")).strip().lower()
        guest = str(frame.get("guest", "")).strip()
        if guest and choose_voice is None:
            voice_name, pitch = _guest_voice(guest, language)
        elif frame_gender in _CAST and choose_voice is None:
            voice_name, pitch = choose_edge_voice(language, role, frame_gender)
        else:
            voice_name, pitch = choose(language, role)
        if lesson.mode == "past" and language == "en":
            voice_name = _PAST_VOICE.get(chosen_gender, voice_name)
            pitch = "+0Hz"
        filename = f"shot-{int(frame['shot_id']):02d}-beat-{int(frame.get('beat', 1)):02d}.mp3"
        path = folder / filename
        report(f"Speaking line {index} of {len(utterances)}.")
        if speak is None and index > 1:
            time.sleep(0.5)
        words: list[dict] = []
        if kind == "phrase" and timed is not None:
            marks = timed(text, voice_name, path, pitch)
            words = _fit_words([str(item["voice"]) for item in group], marks)
        elif lesson.mode == "words" and speak is None:
            edge_speak(text, voice_name, path, pitch, focus=str(frame.get("teaches", "")))
        elif lesson.mode == "mistakes" and speak is None and str(frame.get("delivery", "")).strip():
            edge_speak(
                text,
                voice_name,
                path,
                pitch,
                focus=str(frame.get("teaches", "")),
                delivery=str(frame.get("delivery", "")),
            )
        else:
            engine(text, voice_name, path, pitch)
        clip = {
            "shot_id": frame["shot_id"],
            "beat": frame.get("beat", 1),
            "speaker": role,
            "language": language,
            "voice": voice_name,
            "text": text,
            "path": str(path),
        }
        if words:
            clip["words"] = words
        clips.append(clip)
    if not clips:
        notes.append("No spoken lines, so no voice clips were made.")
    manifest = {
        "stage": "voice",
        "topic": lesson.topic,
        "provider": "edge-tts" if speak is None else "test",
        "clips": clips,
        "notes": notes,
    }
    (folder / "voice.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "voice.txt").write_text(_voice_text(manifest), encoding="utf-8")
    return manifest


def _guest_voice(kind: str, language: str) -> tuple[str, str]:
    """Each woman has her own voice. Neighboring lines do not sound the same."""
    casts = {
        "it": {
            "girl": ("it-IT-IsabellaNeural", "+0Hz"),
            "boy": ("it-IT-ElsaNeural", "+0Hz"),
            "child_girl": ("it-IT-IsabellaNeural", "+6Hz"),
            "child_boy": ("it-IT-ElsaNeural", "+6Hz"),
        },
        "de": {
            "girl": ("de-DE-AmalaNeural", "+0Hz"),
            "boy": ("de-DE-KatjaNeural", "+0Hz"),
            "child_girl": ("de-DE-SeraphinaMultilingualNeural", "+0Hz"),
            "child_boy": ("de-DE-KatjaNeural", "+6Hz"),
        },
        "fr": {
            "girl": ("fr-FR-DeniseNeural", "+0Hz"),
            "boy": ("fr-FR-VivienneMultilingualNeural", "+0Hz"),
            "child_girl": ("fr-FR-DeniseNeural", "+6Hz"),
            "child_boy": ("fr-FR-VivienneMultilingualNeural", "+6Hz"),
        },
        "es": {
            "girl": ("es-ES-ElviraNeural", "+0Hz"),
            "boy": ("es-ES-XimenaNeural", "+0Hz"),
            "child_girl": ("es-ES-ElviraNeural", "+6Hz"),
            "child_boy": ("es-ES-XimenaNeural", "+6Hz"),
        },
        "en": {
            "girl": ("en-US-JennyNeural", "+0Hz"),
            "boy": ("en-US-AriaNeural", "+0Hz"),
            "child_girl": ("en-US-EmmaNeural", "+0Hz"),
            "child_boy": ("en-US-MichelleNeural", "+0Hz"),
        },
    }
    table = casts.get(language, {})
    if kind in table:
        return table[kind]
    pitch = "+6Hz" if kind in {"child_girl", "child_boy"} else "+0Hz"
    fallback = _FALLBACK["female"].get(language)
    if fallback:
        return fallback, pitch
    return _FALLBACK["female"].get(language) or "en-US-AvaMultilingualNeural", pitch


def choose_edge_voice(language: str, role: str, gender: str = "male") -> tuple[str, str]:
    cast = _CAST.get(gender, _CAST["male"])
    fallbacks = _FALLBACK.get(gender, _FALLBACK["male"])
    voice = cast.get((language, role), fallbacks.get(language, fallbacks["en"]))
    # The teacher speaks a little lower, like a senior. A learner who would share that voice sits just above it.
    other = cast.get((language, "local"), voice)
    if role == "learner" and voice == other:
        return voice, "+4Hz"
    if role == "learner":
        return voice, "+0Hz"
    if gender == "female":
        return voice, "-2Hz"
    return voice, "-6Hz"


def _utterances(frames: list[dict]) -> list[tuple[str, list[dict]]]:
    """A stick line is one spoken sentence. Other lines stay one clip each."""
    groups: list[tuple[str, list[dict]]] = []
    index = 0
    while index < len(frames):
        frame = frames[index]
        phrase = str(frame.get("phrase", "")).strip()
        if not phrase:
            groups.append(("line", [frame]))
            index += 1
            continue
        group = [frame]
        index += 1
        while index < len(frames):
            nxt = frames[index]
            same = int(nxt["shot_id"]) == int(frame["shot_id"]) and str(nxt.get("phrase", "")).strip() == phrase
            if not same:
                break
            group.append(nxt)
            index += 1
        groups.append(("phrase", group))
    return groups


def _plain(text: str) -> str:
    return "".join(char for char in text.casefold() if char.isalnum())


def _fit_words(tokens: list[str], marks: list[dict]) -> list[dict]:
    """Lay the spoken sentence's word times onto the words drawn on the board."""
    if not marks:
        return []
    fitted: list[dict] = []
    cursor = 0
    for token in tokens:
        target = _plain(token)
        if not target:
            continue
        start = None
        end = None
        built = ""
        while cursor < len(marks) and built != target:
            piece = _plain(str(marks[cursor].get("text", "")))
            if start is None:
                start = float(marks[cursor]["start"])
            end = float(marks[cursor]["end"])
            built += piece
            cursor += 1
            if len(built) > len(target):
                break
        if start is None or end is None:
            return []
        fitted.append({"text": token, "start": round(start, 3), "end": round(end, 3)})
    if len(fitted) != len([token for token in tokens if _plain(token)]):
        return []
    return fitted


def edge_speak_timed(text: str, voice: str, path: Path, pitch: str = "+0Hz") -> list[dict]:
    """Speak a whole line and keep when each word begins and ends."""
    import edge_tts

    async def _save(chosen: str) -> list[dict]:
        communicate = edge_tts.Communicate(_finished(text), chosen, rate=_SPEECH_RATE, pitch=pitch, boundary="WordBoundary")
        audio = bytearray()
        marks: list[dict] = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = float(chunk["offset"]) / 10_000_000
                length = float(chunk["duration"]) / 10_000_000
                marks.append({"text": str(chunk.get("text", "")), "start": start, "end": start + length})
        path.write_bytes(bytes(audio))
        return marks

    try:
        return asyncio.run(_save(voice))
    except Exception:
        edge_speak(text, voice, path, pitch)
        return []


def edge_speak(
    text: str,
    voice: str,
    path: Path,
    pitch: str = "+0Hz",
    focus: str = "",
    delivery: str = "",
) -> None:
    import edge_tts

    if delivery in {"wrong", "correct"}:
        beats = _mistake_beats(text, delivery, focus, pitch)
    else:
        beats = _teacher_beats(text, focus, pitch) if focus else []

    async def _one(
        chosen: str,
        spoken: str,
        rate: str,
        tone: str,
        destination: Path,
        volume: str = "+0%",
    ) -> None:
        clip = edge_tts.Communicate(spoken, chosen, rate=rate, pitch=tone, volume=volume)
        await clip.save(str(destination))

    async def _save(chosen: str, melody: list[_Beat]) -> None:
        if not melody:
            await _one(chosen, _finished(text), _SPEECH_RATE, pitch, path)
            return
        if len(melody) == 1 and melody[0].pause_after <= 0:
            await _one(chosen, melody[0].text, melody[0].rate, melody[0].pitch, path, melody[0].volume)
            return
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as temp_name:
            temp = Path(temp_name)
            pieces: list[Path] = []
            last = len(melody) - 1
            for index, beat in enumerate(melody):
                piece = temp / f"beat-{index}.mp3"
                await _one(chosen, beat.text, beat.rate, beat.pitch, piece, beat.volume)
                _trim_quiet(piece, drop_lead=index > 0, drop_tail=index < last)
                pieces.append(piece)
            _join_audio(pieces, path)

    for attempt in range(3):
        if attempt:
            report(f"The voice service was busy. Trying this line again, attempt {attempt + 1} of 3.")
            time.sleep(2 * attempt)
        if _saved(voice, beats, _save, path):
            return
        if beats and _saved(voice, [], _save, path):
            return
        fallback = _backup_voice(voice)
        if fallback != voice and _saved(fallback, [], _save, path):
            return
    raise RuntimeError("The voice service refused this line.")


def _saved(voice: str, melody: list, save, path: Path) -> bool:
    try:
        asyncio.run(save(voice, melody))
    except Exception:
        return False
    return path.is_file() and path.stat().st_size >= 100


def _backup_voice(voice: str) -> str:
    if voice == "en-US-AvaMultilingualNeural":
        return "en-US-JennyNeural"
    if voice == "en-US-AndrewMultilingualNeural":
        return "en-US-GuyNeural"
    language = voice.split("-")[0]
    for gender, names in _FALLBACK.items():
        if voice in names.values() or voice in _CAST[gender].values():
            return names.get(language, names["en"])
    return _FALLBACK["male"].get(language, _FALLBACK["male"]["en"])


class _Beat:
    def __init__(
        self,
        text: str,
        rate: str,
        pitch: str,
        pause_after: float = 0.0,
        volume: str = "+0%",
    ) -> None:
        self.text = text
        self.rate = rate
        self.pitch = pitch
        self.pause_after = pause_after
        self.volume = volume


def _mistake_beats(text: str, delivery: str, focus: str, pitch: str) -> list[_Beat]:
    from language_tutor.voice.teacher import mistake_line

    return [
        _Beat(item.text, item.rate, item.pitch, 0.0, item.volume)
        for item in mistake_line(_finished(text), delivery, focus, pitch)
    ]


def _teacher_beats(text: str, focus: str = "", pitch: str = "+0Hz") -> list[_Beat]:
    """Present the word, or explain the example, from the teacher's own pitch."""
    return [
        _Beat(item.text, item.rate, item.pitch, 0.0, item.volume)
        for item in plan(_finished(text), focus, pitch)
    ]


def _trim_quiet(path: Path, drop_lead: bool, drop_tail: bool) -> None:
    """Take off the quiet a separate word leaves, so the next word follows."""
    if not drop_lead and not drop_tail:
        return
    import subprocess

    filters: list[str] = []
    if drop_tail:
        filters.extend(
            [
                "areverse",
                "silenceremove=start_periods=1:start_threshold=-40dB:detection=peak",
                "areverse",
            ]
        )
    if drop_lead:
        filters.append("silenceremove=start_periods=1:start_threshold=-40dB:detection=peak")
    trimmed = path.with_name(f"{path.stem}-tight{path.suffix}")
    subprocess.run(
        [_ffmpeg(), "-y", "-i", str(path), "-af", ",".join(filters), str(trimmed)],
        capture_output=True,
        text=True,
        check=False,
    )
    if trimmed.is_file() and trimmed.stat().st_size >= 100:
        trimmed.replace(path)
        return
    if trimmed.exists():
        trimmed.unlink()


def _join_audio(pieces: list[Path], destination: Path) -> None:
    import subprocess

    command = [_ffmpeg(), "-y"]
    for piece in pieces:
        command.extend(["-i", str(piece)])
    joined = "".join(f"[{index}:a]" for index in range(len(pieces)))
    command.extend(
        [
            "-filter_complex",
            f"{joined}concat=n={len(pieces)}:v=0:a=1[a]",
            "-map",
            "[a]",
            str(destination),
        ]
    )
    subprocess.run(command, capture_output=True, text=True, check=False)


def _ffmpeg() -> str:
    import shutil

    found = shutil.which("ffmpeg")
    if not found:
        raise RuntimeError("ffmpeg is not installed, so the voice cannot change pace.")
    return found


def _finished(text: str) -> str:
    """A short line with no stop sounds cut off. The period is only for the voice."""
    cleaned = " ".join(text.split())
    if cleaned and cleaned[-1] not in ".!?…":
        return cleaned + "."
    return cleaned


def _role(speaker: str) -> str:
    if speaker == "learner":
        return "learner"
    if speaker in {"local", "teacher"}:
        return speaker
    return "teacher"


def _language(lesson: Lesson, lines: dict, shot, text: str) -> str:
    if shot is None or not shot.line_indexes:
        return lesson.target_language
    line = lines.get(shot.line_indexes[0])
    if line is None:
        return lesson.target_language
    spoken = text.strip()
    if spoken == line.learner.strip() and spoken != line.target.strip():
        return lesson.learner_language
    if (line.say_in or "both") == "learner":
        return lesson.learner_language
    return lesson.target_language


def _voice_text(manifest: dict) -> str:
    rows = [manifest["topic"], ""]
    if not manifest["clips"]:
        rows.append("No spoken lines.")
    for clip in manifest["clips"]:
        rows.append(f"Shot {clip['shot_id']}: {clip['speaker']} ({clip['language']}, {clip['voice']})")
        rows.append(f"  {clip['text']}")
        rows.append("")
    for note in manifest["notes"]:
        rows.append(note)
    return "\n".join(rows).rstrip() + "\n"
