"""How a teacher says a words line.

The word on the list is presented clearly. An example is one explanation:
a question sits a little higher, and a wish sits a little brighter. A word
longer than four letters is only a little slower. The rest of the sentence
stays with it, so the voice does not stop between words.
"""

from __future__ import annotations


class Delivery:
    def __init__(self, text: str, rate: str, pitch: str, volume: str = "+0%") -> None:
        self.text = text
        self.rate = rate
        self.pitch = pitch
        self.volume = volume


def mistake_line(text: str, delivery: str, focus: str = "", pitch: str = "+0Hz") -> list[Delivery]:
    """One natural sentence. The picture marks the mistake, so the voice does not."""
    del delivery, focus
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    return [Delivery(cleaned, "+0%", _hz(pitch, 0), "+0%")]


def plan(text: str, focus: str = "", pitch: str = "+0Hz") -> list[Delivery]:
    """The deliveries for one spoken line, already grouped."""
    tokens = text.split()
    if not tokens:
        return []
    focus_key = _key(focus)
    question = text.endswith("?")
    bang = text.endswith("!")
    presenting = (
        len(tokens) == 1
        and bool(focus_key)
        and _key(tokens[0]) == focus_key
        and not question
        and not bang
    )
    if presenting:
        return [Delivery(tokens[0], _rate(tokens[0]), _hz(pitch, 4), "+8%")]
    tone = _hz(pitch, 6) if question or bang else _hz(pitch, 0)
    pieces: list[Delivery] = []
    for token in tokens:
        rate = _rate(token)
        if pieces and pieces[-1].rate == rate and pieces[-1].pitch == tone:
            pieces[-1].text = f"{pieces[-1].text} {token}"
            continue
        pieces.append(Delivery(token, rate, tone))
    return pieces


def _rate(token: str) -> str:
    return "-12%" if _letters(token) > 4 else "+0%"


def _letters(token: str) -> int:
    bare = token.strip(".,!?;:…\"'")
    return sum(1 for char in bare.casefold() if char.isalnum())


def _key(token: str) -> str:
    return "".join(char for char in token.casefold() if char.isalnum())


def _hz(base: str, delta: int) -> str:
    number = int(base.lower().replace("hz", "").replace("+", "") or "0")
    return f"{number + delta:+d}Hz"
