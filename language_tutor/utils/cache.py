"""Save finished script bundles so the same request is not regenerated."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def request_key(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def cache_path(root: Path, key: str) -> Path:
    return root / ".cache" / "lessons" / f"{key}.json"


def load_bundle(root: Path, key: str) -> dict | None:
    path = cache_path(root, key)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_bundle(root: Path, key: str, bundle: dict) -> Path:
    path = cache_path(root, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
