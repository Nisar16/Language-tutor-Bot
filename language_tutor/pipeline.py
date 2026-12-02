"""File pipeline through the finished video.

01_input/request.json -> 02_prompt/ -> 03_conversation/ -> 04_storyboard/ -> 05_frames/ -> 06_voice/ -> 07_video/ -> 08_metadata/
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from language_tutor.dialogue.past_lesson import (
    advance_past_turn,
    build_past_lesson,
    read_past_turn,
    topic_pins_words,
    trick_words,
    uses_past_steps,
)
from language_tutor.dialogue.language_fit import wrong_language
from language_tutor.dialogue.program import (
    is_video,
    program_lesson,
    resolve_sections,
    scene_material,
    shift_pair,
    line_cap,
    video_short,
    video_bounds,
    with_material,
)
from language_tutor.dialogue.prompts import HEADINGS, build_prompt, lesson_length, topic_locks_lines
from language_tutor.env_file import load_env
from language_tutor.dialogue.keep import lesson_can_show
from language_tutor.dialogue.providers import resolve_provider
from language_tutor.dialogue.validate import MIN_LINES, quiz_required, validate_lesson, validate_storyboard
from language_tutor.review.words import (
    drop_words_history,
    inspect_words_delivery,
    review_words,
    write_words_presentation,
)
from language_tutor.request_file import load_request
from language_tutor.reset_bot import forget_memory, fresh_start
from language_tutor.schema import Lesson, lesson_from_dict, storyboard_from_dict
from language_tutor.render.frames import render_frames
from language_tutor.storyboard.director import direct_storyboard
from language_tutor.storyboard.shot_planner import plan_shots, render_storyboard
from language_tutor.progress import report
from language_tutor.utils.cache import load_bundle, request_key, save_bundle
from language_tutor.voice.speak import render_voice
from language_tutor.video.assemble import render_video
from language_tutor.publish.metadata import build_upload_pack, metadata_text


def create_conversation(root: Path) -> dict:
    load_env(root / ".env")
    request_path = root / "01_input" / "request.json"
    request = load_request(request_path)
    sections, plan_notes = resolve_sections(request)
    prompt_dir = root / "02_prompt"
    prompt_dir.mkdir(parents=True, exist_ok=True)
    prompt_path = prompt_dir / "prompt.json"
    shape = "Video" if is_video(request) else "Short"
    if len(sections) == 1:
        section = _prepare_section(root, sections[0])
        report(f"{shape}. Topic: {section.topic}. Mode: {section.mode}. Look: {section.style or 'auto'}.")
        report("Step 1 of 3. Writing the prompt.")
        prompt = build_prompt(section)
        prompt_path.write_text(json.dumps(prompt.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        bundle = _cached_conversation(root, section, prompt)
    else:
        report(f"{shape}. {len(sections)} parts.")
        prompts = []
        bundles = []
        taught: dict[str, dict] = {}
        for index, section in enumerate(sections, start=1):
            report(f"Part {index} of {len(sections)}. {section.topic}. {section.mode}.")
            earlier = taught.get(section.topic)
            if earlier and earlier.get("lines") and section.mode == "quiz":
                section = with_material(section, scene_material(earlier))
            section = _prepare_section(root, section)
            prompt = build_prompt(section)
            prompts.append(prompt.to_dict())
            bundle = _cached_conversation(root, section, prompt)
            conv = bundle["conversation"]
            if section.quiz:
                conv["check"] = section.quiz
            bundles.append(bundle)
            if section.mode != "quiz":
                record = taught.setdefault(section.topic, {"lines": [], "setting": "", "focus": ""})
                record["lines"].extend(conv.get("lines", []))
                record["setting"] = record["setting"] or str(conv.get("setting", ""))
                record["focus"] = record["focus"] or str(conv.get("grammar_focus", ""))
        names = []
        for section in sections:
            if section.topic and section.topic not in names:
                names.append(section.topic)
        document = {
            "stage": "conversation",
            "mode": "program",
            "topic": " | ".join(names) or request.topic,
            "learner_language": request.learner_language,
            "target_language": request.target_language,
            "level": request.level,
            "style": request.style,
            "sections": [item["conversation"] for item in bundles],
            "notes": [f"{len(sections)} parts in one video.", *plan_notes],
        }
        bundle = {"conversation": document, "text": "\n\n".join(item["text"] for item in bundles)}
        prompt_path.write_text(
            json.dumps({"stage": "prompt", "parts": prompts}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    conversation_dir = root / "03_conversation"
    conversation_dir.mkdir(parents=True, exist_ok=True)
    conversation_path = conversation_dir / "conversation.json"
    text_path = conversation_dir / "conversation.txt"
    conversation_path.write_text(
        json.dumps(bundle["conversation"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    text_path.write_text(bundle["text"], encoding="utf-8")
    return {
        "request_path": request_path,
        "prompt_path": prompt_path,
        "conversation_path": conversation_path,
        "text_path": text_path,
        "conversation": bundle["conversation"],
    }


def _prepare_section(root: Path, request):
    if request.mode == "quiz" and request.quiz == "vocabulary":
        from language_tutor.dialogue.quiz_cards import seen_target_words

        request.seen_words = seen_target_words(root)
    return request


def _cached_conversation(root: Path, request, prompt) -> dict:
    identity = {"stage": "conversation", "interpreter": "source-shape-v5", "request": request.to_dict()}
    past_turn = 0
    pinned_words = False
    if request.mode == "past":
        past_turn = 0 if topic_pins_words(request.topic) else read_past_turn(root)
        pinned_words = topic_pins_words(request.topic)
        chosen = trick_words(request.topic, past_turn)
        identity["past_steps"] = "v23"
        identity["past_words"] = [word.infinitive for word in chosen]
    if request.mode == "words":
        identity["words_topic"] = "v13"
    if request.mode == "conjugation":
        identity["conjugation_point"] = "v7"
    if request.mode == "compare":
        identity["compare_shape"] = "v8"
    if request.mode == "dialogue":
        identity["dialogue_card"] = "v3"
    if request.mode == "quiz":
        identity["quiz_shape"] = "v29"
    if request.mode == "mistakes":
        identity["mistake_prompt"] = "v4"
    if request.mode == "lives":
        identity["lives_card"] = "v4"
    key = request_key(identity)
    bundle = load_bundle(root, key)
    if bundle is not None and wrong_language(
        request.target_language,
        [str(line.get("target", "")) for line in bundle["conversation"].get("lines", [])],
    ):
        report("The saved lesson is in another language, so it is written again.")
        bundle = None
    if bundle is None:
        provider = None
        bounds = None
        cap = None
        if uses_past_steps(request):
            report("Step 2 of 3. Writing the past-tense steps. No model is called.")
            lesson = build_past_lesson(request, past_turn)
            if not pinned_words and not request.reset:
                advance_past_turn(root)
            notes = ["Past tense steps written for a beginner. No model was called."]
            expected = len(lesson.lines)
            minimum = MIN_LINES
        else:
            report("Step 2 of 3. Asking a model for the conversation.")
            provider = resolve_provider(request.provider)
            lesson, notes = provider.generate(request, prompt)
            bounds = None if provider.name == "offline" else video_bounds(request)
            cap = None if provider.name == "offline" else line_cap(request)
            if provider.name == "offline":
                expected = min(6, max(4, request.length))
            elif cap is not None:
                expected = None
            elif bounds is not None:
                expected = None
            elif request.mode == "compare" or request.mode == "mistakes":
                expected = None
            elif topic_locks_lines(request):
                expected = lesson_length(request)
            elif request.source_text.strip() and not request.outside_source:
                expected = None
            else:
                expected = request.length
            if topic_locks_lines(request) or (request.source_text.strip() and not request.outside_source):
                minimum = 1
            elif provider.name != "offline":
                minimum = 1
            elif request.mode == "compare" and request.compare == "situation":
                minimum = 2
            elif request.mode == "quiz":
                minimum = 1
            elif bounds is not None:
                minimum = MIN_LINES
            elif request.length < MIN_LINES:
                minimum = max(1, request.length)
            else:
                minimum = MIN_LINES
        check = validate_lesson(
            lesson,
            expected_length=expected,
            min_lines=minimum,
            include_quiz=quiz_required(request.mode, request.include_quiz),
        )
        over_cap = cap is not None and len(lesson.lines) > cap
        if over_cap:
            check.errors.append(f"line_count is at most {cap}. The reply has {len(lesson.lines)} lines.")
        short = video_short(request, len(lesson.lines)) if provider is not None and provider.name != "offline" else ""
        if short:
            check.errors.append(short)
        if check.errors:
            kept = (
                provider is not None
                and getattr(provider, "name", "") != "offline"
                and lesson_can_show(lesson)
                and not over_cap
                and not short
            )
            if kept:
                report("The lesson is complete enough to show, so it is kept.")
                notes.extend(check.errors)
            else:
                joined = "\n".join(f"- {problem}" for problem in check.errors)
                raise RuntimeError(f"The conversation failed checks:\n{joined}")
        notes.extend(check.warnings)
        if bounds is not None and bounds[0] <= len(lesson.lines) < bounds[1]:
            note = (
                f"The scene is complete at {len(lesson.lines)} lines, so it is kept. "
                f"A video can use up to {bounds[1]}."
            )
            notes.append(note)
            report(note)
        document = conversation_document(lesson, notes)
        bundle = {"conversation": document, "text": render_conversation(lesson)}
        if request.reset:
            report("Reset is on, so this lesson is not saved.")
        else:
            save_bundle(root, key, bundle)
            report("Conversation saved.")
    else:
        report("Step 2 of 3. Using the saved conversation, so no model is called.")
    return bundle


def create_storyboard(root: Path) -> dict:
    conversation_result = create_conversation(root)
    request = load_request(root / "01_input" / "request.json")
    conversation = conversation_result["conversation"]
    if conversation.get("mode") == "program":
        return _program_storyboard(root, request, conversation_result)
    lesson = lesson_from_dict(conversation)
    storyboard, notes = _one_board(root, request, lesson)
    report(f"Storyboard ready. {len(storyboard.shots)} shots.")

    payload = storyboard.to_dict()
    payload["stage"] = "storyboard"
    payload["topic"] = lesson.topic
    payload["mode"] = lesson.mode
    payload["notes"] = notes

    storyboard_dir = root / "04_storyboard"
    storyboard_dir.mkdir(parents=True, exist_ok=True)
    storyboard_path = storyboard_dir / "storyboard.json"
    text_path = storyboard_dir / "storyboard.txt"
    storyboard_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    text_path.write_text(render_storyboard(lesson, storyboard), encoding="utf-8")
    return {
        **conversation_result,
        "storyboard_path": storyboard_path,
        "storyboard_text_path": text_path,
        "storyboard": payload,
    }


def _one_board(root: Path, request, lesson: Lesson):
    report("Planning the shots.")
    wants_quiz = quiz_required(lesson.mode, request.include_quiz)
    storyboard = plan_shots(lesson, include_quiz=wants_quiz)
    check = validate_storyboard(lesson, storyboard, include_quiz=wants_quiz)
    if check.errors:
        joined = "\n".join(f"- {problem}" for problem in check.errors)
        raise RuntimeError(f"The storyboard failed checks:\n{joined}")

    notes = list(check.warnings)
    if lesson.mode == "past":
        report("The past steps keep their own cards.")
        notes.append("The past steps keep their own cards, so the director is not called.")
    elif lesson.mode == "compare":
        report("The comparison keeps its own card.")
        notes.append("The comparison keeps its own card, so the director is not called.")
    elif lesson.mode == "mistakes":
        report("The mistakes keep their own card.")
        notes.append("The mistakes keep their own card, so the director is not called.")
    elif lesson.mode == "lives":
        report("The expressions keep their own card.")
        notes.append("The expressions keep their own card, so the director is not called.")
    elif lesson.mode == "quiz":
        report("The quiz keeps its own card.")
        notes.append("The quiz keeps its own card, so the director is not called.")
    elif lesson.mode == "words":
        report("The word sheet keeps its own card.")
        notes.append("The word sheet keeps its own card, so the director is not called.")
    else:
        key = request_key(
            {
                "stage": "storyboard",
                "director": "board-lines-v3",
                "include_quiz": wants_quiz,
                "lesson": lesson.to_dict(),
            }
        )
        bundle = load_bundle(root, key)
        if bundle is None:
            report("Asking a director for the camera.")
            storyboard, director_notes = direct_storyboard(lesson, storyboard)
            notes.extend(director_notes)
            recheck = validate_storyboard(lesson, storyboard, include_quiz=wants_quiz)
            if recheck.errors:
                storyboard = plan_shots(lesson, include_quiz=wants_quiz)
                notes.append("Shot direction kept the rule plan because the directed board failed checks.")
            elif any(note.startswith("Directed by") for note in director_notes) and not request.reset:
                save_bundle(root, key, {"storyboard": storyboard.to_dict(), "notes": director_notes})
        else:
            report("Using the saved shot direction, so the director is not called.")
            storyboard = storyboard_from_dict(bundle["storyboard"])
            notes.extend(bundle.get("notes", []))
    return storyboard, notes


def _program_storyboard(root: Path, request, conversation_result: dict) -> dict:
    conversation = conversation_result["conversation"]
    sections = []
    notes = []
    texts = []
    for index, raw in enumerate(conversation["sections"], start=1):
        lesson = lesson_from_dict(raw)
        report(f"Planning part {index}. {lesson.topic}. {lesson.mode}.")
        storyboard, part_notes = _one_board(root, request, lesson)
        notes.extend(part_notes)
        payload = storyboard.to_dict()
        payload["topic"] = lesson.topic
        payload["mode"] = lesson.mode
        payload["part"] = index
        sections.append(payload)
        texts.append(render_storyboard(lesson, storyboard))
    report(f"Storyboard ready. {len(sections)} parts.")
    payload = {
        "stage": "storyboard",
        "mode": "program",
        "topic": conversation.get("topic", ""),
        "aspect_ratio": "9:16",
        "style": request.style or "whiteboard",
        "shots": [],
        "sections": sections,
        "notes": notes,
    }
    storyboard_dir = root / "04_storyboard"
    storyboard_dir.mkdir(parents=True, exist_ok=True)
    storyboard_path = storyboard_dir / "storyboard.json"
    text_path = storyboard_dir / "storyboard.txt"
    storyboard_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    text_path.write_text("\n\n".join(texts), encoding="utf-8")
    return {
        **conversation_result,
        "storyboard_path": storyboard_path,
        "storyboard_text_path": text_path,
        "storyboard": payload,
    }


def run(root: Path) -> dict:
    """Run up to stop_after. Metadata is the upload text after the video."""
    request_path = root / "01_input" / "request.json"
    request = load_request(request_path)
    if request.reset:
        fresh_start(root)
        report("Saved lessons are cleared. Reset stays on, so this run is not remembered.")
    stop = request.stop_after
    report(f"This run stops after {stop}.")
    try:
        if stop == "prompt":
            result = _write_prompt(root)
        elif stop == "conversation":
            result = create_conversation(root)
        elif stop == "storyboard":
            result = create_storyboard(root)
        elif stop == "frames":
            result = create_frames(root)
        elif stop == "voice":
            result = create_voice(root)
        elif stop == "video":
            result = create_video(root)
        else:
            result = create_metadata(root)
    finally:
        if request.reset:
            forget_memory(root)
    result["stop_after"] = stop
    result["next_stage"] = _next_stage(stop)
    return result


def _next_stage(stop: str) -> str:
    order = ("prompt", "conversation", "storyboard", "frames", "voice", "video", "metadata")
    index = order.index(stop)
    if index + 1 >= len(order):
        return ""
    return order[index + 1]


def _write_prompt(root: Path) -> dict:
    load_env(root / ".env")
    request_path = root / "01_input" / "request.json"
    request = load_request(request_path)
    sections, _plan_notes = resolve_sections(request)
    prompt_dir = root / "02_prompt"
    prompt_dir.mkdir(parents=True, exist_ok=True)
    prompt_path = prompt_dir / "prompt.json"
    if len(sections) == 1:
        section = _prepare_section(root, sections[0])
        report(f"Topic: {section.topic}. Mode: {section.mode}. Look: {section.style or 'auto'}.")
        report("Writing the prompt, then stopping.")
        prompt_path.write_text(json.dumps(build_prompt(section).to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        report(f"Writing {len(sections)} prompts, then stopping.")
        prompts = [build_prompt(_prepare_section(root, section)).to_dict() for section in sections]
        prompt_path.write_text(
            json.dumps({"stage": "prompt", "parts": prompts}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return {"request_path": request_path, "prompt_path": prompt_path}


def create_frames(root: Path) -> dict:
    storyboard_result = create_storyboard(root)
    request = load_request(root / "01_input" / "request.json")
    if storyboard_result["conversation"].get("mode") == "program":
        return _program_frames(root, request, storyboard_result)
    lesson = lesson_from_dict(storyboard_result["conversation"])
    storyboard = storyboard_from_dict(storyboard_result["storyboard"])
    frames_dir = root / "05_frames"
    report("Step 3 of 3. Drawing the pictures.")
    manifest = render_frames(
        lesson,
        storyboard,
        frames_dir,
        include_examples=request.include_examples,
        include_labels=request.include_labels,
        show_hand=request.show_hand,
        show_stick=request.show_stick,
        header=request.header,
        headline=request.headline,
        gender=request.voice,
        channel=request.channel,
        wide=is_video(request),
    )
    if lesson.mode == "words":
        _check_words_delivery(
            root,
            lesson,
            manifest["frames"],
            storyboard_result["conversation"],
            examples=request.include_examples,
        )
    report(f"Pictures ready. {len(manifest['frames'])} files.")
    return {
        **storyboard_result,
        "frames_dir": frames_dir,
        "frames_text_path": frames_dir / "frames.txt",
        "frames": manifest,
    }


def _join_program(frames_dir: Path, request, sections: list[dict], drawn: list[tuple], wide: bool) -> list[dict]:
    """A contents card opens several modes. Each new mode gets a title card, then a wipe."""
    from language_tutor.render.bridge import bridge_frames, card_name, contents_frames, wipe_frames

    frames: list[dict] = []
    language = request.learner_language or "en"
    modes = {str(item.get("mode", "")) for item in sections}
    if len(modes) > 1 and drawn and drawn[0][2]:
        quiz_kinds = {str(item.get("check", "")) for item in sections if item.get("mode") == "quiz" and item.get("check")}
        rows = []
        for item in sections:
            mode = str(item.get("mode", ""))
            check = str(item.get("check", ""))
            previous = "quiz" if mode == "quiz" and len(quiz_kinds) > 1 else ""
            rows.append((str(item.get("topic") or request.topic), card_name(mode, check, previous)))
        topics = []
        for item in sections:
            name = str(item.get("topic") or "")
            if name and name not in topics:
                topics.append(name)
        title = topics[0] if len(topics) == 1 else "This video"
        report("Drawing the contents.")
        opener = contents_frames(frames_dir / "opening", title, rows, wide, request.header, language)
        for card in opener:
            card["shot_id"] = 0
            card["part"] = 1
        frames.extend(opener)
        frames.extend(
            wipe_frames(
                frames_dir / "opening",
                "into",
                _still(opener[-1]["path"]),
                _still(drawn[0][2][0]["path"]),
                0,
                1,
            )
        )
    for index, (raw, _lesson, part_frames, bridge_shot) in enumerate(drawn):
        frames.extend(part_frames)
        if not bridge_shot or index + 1 >= len(drawn):
            continue
        nxt = sections[index + 1]
        report(f"Drawing the card for {nxt.get('mode', 'next')}.")
        cards = bridge_frames(
            frames_dir / f"part-{index + 1:02d}",
            str(nxt.get("topic") or request.topic),
            str(nxt.get("mode", "")),
            str(nxt.get("check", "")),
            wide,
            request.header,
            language,
            str(raw.get("mode", "")),
        )
        for card in cards:
            card["shot_id"] = bridge_shot
            card["part"] = index + 1
        frames.extend(cards)
        nxt_frames = drawn[index + 1][2]
        if nxt_frames:
            frames.extend(
                wipe_frames(
                    frames_dir / f"part-{index + 1:02d}",
                    "onward",
                    _still(cards[-1]["path"]),
                    _still(nxt_frames[0]["path"]),
                    bridge_shot,
                    index + 1,
                )
            )
    return frames


def _still(path: str):
    from PIL import Image

    with Image.open(path) as image:
        return image.convert("RGB")


def _bridge_between(current: dict, nxt: dict) -> bool:
    """A new mode, or a new quiz kind, gets a bridge. Two verbs do not."""
    if str(current.get("mode", "")) == str(nxt.get("mode", "")) == "conjugation":
        return False
    if str(current.get("mode", "")) != str(nxt.get("mode", "")):
        return True
    return str(current.get("check", "")) != str(nxt.get("check", "")) and str(nxt.get("mode", "")) == "quiz"


def _program_frames(root: Path, request, storyboard_result: dict) -> dict:
    frames_dir = root / "05_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("*.png"):
        old.unlink()
    report("Step 3 of 3. Drawing the pictures.")
    conversation = storyboard_result["conversation"]
    boards = storyboard_result["storyboard"]["sections"]
    drawn = []
    shifted = []
    offset = 0
    wide = is_video(request)
    for index, (raw, board_raw) in enumerate(zip(conversation["sections"], boards), start=1):
        lesson = lesson_from_dict(raw)
        board = storyboard_from_dict(board_raw)
        report(f"Drawing part {index}. {lesson.topic}. {lesson.mode}.")
        manifest = render_frames(
            lesson,
            board,
            frames_dir / f"part-{index:02d}",
            include_examples=request.include_examples,
            include_labels=request.include_labels,
            show_hand=request.show_hand,
            show_stick=request.show_stick,
            header=request.header,
            headline=request.headline,
            gender=request.voice,
            channel=request.channel,
            wide=wide,
        )
        frames = manifest["frames"]
        offset = shift_pair(frames, board.shots, offset, index)
        bridge_shot = 0
        if index < len(conversation["sections"]) and _bridge_between(raw, conversation["sections"][index]):
            offset += 1
            bridge_shot = offset
        drawn.append((raw, lesson, frames, bridge_shot))
        part_payload = board.to_dict()
        part_payload["topic"] = lesson.topic
        part_payload["mode"] = lesson.mode
        part_payload["part"] = index
        shifted.append(part_payload)
        if lesson.mode == "words":
            _check_words_delivery(
                root,
                lesson,
                frames,
                raw,
                examples=request.include_examples,
            )
    all_frames = _join_program(frames_dir, request, conversation["sections"], drawn, wide)
    combined = {
        "stage": "frames",
        "mode": "program",
        "topic": conversation.get("topic", ""),
        "style": request.style or "whiteboard",
        "width": int(manifest["width"]),
        "height": int(manifest["height"]),
        "frames": all_frames,
    }
    frames_text = frames_dir / "frames.txt"
    (frames_dir / "frames.json").write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")
    frames_text.write_text(
        "\n".join(f"{index}. {frame.get('voice', '')}" for index, frame in enumerate(all_frames, start=1)),
        encoding="utf-8",
    )
    storyboard_result["storyboard"]["sections"] = shifted
    storyboard_result["storyboard_path"].write_text(
        json.dumps(storyboard_result["storyboard"], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report(f"Pictures ready. {len(all_frames)} files.")
    return {
        **storyboard_result,
        "frames_dir": frames_dir,
        "frames_text_path": frames_text,
        "frames": combined,
    }


def _program_voice(frames_result: dict, request, speak, choose_voice) -> dict:
    voice_dir = frames_result["frames_dir"].parent / "06_voice"
    voice_dir.mkdir(parents=True, exist_ok=True)
    for old in voice_dir.glob("shot-*.mp3"):
        old.unlink()
    conversation = frames_result["conversation"]
    boards = frames_result["storyboard"]["sections"]
    frames = frames_result["frames"]["frames"]
    clips = []
    notes = []
    report("Speaking the lines.")
    for index, (raw, board_raw) in enumerate(zip(conversation["sections"], boards), start=1):
        lesson = lesson_from_dict(raw)
        board = storyboard_from_dict(board_raw)
        part_frames = [frame for frame in frames if frame.get("part") == index]
        manifest = render_voice(
            lesson,
            board,
            part_frames,
            voice_dir / f"part-{index:02d}",
            speak=speak,
            choose_voice=choose_voice,
            gender=request.voice,
        )
        clips.extend(manifest["clips"])
        notes.extend(manifest.get("notes", []))
    combined = {
        "stage": "voice",
        "mode": "program",
        "topic": conversation.get("topic", ""),
        "provider": "edge-tts" if speak is None else "test",
        "clips": clips,
        "notes": notes,
    }
    text_path = voice_dir / "voice.txt"
    (voice_dir / "voice.json").write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")
    text_path.write_text("\n".join(clip.get("text", "") for clip in clips), encoding="utf-8")
    report(f"Voices ready. {len(clips)} clips.")
    return {
        **frames_result,
        "voice_dir": voice_dir,
        "voice_text_path": text_path,
        "voice": combined,
    }


def create_voice(root: Path, speak=None, choose_voice=None) -> dict:
    frames_result = create_frames(root)
    request = load_request(root / "01_input" / "request.json")
    if frames_result["conversation"].get("mode") == "program":
        return _program_voice(frames_result, request, speak, choose_voice)
    lesson = lesson_from_dict(frames_result["conversation"])
    storyboard = storyboard_from_dict(frames_result["storyboard"])
    voice_dir = root / "06_voice"
    report("Speaking the lines.")
    manifest = render_voice(
        lesson,
        storyboard,
        frames_result["frames"]["frames"],
        voice_dir,
        speak=speak,
        choose_voice=choose_voice,
        gender=request.voice,
    )
    report(f"Voices ready. {len(manifest['clips'])} clips.")
    return {
        **frames_result,
        "voice_dir": voice_dir,
        "voice_text_path": voice_dir / "voice.txt",
        "voice": manifest,
    }


def create_video(
    root: Path,
    speak=None,
    choose_voice=None,
    encode_segment=None,
    join_segments=None,
    probe=None,
) -> dict:
    voice_result = create_voice(root, speak=speak, choose_voice=choose_voice)
    video_dir = root / "07_video"
    report("Cutting the video.")
    manifest = render_video(
        voice_result["frames"]["frames"],
        voice_result["voice"],
        video_dir,
        topic=str(voice_result["conversation"].get("topic", "")),
        width=int(voice_result["frames"].get("width", 1080)),
        height=int(voice_result["frames"].get("height", 1920)),
        encode_segment=encode_segment,
        join_segments=join_segments,
        probe=probe,
    )
    if str(voice_result["conversation"].get("mode")) == "words":
        video_lesson = lesson_from_dict(voice_result["conversation"])
        request = load_request(root / "01_input" / "request.json")
        _check_words_delivery(
            root,
            video_lesson,
            voice_result["frames"]["frames"],
            voice_result["conversation"],
            voice=voice_result["voice"],
            video_path=video_dir / "lesson.mp4",
            examples=request.include_examples,
        )
    report(f"Video ready. {manifest['seconds']} seconds.")
    return {
        **voice_result,
        "video_dir": video_dir,
        "video_text_path": video_dir / "video.txt",
        "video": manifest,
    }


def create_metadata(root: Path, speak=None, choose_voice=None, encode_segment=None, join_segments=None, probe=None, ask=None) -> dict:
    video_result = create_video(
        root,
        speak=speak,
        choose_voice=choose_voice,
        encode_segment=encode_segment,
        join_segments=join_segments,
        probe=probe,
    )
    conversation = video_result["conversation"]
    lesson = program_lesson(conversation) if conversation.get("mode") == "program" else lesson_from_dict(conversation)
    request = load_request(root / "01_input" / "request.json")
    if is_video(request):
        lesson = replace(lesson, aspect_ratio="16:9")
    identity = {
        "stage": "metadata",
        "metadata": "v1",
        "topic": lesson.topic,
        "mode": lesson.mode,
        "grammar_focus": lesson.grammar_focus,
        "lines": [line.target for line in lesson.lines],
    }
    key = request_key(identity)
    bundle = load_bundle(root, key)
    folder = root / "08_metadata"
    folder.mkdir(parents=True, exist_ok=True)
    if bundle is None:
        report("Writing the upload text.")
        pack = build_upload_pack(
            lesson,
            request.header,
            float(video_result["video"].get("seconds") or 0),
            ask=ask,
        )
        bundle = {"metadata": pack, "text": metadata_text(pack)}
        if not request.reset:
            save_bundle(root, key, bundle)
    else:
        report("Using the saved upload text, so no model is called.")
    text_path = folder / "metadata.txt"
    json_path = folder / "metadata.json"
    json_path.write_text(json.dumps(bundle["metadata"], ensure_ascii=False, indent=2), encoding="utf-8")
    text_path.write_text(bundle["text"], encoding="utf-8")
    report("Upload text ready.")
    return {
        **video_result,
        "metadata_dir": folder,
        "metadata_path": json_path,
        "metadata_text_path": text_path,
        "metadata": bundle["metadata"],
    }


def _spoken_lines(speaker: str, line) -> list[str]:
    say_in = line.say_in or "both"
    focus = line.target.strip()
    meaning = line.learner.strip()
    if say_in == "learner":
        spoken = [f"{speaker}: {meaning}"]
        if focus and focus.casefold() not in meaning.casefold():
            spoken.append(f"  {focus}")
    elif say_in == "target":
        spoken = [f"{speaker}: {focus}"]
        if meaning:
            spoken.append(f"  {meaning}")
    else:
        spoken = [f"{speaker}: {focus or meaning}"]
        if focus and meaning and meaning != focus:
            spoken.append(f"  {meaning}")
    example = line.example.strip()
    if example:
        spoken.append(f"  Example: {example}")
    return spoken


def _maybe_review_words(root: Path, conversation: dict) -> dict:
    """Review a words lesson. Other modes are left alone."""
    if conversation.get("mode") != "words":
        return {}
    review = review_words(root, lesson_from_dict(conversation))
    return {"review": review}


def _require_words_video(root: Path, lesson: Lesson, review: dict) -> None:
    """Words lessons are drawn. The old editing stop is not used."""
    del root, lesson, review


def _check_words_delivery(root, lesson, frames, conversation, voice=None, video_path=None, examples: bool = True) -> None:
    problems = inspect_words_delivery(
        lesson,
        frames,
        voice=voice,
        video_path=video_path,
        show_examples=examples,
    )
    write_words_presentation(root, problems)
    if not problems:
        if examples:
            report("The words sheet shows the reason and the example.")
        else:
            report("The words sheet shows the table only.")
        return
    history_id = ""
    stamp = conversation.get("words_review") if isinstance(conversation, dict) else None
    if isinstance(stamp, dict):
        history_id = str(stamp.get("history_id", ""))
    drop_words_history(root, history_id)
    joined = "\n".join(f"- {problem}" for problem in problems)
    raise RuntimeError(f"The words video does not deliver the lesson:\n{joined}")


def conversation_document(lesson: Lesson, notes: list[str]) -> dict:
    payload = lesson.to_dict()
    payload["stage"] = "conversation"
    payload["notes"] = notes
    return payload


def render_conversation(lesson: Lesson) -> str:
    names = {character.id: character.name for character in lesson.characters}
    lines = [
        lesson.topic,
        f"{lesson.level} · target {lesson.target_language} · learner {lesson.learner_language}",
        f"Grammar: {lesson.grammar_focus}",
        f"Setting: {lesson.setting}",
        "",
        HEADINGS.get(lesson.mode, "Lesson"),
    ]
    for line in lesson.lines:
        speaker = names.get(line.speaker, line.speaker)
        lines.extend(_spoken_lines(speaker, line))
        lines.append("")
    lines.append("Vocabulary")
    for item in lesson.vocabulary:
        lines.append(f"- {item.target} — {item.learner}")
    lines.append("")
    lines.append("Recap")
    for bullet in lesson.recap:
        lines.append(f"- {bullet}")
    lines.append("")
    lines.append("Quiz")
    for number, item in enumerate(lesson.quiz, start=1):
        lines.append(f"{number}. {item.question}")
        lines.append(f"   {item.answer}")
    return "\n".join(lines).rstrip() + "\n"
