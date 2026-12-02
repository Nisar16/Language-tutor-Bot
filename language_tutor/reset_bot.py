"""Clear saved lessons so the next run is the first video.

The request file and source.txt stay. Reset stays on until you turn it
off. While it is on, the run makes this video and does not remember it.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

_CLEARED = (
    ".cache",
    "history",
    "02_prompt",
    "03_conversation",
    "04_storyboard",
    "05_frames",
    "06_voice",
    "07_video",
    "08_metadata",
    "09_review",
)

_MEMORY_NAMES = {
    "last_place.txt",
    "past-trio.txt",
    "catalog.json",
    "assigned.json",
    "tmp_voice_check.mp3",
}

_OUTPUTS = (
    "02_prompt",
    "03_conversation",
    "04_storyboard",
    "05_frames",
    "06_voice",
    "07_video",
    "08_metadata",
)


def fresh_start(root: Path) -> None:
    """Remove lesson memory and the last rendered video. Leave the input files."""
    for name in _CLEARED:
        folder = root / name
        if folder.exists():
            shutil.rmtree(folder)
    _drop_stray_files(root)


def forget_memory(root: Path) -> None:
    """Drop every saved trace from this run. Leave the pictures, the voice, and the video."""
    for name in (".cache", "history", "09_review"):
        folder = root / name
        if folder.exists():
            shutil.rmtree(folder)
    for name in _OUTPUTS:
        folder = root / name
        if not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            if path.is_file() and path.name in _MEMORY_NAMES:
                path.unlink()
    _drop_stray_files(root)


def _drop_stray_files(root: Path) -> None:
    """Loose files at the project root, such as a voice check or a place note."""
    for path in root.glob("tmp_*"):
        if path.is_file():
            path.unlink()
    for name in _MEMORY_NAMES:
        path = root / name
        if path.is_file():
            path.unlink()


def disarm_reset(path: Path) -> None:
    """Turn reset off in the request file without changing the topic or the mode."""
    text = path.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'("reset"\s*:\s*)true\b',
        r"\1false",
        text,
        count=1,
        flags=re.IGNORECASE,
    )
    if count:
        path.write_text(updated, encoding="utf-8")
