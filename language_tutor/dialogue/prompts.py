"""Prompt engineer.

Reads the lesson request and writes the instructions for the chosen lesson shape.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from language_tutor.dialogue.conjugation_brief import conjugation_fields
from language_tutor.dialogue.conjugation_point import topic_is_sentence
from language_tutor.dialogue.substance import substance
from language_tutor.dialogue.words_brief import words_fields
from language_tutor.review.words import classify_topic
from language_tutor.schema import LessonRequest
from language_tutor.storyboard.shot_planner import LANGUAGE_NAMES

SYSTEM_PROMPT = """You write short language lessons for a professional tutor.
Return one JSON object and nothing else. No markdown fences.
This stage is the lesson script only. Do not plan images or a finished video.

Rules:
- Follow the requested lesson shape exactly.
- One grammar focus for the whole lesson.
- Lines are short enough for subtitles: at most 10 words in the target language.
- The target-language lines must be natural and correct for the requested level.
- Each line is spoken in one language. Do not translate every line into both languages.
- Include at least 3 vocabulary items and a 3-bullet recap.
- Add quiz items only when the user instructions ask for a quiz.
- Quiz questions are in the learner language. Quiz answers are in the target language.
- duration_sec is a float between 2.4 and 6.0.
- Use the character names and speaker ids given for this shape.
- When the learner pastes their own wording, teach that wording. Keep the topic, mode, and style from the request. Do not replace the scene with a different one.
"""

PERSONS = {
    "it": "io, tu, lui/lei, noi, voi, loro",
    "es": "yo, tú, él/ella, nosotros, vosotros, ellos/ellas",
    "fr": "je, tu, il/elle, nous, vous, ils/elles",
    "de": "ich, du, er/sie/es, wir, ihr, sie/Sie",
    "en": "I, you, he/she, we, you plural, they",
}

HEADINGS = {
    "dialogue": "Conversation",
    "words": "Words",
    "compare": "Compare",
    "mistakes": "Common mistakes",
    "quiz": "Quiz",
    "conjugation": "Conjugation",
    "past": "Past",
    "pattern": "Pattern",
    "qa": "Questions",
    "story": "Story",
    "explanation": "Explanation",
    "lives": "One word",
}


@dataclass
class PromptPackage:
    system: str
    user: str
    brief: dict

    def to_dict(self) -> dict:
        return {"stage": "prompt", **asdict(self)}


def build_prompt(request: LessonRequest) -> PromptPackage:
    local_name = request.local_name.strip() or "Choose a natural first name for the local speaker."
    extra = request.extra_instructions.strip() or "None."
    taught = LANGUAGE_NAMES.get(request.target_language, request.target_language)
    known = LANGUAGE_NAMES.get(request.learner_language, request.learner_language)
    samples = _json_samples(request)
    if topic_is_order(request.topic):
        topic_line = "Topic: the pasted wording. The word order is not the subject."
    elif request.mode == "dialogue" and not request.topic.strip():
        topic_line = "Topic: none given. Choose one everyday situation that fits the level."
    else:
        topic_line = f"Topic: {request.topic}"
    user = f"""Create a {request.level} lesson.
The language being taught is {taught}. Write every target field, and every example before ||, in {taught}.
Write meanings and the text after || in {known}. Do not use another language for the target fields.
Lesson shape: {request.mode}
{topic_line}
Target language code: {request.target_language}
Learner language code: {request.learner_language}
Learner name: {request.learner_name}
Local speaker name: {local_name}
{length_line(request)}
Extra instructions: {extra}

{source_instructions(request)}
{material_rule(request)}
{mode_instructions(request)}
{language_choice(request)}
{example_instructions(request)}
{topic_list_rule(request)}
{multiple_topics_rule(request)}
{quiz_instructions(request)}

JSON shape:
{{
  "topic": "{_topic_field(request)}",
  "learner_language": "{request.learner_language}",
  "target_language": "{request.target_language}",
  "level": "{request.level}",
  "mode": "{mode_field(request)}",
  "grammar_focus": "{samples['grammar_focus']}",
  "setting": "{samples['setting']}",
  "characters": {character_example(request)},
  "vocabulary": [{{"target": "word", "learner": "meaning"}}],
  "lines": [
    {{
      "index": 1,
      "speaker": "{speaker_id(request)}",
      "say_in": "learner, target, or both",
      "target": "{samples.get("target", "only the word or phrase being taught, or the spoken target line")}",
      "learner": "{samples.get("learner", "the complete translation in the learner language")}",
      "example": "{samples['example']}",
      "learning_point": "{samples['learning_point']}",
      "duration_sec": 3.2
    }}
  ],
  "recap": ["bullet", "bullet", "bullet"],
  "quiz": [{{"question": "learner language question", "answer": "target language answer"}}]
}}
{samples['warning']}
"""
    brief = {
        "topic": request.topic,
        "learner_language": request.learner_language,
        "target_language": request.target_language,
        "level": request.level,
        "mode": request.mode,
        "line_count": request.length,
        "learner_name": request.learner_name,
        "local_name": request.local_name,
        "extra_instructions": request.extra_instructions,
        "has_source_text": bool(request.source_text.strip()),
    }
    return PromptPackage(system=SYSTEM_PROMPT, user=user, brief=brief)


def _json_samples(request: LessonRequest) -> dict[str, str]:
    """Instruction text inside the JSON sample. A conjugation must not copy the generic placeholders."""
    if request.mode == "conjugation":
        return {
            "grammar_focus": "the meaning in one to three words",
            "setting": "a real scene in two to four words",
            "example": "a scene sentence that uses the form || the same sentence in the learner language",
            "learning_point": "a fact for this row only, or empty",
            "warning": "Do not copy the instruction text from the JSON shape. A copied instruction is rejected.\n",
        }
    if request.mode == "quiz" and request.quiz == "situation":
        known = known_name(request)
        taught = taught_name(request)
        return {
            "grammar_focus": "the quiz name in the learner language",
            "setting": "quiz=situation",
            "target": "pattern || the line to say",
            "learner": f"one short {known} scene, at most 12 words || the {known} question",
            "example": "A. choice || B. choice || C. choice || D. choice",
            "learning_point": (
                f"A || why this fits || the line to say "
                f"## the line to say = its {known} translation "
                f"## a short usage note "
                f"## one more practical {taught} line = its {known} translation"
            ),
            "warning": (
                "The lines array needs one object for every requested question. One object is rejected. "
                "The sample shows the shape of one object. Write every requested object, not only that one. "
                "Every target starts with a pattern. "
                "The scene before || is one sentence of at most 12 words. That is the only spoken scene. "
                "Each question has a different correct answer. Do not reuse a line. "
                "A speaking question uses the best line as the correct choice. "
                "Do not add a listening question. "
                "Replace the sample words with the real question. Do not copy the instruction text into a line.\n"
            ),
        }
    if request.mode == "quiz" and request.quiz == "grammar":
        known = known_name(request)
        return {
            "grammar_focus": "the quiz name in the learner language",
            "setting": "quiz=grammar",
            "target": "pattern || the sentence under test, with ___ when a form is missing",
            "learner": f"the short rule || the {known} question",
            "example": "A. form || B. form || C. form || D. form",
            "learning_point": (
                f"A || the rule in one sentence || the finished sentence "
                f"## the finished sentence = its {known} translation"
            ),
            "warning": (
                "The lines are the questions. Leave the quiz list empty. "
                "The sample shows one line. Write every requested line, not only that one. "
                "Every target starts with a pattern. "
                "choose_correct_form keeps one ___ in the sentence. "
                "The finished sentence uses the correct choice. "
                "Do not add a second example after the translation. "
                "Replace the sample words with the real question. Do not copy the instruction text into a line.\n"
            ),
        }
    if request.mode == "quiz" and request.quiz == "natural":
        known = known_name(request)
        taught = taught_name(request)
        return {
            "grammar_focus": "the quiz name in the learner language",
            "setting": "quiz=natural",
            "target": "pattern || the natural sentence",
            "learner": f"the situation || the {known} question",
            "example": "A. full line || B. full line || C. full line || D. full line",
            "learning_point": (
                f"A || why people say this || the natural sentence "
                f"## the natural sentence = its {known} translation "
                f"## a short usage note ## one more native sentence = its {known} translation"
            ),
            "warning": (
                "The lines are the questions. Leave the quiz list empty. "
                "The sample shows one line. Write every requested line, not only that one. "
                "Every target starts with a pattern. "
                "The correct choice is the natural sentence, except when the pattern is identify_unnatural. "
                "Then the correct choice is the awkward line, and the natural sentence is the one people should say. "
                f"Keep the ## translation, the usage note, and one more {taught} sentence. "
                "Replace the sample words with the real question. Do not copy the instruction text into a line.\n"
            ),
        }
    if request.mode == "quiz" and request.quiz == "completion":
        known = known_name(request)
        return {
            "grammar_focus": "the quiz name in the learner language",
            "setting": "quiz=completion",
            "target": "pattern || one sentence with ___ for the missing piece",
            "learner": f"a short {known} question that does not name the answer",
            "example": "A. choice || B. choice || C. choice || D. choice",
            "learning_point": (
                f"A || why this piece fits || the finished sentence ## the finished sentence = its natural {known} translation"
            ),
            "warning": (
                "The lines are the questions. Leave the quiz list empty. "
                "The sample shows one line. Write every requested line, not only that one. "
                "Keep one ___ in every target. "
                "End every learning_point with ## the finished sentence = its translation. "
                "Replace the sample words with the real question. Do not copy the instruction text into a line.\n"
            ),
        }
    if request.mode == "quiz":
        return {
            "grammar_focus": "the quiz name in the learner language",
            "setting": f"quiz={request.quiz or 'vocabulary'}",
            "learner": "the question in the learner language",
            "example": "A. choice || B. choice || C. choice || D. choice",
            "learning_point": "B || the reason || the correct line in the target language",
            "warning": (
                "The lines are the questions. Leave the quiz list empty. "
                "Do not copy the instruction text into a line.\n"
            ),
        }
    if request.mode == "mistakes":
        taught = taught_name(request)
        known = known_name(request)
        return {
            "grammar_focus": "the kind of mistake, in a few words",
            "setting": "common beginner mistakes",
            "example": "",
            "learning_point": "the direct rule for this pair",
            "warning": (
                "Every line is one mistake beginners really say. "
                f"target is 'wrong {taught} || correct {taught}'. "
                f"learner is the {known} of the wrong line || the {known} of the correct line. "
                "Write both translations. Do not leave either side empty. "
                "learning_point is the direct rule under the correct line. It is not spoken. "
                "A label that only fills the space is rejected.\n"
            ),
        }
    if request.mode == "lives":
        from language_tutor.dialogue.lives_word import named_lives_word

        taught = taught_name(request)
        known = known_name(request)
        word = named_lives_word(request.topic)
        return {
            "grammar_focus": (
                f"{word} || [plain {known} meaning]"
                if word
                else f"the exact {taught} word || [plain {known} meaning]"
            ),
            "setting": "everyday expressions",
            "target": "the expression",
            "learner": f"the natural {known} of the whole expression",
            "example": "",
            "learning_point": "the situation in a few words, or empty",
            "warning": (
                "grammar_focus is mandatory and must contain the exact main word, then ||, "
                f"then its actual plain meaning in {known}. Replace the bracketed instruction with the meaning; "
                "never copy the brackets. For example: 'chiamare || to call' or 'fare || to do / to make'. "
                "Never return only the main word, an empty meaning, or a description of the lesson.\n"
                "One expression per line. Each line is a different situation. "
                "Do not copy the sample wording. A copied instruction is rejected.\n"
            ),
        }
    if request.mode == "compare":
        known = known_name(request)
        return {
            "grammar_focus": f"Left || Right || left {known} || right {known}",
            "setting": "template=situation",
            "example": "",
            "learning_point": "",
            "warning": (
                "Every line uses both sides. "
                "target is 'left sentence || right sentence'. "
                f"learner is 'left {known} || right {known}'. "
                "A line with one side is rejected. "
                "Write this topic's own sentences. Do not copy the placeholder words.\n"
            ),
        }
    return {
        "grammar_focus": "one sentence",
        "setting": "where or how this lesson is presented",
        "example": "the sample that shows this same point in use, or empty",
        "learning_point": "why this line matters",
        "warning": "",
    }


def taught_name(request: LessonRequest) -> str:
    return LANGUAGE_NAMES.get(request.target_language, request.target_language)


def known_name(request: LessonRequest) -> str:
    return LANGUAGE_NAMES.get(request.learner_language, request.learner_language)


def mistake_reason_rule(request: LessonRequest) -> str:
    """The line under the correct sentence. One direct rule, not a label."""
    taught = taught_name(request)
    known = known_name(request)
    return (
        "learning_point is the line printed under the correct sentence. It is written, not spoken. "
        f"Write it in {known}. "
        "Write the direct reason this pair exists: the real rule, in one plain sentence. "
        "A beginner who reads only that line should know what to change, and why the correct line is the one to say. "
        "The same reason must still be true in another sentence of the same kind. "
        f"Do not restate the {known} translation. Do not write another example. "
        "Do not fill the space with a label such as Use WORD for this, This is correct, Word order, or Remember this. "
        f"Put the {taught} word in capitals only when that word is the one that moves or the one that replaces the wrong word. "
        "One sentence, at most 12 words. "
        f"Use only a rule that is true in {taught}. Do not import a rule from another language."
    )


def topic_is_order(topic: str) -> bool:
    """The word order means: use the paste. It is not the subject of the lesson."""
    return " ".join(str(topic).split()).casefold() in {"order", "orders"}


def topic_subjects(topic: str) -> list[str]:
    """Several subjects in one field, such as train station, gym or gym, cafe."""
    text = " ".join(str(topic).split())
    if len(text) < 3 or (text.startswith("[") and text.endswith("]")):
        return []
    if re.search(r"\bvs\.?\b|\bversus\b", text, flags=re.IGNORECASE):
        return []
    if not re.search(r"[,;]", text):
        return []
    parts = [part.strip(" .") for part in re.split(r"[,;]+", text) if part.strip(" .")]
    if len(parts) < 2 or any(re.search(r"[.?!]", part) or len(part.split()) > 4 for part in parts):
        return []
    return parts


def compare_topics(topic: str) -> list[str]:
    """Several comparisons in one field. One pair, such as venire vs andare, stays whole."""
    text = " ".join(str(topic).split())
    if not re.search(r"[,;]", text):
        return []
    if re.search(r"\bvs\.?\b|\bversus\b", text, flags=re.IGNORECASE):
        parts = [part.strip(" .") for part in re.split(r"[,;]+", text) if part.strip(" .")]
        if len(parts) < 2 or any(len(part.split()) > 8 for part in parts):
            return []
        return parts
    return topic_subjects(text)


def topic_items(topic: str) -> list[str]:
    """A topic written as [one, two] is that list. Anything else is a normal topic."""
    text = " ".join(str(topic).split())
    if len(text) < 2 or not text.startswith("[") or not text.endswith("]"):
        return []
    return [part.strip() for part in text[1:-1].split(",") if part.strip()]


def topic_locks_lines(request: LessonRequest) -> bool:
    """A listed topic is the whole lesson, except where the mode already has a fixed chart."""
    if request.mode in {"conjugation", "past", "compare"}:
        return False
    if topic_items(request.topic):
        return True
    if request.mode == "quiz" and request.quiz == "vocabulary":
        from language_tutor.dialogue.quiz_cards import vocabulary_plan

        return vocabulary_plan(request.topic, request.level).kind == "exact"
    if request.mode == "quiz" and request.quiz == "completion":
        from language_tutor.dialogue.quiz_cards import completion_plan

        return completion_plan(request.topic, request.level).kind == "exact"
    if request.mode == "quiz" and request.quiz == "natural":
        from language_tutor.dialogue.quiz_cards import natural_plan

        return natural_plan(request.topic, request.level).kind == "exact"
    if request.mode == "quiz" and request.quiz == "grammar":
        from language_tutor.dialogue.quiz_cards import grammar_plan

        return grammar_plan(request.topic, request.level).kind == "exact"
    if request.mode == "quiz" and request.quiz == "situation":
        from language_tutor.dialogue.quiz_cards import situation_plan

        return situation_plan(request.topic, request.level).kind == "exact"
    return False


def pasted_rows(text: str) -> list[str]:
    """The real lines in a paste. Comment lines and blank lines stay out."""
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def source_pairs(text: str) -> list[tuple[str, str]]:
    """One pasted row is one pair. A tab, ||, or a second sentence splits the two sides."""
    pairs: list[tuple[str, str]] = []
    for raw in pasted_rows(text):
        if "\t" in raw:
            left, right = raw.split("\t", 1)
        elif "||" in raw:
            left, right = raw.split("||", 1)
        else:
            found = re.search(r"^(.*\S)\s+([A-ZÀ-Ý].*)$", raw)
            if not found:
                continue
            left, right = found.group(1), found.group(2)
        left, right = " ".join(left.split()), " ".join(right.split())
        if left and right:
            pairs.append((left, right))
    return pairs


def lesson_length(request: LessonRequest) -> int:
    """The length the mode would use with no paste. A listed topic uses one line per item."""
    from language_tutor.dialogue.program import VIDEO_MAX

    if request.mode == "quiz" and request.quiz == "vocabulary":
        from language_tutor.dialogue.quiz_cards import vocabulary_plan

        plan = vocabulary_plan(request.topic, request.level)
        if plan.kind == "exact" and plan.words:
            return max(1, min(VIDEO_MAX, len(plan.words)))
    if request.mode == "quiz" and request.quiz == "completion":
        from language_tutor.dialogue.quiz_cards import completion_plan

        plan = completion_plan(request.topic, request.level)
        if plan.kind == "exact" and plan.items:
            return max(1, min(VIDEO_MAX, len(plan.items)))
    if request.mode == "quiz" and request.quiz == "natural":
        from language_tutor.dialogue.quiz_cards import natural_plan

        plan = natural_plan(request.topic, request.level)
        if plan.kind == "exact" and plan.items:
            return max(1, min(VIDEO_MAX, len(plan.items)))
    if request.mode == "quiz" and request.quiz == "grammar":
        from language_tutor.dialogue.quiz_cards import grammar_plan

        plan = grammar_plan(request.topic, request.level)
        if plan.kind == "exact" and plan.items:
            return max(1, min(VIDEO_MAX, len(plan.items)))
    if request.mode == "quiz" and request.quiz == "situation":
        from language_tutor.dialogue.quiz_cards import situation_plan

        plan = situation_plan(request.topic, request.level)
        if plan.kind == "exact" and plan.items:
            return max(1, min(VIDEO_MAX, len(plan.items)))
    items = topic_items(request.topic)
    if topic_locks_lines(request):
        return max(1, min(VIDEO_MAX, len(items)))
    return request.length


def hint_limit(request: LessonRequest) -> int | None:
    """outside_source off stays inside the paste. On, the normal length may go further."""
    if not request.source_text.strip() or request.outside_source:
        return None
    rows = pasted_rows(request.source_text)
    if not rows:
        return None
    from language_tutor.dialogue.program import VIDEO_MAX

    if request.mode == "mistakes":
        return max(1, min(VIDEO_MAX, len(source_pairs(request.source_text)) or len(rows)))
    return max(1, min(VIDEO_MAX, len(rows)))


def length_line(request: LessonRequest) -> str:
    from language_tutor.dialogue.program import video_bounds

    def near(count: int, unit: str) -> str:
        return (
            f"Aim close to {count}. One or two fewer is fine when the next {unit} would repeat an idea. "
            "Do not stop halfway. Do not go past that number. "
            "Do not add a weak line only to fill the count. "
        )

    bounds = video_bounds(request)
    if bounds is not None and request.mode in {"dialogue", "words", "mistakes", "lives", "quiz"}:
        low, high = bounds
        if request.mode == "dialogue":
            detail = "Open the scene, do the real task, and close it once. "
        elif request.mode == "mistakes":
            detail = "One different mistake per line. "
        elif request.mode == "lives":
            detail = "One different expression per line. "
        elif request.mode == "quiz":
            detail = "One question per line. "
        else:
            detail = "One useful word or phrase per line. "
        if request.length == high:
            floor = f"Use at least {low}. " if request.length > low else ""
            return (
                f"Number of lines: {request.length} at most. "
                f"{floor}"
                f"{detail}"
                f"{near(request.length, 'line')}"
            )
        return (
            f"Number of lines: from {low} to {high}. "
            f"{detail}"
            "Choose the count this lesson needs. "
            "Every line must teach something new. "
            "Do not add a weaker line just to reach the top of the range."
        )
    if request.mode == "conjugation":
        return "Number of lines: 6. Write the six persons and no other lines."
    if request.mode == "past":
        return "Number of lines: 6. One example for are, one for ere, and one for ire."
    if request.mode == "quiz":
        count = lesson_length(request)
        if topic_locks_lines(request):
            return (
                f"Number of lines: {count}. One question per line. "
                "Do not add a question. Do not drop a question. "
                "Do not explain the answer before the choice."
            )
        return (
            f"Number of lines: {count} at most. One strong question per line. "
            f"{near(count, 'question')}"
            "Do not explain the answer before the choice."
        )
    if request.mode == "mistakes":
        count = hint_limit(request) or lesson_length(request)
        return (
            f"Number of lines: {count} at most. One mistake per line. "
            "Each line is a different mistake. Do not repeat one error in a new sentence. "
            "That number is the most you may write. "
            f"{near(count, 'mistake')}"
        )
    if request.mode == "lives":
        count = hint_limit(request) or lesson_length(request)
        return (
            f"Number of lines: {count} at most. One expression per line. "
            "Each line is a different life of the same word. "
            f"{near(count, 'expression')}"
            "Do not repeat one expression in a new sentence."
        )
    if request.mode == "compare" and request.compare == "situation":
        return (
            "Number of lines: 2. One pair per line. "
            "The two examples must be different contexts. "
            "Different people, a different place, and a different sentence. "
            "Fit each example to that word's own use. "
            "Do not tell one moment twice. "
            "Do not make the right side a copy of the left with only the word swapped."
        )
    if request.mode == "compare":
        return (
            "Number of lines: 4. One matched pair per line. "
            "Do not list every person, and do not turn this into the present-to-past lesson."
        )
    count = lesson_length(request)
    if topic_locks_lines(request):
        return f"Number of lines: {count}"
    return (
        f"Number of lines: {count} at most. "
        f"{near(count, 'line')}"
    )


def mode_field(request: LessonRequest) -> str:
    return request.mode


def material_rule(request: LessonRequest) -> str:
    """A later quiz stays on the lines this video already taught."""
    text = request.material.strip()
    if not text:
        return ""
    return (
        "This part checks the lines already taught in this video. "
        "Use only these lines. Do not invent a new situation.\n"
        "The correct answer is one of these lines, unchanged. "
        "Ask about the place, the request, or a word that is already here.\n"
        f"{text}\n"
    )


def source_bound(request: LessonRequest) -> str:
    """The paste is a hint. outside_source decides whether the lesson may go past it."""
    if request.outside_source:
        return (
            "outside_source is on. The hint is the start. "
            f"You may go broader than the hint until there are {request.length} lines. "
            "Anything you add still has to follow this mode.\n"
        )
    return (
        "outside_source is off. Do not go broader than the hint. "
        "Do not add a line whose idea is not already in the hint.\n"
    )


def subject_pool(topic: str, alone: str) -> str:
    """One subject stays as written. Several subjects must all be taught."""
    subjects = topic_subjects(topic)
    if len(subjects) < 2:
        return alone
    named = ", ".join(subjects)
    return (
        f"The topic names more than one subject: {named}. "
        "Cover every subject. Do not stay on only the first. "
    )


def multiple_topics_rule(request: LessonRequest) -> str:
    """Every mode covers each subject when the topic lists more than one."""
    subjects = topic_subjects(request.topic)
    if len(subjects) < 2:
        return ""
    if (
        request.mode == "quiz"
        and request.quiz == "vocabulary"
        and all(len(item.split()) == 1 for item in subjects)
    ):
        return ""
    lines = "\n".join(f"{index}. {item}" for index, item in enumerate(subjects, start=1))
    if request.mode in {"mistakes", "words"} and any(len(item.split()) > 1 for item in subjects):
        return (
            "The topic names more than one subject. They are one combined subject, not separate lessons. "
            "Write the lesson for that one subject. "
            "A line may bring the subjects together. "
            "Do not finish one subject and then start the next as its own part.\n"
            f"Subjects:\n{lines}\n"
        )
    if request.mode == "words":
        return ""
    return (
        "The topic field holds more than one subject. Cover every subject. "
        "Do not teach only the first one. Spread the lines across them.\n"
        f"Subjects:\n{lines}\n"
    )


def topic_list_rule(request: LessonRequest) -> str:
    """The bracket list is the lesson. Spelling and grammar may be repaired. Nothing is added."""
    items = topic_items(request.topic)
    if not items:
        return ""
    if request.mode == "quiz":
        lines = "\n".join(f"{index}. {item}" for index, item in enumerate(items, start=1))
        return (
            "The topic is a list. Each item is the subject of one question, in this order.\n"
            "Do not add a question. Do not drop an item. "
            "You may correct spelling and grammar. Do not change what the item is about.\n"
            "Build the question, the choices, and the reason around that item.\n"
            f"Items:\n{lines}\n"
        )
    taught = taught_name(request)
    known = known_name(request)
    lines = "\n".join(f"{index}. {item}" for index, item in enumerate(items, start=1))
    return (
        "The topic is a list. These items are the lesson, in this order.\n"
        "Take each item as it is. Do not add an item. Do not drop an item. "
        "Do not add a word, a place, or a new idea.\n"
        f"You may correct spelling and grammar in {known}. "
        "A misspelled word and a wrong verb form are the only changes. "
        "Keep the tense that is already in the item.\n"
        f"target is that same item in {taught}. "
        f"learner is the corrected item in {known}, even when it is a full sentence. "
        "Do not shorten it to a gloss.\n"
        "The example, when this mode uses one, is that same corrected item. It is not a new sentence.\n"
        f"Items:\n{lines}\n"
    )


def _topic_field(request: LessonRequest) -> str:
    if topic_is_order(request.topic):
        return "a short name of the pasted material"
    return request.topic


def source_instructions(request: LessonRequest) -> str:
    pasted = request.source_text.strip()
    if not pasted:
        return "No pasted wording. Build the lesson from the topic and the lesson shape.\n"
    order = ""
    if topic_is_order(request.topic):
        order = "The word order is not the subject. Take the subject from the hint.\n"
    return f"""The learner pasted a hint. It is not a script.
Build the lesson the same way you would with no paste. Use the mode, the style, the languages, the level, and every rule below.
The hint only points at what to teach.
{order}{source_bound(request)}
Hint:
\"\"\"
{pasted}
\"\"\"
"""


def words_shape(request: LessonRequest) -> str:
    brief = classify_topic(request.topic)
    band = example_band(request.level)
    if band == "A1":
        phrases = "best beginner phrases"
        who = "a beginner"
        uses = "beginner"
        able = "the beginner"
    else:
        phrases = f"best {band} phrases"
        who = f"an {band} learner" if band[0] in "AEIOU" else f"a {band} learner"
        uses = band
        able = f"the {band} learner"
    taught = LANGUAGE_NAMES.get(request.target_language, request.target_language)
    subjects = topic_subjects(request.topic)
    combined = len(subjects) >= 2 and any(len(item.split()) > 1 for item in subjects)
    if topic_items(request.topic):
        listed = "The topic is a list, so those items are the whole lesson. Do not fill extra lines. "
    elif combined:
        named = " and ".join(subjects)
        listed = (
            f"The names in the topic are one combined subject: {named}. "
            "Choose phrases a learner would use in that one situation. "
            "Do not make a separate list for each name. "
        )
        brief = {
            "kind": "situation",
            "objective": f"A learner can handle {named} as one situation.",
            "recommendation": (
                "The names are one combined subject. Every phrase belongs to that one situation. "
                "Do not teach one name and then the other."
            ),
        }
    else:
        listed = (
            f"If the line count is longer, fill the rest with the {phrases} that go with those words. "
            "If the topic lists more words than the line count, keep the most useful ones and do not go over the line count. "
        )
    return (
        "Shape: a word-and-phrase list, not a conversation. "
        f"The language being taught is {taught}. Every target field is {taught}. "
        f"Do not write those fields in any other language. "
        "Take the topic seriously. Every line has to belong to it. "
        "If the topic lists particular words, teach those words first, in that order. "
        "Put each one in the target language, with its short meaning. "
        f"{listed}"
        f"If the topic is one situation, choose the phrases {who} would actually say there. "
        "Name the job, such as Ask for the bill, instead of only naming the place. "
        "Do not swap in a different subject. Do not pad the list with unrelated verbs. "
        "A chunk is something they can say, such as 'I go', 'I eat', or 'I sleep', and only when it fits this topic. "
        "The target field is only that phrase in the target language. "
        "The learner field is the meaning of that whole line. Write it on every line. Do not leave it empty. "
        "The learning_point records the mistake it prevents. "
        "The label is the hidden difference for that line: the target-language group this line belongs to, when the learner language made the lines look the same. "
        "The meaning stays in learner. "
        f"{words_fields(request)} "
        "A phrase from an earlier video may return only when this lesson gives it a new use. "
        "say_in is target. "
        "Speaker id is teacher on every line. Do not invent a back-and-forth dialogue. "
        f"You decide whether each word needs one example or two. "
        f"One {uses} meaning stays one example: the sentence, then || , then the translation. "
        f"Two {uses} uses that a beginner would mix up stay on that same line. "
        "Write them as Use || sentence || translation ## Use || sentence || translation. "
        "The video opens a second slide for that word only when both uses are written. "
        "This choice is the same in every language being taught. "
        f"Lesson type: {brief['kind']}. {brief['objective']} {brief['recommendation']} "
        f"grammar_focus is one plain sentence that says what {able} will be able to do. "
        "Do not copy a placeholder such as one sentence."
    )


def example_band(level: str) -> str:
    """The CEFR band the example must fit. Unknown labels stay at A1."""
    token = "".join(char for char in level.upper() if char.isalnum())
    for name in ("C2", "C1", "B2", "B1", "A2", "A1"):
        if token.startswith(name):
            return "B2" if name in {"B2", "C1", "C2"} else name
    return "A1"


def example_level(level: str) -> str:
    """How hard the sample sentence may be."""
    band = example_band(level)
    guides = {
        "A1": (
            "A1 example: one present-tense sentence of about 3 to 6 words, with only everyday words. "
            "No past, no future, no subjunctive, and no subordinate clause."
        ),
        "A2": (
            "A2 example: one simple sentence, in the present or a simple past or near future. "
            "One idea. No subjunctive and no long subordinate clause."
        ),
        "B1": (
            "B1 example: one natural everyday sentence. It may join two short ideas. "
            "No literary style and no rare grammar."
        ),
        "B2": (
            "B2 example: one natural sentence a fluent learner can say aloud. "
            "Everyday register. No academic or literary wording."
        ),
    }
    return guides[band]


def example_instructions(request: LessonRequest) -> str:
    level = example_level(request.level)
    if request.mode == "quiz":
        return (
            "Examples: the example field is the four choices, not a sample sentence. "
            "Write them as A. choice || B. choice || C. choice || D. choice.\n"
        )
    if request.mode == "words":
        return (
            "Examples: you decide whether the word needs one example or two. "
            "One meaning is one target-language sentence that uses that exact phrase, "
            "then \" || \", then the learner-language translation. "
            "Two uses a beginner would mix up stay on the same line: "
            "Use || sentence || translation ## Use || sentence || translation. "
            f"{level} "
            "The card shows that sentence. It is not a new line.\n"
        )
    if request.mode == "past":
        return (
            "Examples: the example field holds the pieces of that step, split by \" || \". "
            "It is not a sample sentence and it is not a new line.\n"
        )
    if request.mode == "mistakes":
        return (
            "Examples: leave every example field empty. "
            "The mistake is the line itself. "
            "Do not repeat the same change on a later line. "
            f"target is wrong {taught_name(request)} || correct {taught_name(request)}. "
            f"learner is the {known_name(request)} of the wrong line || the {known_name(request)} of the correct line. "
            "Write both translations. Do not leave either side empty. "
            f"{mistake_reason_rule(request)}\n"
        )
    if request.mode == "lives":
        known = known_name(request)
        return (
            "Examples: do not add an example sentence. "
            "Leave every example field empty. "
            "The card shows the expression and its meaning. "
            f"The {known} meaning is not spoken.\n"
        )
    if request.mode == "compare":
        return (
            "Examples: leave every example field empty. "
            "The pair is the line itself. "
            "target is left sentence || right sentence. "
            f"learner is left {known_name(request)} || right {known_name(request)}. "
            "One side on its own line is rejected.\n"
        )
    if request.mode == "conjugation" and topic_is_sentence(request.topic):
        if not request.include_examples:
            return (
                "Examples: do not add example sentences. "
                "Leave every example field empty. "
                "The six lines are the sentence itself.\n"
            )
        return (
            "Examples: the target is already the full sentence for that person. "
            "An example is a different short sentence from the same scene. "
            "It does not repeat the target. "
            "Write the target-language sentence, then \" || \", then the learner-language translation.\n"
        )
    if request.mode == "conjugation":
        if not request.include_examples:
            return (
                "Examples: do not add example sentences. "
                "Leave every example field empty. "
                "The video shows the person and the form only.\n"
            )
        return (
            "Examples: every person line needs one sentence from the same real scene. "
            "The sentence uses that row's form and does not repeat the person plus the form. "
            "Write the target-language sentence, then \" || \", then the learner-language translation. "
            "The shape, which is not the lesson, is \"Parlo con Marco. || I am speaking with Marco.\" "
            "\"io parlo italiano\" repeats the row and is rejected. "
            f"{level} "
            "The target field stays the person plus the form, such as 'io vedo', not only 'vedo'. "
            "Keep the example on that same line. Do not make it a new line.\n"
        )
    if request.include_examples:
        return (
            "Examples: include one sample sentence for a word or a spoken line when it helps. "
            f"{level} "
            "Keep that sample on the same item.\n"
        )
    return (
        "Examples: do not add example sentences or a sample dialogue. "
        "Leave every example field empty. A word list is only the word and its meaning.\n"
    )


def quiz_instructions(request: LessonRequest) -> str:
    if request.mode == "quiz":
        return "Quiz: the lines are the questions. Leave the quiz list empty.\n"
    if request.mode in {"dialogue", "lives"}:
        return "Quiz: do not add a quiz. Leave the quiz list empty.\n"
    if request.include_quiz:
        return (
            "Quiz: add 2 short questions. Each question is in the learner language and each answer is in the target language.\n"
        )
    return "Quiz: do not add a quiz. Leave the quiz list empty.\n"


def language_choice(request: LessonRequest) -> str:
    if request.mode == "quiz":
        known = known_name(request)
        taught = taught_name(request)
        return (
            "say_in is target. "
            f"The question is written in {known}. "
            f"The word or sentence being tested is written in {taught}. "
            f"Vocabulary speaks {taught} while the choices are still open. "
            f"Listening shows the question and the choices, plays the {taught} sentence while they are open, and keeps that sentence hidden until the answer. "
            f"Sentence completion and grammar speak only the short {known} question, such as which form is correct. "
            "They do not speak the instruction written above that question, and they do not read the unfinished sentence while the choices are open. "
            f"Natural speech speaks the {known} question first, then the natural {taught} line after the choice. "
            f"A real situation speaks the {known} scene written above the question. It does not speak the question, such as what to say. "
            f"The other categories speak the {known} question first. "
            f"After the choice, the voice says the correct {taught} line. "
            "The reason is written and is not spoken.\n"
        )
    if request.mode == "lives":
        return (
            "say_in is target on every line. "
            f"The voice says the word first, then each {taught_name(request)} expression. "
            f"The {known_name(request)} meaning stays on the card and is not spoken. "
            "Do not speak an example sentence.\n"
        )
    if request.mode == "mistakes":
        return (
            "say_in is target on every line. "
            f"The voice says the wrong {request.target_language} first, then the correct {request.target_language}. "
            "Both translations are written under their own sentences and are not spoken. "
            "learning_point is written under the correct line and is not spoken.\n"
        )
    if request.mode == "compare":
        return (
            "say_in is target on every line. "
            f"Speak in {taught_name(request)}. The {known_name(request)} stays in learner. "
            "Both sides of the pair go in that one line, separated by ||. "
            "Do not leave either side empty. "
            "Do not put one verb on its own line.\n"
        )
    if request.mode == "past":
        return (
            "say_in follows the steps above. "
            f"Every example still writes its {known_name(request)} meaning on the card. "
            "Do not leave that meaning blank.\n"
        )
    known = known_name(request)
    return f"""Choose say_in for every line from what that line is doing. This applies to every lesson and every language pair.
- learner: speak in {known}. Use this for guidance and gentle corrections. The word being taught stays in {taught_name(request)} inside the sentence. Also write the complete {known} translation of that line.
- target: speak in {taught_name(request)}. Use this for the word, verb form, or sentence the student should learn to say. learner is the complete {known} translation of that whole line.
- both: only when the student must hear a full spoken turn and its translation, usually in a dialogue or a question and answer.

Write that {known} translation on every line, including the other speaker. Do not leave learner empty. Do not skip a line because an earlier line was similar.
Do not add a word gloss, and do not write word = meaning.
One line, one spoken language. Do not write the same sentence twice.
An example shows the line it belongs to. It is not another line and it does not change say_in.
"""


def chosen_mode(value: str, fallback: str) -> str:
    aliases = {
        "conversation": "dialogue",
        "chat": "dialogue",
        "vocab": "words",
        "vocabulary": "words",
        "phrases": "words",
        "verb": "conjugation",
        "verbs": "conjugation",
        "conjugate": "conjugation",
        "passato": "past",
        "passato_prossimo": "past",
        "present_to_past": "past",
        "past_tense": "past",
        "vs": "compare",
        "versus": "compare",
        "difference": "compare",
        "differences": "compare",
        "contrast": "compare",
        "mistake": "mistakes",
        "mistakes": "mistakes",
        "error": "mistakes",
        "errors": "mistakes",
        "quiz": "quiz",
        "quizzes": "quiz",
        "lives": "lives",
        "one word": "lives",
        "different lives": "lives",
        "word lives": "lives",
        "one word, different lives": "lives",
    }
    allowed = {"dialogue", "words", "conjugation", "past", "compare", "mistakes", "quiz", "lives"}
    key = aliases.get(str(value).strip().lower(), str(value).strip().lower())
    return key if key in allowed else fallback


def _conjugation_shape(
    request: LessonRequest,
    persons: str,
    taught: str,
    known: str,
    focus_line: str,
    form_example: str,
    voice_example: str,
    meaning_example: str,
) -> str:
    """A single infinitive stays a verb table. A sentence is written once for each person."""
    if topic_is_sentence(request.topic):
        body = (
            "Shape: the six persons of one sentence, not a conversation and not a bare verb. "
            "The topic is a sentence. Keep every word that is not the verb. "
            f"Write that whole sentence once for each person, in this order: {persons}. "
            f"The target field is the full {taught} sentence for that person, starting with the person label. "
            "Change the verb, and any word that has to agree with that person. "
            f"The learner field is the full sentence in {known} for that person, not only the verb. "
            "Write it on every line. Do not leave it empty. "
            "Do not reduce the line to the bare verb. Do not add a period. "
            f"say_in is target, so the voice says the whole {taught} sentence. "
            "Start each target with the person label even when everyday speech would leave that label out. "
        )
    else:
        body = (
            "Shape: a word-and-phrase list, not a conversation. "
            f"The topic is only the infinitive in {taught}. "
            f"{focus_line}"
            f"Write one line per person, in this order: {persons}. "
            f"The target field is the person label plus the correct form, {form_example}. "
            "Keep that person label when an example is included. Do not write only the bare form. "
            f"say_in is target, {voice_example}. "
            f"The learner field is the meaning, {meaning_example}. "
            "Write it on every line. Do not leave it empty. "
        )
    return (
        f"{body}"
        "Do not skip a person. Do not turn this into a conversation. "
        "Speaker id is teacher on every line. "
        "Write exactly one line per person. Do not add extra lines after the paradigm. "
        f"{conjugation_fields(request)}"
    )


def _vocabulary_contract(request: LessonRequest, taught: str, known: str) -> str:
    """The vocabulary pool, the card style, and the fields the picture reads."""
    from language_tutor.dialogue.quiz_cards import quiz_style_name, vocabulary_plan

    plan = vocabulary_plan(request.topic, request.level)
    style = quiz_style_name(request.quiz_style)
    if not style:
        style = "mix"
    if plan.kind == "exact":
        named = ", ".join(plan.words)
        pool = (
            "The topic is an exact word list. Test only these words, in this order. "
            "Do not add a word. Do not drop a word. You may correct spelling. "
            f"Words: {named}. "
        )
    elif plan.kind == "random":
        pool = (
            f"No theme was given. Choose useful {plan.level} {taught} words from different everyday themes. "
            "Do not stay inside one theme. "
        )
    elif plan.kind == "mixed":
        pool = (
            f"The topic asks for common {plan.level} words, not one theme. "
            f"Choose {plan.level} {taught} words from different everyday themes. "
        )
    elif plan.kind == "challenging":
        pool = (
            f"Choose {taught} words a learner at {plan.level} finds difficult, and still useful. "
            "They may sit one step above the easiest words. Do not pick rare literary words. "
        )
    else:
        pool = subject_pool(
            request.topic,
            f"The topic is one theme: {request.topic}. "
            f"Every word belongs to that theme in {taught}. Do not add a word from another theme. ",
        )
    if style == "word_meaning":
        cards = (
            "Every line is word_meaning. "
            "A word with more than one common meaning is not allowed on this card. Pick a word with one clear meaning. "
        )
    elif style == "meaning_in_context":
        cards = (
            "Every line is meaning_in_context. "
            "The sentence must make one meaning true and the other three false. "
        )
    else:
        cards = (
            "Mix word_meaning and meaning_in_context. Start with word_meaning, then alternate. "
            "A word with more than one common meaning must be meaning_in_context, so the sentence picks the meaning. "
        )
    seen = " ".join(str(getattr(request, "seen_words", "")).split())
    history = ""
    if seen and plan.kind != "exact":
        history = f"These words were already taught. Do not use them again: {seen}. "
    return (
        "Category: vocabulary. "
        f"{pool}{cards}{history}"
        "Aim close to the requested number of questions, and do not go past it. One or two fewer is fine when the next question would repeat an idea. Do not stop halfway. Do not repeat a word. "
        f"Each question tests one useful {taught} word at {plan.level}. "
        "target is 'word_meaning || the word' or 'meaning_in_context || the word || the sentence'. "
        "word_meaning has no sentence in target. meaning_in_context must use the word in that sentence. "
        f"learner is the question in {known}. "
        f"The four choices are short meanings in {known}. "
        "Exactly one is correct. "
        "Each wrong choice is a meaning a learner might really pick: a near meaning, a false friend, or a word often confused with this one. "
        "Do not use a joke or an unrelated meaning. Do not mark a valid translation as wrong. "
        "Do not set one theme item against the other items in that theme. A drink against three other drinks is not a question. "
        "word_meaning still shows one word, but the four meanings must be confusable. "
        "meaning_in_context uses a sentence a learner can misread, and the wrong meanings must almost fit that sentence. "
        f"learning_point is 'LETTER || one simple {known} sentence || the word'. "
        "The reason says what the word covers. It does not only repeat the correct choice. "
        f"Then add ## the sentence = its natural {known} translation. "
        f"The translation is one complete {known} sentence with the same meaning. "
        "Say it the way a person would. Do not copy the words one by one if that sounds unnatural. "
        "Do not write only the correct choice. "
        f"For word_meaning, the sentence is a new {taught} sentence that uses the word. "
        "For meaning_in_context, the sentence is the same sentence that is in target. "
        f"setting is exactly quiz=vocabulary;style={style}. "
    )


def _completion_contract(request: LessonRequest, taught: str, known: str) -> str:
    """Sentence completion. The topic decides the sentences. One blank has one answer."""
    from language_tutor.dialogue.quiz_cards import completion_plan

    plan = completion_plan(request.topic, request.level)
    if plan.kind == "auto":
        pool = (
            "No topic. Choose useful sentence skills for this level. "
            "Mix the five patterns. Do not repeat a pattern until each of the five has been used. "
        )
    elif plan.kind == "balanced":
        pool = f"Balanced questions at {plan.level}. Mix the five patterns. "
    elif plan.kind == "daily":
        pool = "Everyday situations a learner actually meets. Mix the five patterns. "
    elif plan.kind == "mistakes":
        pool = "Each sentence targets a mistake learners often make at this level. Mix the five patterns. "
    elif plan.kind == "exact":
        listed = "\n".join(f"{index}. {item}" for index, item in enumerate(plan.items, start=1))
        pool = (
            "The topic is a list. Each item is the subject of one question, in this order. "
            "Do not add a question. Do not drop an item. The sentence must use that item. "
            f"Items:\n{listed}\n"
        )
    elif plan.kind == "skill" and plan.pattern:
        pool = (
            f"Every line is {plan.pattern}. "
            f"The subject is: {request.topic}. "
            "Do not switch to another pattern. "
        )
    elif plan.kind == "skill":
        pool = (
            f"Every line practices this skill: {plan.skill}. "
            "Use the pattern that really tests it. Do not drift into a different skill. "
        )
    else:
        pool = subject_pool(
            request.topic,
            f"The topic is one theme: {request.topic}. "
            f"Every sentence belongs to that theme in {taught}. Mix the five patterns. ",
        )
        if topic_subjects(request.topic):
            pool += "Mix the five patterns. "
    count = lesson_length(request)
    return (
        "Category: sentence completion. "
        f"Aim close to {count} lines, and do not go past it. One or two fewer is fine when the next question would repeat an idea. Do not stop halfway. "
        f"{pool}"
        f"Respect the level {plan.level}. "
        "Five patterns. "
        "vocabulary_in_context: the missing word is the one the situation needs. "
        "conjugation: the missing piece is the verb form that fits the subject and the time. "
        "prepositions: the missing piece is the preposition, or the small word that joins the next noun. "
        "expressions: the missing piece finishes a fixed expression people actually say. "
        "logic: the missing piece is the linking word, and only one meaning fits. "
        f"target is 'pattern || one {taught} sentence with ___ where the piece is missing'. "
        "The pattern is one of vocabulary_in_context, conjugation, prepositions, expressions, logic. "
        "One blank only, written as ___. Do not put the missing piece in target. "
        f"learner is 'one short instruction in {known} || the question in {known}'. "
        "The instruction is the line above the sentence. It is written, not spoken. "
        "The question only asks which form is correct, or which sentence is correct. It does not name the answer and it does not repeat the instruction. "
        f"The four choices are short {taught} pieces that could sit in that blank. "
        "Exactly one is correct. "
        "All four choices are different. Do not repeat a choice, even with different punctuation. "
        "Keep the wrong choices close to the right one: the same kind of word, a nearby ending, or one small change. "
        "The blank must turn on a distinction learners miss, not the most obvious word in the topic. "
        "The other three are mistakes a learner really makes: a near form, a word from the same family, or a word that fits a different meaning. "
        "Keep the choices about the same length. Do not make the right one longer or more specific. "
        "Where it is honest, each wrong choice is still a real word of the same kind. "
        "The sentence must make every wrong choice fail. If two choices could both complete it, rewrite the sentence until only one meaning is possible. "
        "Write a sentence a person would say. Do not build a stiff line just to force the answer. "
        f"learning_point is 'LETTER || one simple {known} reason || the finished {taught} sentence'. "
        "The reason says why that piece fits. It does not only repeat the choice. "
        f"Then add ## the finished sentence = its natural {known} translation. "
        "The translation is one complete sentence. It is not only the missing word. "
        "setting is exactly quiz=completion. "
    )


def _grammar_contract(request: LessonRequest, taught: str, known: str) -> str:
    """Grammar. One rule, applied, not a sentence with a random gap."""
    from language_tutor.dialogue.quiz_cards import grammar_plan

    plan = grammar_plan(request.topic, request.level)
    if plan.kind == "auto":
        pool = "No topic. Choose useful grammar points for this level. Mix the four patterns. Do not repeat a rule. "
    elif plan.kind == "balanced":
        pool = f"Grammar that belongs at {plan.level}. Mix the four patterns. Do not repeat a rule. "
    elif plan.kind == "mistakes":
        pool = "Each question targets a grammatical mistake learners often make. Mix the four patterns. "
    elif plan.kind == "exact":
        listed = "\n".join(f"{index}. {item}" for index, item in enumerate(plan.items, start=1))
        pool = (
            "The topic is one rule or a list of rules. Each item is the subject of one question, in this order. "
            "Do not add a question. Do not drop an item. Do not switch to a different rule. "
            f"Items:\n{listed}\n"
        )
    elif plan.kind == "skill":
        pool = f"Every line is {plan.pattern}. The subject is: {request.topic}. Do not switch to another pattern. "
    else:
        if topic_subjects(request.topic):
            pool = subject_pool(request.topic, "") + "Mix the four patterns. "
        else:
            pool = (
                f"Every line practices this grammar point: {plan.focus}. "
                "Use the pattern that really tests that rule. Do not drift into a different rule. "
            )
    level_note = ""
    folded = " ".join(str(request.topic).split()).casefold()
    if plan.level in {"A1", "A2"} and "conditional" not in folded and "subjunctive" not in folded:
        level_note = "Do not use the conditional or the subjunctive unless the topic names that rule. "
    count = lesson_length(request)
    return (
        "Category: grammar. "
        f"Aim close to {count} lines, and do not go past it. One or two fewer is fine when the next question would repeat an idea. Do not stop halfway. "
        f"{pool}"
        f"Respect the level {plan.level}. {level_note}"
        + (
            "Each subject keeps its own useful rule. Do not test whether the line merely sounds natural. "
            if topic_subjects(request.topic)
            else "Test one grammatical rule. Do not test whether the line merely sounds natural. "
        )
        + "Four patterns. "
        "choose_correct_form: the learner picks the form that fits the subject, the time, and the rule. "
        "apply_rule: the learner picks the full sentence that follows the rule. "
        "transform_sentence: the learner picks the correct transformed sentence. "
        "grammar_in_context: the sentence shows the rule at work, and the learner picks the form that shows how it works. "
        "Do not ask the learner to find the incorrect word or article inside a phrase. "
        f"target is 'pattern || one {taught} sentence'. "
        "choose_correct_form writes the missing form as ___. One blank only. Do not put the missing form in target. "
        "The pattern is one of choose_correct_form, apply_rule, transform_sentence, grammar_in_context. "
        f"learner is 'the rule in one short {known} sentence || the question in {known}'. "
        "The rule is written above the question and is not spoken. "
        "The question only asks which form is correct, or which sentence is correct. It does not name the answer and it does not repeat the rule. "
        f"The four choices are {taught} forms or full lines of about the same length. "
        "Exactly one is correct. "
        "All four choices are different. Do not repeat a choice. "
        "Keep the wrong choices close to the right one: a nearby form or one small change. "
        "The other three are real learner mistakes: the wrong person, the wrong article, the wrong pronoun, the wrong auxiliary, or the wrong agreement. "
        "Test a form learners mix up. Do not ask for the one obvious word the topic already names. "
        "If two choices could both be right, rewrite the sentence until only one rule fits. "
        f"Use only a rule that is true in {taught}. Do not import a rule from another language. "
        "Do not teach a shortcut that is false, such as a claim that every motion verb takes the same auxiliary. "
        f"learning_point is 'LETTER || one simple {known} rule || the finished {taught} sentence'. "
        "The rule says why that form is required. It does not only name the letter. "
        f"Then add ## the finished sentence = its {known} translation. "
        "Do not add another example sentence after that translation. "
        "The finished sentence uses the correct choice. "
        "setting is exactly quiz=grammar. "
    )


def _situation_contract(request: LessonRequest, taught: str, known: str) -> str:
    """A real situation. The learner chooses what to say."""
    from language_tutor.dialogue.quiz_cards import situation_plan

    plan = situation_plan(request.topic, request.level)
    if plan.kind == "auto":
        pool = "No topic. Choose useful everyday situations. Mix the speaking patterns. "
    elif plan.kind == "balanced":
        pool = f"Everyday situations at {plan.level}. Mix the speaking patterns. "
    elif plan.kind == "mistakes":
        pool = "Each question targets a situational mistake, such as the wrong register or a line that does not answer the person. Mix the speaking patterns. "
    elif plan.kind == "exact":
        listed = "\n".join(f"{index}. {item}" for index, item in enumerate(plan.items, start=1))
        pool = (
            "The topic is a list or one situation. Each item is one question, in this order. "
            "Do not add a question. Do not drop an item. "
            f"Items:\n{listed}\n"
        )
    elif plan.kind == "skill":
        pool = f"Every line is {plan.pattern}. The subject is: {request.topic}. Do not switch to another pattern. "
    elif plan.kind == "focus":
        pool = f"Every line happens in this situation: {plan.focus}. Mix the speaking patterns. Do not leave that situation. "
    else:
        pool = subject_pool(
            request.topic,
            f"The topic is one situation: {request.topic}. Every line belongs to it. Mix the speaking patterns. ",
        )
        if topic_subjects(request.topic):
            pool += "Mix the speaking patterns. "
    count = lesson_length(request)
    return (
        "Category: a real situation. "
        f"Aim close to {count} lines, and do not go past it. One or two fewer is fine when the next question would repeat an idea. Do not stop halfway. "
        f"{pool}"
        f"Respect the level {plan.level}. "
        "Test what a person should say. Do not test a grammar rule, and do not add a listening question. "
        "Patterns. "
        "what_to_say: the learner sees a situation and picks the line to say. "
        "appropriate_response: someone has just spoken. The learner picks the reply. "
        "complete_conversation: a short exchange is missing the next line. The learner picks it. "
        "register: the situation makes formal or informal the only fit. "
        "communication_problem: the learner handles a misunderstanding, a request to repeat, an apology, or a difficulty. "
        f"target is 'pattern || one {taught} line'. "
        "The pattern is one of what_to_say, appropriate_response, complete_conversation, register, communication_problem. "
        f"learner is 'one short {known} scene || the question in {known}'. "
        "The scene is the only line the voice speaks. One sentence, at most 12 words, in plain words. A second sentence is rejected. "
        "The question does not name the answer and is not spoken. "
        "Each question is a different moment and has a different correct answer. "
        "Do not reuse a reply, and do not make a new answer by adding only a greeting. "
        "Change the four choices on every question. "
        "Choices are full lines in the taught language. "
        "When the situation needs politeness, one choice is polite and natural. One is a bare demand. One is rude or the wrong register. "
        "One is understandable and still not what people say. "
        "The correct line is the one this situation needs. Do not mark another acceptable line as wrong. "
        "All four choices are different. Keep the wrong ones close and plausible. "
        "The situation must force a real choice: politeness, the reply the other person needs, or a line that almost fits and still fails. "
        "Exactly one is the best answer. If two could both be said, rewrite the situation until only one fits. "
        f"learning_point is 'LETTER || why this fits, in {known} || the {taught} line to say'. "
        f"Then add ## that whole {taught} line = its complete {known} translation. "
        "The translation says every part of that line and adds nothing. A short fragment is rejected. "
        "A short usage note and one more practical line may follow it. "
        "A polite line may be longer than a short wrong line. Do not reject a choice only because it is shorter. "
        "setting is exactly quiz=situation. "
    )


def _natural_contract(request: LessonRequest, taught: str, known: str) -> str:
    """Natural speech. The question is what a person would say, not what grammar allows."""
    from language_tutor.dialogue.quiz_cards import natural_plan

    plan = natural_plan(request.topic, request.level)
    if plan.kind == "auto":
        pool = "No topic. Choose useful everyday expressions for this level. Mix the five patterns. "
    elif plan.kind == "balanced":
        pool = f"Balanced everyday expressions at {plan.level}. Mix the five patterns. "
    elif plan.kind == "daily":
        pool = "Everyday situations a person actually meets. Mix the five patterns. "
    elif plan.kind == "mistakes":
        pool = (
            "Each question targets an unnatural line learners build by translating word for word. "
            "Mix the five patterns. "
        )
    elif plan.kind == "register":
        pool = "Each question turns on formal or informal. The context makes only one register fit. Mix the five patterns. "
    elif plan.kind == "exact":
        listed = "\n".join(f"{index}. {item}" for index, item in enumerate(plan.items, start=1))
        pool = (
            "The topic is a list or one sentence. Each item is the subject of one question, in this order. "
            "Test that wording and the natural alternatives. Do not add a question. Do not drop an item. "
            f"Items:\n{listed}\n"
        )
    elif plan.kind == "skill":
        pool = (
            f"Every line is {plan.pattern}. "
            f"The subject is: {request.topic}. "
            "Do not switch to another pattern. "
        )
    else:
        pool = subject_pool(
            request.topic,
            f"The topic is one theme: {request.topic}. "
            f"Every sentence belongs to that theme in {taught}. Mix the five patterns. ",
        )
        if topic_subjects(request.topic):
            pool += "Mix the five patterns. "
    count = lesson_length(request)
    return (
        "Category: natural speech. "
        f"Aim close to {count} lines, and do not go past it. One or two fewer is fine when the next question would repeat an idea. Do not stop halfway. "
        f"{pool}"
        f"Respect the level {plan.level}. "
        "Ask whether the line sounds natural in a real conversation. Do not ask only whether the grammar is possible. "
        "Five patterns. "
        "choose_natural_sentence: the learner picks the line people would actually say. "
        "identify_unnatural: the learner picks the line that sounds translated or awkward. The other lines are natural. "
        "natural_reply: someone has just spoken. The learner picks the reply people give. "
        "english_to_natural: the question gives an everyday idea in the learner language. The learner picks the natural equivalent. "
        "improve_sentence: one line is understandable and still not what people say. The learner picks the natural replacement. "
        f"target is 'pattern || the natural {taught} sentence'. "
        "The pattern is one of choose_natural_sentence, identify_unnatural, natural_reply, english_to_natural, improve_sentence. "
        f"learner is 'a short situation || the question in {known}'. The question does not name the answer. "
        f"The four choices are full {taught} lines of about the same length. "
        "Exactly one choice fits this context. "
        "One choice is the word-for-word line a beginner builds. That choice is wrong, unless the pattern is identify_unnatural and that line is the one they must find. "
        "One choice is grammatically possible and still not what people say. "
        "One choice has the wrong intention or the wrong register for this situation. "
        "The natural line must not be obvious from one familiar word. The other lines should look possible until the situation is read. "
        "If two choices are both natural here, rewrite the situation or the choices until only one fits. "
        "Use an all-of-these choice only when every other line is truly natural and the question asks for that. "
        "Do not mark a regional expression unnatural unless the situation says that region is out of place. "
        "Do not call a line wrong when people do say it. "
        f"learning_point is 'LETTER || one simple {known} reason || the natural {taught} sentence'. "
        "The reason says why people say it here. It does not only repeat the choice. "
        f"Then add ## the natural sentence = its natural {known} translation. "
        f"Then add ## a short {known} usage note, with no equals sign. "
        f"Then add ## one more native {taught} sentence = its {known} translation. "
        "For identify_unnatural, the correct letter marks the awkward line, and the natural sentence is the line people should say instead. "
        "For the other patterns, the correct choice and the natural sentence are the same line. "
        "setting is exactly quiz=natural. "
    )


def _quiz_shape(request: LessonRequest) -> str:
    """One category, written for the language being taught. The sample sentences are not copied."""
    taught = taught_name(request)
    known = known_name(request)
    kind = request.quiz or "vocabulary"
    if kind == "vocabulary":
        band = (
            f"Respect the level {request.level}. Stay inside it, and use its hardest useful distinctions. "
            "Do not drop to the first words of the topic, and do not jump past the level. "
        )
    elif kind == "natural":
        band = "This quiz stays inside A1 to B1. "
        if request.level.upper() == "A1":
            band += "The level is A1, so the words stay A1, but each question is still a real decision. "
    else:
        band = "This quiz stays inside A1 to B1. "
    if kind != "vocabulary" and request.level.upper() == "B2":
        band += "Keep each question to one idea that still fits on one card. "
    scopes = {
        "vocabulary": _vocabulary_contract(request, taught, known),
        "completion": _completion_contract(request, taught, known),
        "natural": _natural_contract(request, taught, known),
        "grammar": _grammar_contract(request, taught, known),
        "situation": _situation_contract(request, taught, known),
        "listening": (
            "Category: listening. target is only the sentence that will be spoken. "
            "Play the audio while the question and the choices are open. Do not show the spoken sentence until the answer. "
            f"learner is only the question in {known}. "
            "Do not add a glossary, a ## pair, or the answer to the question. A word gloss gives the answer away. "
            f"The four choices are in {known}. They are close. Each one could fit a similar sentence. "
            "The spoken line is a full sentence. The choices differ by one detail a learner can miss: who, when, how much, or how polite. "
            "Do not offer four nouns from the same list. "
            "Only the audio decides. Do not put the spoken sentence inside a choice. "
            "Each question asks a different thing, in this order as far as the lines go: "
            "meaning, action, person, place, time, feeling, object, whole sentence. "
            "The question names that job and does not contain the answer. "
            f"The line under the spoken sentence is the complete {known} translation of that whole sentence. "
            "Translate every part of it. The short choice answers the question and is not that translation. "
            "Do not describe the task, and do not add who is speaking or what a word means. "
        ),
    }
    setting = "" if kind == "vocabulary" else f"setting is exactly quiz={kind}. "
    example_line = "example is exactly 'A. choice || B. choice || C. choice || D. choice'. "
    if kind in {"vocabulary", "completion", "natural", "grammar", "situation"}:
        point = ""
    elif kind == "listening":
        point = (
            f"learning_point is 'LETTER || the whole spoken sentence in {known} || the spoken {taught} sentence'. "
            "The translation says every part of that sentence and adds nothing. "
            "Do not copy the short choice. Do not write a comment such as what the speaker wants or what a word means. "
        )
    else:
        point = (
            f"learning_point is 'LETTER || one {known} reason || the correct {taught} line'. "
            "The reason is one sentence that is still true in another sentence of the same kind. "
            "Do not restate the question. Do not write only the letter. "
        )
    return (
        "Shape: a quiz. One question per line. Do not teach the point before the choice. "
        f"{setting}"
        f"grammar_focus is the name of this quiz in {known}, two or three words. "
        f"{example_line}"
        f"{point}"
        "Exactly one choice is correct. "
        "This is a real test at the learner's level, not a warm-up. "
        "Make it the hard end of this level. "
        "Each question turns on one distinction learners miss: a false friend, a small word, a similar form, register, or two lines that both seem to fit. "
        "The four choices are close. "
        "Someone who did not study the point, or who only notices one familiar word, must not be able to guess. "
        "A wrong choice is a plausible mistake: a near meaning, a wrong small word, a word-for-word translation, or a line for a similar moment. "
        "Do not use an unrelated drink, color, number, or place as filler. "
        "say_in is target. Speaker id is teacher on every line. "
        "Leave the quiz list empty. "
        "recap is two short bullets about the skill, not the answers. "
        f"vocabulary holds three pairs from this quiz, each a {taught} item and its {known} meaning. "
        f"{band}"
        f"{scopes.get(kind, scopes['vocabulary'])}"
    )


def mode_instructions(request: LessonRequest) -> str:
    from language_tutor.dialogue.lives_word import named_lives_word

    if request.mode == "words":
        return f"{words_shape(request)} {substance(request)}"
    persons = PERSONS.get(request.target_language, "every textbook person, including the they-form")
    taught = taught_name(request)
    known = known_name(request)
    if request.target_language == "it":
        form_example = "such as 'io vedo' or 'loro vedono'"
        voice_example = "so the voice says 'io vedo'"
        meaning_example = "such as 'I see' or 'they see'"
        focus_line = f"Set grammar_focus to the short meaning of that infinitive in {known}, such as 'see'. "
    else:
        form_example = f"the person label plus the correct {taught} form"
        voice_example = f"so the voice says that {taught} form"
        meaning_example = f"the meaning in {known}"
        focus_line = f"Set grammar_focus to the short meaning of that infinitive in {known}. "
    if request.compare == "situation":
        situation_line = (
            "situation: each example fits that word's own use. "
            "The two examples must be different contexts. "
        )
        pair_line = (
            "Each example is written for its own word. "
            "The two examples must be different contexts: different people, a different place, and a different sentence. "
            "Do not tell one moment twice. "
            "A lesson that only swaps the two words into the same sentences is rejected. "
        )
    else:
        situation_line = "situation: movement or a scene you can point at, one shared scene per row. "
        pair_line = (
            "Both sides of a row use the same sentence frame. Only the difference changes. "
            "The examples belong to one scene. A lesson that only swaps the two words into the same sentences is rejected. "
        )
    if topic_is_order(request.topic):
        area_line = "The topic word is order, so it is not an area. The pasted rows are the material. "
    else:
        area_line = "The topic names the area. A broad topic such as common mistakes uses different areas. A narrow topic stays inside that area. "
    if request.mode == "mistakes" and len(topic_subjects(request.topic)) >= 2:
        named = " and ".join(topic_subjects(request.topic))
        area_line = (
            f"The topic is one combined area: {named}. "
            "Every mistake belongs to that one area. "
            "Do not finish one name and then start the next. "
        )
    guides = {
        "dialogue": (
            "Shape: one real conversation in one place, the way people actually talk. "
            f"Speakers are {request.learner_name} (id learner) and the local speaker (id local). They take turns. "
            "The learner is a young man with short brown hair and a navy jacket. "
            "The local speaker is a young woman with dark hair in a bun. "
            "Use this same man and this same woman on every line. "
            "Each person keeps one manner: formal with a stranger or at work, informal with a friend. Do not mix the two. "
            f"Match the sentences to {request.level}. A1 stays short. Higher levels may use a natural spoken phrase. "
            "Open with a greeting when the meeting starts, then the real purpose, then a response, a follow-up, and a reaction. "
            "Every line must move the scene forward and give the viewer a phrase they can say again. "
            "Do not add a second goodbye, a second thanks, or a compliment just to fill the line count. "
            "Do not repeat a line just to make the conversation longer. Do not write a textbook drill. "
            "The situation may be a greeting, a café, a restaurant, a shop, a supermarket, a train, work, plans, a phone call, a formal desk, a problem, or home. "
            "Stay inside the situation the lines describe. Do not change rooms halfway. "
            "This conversation belongs only to this topic. Its place and its task come from this topic. "
            "Do not write a scene that would fit a different topic. "
            "say_in is target. The voice is only that target-language sentence. "
            f"learner is only the complete {known} sentence on every line, including the other speaker. "
            "Do not leave it empty. Do not add a word gloss, and do not write word = meaning. "
            f"learning_point is one short {known} tip, at most eight words. Do not write word = meaning. "
            "Do not start with Use this, Listen for, or Ask this. It is not spoken. "
            "grammar_focus is what the learner can do after this conversation, in one sentence. "
            "setting is the real place, specific enough to photograph, such as a café counter or a ticket window. "
            "Do not add a recap line. Do not list words instead of talking."
        ),
        "conjugation": _conjugation_shape(request, persons, taught, known, focus_line, form_example, voice_example, meaning_example),
        "past": (
            "Shape: a short beginner lesson for the everyday past. "
            "Speaker id is teacher on every line. Do not add a recap line. "
            "Keep each card to one idea, with space around it. "
            "Set learning_point to the bracketed word, in this order. "
            "Use easy words. "
            "1 [title] say_in learner. The board title is Present to past. Say: Let's make the past. "
            "2 [replace] say_in learner. Say: First, change the ending. Are becomes ato, ere becomes uto, and ire becomes ito. "
            "3 [chart] say_in learner. Say only: Choose essere or avere. "
            "Do not say ho, sono, or which helper a verb uses. Do not list every person. "
            "4 to 6 [example] say_in learner. Say only that the infinitive becomes the past form, such as 'Credere becomes creduto.' "
            "Do not say 'Choose essere or avere' on an example. "
            "Do not say that the verb takes avere or essere. Do not repeat the choice on an example. "
            f"Do not say a {known} translation. Write it on the card only. Do not use tu, lui, lei, noi, or voi. "
            "The same page then shows all six forms and says the line plus 'Same for every person', such as 'Ho mangiato. Same for every person.' Do not list each person. "
            f"example is 'ending || ho or sono || infinitive || past form || {known} gloss || {known} past'. "
            "One example for are, one for ere, and one for ire. The card shows the infinitive becoming the past form, not ho or sono plus that form. "
            "Do not add a helpers table, a present-to-past arrow list, or an agreement list."
        ),
        "pattern": (
            "Shape: one sentence pattern repeated with a new word each line. "
            "Keep the frame identical and swap only the slot, such as 'I would like coffee' then 'I would like water'. "
            "Speaker id is teacher on every line. "
            f"Every line writes the complete {known} translation in learner. Do not leave it empty."
        ),
        "qa": (
            "Shape: question and answer practice. "
            f"The local speaker (id local) asks. {request.learner_name} (id learner) answers. "
            "Alternate question, answer, question, answer. Answers stay short. "
            f"Every line writes the complete {known} translation in learner. Do not leave it empty."
        ),
        "story": (
            "Shape: a very short story told in simple sentences. "
            "Each line is the next sentence, with its gloss. "
            "Speaker id is teacher on every line. Use the same characters if names are given. "
            f"Every line writes the complete {known} translation in learner. Do not leave it empty."
        ),
        "explanation": (
            "Shape: the teacher explains one rule, then gives short examples. "
            "The first line states the rule in the learner language and shows the target form. "
            "The remaining lines are examples. Speaker id is teacher on every line. "
            f"Every example writes the complete {known} translation in learner. Do not leave it empty."
        ),
        "compare": (
            "Shape: a difference lesson, not a vocabulary list, not a conjugation, and not the present-to-past walkthrough. "
            "The topic is ordinary language, such as 'venire vs andare' or 'credere vs creduto'. "
            "The left column is the first thing named. The right column is the second. "
            "setting is exactly one of template=table, template=situation, template=intention, template=sentence, template=overlap. "
            "Pick the template from the real difference. "
            "table: close meanings, a few matched uses. "
            f"{situation_line}"
            "intention: formality or what the speaker is trying to do. "
            "sentence: the grammar changes inside one sentence. Do not list all six persons. "
            "overlap: what they share, then one row per case that does not swap. "
            f"grammar_focus is exactly 'Left || Right || left {known} || right {known}'. "
            f"Every line is one matched pair. target is 'left {taught} || right {taught}'. "
            f"learner is 'left {known} || right {known}'. say_in is target. "
            f"Example rows are spoken in {taught}. "
            "recap is exactly four learner-language bullets, labeled hook:, difference:, mistake:, and takeaway:. "
            "The hook names the confusion. The difference is the real rule. "
            "The mistake is the error a beginner makes. The takeaway is one line to remember. "
            "Those four are spoken in the learner language. "
            f"{pair_line}"
            "The difference is true of this pair and false for a neighbour pair. "
            "Do not put one side on its own line. Each side is at most eight words. "
            "Movement uses template=situation. "
            "The two sides are the two things named in the topic. Do not switch to a different pair. "
            "This comparison is only this pair. A different pair is a different lesson and must not reuse these sentences. "
            f"Each gloss is the direct {known}, at most four words. Do not write that a word means something. "
            "The first line is the one short pair that shows the difference in a glance. "
            "For a verb and its past word, use template=sentence and four real sentences, not six bare forms. "
            "Speaker id is teacher on every line."
        ),
        "mistakes": (
            "Shape: common mistakes, what not to say. "
            f"{area_line}"
            f"Each line is one mistake a beginner really says, most often a {known} speaker learning {taught}. "
            "Use an error a teacher would recognize from class, the mistakes that usually happen, not a typo and not a generic slip. "
            f"Think through the real transfer from {known}: the wrong verb, the wrong preposition, a plural {taught} does not use, "
            f"a word copied from {known}, word order, agreement, or a phrase that is possible and still not what people say. "
            "Each line is a different kind of mistake. "
            "Do not repeat one error with a new noun, a new name, or a new number. "
            f"Match {request.level}. Do not drop to a first-week slip, or to a missing word, just because more lines were requested. "
            f"target is 'wrong {taught} || correct {taught}'. "
            "The wrong side is the sentence the learner actually says. The correct side is what a native says for that same meaning. "
            "If the wrong side is already valid for that meaning, it is not a mistake. Replace it. "
            f"learner is the {known} of the wrong line || the {known} of the correct line. "
            "The left translation is what the wrong sentence says. If that sentence is not real language, write the meaning the learner was trying to say. "
            "The right translation is the complete translation of the correct sentence. "
            "Write both, even when the meaning is the same. Do not leave either side empty. "
            f"{mistake_reason_rule(request)} "
            "Do not teach a rule that is not true. "
            "say_in is target. Speaker id is teacher on every line."
        ),
        "lives": (
            "Shape: one word, different lives. This is not a word list and not a conjugation. "
            "One word has several expressions. Each expression is a different situation and a different meaning. "
            f"The topic names the word in {taught}. If the topic names a word, that is the only word. "
            + (
                f"The word is exactly {named_lives_word(request.topic)}. "
                "Write that same spelling on the card and as the first word of every expression. "
                "Do not conjugate it. Do not translate it. Do not swap it for another word. "
                if named_lives_word(request.topic)
                else ""
            )
            + "If the topic is empty or only says common words, choose one word that native speakers use in many everyday expressions. "
            "A word qualifies when it has several useful expressions, such as fare, prendere, mettere, dare, tenere, portare, passare, or venire. "
            "Do not switch to one of those if the topic names another word. "
            "Do not choose a word that has only one meaning. "
            f"grammar_focus is mandatory and must be exactly '{named_lives_word(request.topic) or 'the exact ' + taught + ' word'} || its plain meaning in {known}'. "
            "Return the actual meaning, not an instruction or placeholder. Never return only the Italian word. "
            "The part before || is the exact main word, with its original spelling. The part after || is its natural, accurate meaning in the learner language. "
            "Examples: 'chiamare || to call'; 'fare || to do / to make'; 'prendere || to take'. "
            "Do not put the word's expressions, a lesson description, or a sentence in the meaning field. "
            "Do not leave the meaning empty. Do not omit the || separator. "
            "The meaning is the ordinary sense of that word, at most four words. "
            "It is written under the word on the opening card and is not spoken. "
            "Each line is one expression. "
            f"target is the expression in {taught}, at most six words. "
            f"learner is the natural {known} of that whole expression. "
            "Do not translate only the main word. Do not write word = meaning. "
            "Do not write an example sentence. Leave every example field empty. "
            "The voice says the word first, then only the expression. The meaning is not spoken. "
            "learning_point is the situation in at most three words, such as a meal or a photo. It is written, not spoken. "
            "Every line is a different situation. Do not repeat an expression with a new noun. "
            f"Match {request.level}. Prefer expressions a person actually uses at that level. "
            "Do not add a rare line just to fill the count. "
            "Do not copy a listed word unless the topic is that word. "
            "say_in is target. Speaker id is teacher on every line."
        ),
        "quiz": _quiz_shape(request),
    }
    if request.target_language != "it":
        guides["past"] = (
            f"Shape: a short beginner lesson for the everyday past in {taught}. "
            "Speaker id is teacher on every line. Do not add a recap line. "
            f"Explain the steps in {known}. Keep the forms in {taught}. "
            f"The {known} meaning stays on the card and is not spoken. "
            f"Every line that shows a form also writes that {known} meaning. Do not leave it blank. "
            "Use the past a beginner of this language actually meets first. "
            "Do not import endings or helper verbs from another language."
        )
    guide = f"{guides[request.mode]} {substance(request)}"
    if request.mode == "compare" and request.compare == "pp":
        guide += (
            " This comparison is past versus present. Use template=sentence. "
            "The page title is Past vs present, above the chart."
        )
    if request.mode == "compare" and request.compare == "pf":
        guide += (
            " This comparison is present to future. Use template=sentence. "
            "The page title is Present to future, above the chart."
        )
    if request.mode == "compare" and request.compare == "situation":
        guide += (
            f" This comparison is two {taught} words joined by vs. "
            "Find their real difference in meaning, perspective, direction, context, or use. "
            "Do not invent a grammatical rule, and do not claim a distinction that does not exist. "
            "Do not give a dictionary translation or a vague line such as used when going somewhere. "
            "Use template=situation. Do not turn this into a tense chart. "
            f"Each gloss is the direct {known}, at most four words. "
            "Write use_left and use_right once, in the recap, as use_left: and use_right:. "
            "Each is a short general point, not a sentence, at most 8 words. "
            "It names the real job of that word: direction, perspective, context, or relation. "
            "Start with a gerund or a noun. No I, you, he, she, names, or quoted speech. "
            "The point must still be true if the people and the place change. "
            "The two points contrast, and neither one could be swapped onto the other word. "
            "This shape is only a pattern, so do not copy it unless the topic is that pair: "
            "Coming toward a person or reference point; Going to a place or moving elsewhere. "
            "The same shape must fit any pair, including near-synonyms and formal pairs, not only verbs of movement. "
            "The two lines are the examples, kept separate from that point. "
            "The two examples must be different contexts. "
            "Write the left example for the left word's own use, the sentence a speaker would actually say with that word. "
            "Write the right example for the right word's own use, in a different context that fits that word. "
            "Different people, a different place, and a different sentence. "
            "Do not tell one moment twice. "
            "Do not make the right side a copy of the left with only the word swapped. "
            f"The left {taught}, and its {known}, must show the left word's meaning and use_left. "
            f"The right {taught}, and its {known}, must show the right word's meaning and use_right. "
            f"A reader who sees only the {known} should know which word fits and why. "
            "Do not repeat the point inside the example. "
            f"target is the {taught} pair. learner is the plain {known} of those two {taught} sentences."
        )
    return guide


def character_example(request: LessonRequest) -> str:
    if request.mode in {"dialogue", "qa"}:
        return (
            "["
            f'{{"id": "learner", "name": "{request.learner_name}", "role": "learner", "description": "A young man with short brown hair and a navy jacket.", "voice": "learner_mid"}}, '
            '{"id": "local", "name": "local name", "role": "local", "description": "A young woman with dark hair in a bun.", "voice": "local_warm"}'
            "]"
        )
    return (
        '[{"id": "teacher", "name": "Teacher", "role": "teacher", '
        '"description": "A calm tutor at a desk with a notebook.", "voice": "teacher_warm"}]'
    )


def speaker_id(request: LessonRequest) -> str:
    if request.mode == "qa":
        return "local"
    if request.mode == "dialogue":
        return "learner"
    return "teacher"
