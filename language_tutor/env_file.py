"""Load keys from the project .env file into the process environment."""

from __future__ import annotations

import os
from collections.abc import MutableMapping
from pathlib import Path


def load_env(path: Path, environ: MutableMapping[str, str] | None = None) -> None:
    """Fill empty environment variables from a KEY=value file.

    A value already set in the environment is left as it is.
    Blank values and comments are ignored.
    """
    target = os.environ if environ is None else environ
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if not key or not value:
            continue
        if target.get(key, "").strip():
            continue
        target[key] = value
