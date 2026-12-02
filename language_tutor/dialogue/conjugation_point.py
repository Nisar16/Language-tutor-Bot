"""Read the label and the scene the model wrote. No verb is stored here."""

from __future__ import annotations

from language_tutor.schema import Lesson

_COPIED = {
    "one sentence",
    "the short meaning",
    "short meaning",
    "the meaning in one to three words",
    "why this line matters",
    "where or how this lesson is presented",
    "a real scene in two to four words",
    "a fact for this row only, or empty",
    "two or three word fact, or empty",
    "fact for this row only, or empty",
}
_FLAT_SCENE = {
    "a",
    "an",
    "the",
    "daily",
    "simple",
    "talk",
    "conversation",
    "example",
    "lesson",
    "verb",
    "practice",
    "basic",
    "normal",
    "general",
    "forms",
}


def topic_is_sentence(topic: str) -> bool:
    """A topic with more than one word is a sentence. One word is the infinitive."""
    words = [word.strip(".,!?;:\"'") for word in topic.split()]
    return len([word for word in words if word]) > 1


def row_note(text: str) -> tuple[str, str]:
    """A row label, and the letters inside the form that carry the fact.

    The model writes ``With someone`` or ``With isc || isc``. A lecture is ignored.
    """
    cleaned = " ".join(text.split())
    if not cleaned:
        return "", ""
    label, _, mark = cleaned.partition("||")
    first, _separator, rest = _split_sentence(label)
    first = first.strip(" .,:;\"'")
    # A one-word title followed by a lecture is the verb again, not a fact.
    if rest.strip() and len(first.split()) < 2:
        return "", ""
    if not first or len(first.split()) > 4:
        return "", ""
    mark = mark.strip(" .")
    if len(mark.split()) > 3:
        mark = ""
    return first, mark


def scene_name(text: str) -> str:
    """The example-card title. A grammar sentence is not a scene."""
    cleaned = " ".join(text.split()).strip()
    if not cleaned or any(mark in cleaned[:-1] for mark in ".!?"):
        return ""
    cleaned = cleaned.rstrip(".!? ").strip()
    words = cleaned.split()
    if not 1 <= len(words) <= 5:
        return ""
    return cleaned


def settle_conjugation(lesson: Lesson) -> Lesson:
    """Keep the short fact, and take the person label off an example that repeats the row."""
    focus = " ".join(lesson.grammar_focus.split()).strip()
    if focus and focus[-1] in ".!?" and not any(mark in focus[:-1] for mark in ".!?"):
        focus = focus[:-1].strip()
    if focus:
        lesson.grammar_focus = focus
    named = scene_name(lesson.setting)
    if named:
        lesson.setting = named
    for line in lesson.lines:
        label, mark = row_note(line.learning_point)
        if label:
            line.learning_point = f"{label} || {mark}" if mark else label
        italian, english = _example_sides(line.example)
        if italian and _repeats_row(italian, line.target):
            italian = _without_person(italian, line.target)
            line.example = f"{italian} || {english}" if english else italian
    return lesson


def conjugation_gaps(lesson: Lesson, *, require_examples: bool = True, topic: str = "") -> list[str]:
    """What is missing when the video would still be the same table with a new verb."""
    gaps: list[str] = []
    focus = " ".join(lesson.grammar_focus.split())
    focus_words = focus.split()
    if (
        not focus
        or focus.casefold() in _COPIED
        or not 1 <= len(focus_words) <= 3
        or focus[-1] in ".!?"
    ):
        gaps.append("grammar_focus must be the short meaning of this verb, one to three words, not a copied instruction.")
    scene = scene_name(lesson.setting)
    scene_words = [word.strip(",.") for word in scene.casefold().split()]
    if not scene or scene.casefold() in _COPIED or all(word in _FLAT_SCENE for word in scene_words):
        gaps.append("setting must be a real scene of two to four words, a place or a moment, not a copied instruction.")
    focus_key = focus.casefold()
    labels = []
    for line in lesson.lines:
        label, _mark = row_note(line.learning_point)
        if label and label.casefold() not in {line.learner.casefold(), focus_key}:
            labels.append(label)
    if not labels:
        gaps.append(
            "One row needs a one-to-three word fact that is true of this verb and wrong for a neighbour. "
            "An empty learning_point on every row is only a table."
        )
    if topic_is_sentence(topic):
        short = [line.index for line in lesson.lines if len(line.target.split()) < 3]
        if short:
            gaps.append(
                f"Line {short[0]} is only the verb. The topic is a sentence, so each line keeps the rest of that sentence."
            )
    if require_examples:
        for line in lesson.lines:
            italian = _example_target(line.example)
            if not italian:
                gaps.append(f"Line {line.index} needs an example from the scene.")
                continue
            if _repeats_row(italian, line.target):
                gaps.append(f"Line {line.index} repeats the table form inside the example.")
            elif not _uses_form(italian, line.target):
                gaps.append(f"Line {line.index} example does not use that row's form.")
    return gaps


def _split_sentence(text: str) -> tuple[str, str, str]:
    for mark in (".", "!", "?"):
        if mark in text:
            head, tail = text.split(mark, 1)
            return head, mark, tail
    return text, "", ""


def _example_sides(example: str) -> tuple[str, str]:
    text = " ".join(example.split())
    if "||" not in text:
        return "", ""
    italian, english = text.split("||", 1)
    return italian.strip(), english.strip()


def _example_target(example: str) -> str:
    italian, _english = _example_sides(example)
    return italian


def _without_person(example: str, target: str) -> str:
    """Drop the subject pronoun that repeats the table row. Keep the verb form."""
    words = example.split()
    if not words or not target.split():
        return example
    form = target.split()[-1].casefold().strip(".,!?")
    persons = {part.casefold() for part in target.replace("/", " ").split()[:-1]}
    persons.update({"io", "tu", "lui", "lei", "noi", "voi", "loro"})
    lowered = [word.strip(".,!?").casefold() for word in words]
    skip = {
        index - 1
        for index, word in enumerate(lowered)
        if word == form and index > 0 and lowered[index - 1] in persons
    }
    kept = [word for index, word in enumerate(words) if index not in skip]
    if not kept:
        return example
    if kept[0][:1].islower():
        kept[0] = kept[0][:1].upper() + kept[0][1:]
    text = " ".join(kept)
    if text[-1] not in ".!?":
        text += "."
    return text


def _repeats_row(example: str, target: str) -> bool:
    example_words = example.casefold().strip(" .!?").split()
    target_words = " ".join(target.split()).casefold().split()
    if len(target_words) < 2:
        return False
    width = len(target_words)
    return any(example_words[index : index + width] == target_words for index in range(len(example_words) - width + 1))


def _uses_form(example: str, target: str) -> bool:
    parts = " ".join(target.split()).casefold().split()
    if not parts:
        return False
    return parts[-1] in example.casefold().strip(" .!?").split()
