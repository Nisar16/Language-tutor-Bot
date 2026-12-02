"""Two uses of one word, taken from the line the model wrote.

Most words stay on one example. A second slide opens only when that line's
example names both uses. The language being taught does not change the rule.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WordUse:
    label: str
    italian: str
    english: str


def two_uses(target: str, example: str = "", level: str = "A1") -> tuple[WordUse, WordUse] | None:
    """The model marks two uses in the example. Any other line stays one example."""
    del target, level
    return _from_example(example)


def _from_example(example: str) -> tuple[WordUse, WordUse] | None:
    if "##" not in example:
        return None
    sides = [side.strip() for side in example.split("##")]
    if len(sides) != 2:
        return None
    uses = []
    for side in sides:
        parts = [part.strip() for part in side.split("||")]
        if len(parts) < 3 or not all(parts[:3]):
            return None
        uses.append(WordUse(parts[0], parts[1], parts[2]))
    return uses[0], uses[1]
