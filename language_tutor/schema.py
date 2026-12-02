"""Shared lesson contract.

Every later stage (voice, images, subtitles, final render) reads these objects.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Character:
    id: str
    name: str
    role: str
    description: str
    voice: str


@dataclass
class Line:
    index: int
    speaker: str
    target: str
    learner: str
    learning_point: str
    duration_sec: float
    say_in: str = "both"
    example: str = ""


@dataclass
class VocabItem:
    target: str
    learner: str


@dataclass
class QuizItem:
    question: str
    answer: str


@dataclass
class Lesson:
    topic: str
    learner_language: str
    target_language: str
    level: str
    style: str
    mode: str
    aspect_ratio: str
    grammar_focus: str
    setting: str
    gloss_language: str
    provider: str
    characters: list[Character] = field(default_factory=list)
    vocabulary: list[VocabItem] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    recap: list[str] = field(default_factory=list)
    quiz: list[QuizItem] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class BoardBeat:
    at_sec: float
    voice: str
    learner: str
    target: str
    kind: str


@dataclass
class Shot:
    shot_id: int
    kind: str
    camera: str
    description: str
    speaker: str | None
    line_indexes: list[int]
    on_screen_text: str
    answer_text: str
    duration_sec: float
    spoken: str = ""
    example: str = ""
    beats: list[BoardBeat] = field(default_factory=list)


@dataclass
class Storyboard:
    aspect_ratio: str
    style: str
    shots: list[Shot] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class LessonRequest:
    topic: str
    learner_language: str = "en"
    target_language: str = "it"
    level: str = "A1"
    style: str = ""
    mode: str = "dialogue"
    length: int = 6
    lengths: tuple = ()
    learner_name: str = "Alex"
    local_name: str = ""
    extra_instructions: str = ""
    source_text: str = ""
    outside_source: bool = False
    provider: str = "auto"
    include_examples: bool = False
    include_labels: bool = False
    include_quiz: bool = False
    show_hand: bool = False
    show_stick: bool = False
    header: str = ""
    headline: str = ""
    channel: str = "bella"
    voice: str = "male"
    stop_after: str = "frames"
    reset: bool = False
    compare: str = ""
    quiz: str = ""
    quiz_style: str = ""
    seen_words: str = ""
    parts: tuple = ()
    topics: tuple = ()
    modes: tuple = ()
    quizzes: tuple = ()
    material: str = ""
    format: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        # These only decide the pictures, the voice, and where a run stops. They must not change the saved lesson.
        data.pop("stop_after", None)
        data.pop("include_labels", None)
        data.pop("show_hand", None)
        data.pop("show_stick", None)
        data.pop("header", None)
        data.pop("headline", None)
        data.pop("channel", None)
        data.pop("voice", None)
        data.pop("reset", None)
        if not data.get("lengths"):
            data.pop("lengths", None)
        if not data.get("parts"):
            data.pop("parts", None)
        if not data.get("topics"):
            data.pop("topics", None)
        if not data.get("modes"):
            data.pop("modes", None)
        if not data.get("quizzes"):
            data.pop("quizzes", None)
        if not data.get("material"):
            data.pop("material", None)
        if not data.get("format"):
            data.pop("format", None)
        if data.get("mode") != "quiz" or data.get("quiz") != "vocabulary":
            data.pop("quiz_style", None)
            data.pop("seen_words", None)
        elif not data.get("seen_words"):
            data.pop("seen_words", None)
        return data


def lesson_from_dict(data: dict) -> Lesson:
    characters = [Character(**item) for item in data.get("characters", [])]
    vocabulary = [VocabItem(**item) for item in data.get("vocabulary", [])]
    lines = [Line(**item) for item in data.get("lines", [])]
    quiz = [QuizItem(**item) for item in data.get("quiz", [])]
    return Lesson(
        topic=data["topic"],
        learner_language=data["learner_language"],
        target_language=data["target_language"],
        level=data["level"],
        style=data["style"],
        mode=data["mode"],
        aspect_ratio=data.get("aspect_ratio", "9:16"),
        grammar_focus=data.get("grammar_focus", ""),
        setting=data.get("setting", ""),
        gloss_language=data.get("gloss_language", data["learner_language"]),
        provider=data.get("provider", "unknown"),
        characters=characters,
        vocabulary=vocabulary,
        lines=lines,
        recap=list(data.get("recap", [])),
        quiz=quiz,
    )


def storyboard_from_dict(data: dict) -> Storyboard:
    shots = [_shot_from_dict(item) for item in data.get("shots", [])]
    return Storyboard(
        aspect_ratio=data.get("aspect_ratio", "9:16"),
        style=data["style"],
        shots=shots,
    )


def _shot_from_dict(item: dict) -> Shot:
    raw = dict(item)
    beats = [
        BoardBeat(
            at_sec=float(beat.get("at_sec", 0)),
            voice=str(beat.get("voice", "")),
            learner=str(beat.get("learner", "")),
            target=str(beat.get("target", "")),
            kind=str(beat.get("kind", "")),
        )
        for beat in raw.pop("beats", [])
        if isinstance(beat, dict)
    ]
    return Shot(**raw, beats=beats)
