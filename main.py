"""Create the lesson, the pictures, the voices, and the video, from 01_input/request.json.

Edit that file, then run:

    python main.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from language_tutor.dialogue.providers import LessonError
from language_tutor.pipeline import run


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("Starting. Each step prints as it begins.", flush=True)
    try:
        result = run(ROOT)
    except (LessonError, RuntimeError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if "prompt_path" in result:
        print(f"Prompt: {result['prompt_path']}")
    conversation = result.get("conversation")
    if conversation is not None:
        print(f"Conversation: {result['text_path']}")
        sections = conversation.get("sections") if isinstance(conversation.get("sections"), list) else []
        if sections:
            focuses = [
                " ".join(str(part.get("grammar_focus") or part.get("topic") or "").split())
                for part in sections
            ]
            focuses = [item for item in focuses if item]
            lines = sum(len(part.get("lines") or []) for part in sections)
            print(f"Grammar: {' | '.join(focuses)}")
            print(f"Lines: {lines}")
        else:
            print(f"Grammar: {conversation.get('grammar_focus', '')}")
            print(f"Lines: {len(conversation.get('lines') or [])}")
        for note in conversation.get("notes", []):
            print(f"Note: {note}")
    if "storyboard" in result:
        print(f"Storyboard: {result['storyboard_text_path']}")
        board = result["storyboard"]
        shots = list(board.get("shots") or [])
        for part in board.get("sections") or []:
            shots.extend(part.get("shots") or [])
        print(f"Shots: {len(shots)}")
        print(f"Look: {result['storyboard']['style']}")
        for note in result["storyboard"].get("notes", []):
            print(f"Note: {note}")
    if "frames" in result:
        print(f"Frames: {result['frames_text_path']}")
        print(f"Pictures: {len(result['frames']['frames'])}")
    if "voice" in result:
        print(f"Voice: {result['voice_text_path']}")
        print(f"Clips: {len(result['voice']['clips'])}")
    if "video" in result:
        print(f"Video: {result['video']['path']}")
        print(f"Length: {result['video']['seconds']} seconds.")
    if "metadata" in result:
        print(f"Upload text: {result['metadata_text_path']}")
        print(f"Title: {result['metadata']['youtube_title']}")
    print(f"Stopped after {result['stop_after']}.")
    folders = ["02_prompt", "03_conversation", "04_storyboard", "05_frames"]
    if "voice" in result:
        folders.append("06_voice")
    if "video" in result:
        folders.append("07_video")
    if "metadata" in result:
        folders.append("08_metadata")
    print("Look at " + ", ".join(folders[:-1]) + ", and " + folders[-1] + ".")
    if result["next_stage"]:
        print(f"The next stage is {result['next_stage']}. This run does not start it.")
    else:
        print("This is the last stage.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
