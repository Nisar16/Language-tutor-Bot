"""Short progress lines for a long run. They print immediately."""

from __future__ import annotations


def report(message: str) -> None:
    print(message, flush=True)
