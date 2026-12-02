"""One quiz question, read the same way for every target language.

The category decides what is spoken, what is hidden, and which choice is correct.
A vocabulary topic decides which words are allowed. The picture only reads the fields.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path

from language_tutor.schema import Lesson, Line, VocabItem

QUIZ_KINDS = ("vocabulary", "completion", "natural", "grammar", "situation", "listening")
QUESTION_TYPES = ("word_meaning", "meaning_in_context")
COMPLETION_TYPES = ("vocabulary_in_context", "conjugation", "prepositions", "expressions", "logic")
NATURAL_TYPES = (
    "choose_natural_sentence",
    "identify_unnatural",
    "natural_reply",
    "english_to_natural",
    "improve_sentence",
)
GRAMMAR_TYPES = (
    "choose_correct_form",
    "apply_rule",
    "transform_sentence",
    "grammar_in_context",
)
SITUATION_SPEAKING = (
    "what_to_say",
    "appropriate_response",
    "complete_conversation",
    "register",
    "communication_problem",
)
SITUATION_TYPES = SITUATION_SPEAKING

_OPTION = re.compile(r"^([A-D])[\.\):\-]\s+(.+)$", re.IGNORECASE)


@dataclass(frozen=True)
class VocabularyPlan:
    """How a vocabulary topic is allowed to choose words."""

    kind: str
    words: tuple[str, ...]
    level: str


@dataclass(frozen=True)
class CompletionPlan:
    """How a sentence-completion topic is allowed to choose questions."""

    kind: str
    pattern: str
    skill: str
    items: tuple[str, ...]
    level: str


@dataclass(frozen=True)
class NaturalPlan:
    """How a natural-speech topic chooses its questions."""

    kind: str
    pattern: str
    items: tuple[str, ...]
    level: str


@dataclass(frozen=True)
class GrammarPlan:
    """How a grammar topic chooses the rule and the question pattern."""

    kind: str
    pattern: str
    focus: str
    items: tuple[str, ...]
    level: str


@dataclass(frozen=True)
class SituationPlan:
    """How a real-life topic chooses what the learner should say."""

    kind: str
    pattern: str
    focus: str
    items: tuple[str, ...]
    level: str
    submode: str


@dataclass(frozen=True)
class QuizView:
    kind: str
    question: str
    piece: str
    context: str
    options: tuple[tuple[str, str], ...]
    letter: str
    reason: str
    spoken: str
    extensions: tuple[str, ...]
    ask_voice: str
    ask_language: str
    answer_voice: str
    question_type: str = ""
    example_target: str = ""
    example_learner: str = ""
    usage_note: str = ""
    extra_target: str = ""
    extra_learner: str = ""


def quiz_kind(setting: str) -> str:
    """setting stores quiz=vocabulary. A style note after ; is ignored here."""
    name = " ".join(str(setting or "").strip().lower().split())
    if "quiz=" in name:
        name = name.split("quiz=", 1)[1]
    name = name.split(";", 1)[0].strip()
    return name if name in QUIZ_KINDS else ""


def quiz_style_name(value: str) -> str:
    """Empty mixes the two vocabulary cards. A named style stays on that card."""
    name = " ".join(str(value or "").strip().lower().replace("_", " ").split())
    aliases = {
        "": "mix",
        "mix": "mix",
        "auto": "mix",
        "word": "word_meaning",
        "word meaning": "word_meaning",
        "meaning": "word_meaning",
        "context": "meaning_in_context",
        "meaning in context": "meaning_in_context",
        "in context": "meaning_in_context",
    }
    return aliases.get(name, "")


def quiz_style_from_setting(setting: str) -> str:
    """The style written beside the category. Missing means mix."""
    raw = str(setting or "")
    if "style=" not in raw.lower():
        return "mix"
    tail = raw.lower().split("style=", 1)[1].split(";", 1)[0]
    return quiz_style_name(tail) or "mix"


def vocabulary_plan(topic: str, level: str) -> VocabularyPlan:
    """The topic chooses the pool. It does not let the model invent a different pool."""
    named = _named_level(topic) or (level or "A1").upper()
    text = " ".join(str(topic).split())
    folded = text.casefold()
    if folded in {"", "random", "none", "any", "no topic", "anything"}:
        return VocabularyPlan("random", (), named)
    listed = topic_list(text)
    if listed and all(len(part.split()) == 1 for part in listed):
        return VocabularyPlan("exact", tuple(listed), named)
    if _several_subjects(text):
        return VocabularyPlan("theme", (), named)
    if listed:
        return VocabularyPlan("exact", tuple(listed), named)
    if re.search(r"\b(difficult|challenging|hard|advanced|tricky)\b", folded):
        return VocabularyPlan("challenging", (), named)
    tokens = re.findall(r"[a-z0-9]+", folded)
    loose = {"italian", "spanish", "french", "german", "english", "word", "words", "vocabulary", "vocab", "common", "basic", "useful", "everyday", "a1", "a2", "b1", "b2"}
    if tokens and all(token in loose for token in tokens):
        return VocabularyPlan("mixed", (), named)
    return VocabularyPlan("theme", (), named)


def completion_plan(topic: str, level: str) -> CompletionPlan:
    """The topic is the skill or the subject. It is not a free choice of sentences."""
    named = _named_level(topic) or (level or "A1").upper()
    text = " ".join(str(topic).split())
    folded = text.casefold()
    if folded in {"", "random", "none", "any", "no topic", "anything"}:
        return CompletionPlan("auto", "", "", (), named)
    if _several_subjects(text):
        return CompletionPlan("theme", "", "", (), named)
    items = _completion_items(text)
    if items:
        return CompletionPlan("exact", "", "", tuple(items), named)
    if re.search(r"\b(common mistakes|common mistake|learner mistakes|mistakes|errors)\b", folded):
        return CompletionPlan("mistakes", "", "", (), named)
    if re.search(r"\b(daily life|daily italian|everyday life|everyday|daily)\b", folded):
        return CompletionPlan("daily", "", "", (), named)
    pattern = _completion_pattern(folded)
    if pattern:
        return CompletionPlan("skill", pattern, pattern, (), named)
    grammar = _grammar_skill(folded)
    if grammar:
        return CompletionPlan("skill", "", grammar, (), named)
    tokens = re.findall(r"[a-z0-9]+", folded)
    loose = {
        "italian", "spanish", "french", "german", "english",
        "sentence", "sentences", "completion", "complete", "quiz",
        "a1", "a2", "b1", "b2",
    }
    if tokens and all(token in loose for token in tokens):
        return CompletionPlan("balanced", "", "", (), named)
    return CompletionPlan("theme", "", "", (), named)


def natural_plan(topic: str, level: str) -> NaturalPlan:
    """The topic is a situation, a skill, or one sentence. It is not a free quiz."""
    named = _named_level(topic) or (level or "A1").upper()
    text = " ".join(str(topic).split())
    folded = text.casefold()
    if folded in {"", "random", "none", "any", "no topic", "anything"}:
        return NaturalPlan("auto", "", (), named)
    if _several_subjects(text):
        return NaturalPlan("theme", "", (), named)
    items = _natural_items(text)
    if items:
        return NaturalPlan("exact", "", tuple(items), named)
    if re.search(r"\b(common mistakes|common mistake|learner mistakes|english interference|mistakes|errors)\b", folded):
        return NaturalPlan("mistakes", "", (), named)
    if re.search(r"\b(daily life|daily italian|everyday life|everyday|daily)\b", folded):
        return NaturalPlan("daily", "", (), named)
    if re.search(r"\b(formal vs informal|formal and informal|formal or informal)\b", folded) or folded in {"formal", "informal"}:
        return NaturalPlan("register", "", (), named)
    pattern = _natural_pattern(folded)
    if pattern:
        return NaturalPlan("skill", pattern, (), named)
    tokens = re.findall(r"[a-z0-9]+", folded)
    loose = {
        "italian", "spanish", "french", "german", "english",
        "natural", "speech", "conversation", "quiz", "expressions", "expression",
        "a1", "a2", "b1", "b2",
    }
    if tokens and all(token in loose for token in tokens) and "english" not in tokens:
        return NaturalPlan("balanced", "", (), named)
    if re.search(r"[.?!]$", text) or len(text.split()) >= 6:
        return NaturalPlan("exact", "", (text.strip(" .?!"),), named)
    return NaturalPlan("theme", "", (), named)


def grammar_plan(topic: str, level: str) -> GrammarPlan:
    """The topic is one grammar point. It is not a free sentence quiz."""
    named = _named_level(topic) or (level or "A1").upper()
    text = " ".join(str(topic).split())
    folded = text.casefold()
    if folded in {"", "random", "none", "any", "no topic", "anything"}:
        return GrammarPlan("auto", "", "", (), named)
    if _several_subjects(text):
        return GrammarPlan("focus", "", "", (), named)
    items = _natural_items(text)
    if items:
        return GrammarPlan("exact", "", "", tuple(items), named)
    if re.search(r"\b(common mistakes|common mistake|learner mistakes|mistakes|errors)\b", folded):
        return GrammarPlan("mistakes", "", "", (), named)
    pattern = _grammar_pattern(folded)
    if pattern:
        return GrammarPlan("skill", pattern, "", (), named)
    focus = _grammar_focus_name(folded)
    if focus:
        return GrammarPlan("focus", "", text, (), named)
    tokens = re.findall(r"[a-z0-9]+", folded)
    loose = {
        "italian", "spanish", "french", "german", "english",
        "grammar", "rule", "rules", "quiz", "tense",
        "a1", "a2", "b1", "b2",
    }
    if tokens and all(token in loose for token in tokens):
        return GrammarPlan("balanced", "", "", (), named)
    if re.search(r"[.?!]$", text) or len(text.split()) >= 6:
        return GrammarPlan("exact", "", "", (text.strip(" .?!"),), named)
    return GrammarPlan("focus", "", text, (), named)


def situation_plan(topic: str, level: str) -> SituationPlan:
    """The topic is a real situation. Every question asks what to say."""
    named = _named_level(topic) or (level or "A1").upper()
    text = " ".join(str(topic).split())
    folded = text.casefold()
    if folded in {"", "random", "none", "any", "no topic", "anything"}:
        return SituationPlan("auto", "", "", (), named, "auto")
    if _several_subjects(text):
        return SituationPlan("theme", "", text, (), named, "speaking")
    items = _natural_items(text)
    if items:
        return SituationPlan("exact", "", "", tuple(items), named, "speaking")
    if re.search(r"\b(common mistakes|common mistake|learner mistakes|mistakes|errors)\b", folded):
        return SituationPlan("mistakes", "", "", (), named, "speaking")
    focus = _situation_focus_name(folded)
    pattern = _situation_pattern(folded)
    if pattern:
        return SituationPlan("skill", pattern, "", (), named, "speaking")
    if focus:
        return SituationPlan("focus", "", text, (), named, "speaking")
    tokens = re.findall(r"[a-z0-9]+", folded)
    loose = {
        "italian", "spanish", "french", "german", "english",
        "situation", "situations", "real", "life", "quiz", "daily",
        "a1", "a2", "b1", "b2",
    }
    if tokens and all(token in loose for token in tokens):
        return SituationPlan("balanced", "", "", (), named, "speaking")
    if re.search(r"[.?!]$", text) or len(text.split()) >= 6:
        return SituationPlan("exact", "", "", (text.strip(" .?!"),), named, "speaking")
    return SituationPlan("theme", "", text, (), named, "speaking")


def _several_subjects(topic: str) -> bool:
    from language_tutor.dialogue.prompts import topic_subjects

    return len(topic_subjects(topic)) >= 2


def topic_list(topic: str) -> list[str]:
    """A bracket list or a short comma list is the exact words. A theme is not."""
    text = " ".join(str(topic).split())
    if len(text) >= 2 and text.startswith("[") and text.endswith("]"):
        return [part.strip() for part in text[1:-1].split(",") if part.strip()]
    if not re.search(r"[,;]", text):
        return []
    parts = [part.strip() for part in re.split(r"[,;]+", text) if part.strip()]
    if len(parts) < 2 or any(len(part.split()) > 3 for part in parts):
        return []
    return parts


def seen_target_words(root: Path) -> str:
    """Words already used in a words lesson. A new quiz should not repeat them by accident."""
    folder = root / "history" / "words"
    if not folder.exists():
        return ""
    found: list[str] = []
    seen: set[str] = set()
    for path in sorted(folder.glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for phrase in record.get("phrases") or []:
            if not isinstance(phrase, dict):
                continue
            word = " ".join(str(phrase.get("target", "")).split())
            key = word.casefold()
            if word and key not in seen:
                seen.add(key)
                found.append(word)
    return ", ".join(found[-40:])


def parse_options(example: str, letters: tuple[str, ...] = ("A", "B", "C", "D")) -> list[tuple[str, str]]:
    """A. text || B. text || C. text || D. text. The letters have to stay in order."""
    parts = [part.strip() for part in str(example).split("||") if part.strip()]
    found: list[tuple[str, str]] = []
    for part in parts:
        match = _OPTION.match(part)
        if match is None:
            return []
        found.append((match.group(1).upper(), " ".join(match.group(2).split())))
    if [letter for letter, _text in found] != list(letters):
        return []
    if any(not text for _letter, text in found):
        return []
    return found


def option_letters(kind: str) -> tuple[str, ...]:
    """Every quiz gives four choices."""
    return ("A", "B", "C", "D")


def parse_point(text: str) -> tuple[str, str, str, list[str]]:
    """LETTER || reason || spoken line, then optional extensions split by ##."""
    raw = " ".join(str(text).split())
    main, *extras = raw.split("##")
    bits = [part.strip() for part in main.split("||")]
    letter = bits[0].strip().upper()[:1] if bits and bits[0].strip() else ""
    if letter not in {"A", "B", "C", "D"}:
        letter = ""
    reason = bits[1].strip() if len(bits) > 1 else ""
    spoken = bits[2].strip() if len(bits) > 2 else ""
    extensions = [" ".join(part.split()) for part in [*bits[3:], *extras] if part.strip()]
    return letter, reason, spoken, extensions


def read_card(line: Line, kind: str, learner_language: str, target_language: str) -> QuizView:
    """The question card and the answer card, including which language is spoken."""
    options = tuple(parse_options(line.example, option_letters(kind)))
    letter, reason, spoken, extensions = parse_point(line.learning_point)
    question_type = ""
    example_target = ""
    example_learner = ""
    usage_note = ""
    extra_target = ""
    extra_learner = ""
    if kind == "vocabulary":
        question_type, piece, context = parse_vocabulary_target(line.target)
        example_target, example_learner = _example_pair(extensions)
    elif kind == "completion":
        question_type, piece = parse_completion_target(line.target)
        example_target, example_learner = _example_pair(extensions, allow_plain=True)
        context = ""
    elif kind == "natural":
        question_type, piece = parse_natural_target(line.target)
        example_target, example_learner, usage_note, extra_target, extra_learner = _natural_notes(extensions)
        example_learner = _answer_gloss(example_learner, usage_note, reason)
        context = ""
    elif kind == "grammar":
        question_type, piece = parse_grammar_target(line.target)
        example_target, example_learner, usage_note, _extra_line, _extra_translation = _natural_notes(extensions)
        context = ""
    elif kind == "situation":
        question_type, piece = parse_situation_target(line.target)
        example_target, example_learner, usage_note, extra_target, extra_learner = _natural_notes(extensions)
        example_learner = _answer_gloss(example_learner, usage_note, reason)
        context = ""
    else:
        piece, context = _piece(line.target, kind)
    correct = next((text for mark, text in options if mark == letter), "")
    if not spoken:
        spoken = _fallback_spoken(kind, piece, correct)
    question = " ".join(str(line.learner).split())
    if kind == "listening":
        question = " ".join(question.split("##", 1)[0].split())
        ask_voice, ask_language = piece, target_language
        answer_voice = spoken or piece
    elif kind == "vocabulary":
        if question_type == "meaning_in_context" and context:
            ask_voice = context
            answer_voice = piece
        else:
            ask_voice = piece
            answer_voice = example_target or piece
        ask_language = target_language
    elif kind == "completion":
        situation, asked = _situation(line.learner)
        context = situation
        question = asked or question
        ask_voice = question
        ask_language = learner_language
        answer_voice = spoken
    elif kind == "natural":
        situation, asked = _situation(line.learner)
        context = situation
        question = asked or question
        ask_voice = question
        ask_language = learner_language
        answer_voice = spoken or piece
    elif kind == "grammar":
        situation, asked = _situation(line.learner)
        context = situation
        question = asked or question
        ask_voice = question
        ask_language = learner_language
        answer_voice = _spoken_line(spoken or piece)
    elif kind == "situation":
        scene, asked = _situation(line.learner)
        context = scene
        question = asked or question
        ask_voice = scene
        ask_language = learner_language
        answer_voice = spoken or piece
    else:
        ask_voice, ask_language = question, learner_language
        answer_voice = spoken
    return QuizView(
        kind=kind,
        question=question,
        piece=piece,
        context=context if question_type == "meaning_in_context" or kind in {"completion", "natural", "grammar", "situation"} else "",
        options=options,
        letter=letter,
        reason=reason,
        spoken=spoken,
        extensions=tuple(extensions),
        ask_voice=ask_voice,
        ask_language=ask_language,
        answer_voice=answer_voice,
        question_type=question_type,
        example_target=example_target,
        example_learner=example_learner,
        usage_note=usage_note if kind in {"natural", "grammar", "situation"} else "",
        extra_target=extra_target if kind in {"natural", "situation"} else "",
        extra_learner=extra_learner if kind in {"natural", "situation"} else "",
    )


_LISTENING_ASKS = (
    "What is this about?",
    "What action is requested?",
    "Who is this about?",
    "Where does this happen?",
    "When does this happen?",
    "How does the person feel?",
    "What thing is named?",
    "What was said?",
)
_COMMENT_PREFIXES = (
    "the speaker is asking for",
    "the speaker asks for",
    "the speaker wants to",
    "the speaker wants",
    "the speaker said",
    "the speaker",
    "is asking for",
    "asks for",
    "this is about",
    "refers to",
)


def repair_quiz(lesson: Lesson) -> Lesson:
    """Keep a quiz that can be shown. A wording miss does not throw the questions away."""
    if lesson.mode != "quiz":
        return lesson
    lesson = _fill_shell(_hide_answers(lesson))
    lesson = _repair_examples(lesson)
    if quiz_kind(lesson.setting) == "listening":
        lesson = repair_listening(lesson)
    showable = [line for line in lesson.lines if _line_can_show(line)]
    if showable and len(showable) < len(lesson.lines):
        lesson = replace(
            lesson,
            lines=[replace(line, index=number) for number, line in enumerate(showable, start=1)],
        )
    return _fill_shell(lesson)


def quiz_can_play(lesson: Lesson, errors: list[str]) -> bool:
    """A quiz check may be strict and the card can still be drawn."""
    if lesson.mode != "quiz" or not errors or not lesson.lines:
        return False
    gaps = set(quiz_gaps(lesson))
    if not gaps or any(error not in gaps for error in errors):
        return False
    return all(_line_can_show(line) for line in lesson.lines)


def _line_can_show(line: Line) -> bool:
    if not str(line.learner).strip():
        return False
    options = parse_options(line.example)
    letter, _reason, _spoken, _extras = parse_point(line.learning_point)
    return bool(options) and bool(letter) and any(mark == letter for mark, _text in options)


def _hide_answers(lesson: Lesson) -> Lesson:
    """The question must not contain the correct choice."""
    used: set[str] = set()
    lines: list[Line] = []
    for index, line in enumerate(lesson.lines):
        letter, _reason, _spoken, _extras = parse_point(line.learning_point)
        options = parse_options(line.example)
        correct = next((text for mark, text in options if mark == letter), "")
        scene, asked = _situation(line.learner)
        question = asked or " ".join(str(line.learner).split())
        if correct and _has_piece(question, correct):
            question = _safe_question("", correct, index, used)
        if question:
            used.add(question.casefold())
            learner = f"{scene} || {question}" if scene else question
            line = replace(line, learner=learner)
        lines.append(line)
    return replace(lesson, lines=lines)


def _fill_shell(lesson: Lesson) -> Lesson:
    kind = quiz_kind(lesson.setting) or "quiz"
    focus = lesson.grammar_focus.strip() or kind.replace("_", " ").title()
    setting = lesson.setting.strip() or f"quiz={kind}"
    recap = list(lesson.recap)
    fillers = ("Choose the line that fits.", "Read the choices before you answer.")
    while len(recap) < 2:
        recap.append(fillers[len(recap)])
    vocabulary = list(lesson.vocabulary)
    while len(vocabulary) < 3:
        vocabulary.append(VocabItem(f"phrase {len(vocabulary) + 1}", "a useful phrase"))
    return replace(lesson, grammar_focus=focus, setting=setting, recap=recap, vocabulary=vocabulary)


def _repair_examples(lesson: Lesson) -> Lesson:
    """Add the example sentence a quiz line is missing, using the word already chosen."""
    kind = quiz_kind(lesson.setting)
    if kind not in {"vocabulary", "completion", "grammar", "natural", "situation"}:
        return lesson
    lines = [_repair_example_line(line, kind) for line in lesson.lines]
    return replace(lesson, lines=lines)


def _repair_example_line(line: Line, kind: str) -> Line:
    letter, reason, spoken, extras = parse_point(line.learning_point)
    if not letter:
        return line
    options = parse_options(line.example)
    correct = next((text for mark, text in options if mark == letter), "")
    target = " ".join(line.target.split())
    point = " ".join(line.learning_point.split())
    if kind != "listening" and len(reason.split()) < 3:
        point = _replace_reason(point, _plain_gloss(reason, correct, ""))
        letter, reason, spoken, extras = parse_point(point)
    if kind == "vocabulary":
        question_type, word, context = parse_vocabulary_target(target)
        sentence, translation = _example_pair(extras)
        gloss = _plain_gloss(reason, correct, word)
        if question_type == "meaning_in_context":
            if word and (not context or word.casefold() not in context.casefold()):
                context = f"{word} va bene."
                target = f"meaning_in_context || {word} || {context}"
            if context and (not _same_text(sentence, context) or len(translation.split()) < 2 or translation.casefold() == correct.casefold()):
                point = _with_pair(point, f"{context} = {gloss}")
        elif not sentence or len(translation.split()) < 2 or translation.casefold() == correct.casefold():
            shown = f"{word} va bene." if word else "Va bene."
            point = _with_pair(point, f"{shown} = {gloss}")
            if context:
                target = f"word_meaning || {word}" if word else target
        if point == " ".join(line.learning_point.split()) and target == " ".join(line.target.split()):
            return line
        return replace(line, target=target, learning_point=point)
    gloss = _plain_gloss(reason, correct, "")
    if kind == "completion":
        pattern, sentence = parse_completion_target(target)
        _shown, translation = _example_pair(extras, allow_plain=True)
        done = spoken or sentence.replace("___", correct or "___")
        if pattern not in COMPLETION_TYPES:
            blank = sentence if "___" in sentence else (sentence.replace(correct, "___", 1) if correct and correct in sentence else f"{sentence} ___")
            target = f"vocabulary_in_context || {blank}".strip()
            done = spoken or blank.replace("___", correct or "___")
        if len(translation.split()) < 2 or translation.casefold() == correct.casefold():
            point = _with_pair(point, f"{done} = {gloss}")
        return replace(line, target=target, learning_point=point) if (target != " ".join(line.target.split()) or point != " ".join(line.learning_point.split())) else line
    done = spoken or " ".join(target.split("||")[-1].split())
    _left, translation, usage, extra_line, extra_translation = _natural_notes(extras)
    need = 2
    if kind == "situation":
        need = max(2, len(done.split()) - 1)
    gloss = _fit_length(_plain_gloss(reason, correct, ""), need)
    changed = False
    if len(translation.split()) < need or any(phrase in translation.casefold() for phrase in ("means", "the speaker", "people use", "this is how")):
        point = _with_pair(point, f"{done} = {gloss}")
        changed = True
    if kind == "natural":
        if len(usage.split()) < 3:
            point = _with_pair(point, "People say this in this situation.")
            changed = True
        if not extra_line or len(extra_translation.split()) < 2:
            point = _with_pair(point, f"Anche {done} = Again, {gloss}")
            changed = True
        pattern, sentence = parse_natural_target(target)
        if pattern not in NATURAL_TYPES and (sentence or done):
            target = f"choose_natural_sentence || {sentence or done}"
            changed = True
    if kind == "grammar":
        pattern, sentence = parse_grammar_target(target)
        if pattern not in GRAMMAR_TYPES and (sentence or done):
            target = f"choose_correct_form || {sentence or done}"
            changed = True
    if kind == "situation":
        pattern, sentence = parse_situation_target(target)
        if pattern not in SITUATION_TYPES and done.strip():
            target = f"what_to_say || {done}"
            changed = True
    if not changed:
        return line
    return replace(line, target=target, learning_point=point)


def _replace_reason(point: str, reason: str) -> str:
    letter, _old, spoken, extras = parse_point(point)
    bits = [letter or "A", reason]
    if spoken:
        bits.append(spoken)
    text = " || ".join(bits)
    tail = " ## ".join(extras)
    return f"{text} ## {tail}" if tail else text


def _plain_gloss(reason: str, correct: str, word: str) -> str:
    text = " ".join(str(reason).split()).strip(" .")
    choice = " ".join(str(correct or "").split()).strip(" .")
    blocked = ("means", "the speaker", "people use", "this is how", "asks for", "translation of", "correct translation")
    if len(text.split()) >= 2 and text.casefold() != choice.casefold() and not any(phrase in text.casefold() for phrase in blocked):
        return text if text[-1:] in ".!?" else f"{text}."
    name = choice or word or "this"
    return f"Here, this is {name}."


def _fit_length(text: str, need: int) -> str:
    gloss = " ".join(str(text).split())
    while len(gloss.split()) < need:
        gloss = gloss.rstrip(".") + " in this case."
    return gloss


def _with_pair(point: str, pair: str) -> str:
    """Put a sentence = translation where the quiz card reads it."""
    letter, reason, spoken, extras = parse_point(point)
    notes = [item for item in extras if "=" not in item]
    pairs = [item for item in extras if "=" in item]
    if "=" in pair:
        pairs = [pair, *pairs]
    else:
        notes.append(pair)
    bits = [letter or "A"]
    if reason:
        bits.append(reason)
    if spoken:
        bits.append(spoken)
    text = " || ".join(bits)
    tail = " ## ".join([*pairs, *notes])
    return f"{text} ## {tail}" if tail else text


def _same_text(left: str, right: str) -> bool:
    def norm(text: str) -> str:
        return " ".join(text.casefold().strip(" .!?").split())
    return bool(left and right and norm(left) == norm(right))


def repair_listening(lesson: Lesson) -> Lesson:
    """Turn a comment or a leaked answer into the sentence the card can show."""
    if lesson.mode != "quiz" or quiz_kind(lesson.setting) != "listening":
        return lesson
    used: set[str] = set()
    kept: list[Line] = []
    for index, line in enumerate(lesson.lines):
        fixed = _repair_listening_line(line, index, used)
        if fixed is None:
            continue
        probe = replace(lesson, lines=[fixed])
        if any(item.startswith(f"Line {fixed.index}") for item in quiz_gaps(probe)):
            continue
        used.add(" ".join(fixed.learner.split()).casefold())
        kept.append(fixed)
    if len(kept) < 4:
        return lesson
    lines = [replace(line, index=number) for number, line in enumerate(kept, start=1)]
    repaired = replace(lesson, lines=lines)
    if quiz_gaps(repaired):
        return lesson
    return repaired


def _repair_listening_line(line: Line, index: int, used: set[str]) -> Line | None:
    letter, reason, spoken, _extras = parse_point(line.learning_point)
    options = parse_options(line.example)
    if not letter or not options:
        return None
    correct = next((text for mark, text in options if mark == letter), "")
    target = " ".join(line.target.split())
    if len(target.split()) < 2 and len(spoken.split()) >= 2:
        target = spoken
    if len(target.split()) < 2:
        return None
    translation = _repair_translation(reason, target, correct)
    if not translation:
        return None
    question = _safe_question(line.learner, correct, index, used)
    if not question:
        return None
    return replace(
        line,
        target=target,
        learner=question,
        learning_point=f"{letter} || {translation} || {target}",
    )


def _repair_translation(reason: str, spoken: str, choice: str) -> str:
    if listening_translation(reason, spoken, choice):
        return " ".join(reason.split())
    if choice and listening_translation(choice, spoken) and not commentary_translation(choice):
        return " ".join(choice.split())
    plain = _uncomment(reason, choice)
    if plain and listening_translation(plain, spoken, choice):
        return plain
    return ""


def _uncomment(reason: str, choice: str) -> str:
    """A comment such as 'the speaker wants coffee' becomes the sentence 'I would like coffee.'"""
    note = " ".join(str(reason).split())
    folded = note.casefold()
    if any(phrase in folded for phrase in ("means", "correct translation", "translation of", "spoken sentence", "the answer")):
        return ""
    stripped = False
    for prefix in _COMMENT_PREFIXES:
        if folded.startswith(prefix):
            note = note[len(prefix):].strip(" .")
            stripped = True
            break
    if not stripped:
        return ""
    piece = note.strip(" .") or choice.strip(" .")
    if not piece:
        return ""
    if piece.casefold() == choice.strip(" .").casefold() or len(piece.split()) <= 4:
        return f"I would like {piece.rstrip('.')}."
    return piece if piece.endswith((".", "!", "?")) else f"{piece}."


def _safe_question(current: str, choice: str, index: int, used: set[str]) -> str:
    asked = " ".join(str(current).split("##", 1)[0].split())
    if choice and _has_piece(asked, choice):
        asked = ""
    order = _LISTENING_ASKS[index % len(_LISTENING_ASKS):] + _LISTENING_ASKS[: index % len(_LISTENING_ASKS)]
    for candidate in (asked, *order):
        text = " ".join(str(candidate).split())
        if not text or text.casefold() in used:
            continue
        if choice and _has_piece(text, choice):
            continue
        if "##" in text or "=" in text:
            continue
        return text
    return ""


def quiz_gaps(lesson: Lesson) -> list[str]:
    """Reject a quiz that would show the answer too early or leave a choice blank."""
    if lesson.mode != "quiz":
        return []
    kind = quiz_kind(lesson.setting)
    if not kind:
        return ["setting must be quiz=vocabulary, quiz=completion, quiz=natural, quiz=grammar, quiz=situation, or quiz=listening."]
    problems: list[str] = []
    jobs: list[str] = []
    for line in lesson.lines:
        if not line.learner.strip():
            problems.append(f"Line {line.index} needs the question in the learner language.")
        letters = option_letters(kind)
        options = parse_options(line.example, letters)
        if not options:
            shown = " || ".join(f"{letter}. ..." for letter in letters)
            problems.append(f"Line {line.index} needs {len(letters)} choices: {shown}")
            continue
        letter, reason, _spoken, _extras = parse_point(line.learning_point)
        if not letter:
            problems.append(f"Line {line.index} needs the correct letter, then ||, then the reason.")
        if kind != "listening" and len(reason.split()) < 3:
            problems.append(f"Line {line.index} needs a real reason, not a label.")
        if kind == "completion" and "___" not in line.target:
            problems.append(f"Line {line.index} needs a blank written as ___.")
        if kind == "listening":
            heard = " ".join(line.target.split())
            asked = " ".join(line.learner.split("##", 1)[0].split())
            if len(heard.split()) < 2:
                problems.append(f"Line {line.index} needs the spoken sentence in the target language.")
            if "##" in line.learner or "=" in line.learner:
                problems.append(f"Line {line.index} puts a word gloss in the question.")
            correct = next((text for mark, text in options if mark == letter), "")
            if commentary_translation(reason):
                problems.append(f"Line {line.index} needs the exact translation, not an explanation.")
            elif not listening_translation(reason, heard, correct):
                problems.append(f"Line {line.index} needs the complete translation of the whole sentence.")
            if correct and _has_piece(asked, correct):
                problems.append(f"Line {line.index} shows the answer in the question.")
            choices = " ".join(text for _mark, text in options).casefold()
            bare = heard.casefold().strip(" .!?")
            if bare and bare in choices:
                problems.append(f"Line {line.index} shows the spoken sentence in the choices.")
            jobs.append(asked.casefold())
    if kind == "listening" and len(jobs) > 1 and len(set(jobs)) < len(jobs):
        problems.append("Each listening question has to ask a different thing.")
    if kind == "vocabulary":
        problems.extend(_vocabulary_gaps(lesson))
    if kind == "completion":
        problems.extend(_completion_gaps(lesson))
    if kind == "natural":
        problems.extend(_natural_gaps(lesson))
    if kind == "grammar":
        problems.extend(_grammar_gaps(lesson))
    if kind == "situation":
        problems.extend(_situation_gaps(lesson))
    return problems


def parse_vocabulary_target(target: str) -> tuple[str, str, str]:
    """word_meaning || word, or meaning_in_context || word || sentence."""
    parts = [part.strip() for part in str(target).split("||")]
    parts = [part for part in parts if part]
    if parts and parts[0] in QUESTION_TYPES:
        word = parts[1] if len(parts) > 1 else ""
        context = parts[2] if len(parts) > 2 else ""
        return parts[0], word, context
    if len(parts) >= 2:
        return "meaning_in_context", parts[0], parts[1]
    return "word_meaning", parts[0] if parts else "", ""


def _vocabulary_gaps(lesson: Lesson) -> list[str]:
    """The word, the style, and the topic pool. Meanings stay in the choices."""
    style = quiz_style_from_setting(lesson.setting)
    problems: list[str] = []
    types: list[str] = []
    words: list[str] = []
    for line in lesson.lines:
        question_type, word, context = parse_vocabulary_target(line.target)
        if question_type not in QUESTION_TYPES or not word:
            problems.append(f"Line {line.index} needs word_meaning or meaning_in_context, then the word.")
            continue
        key = word.casefold()
        if key in words:
            problems.append(f"Line {line.index} repeats {word}.")
        words.append(key)
        types.append(question_type)
        if question_type == "meaning_in_context":
            if not context:
                problems.append(f"Line {line.index} needs the sentence that shows the meaning.")
            elif key not in context.casefold():
                problems.append(f"Line {line.index} uses a sentence that does not contain {word}.")
        elif context:
            problems.append(f"Line {line.index} is word meaning, so the sentence does not go in target.")
        options = parse_options(line.example, option_letters("vocabulary"))
        texts = [text.casefold() for _letter, text in options]
        if len(texts) == 4 and len(set(texts)) < 4:
            problems.append(f"Line {line.index} repeats a choice.")
        letter, _reason, _spoken, extras = parse_point(line.learning_point)
        correct = next((text for mark, text in options if mark == letter), "")
        if correct and correct.casefold() == key:
            problems.append(f"Line {line.index} puts the word in the choices. The choices are meanings.")
        sentence, translation = _example_pair(extras)
        if question_type == "meaning_in_context" and context:
            same = " ".join(sentence.casefold().strip(" .!?").split()) == " ".join(context.casefold().strip(" .!?").split())
            if not same or len(translation.split()) < 2:
                problems.append(f"Line {line.index} needs the sentence = its natural translation.")
        elif question_type == "word_meaning" and (not sentence or len(translation.split()) < 2):
            problems.append(f"Line {line.index} needs a sentence and its natural translation.")
        if translation and correct and translation.casefold() == correct.casefold():
            problems.append(f"Line {line.index} translates the sentence with only the correct choice.")
    if style == "word_meaning" and any(kind != "word_meaning" for kind in types):
        problems.append("This quiz is word meaning only.")
    if style == "meaning_in_context" and any(kind != "meaning_in_context" for kind in types):
        problems.append("This quiz is meaning in context only.")
    if style == "mix" and len(types) >= 2 and len(set(types)) < 2:
        problems.append("Mix word meaning and meaning in context.")
    plan = vocabulary_plan(lesson.topic, lesson.level)
    if plan.kind == "exact":
        allowed = {word.casefold() for word in plan.words}
        for word in words:
            if word not in allowed:
                problems.append(f"{word} is not one of the topic words.")
        if len(lesson.lines) >= len(plan.words):
            for wanted in plan.words:
                if wanted.casefold() not in words:
                    problems.append(f"Missing the topic word {wanted}.")
    return problems


def parse_completion_target(target: str) -> tuple[str, str]:
    """pattern || sentence with one ___. A sentence with no pattern still renders."""
    parts = [part.strip() for part in str(target).split("||")]
    parts = [part for part in parts if part]
    if parts and parts[0] in COMPLETION_TYPES:
        return parts[0], " ".join(parts[1:])
    return "", " ".join(parts)


def _completion_gaps(lesson: Lesson) -> list[str]:
    """One blank, one real answer, and a sentence that belongs to the topic."""
    plan = completion_plan(lesson.topic, lesson.level)
    problems: list[str] = []
    types: list[str] = []
    covered: list[str] = []
    for line in lesson.lines:
        pattern, sentence = parse_completion_target(line.target)
        letter, _reason, spoken, extras = parse_point(line.learning_point)
        options = parse_options(line.example, option_letters("completion"))
        correct = next((text for mark, text in options if mark == letter), "")
        _sentence, translation = _example_pair(extras, allow_plain=True)
        if len(translation.split()) < 2:
            problems.append(f"Line {line.index} needs the finished sentence = its natural translation.")
        elif correct and translation.casefold() == correct.casefold():
            problems.append(f"Line {line.index} translates the sentence with only the missing word.")
        if pattern not in COMPLETION_TYPES or "___" not in sentence:
            problems.append(f"Line {line.index} needs a pattern, then ||, then one sentence with ___.")
            covered.append(f"{sentence} {spoken} {correct}".casefold())
            continue
        if sentence.count("___") != 1:
            problems.append(f"Line {line.index} needs exactly one blank.")
        if len(sentence.replace("___", "word").split()) < 4:
            problems.append(f"Line {line.index} needs enough context to rule out the other choices.")
        types.append(pattern)
        keys = [_choice_key(text) for _letter, text in options]
        if len(keys) == 4 and len(set(keys)) < 4:
            problems.append(f"Line {line.index} repeats a choice.")
        lengths = [len(text) for _letter, text in options]
        if lengths and max(lengths) > min(lengths) * 2 + 4:
            problems.append(f"Line {line.index} makes one choice obvious by its length.")
        if correct and _has_piece(sentence.replace("___", " "), correct):
            problems.append(f"Line {line.index} shows the missing word before the answer.")
        if "___" in spoken:
            problems.append(f"Line {line.index} leaves the blank in the finished sentence.")
        elif correct and not _has_piece(spoken, correct):
            problems.append(f"Line {line.index} finishes the sentence without the correct choice.")
        covered.append(f"{sentence} {spoken} {correct}".casefold())
    if plan.pattern and any(kind != plan.pattern for kind in types):
        problems.append(f"Every line is {plan.pattern}.")
    if plan.kind in {"auto", "balanced", "daily", "mistakes", "theme"} and len(types) >= 2 and len(set(types)) < min(len(types), len(COMPLETION_TYPES)):
        problems.append("Mix the sentence patterns.")
    if plan.kind == "exact":
        used: set[int] = set()
        for item in plan.items:
            hits = [index for index, blob in enumerate(covered) if item.casefold() in blob and index not in used]
            if not hits:
                problems.append(f"Missing the topic item {item}.")
            else:
                used.add(hits[0])
        if len(lesson.lines) > len(plan.items):
            problems.append("Do not add a question past the topic list.")
    return problems


def _completion_items(topic: str) -> list[str]:
    text = " ".join(str(topic).split())
    if len(text) >= 2 and text.startswith("[") and text.endswith("]"):
        return [part.strip() for part in text[1:-1].split(",") if part.strip()]
    if not re.search(r"[,;]", text):
        return []
    parts = [part.strip() for part in re.split(r"[,;]+", text) if part.strip()]
    return parts if len(parts) >= 2 else []


def _completion_pattern(folded: str) -> str:
    aliases = (
        ("vocabulary in context", "vocabulary_in_context"),
        ("in context", "vocabulary_in_context"),
        ("prepositions", "prepositions"),
        ("preposition", "prepositions"),
        ("conjugation", "conjugation"),
        ("verbs", "conjugation"),
        ("verb", "conjugation"),
        ("expressions", "expressions"),
        ("expression", "expressions"),
        ("idioms", "expressions"),
        ("idiom", "expressions"),
        ("sentence logic", "logic"),
        ("connectors", "logic"),
        ("connector", "logic"),
        ("conjunctions", "logic"),
        ("conjunction", "logic"),
        ("logic", "logic"),
    )
    for name, pattern in aliases:
        if re.search(rf"\b{re.escape(name)}\b", folded):
            return pattern
    return ""


def _grammar_skill(folded: str) -> str:
    names = (
        ("passato prossimo", "passato prossimo"),
        ("present perfect", "present perfect"),
        ("imperfetto", "imperfetto"),
        ("conditional", "conditional"),
        ("subjunctive", "subjunctive"),
        ("auxiliaries", "auxiliaries"),
        ("auxiliary", "auxiliaries"),
        ("articles", "articles"),
        ("article", "articles"),
        ("pronouns", "pronouns"),
        ("pronoun", "pronouns"),
        ("agreement", "agreement"),
        ("futuro", "future"),
        ("future", "future"),
        ("present", "present"),
        ("past", "past"),
    )
    for name, skill in names:
        if re.search(rf"\b{re.escape(name)}\b", folded):
            return skill
    return ""


def listening_translation(text: str, spoken: str, choice: str = "") -> bool:
    """The learner-language line is the whole spoken sentence, not the short answer."""
    if commentary_translation(text):
        return False
    if len(str(text).split()) < max(2, len(str(spoken).split()) - 1):
        return False
    if choice and _choice_key(text) == _choice_key(choice) and len(choice.split()) < len(spoken.split()):
        return False
    return True


def commentary_translation(text: str) -> bool:
    """A note about the sentence, rather than the sentence in the learner language."""
    note = " ".join(str(text).casefold().split())
    if len(note.split()) < 2:
        return True
    phrases = (
        "means", "the speaker", "asks for", "is asking", "refers to", "this is about",
        "correct translation", "spoken sentence", "translation of", "the answer",
    )
    return any(phrase in note for phrase in phrases)


def _short_scene(text: str) -> bool:
    """The spoken scene is one plain sentence the viewer can follow."""
    words = text.split()
    if not words or len(words) > 12:
        return False
    return re.search(r"[.!?][\"')\]]*\s+\S", text.strip()) is None


def _choice_key(text: str) -> str:
    """Choices that differ only by capitals or punctuation count as the same choice."""
    return re.sub(r"[^\w]+", " ", text.casefold(), flags=re.UNICODE).strip()


def _has_piece(text: str, piece: str) -> bool:
    """The choice is its own word, not a fragment hidden inside a longer word."""
    if not piece.strip():
        return False
    return re.search(rf"(?<!\w){re.escape(piece.strip())}(?!\w)", text, flags=re.IGNORECASE) is not None


def _example_pair(extensions: list[str], allow_plain: bool = False) -> tuple[str, str]:
    plain = ""
    for item in extensions:
        if "=" in item:
            left, right = item.split("=", 1)
            left, right = left.strip(), right.strip()
            if left and right:
                return left, right
        elif allow_plain and not plain and len(item.split()) >= 2:
            plain = item.strip()
    if plain:
        return plain, plain
    return "", ""


def _named_level(topic: str) -> str:
    found = re.search(r"\b(A1|A2|B1|B2)\b", topic, flags=re.IGNORECASE)
    return found.group(1).upper() if found else ""


def _piece(target: str, kind: str) -> tuple[str, str]:
    cleaned = " ".join(str(target).split())
    if kind == "vocabulary" and "||" in cleaned:
        word, context = cleaned.split("||", 1)
        return word.strip(), context.strip()
    return cleaned, ""


def _blank_spoken(piece: str, correct: str) -> str:
    """The unfinished sentence, with a pause where the answer would be."""
    text = str(piece).replace("___", "...")
    if correct.strip():
        text = re.sub(rf"(?<!\w){re.escape(correct.strip())}(?!\w)", "...", text, flags=re.IGNORECASE)
    return " ".join(text.split())


def parse_situation_target(target: str) -> tuple[str, str]:
    """pattern || the line to say."""
    parts = [part.strip() for part in str(target).split("||")]
    parts = [part for part in parts if part]
    if parts and parts[0] in SITUATION_TYPES:
        return parts[0], " ".join(parts[1:])
    return "", " ".join(parts)


def _situation_gaps(lesson: Lesson) -> list[str]:
    """One real situation and one best line to say."""
    plan = situation_plan(lesson.topic, lesson.level)
    problems: list[str] = []
    types: list[str] = []
    covered: list[str] = []
    answers: list[str] = []
    scenes: list[str] = []
    choice_sets: list[tuple[str, ...]] = []
    for line in lesson.lines:
        pattern, sentence = parse_situation_target(line.target)
        letter, _reason, spoken, extras = parse_point(line.learning_point)
        options = parse_options(line.example, option_letters("situation"))
        correct = next((text for mark, text in options if mark == letter), "")
        done = spoken or sentence
        _left, translation, _usage, _extra_line, _extra_translation = _natural_notes(extras)
        scene, asked = _situation(line.learner)
        scene_key = _choice_key(scene)
        if not _short_scene(scene):
            problems.append(f"Line {line.index} needs a short scene. The voice says only that line.")
        elif scene_key in scenes:
            problems.append(f"Line {line.index} repeats a scene.")
        else:
            scenes.append(scene_key)
        answer_key = _choice_key(correct or done)
        if answer_key and any(answer_key == earlier or _has_piece(answer_key, earlier) or _has_piece(earlier, answer_key) for earlier in answers):
            problems.append(f"Line {line.index} repeats an earlier answer.")
        elif answer_key:
            answers.append(answer_key)
        taught_line = done or sentence
        if len(translation.split()) < max(2, len(taught_line.split()) - 1) or any(
            phrase in translation.casefold() for phrase in ("means", "the speaker", "people use", "this is how")
        ):
            problems.append(f"Line {line.index} needs the complete translation of the whole line.")
        if pattern not in SITUATION_TYPES or not done.strip():
            problems.append(f"Line {line.index} needs a speaking pattern, then ||, then the line to say.")
            covered.append(f"{scene} {asked} {done} {correct}".casefold())
            continue
        types.append(pattern)
        keys = [_choice_key(text) for _mark, text in options]
        if len(keys) == 4 and len(set(keys)) < 4:
            problems.append(f"Line {line.index} repeats a choice.")
        bundle = tuple(sorted(keys))
        if len(bundle) == 4 and bundle in choice_sets:
            problems.append(f"Line {line.index} repeats the choices.")
        elif len(bundle) == 4:
            choice_sets.append(bundle)
        if correct and _has_piece(f"{scene} {asked}", correct):
            problems.append(f"Line {line.index} shows the answer in the question.")
        if correct and not (_same_saying(correct, done) or _has_piece(done, correct)):
            problems.append(f"Line {line.index} does not use the correct line.")
        covered.append(f"{scene} {asked} {done} {correct} {sentence}".casefold())
    if plan.pattern and any(kind != plan.pattern for kind in types):
        problems.append(f"Every line is {plan.pattern}.")
    if plan.submode in {"speaking", "auto"} and len(types) >= 2 and len(set(types)) < 2:
        problems.append("Mix the situation patterns.")
    if plan.kind == "exact":
        used: set[int] = set()
        for item in plan.items:
            hits = [index for index, blob in enumerate(covered) if item.casefold() in blob and index not in used]
            if not hits:
                problems.append(f"Missing the topic item {item}.")
            else:
                used.add(hits[0])
        if len(lesson.lines) > len(plan.items):
            problems.append("Do not add a question past the topic list.")
    return problems


def _situation_pattern(folded: str) -> str:
    phrases = (
        ("what would you say", "what_to_say"),
        ("what to say", "what_to_say"),
        ("appropriate response", "appropriate_response"),
        ("complete the conversation", "complete_conversation"),
        ("polite vs informal", "register"),
        ("formal vs informal", "register"),
        ("communication problem", "communication_problem"),
        ("formal", "register"),
        ("informal", "register"),
    )
    for name, pattern in phrases:
        if re.search(rf"\b{re.escape(name)}\b", folded):
            return pattern
    return ""


def _situation_focus_name(folded: str) -> str:
    names = (
        ("restaurant", "restaurant"),
        ("cafe", "cafe"),
        ("café", "cafe"),
        ("coffee", "cafe"),
        ("supermarket", "supermarket"),
        ("shopping", "shopping"),
        ("directions", "directions"),
        ("public transport", "transport"),
        ("transport", "transport"),
        ("train", "transport"),
        ("bus", "transport"),
        ("meeting", "meeting"),
        ("introduction", "meeting"),
        ("introductions", "meeting"),
        ("workplace", "workplace"),
        ("work", "workplace"),
        ("appointment", "appointment"),
        ("appointments", "appointment"),
        ("problem", "problems"),
        ("problems", "problems"),
        ("daily life", "daily"),
        ("everyday", "daily"),
    )
    for name, focus in names:
        if re.search(rf"\b{re.escape(name)}\b", folded):
            return focus
    return ""


def parse_grammar_target(target: str) -> tuple[str, str]:
    """pattern || the sentence under test. A bare sentence still renders."""
    parts = [part.strip() for part in str(target).split("||")]
    parts = [part for part in parts if part]
    if parts and parts[0] in GRAMMAR_TYPES:
        return parts[0], " ".join(parts[1:])
    return "", " ".join(parts)


def _grammar_gaps(lesson: Lesson) -> list[str]:
    """One rule, one finished sentence, and no second line that asks the same thing."""
    plan = grammar_plan(lesson.topic, lesson.level)
    problems: list[str] = []
    types: list[str] = []
    finished: list[str] = []
    covered: list[str] = []
    for line in lesson.lines:
        pattern, sentence = parse_grammar_target(line.target)
        letter, _reason, spoken, extras = parse_point(line.learning_point)
        options = parse_options(line.example, option_letters("grammar"))
        correct = next((text for mark, text in options if mark == letter), "")
        done = spoken or sentence
        _left, translation, _usage, _extra_line, _extra_translation = _natural_notes(extras)
        if len(translation.split()) < 2:
            problems.append(f"Line {line.index} needs the finished sentence = its translation.")
        if pattern not in GRAMMAR_TYPES or not done.strip():
            problems.append(f"Line {line.index} needs a pattern, then ||, then the sentence under test.")
            covered.append(f"{line.learner} {done} {correct}".casefold())
            continue
        types.append(pattern)
        if pattern == "choose_correct_form" and sentence.count("___") != 1:
            problems.append(f"Line {line.index} needs exactly one blank.")
        keys = [_choice_key(text) for _mark, text in options]
        if len(keys) == 4 and len(set(keys)) < 4:
            problems.append(f"Line {line.index} repeats a choice.")
        lengths = [len(text) for _mark, text in options]
        if lengths and max(lengths) > min(lengths) * 2 + 8:
            problems.append(f"Line {line.index} makes one choice obvious by its length.")
        if "___" in done:
            problems.append(f"Line {line.index} leaves the blank in the finished sentence.")
        elif correct and not (_same_saying(correct, done) or _has_piece(done, correct)):
            problems.append(f"Line {line.index} finishes the sentence without the correct choice.")
        if pattern == "choose_correct_form" and correct and _has_piece(sentence.replace("___", " "), correct):
            problems.append(f"Line {line.index} shows the missing form before the answer.")
        norm = re.sub(r"[^\w]+", " ", done.casefold()).strip()
        if norm and norm in finished:
            problems.append(f"Line {line.index} repeats a question.")
        elif norm:
            finished.append(norm)
        situation, asked = _situation(line.learner)
        if correct and _has_piece(f"{situation} {asked}", correct):
            problems.append(f"Line {line.index} shows the answer in the question.")
        covered.append(f"{situation} {asked} {done} {correct}".casefold())
    if plan.pattern and any(kind != plan.pattern for kind in types):
        problems.append(f"Every line is {plan.pattern}.")
    if plan.kind in {"auto", "balanced", "mistakes"} and len(types) >= 2 and len(set(types)) < min(len(types), len(GRAMMAR_TYPES)):
        problems.append("Mix the grammar patterns.")
    if plan.kind == "exact":
        used: set[int] = set()
        for item in plan.items:
            hits = [index for index, blob in enumerate(covered) if item.casefold() in blob and index not in used]
            if not hits:
                problems.append(f"Missing the topic item {item}.")
            else:
                used.add(hits[0])
        if len(lesson.lines) > len(plan.items):
            problems.append("Do not add a question past the topic list.")
    return problems


def _grammar_pattern(folded: str) -> str:
    phrases = (
        ("choose the correct form", "choose_correct_form"),
        ("correct form", "choose_correct_form"),
        ("apply a grammar rule", "apply_rule"),
        ("apply a rule", "apply_rule"),
        ("apply the rule", "apply_rule"),
        ("transform a sentence", "transform_sentence"),
        ("transform the sentence", "transform_sentence"),
        ("grammar in context", "grammar_in_context"),
        ("in context", "grammar_in_context"),
    )
    for name, pattern in phrases:
        if re.search(rf"\b{re.escape(name)}\b", folded):
            return pattern
    return {"transform": "transform_sentence"}.get(folded, "")


def _grammar_focus_name(folded: str) -> str:
    names = (
        ("passato prossimo", "passato prossimo"),
        ("present perfect", "present perfect"),
        ("essere vs avere", "auxiliaries"),
        ("essere or avere", "auxiliaries"),
        ("essere versus avere", "auxiliaries"),
        ("reflexive verbs", "reflexive"),
        ("reflexive verb", "reflexive"),
        ("modal verbs", "modals"),
        ("present tense", "present"),
        ("imperfetto", "imperfect"),
        ("imperfect", "imperfect"),
        ("articles", "articles"),
        ("article", "articles"),
        ("prepositions", "prepositions"),
        ("preposition", "prepositions"),
        ("pronouns", "pronouns"),
        ("pronoun", "pronouns"),
        ("agreement", "agreement"),
        ("auxiliaries", "auxiliaries"),
        ("auxiliary", "auxiliaries"),
        ("imperative", "imperative"),
        ("comparatives", "comparatives"),
        ("comparative", "comparatives"),
        ("superlatives", "superlatives"),
        ("superlative", "superlatives"),
        ("conditional", "conditional"),
        ("subjunctive", "subjunctive"),
        ("reflexive", "reflexive"),
        ("futuro", "future"),
        ("future", "future"),
        ("present", "present"),
        ("past", "past"),
    )
    for name, focus in names:
        if re.search(rf"\b{re.escape(name)}\b", folded):
            return focus
    return ""


def parse_natural_target(target: str) -> tuple[str, str]:
    """pattern || the natural sentence. A bare sentence still renders."""
    parts = [part.strip() for part in str(target).split("||")]
    parts = [part for part in parts if part]
    if parts and parts[0] in NATURAL_TYPES:
        return parts[0], " ".join(parts[1:])
    return "", " ".join(parts)


def _natural_gaps(lesson: Lesson) -> list[str]:
    """One natural line, one real choice, and a note a learner can use again."""
    plan = natural_plan(lesson.topic, lesson.level)
    problems: list[str] = []
    types: list[str] = []
    covered: list[str] = []
    for line in lesson.lines:
        pattern, sentence = parse_natural_target(line.target)
        letter, _reason, spoken, extras = parse_point(line.learning_point)
        options = parse_options(line.example, option_letters("natural"))
        correct = next((text for mark, text in options if mark == letter), "")
        natural = spoken or sentence
        _left, translation, usage, extra_line, extra_translation = _natural_notes(extras)
        if len(translation.split()) < 2:
            problems.append(f"Line {line.index} needs the natural sentence = its translation.")
        if len(usage.split()) < 3:
            problems.append(f"Line {line.index} needs a short usage note.")
        if not extra_line or len(extra_translation.split()) < 2:
            problems.append(f"Line {line.index} needs one more native sentence = its translation.")
        if pattern not in NATURAL_TYPES or not natural.strip():
            problems.append(f"Line {line.index} needs a pattern, then ||, then the natural sentence.")
            covered.append(f"{line.learner} {natural} {correct}".casefold())
            continue
        types.append(pattern)
        texts = [text.casefold() for _mark, text in options]
        if len(texts) == 4 and len(set(texts)) < 4:
            problems.append(f"Line {line.index} repeats a choice.")
        lengths = [len(text) for _mark, text in options]
        if lengths and not _all_of_these(correct) and max(lengths) > min(lengths) * 2 + 8:
            problems.append(f"Line {line.index} makes one choice obvious by its length.")
        if pattern == "identify_unnatural":
            if correct and _same_saying(correct, natural):
                problems.append(f"Line {line.index} marks the natural sentence as the awkward one.")
        elif correct and not _all_of_these(correct) and not _same_saying(correct, natural):
            problems.append(f"Line {line.index} the correct choice is not the natural sentence.")
        situation, asked = _situation(line.learner)
        shown = f"{situation} {asked}"
        if correct and not _all_of_these(correct) and _has_piece(shown, correct):
            problems.append(f"Line {line.index} shows the answer in the question.")
        covered.append(f"{shown} {natural} {correct}".casefold())
    if plan.pattern and any(kind != plan.pattern for kind in types):
        problems.append(f"Every line is {plan.pattern}.")
    if plan.kind in {"auto", "balanced", "daily", "mistakes", "register", "theme"} and len(types) >= 2 and len(set(types)) < min(len(types), len(NATURAL_TYPES)):
        problems.append("Mix the natural-speech patterns.")
    if plan.kind == "exact":
        used: set[int] = set()
        for item in plan.items:
            hits = [index for index, blob in enumerate(covered) if item.casefold() in blob and index not in used]
            if not hits:
                problems.append(f"Missing the topic item {item}.")
            else:
                used.add(hits[0])
        if len(lesson.lines) > len(plan.items):
            problems.append("Do not add a question past the topic list.")
    return problems


def _natural_items(topic: str) -> list[str]:
    text = " ".join(str(topic).split())
    if len(text) >= 2 and text.startswith("[") and text.endswith("]"):
        return [part.strip() for part in text[1:-1].split(",") if part.strip()]
    if not re.search(r"[,;]", text):
        return []
    parts = [part.strip() for part in re.split(r"[,;]+", text) if part.strip()]
    return parts if len(parts) >= 2 else []


def _natural_pattern(folded: str) -> str:
    phrases = (
        ("choose the natural sentence", "choose_natural_sentence"),
        ("natural sentence", "choose_natural_sentence"),
        ("identify unnatural", "identify_unnatural"),
        ("unnatural italian", "identify_unnatural"),
        ("natural reply", "natural_reply"),
        ("english to natural", "english_to_natural"),
        ("english expressions", "english_to_natural"),
        ("english expression", "english_to_natural"),
        ("improve the sentence", "improve_sentence"),
    )
    for name, pattern in phrases:
        if re.search(rf"\b{re.escape(name)}\b", folded):
            return pattern
    exact = {
        "unnatural": "identify_unnatural",
        "reply": "natural_reply",
        "replies": "natural_reply",
        "improve": "improve_sentence",
        "english": "english_to_natural",
    }
    return exact.get(folded, "")


def _situation(learner: str) -> tuple[str, str]:
    parts = [part.strip() for part in str(learner).split("||")]
    parts = [part for part in parts if part]
    if len(parts) >= 2:
        return parts[0], " ".join(parts[1:])
    return "", " ".join(parts)


def _natural_notes(extensions: list[str]) -> tuple[str, str, str, str, str]:
    pairs: list[tuple[str, str]] = []
    notes: list[str] = []
    for item in extensions:
        if "=" in item:
            left, right = item.split("=", 1)
            left, right = left.strip(), right.strip()
            if left and right:
                pairs.append((left, right))
        elif len(item.split()) >= 2:
            notes.append(item.strip())
    translation = pairs[0] if pairs else ("", "")
    extra = pairs[1] if len(pairs) > 1 else ("", "")
    if not translation[1] and notes:
        translation = ("", notes.pop(0))
    usage = next((item for item in notes if len(item.split()) >= 3), "")
    return translation[0], translation[1], usage, extra[0], extra[1]


def _spoken_line(text: str) -> str:
    """The answer sentence. A translation or a rule after = is not spoken."""
    head = str(text).split("=", 1)[0]
    return " ".join(head.split())


def _answer_gloss(english: str, note: str, reason: str) -> str:
    """The learner-language line under the answer, not the explanation."""
    if _is_gloss(english, reason):
        return " ".join(english.split())
    if _is_gloss(note, reason):
        return " ".join(note.split())
    return ""


def _is_gloss(text: str, reason: str) -> bool:
    folded = " ".join(str(text).casefold().split())
    if not folded:
        return False
    if folded.startswith(("again", "use ", "do not ", "don't ", "keep ", "putting ")):
        return False
    reason_fold = " ".join(str(reason).casefold().split()).strip(" .'")
    if reason_fold and reason_fold in folded:
        return False
    return True


def _same_saying(left: str, right: str) -> bool:
    def norm(text: str) -> str:
        return re.sub(r"[^\w]+", " ", text.casefold(), flags=re.UNICODE).strip()
    return bool(norm(left) and norm(left) == norm(right))


def _all_of_these(text: str) -> bool:
    folded = " ".join(str(text).casefold().split())
    return any(phrase in folded for phrase in ("all of", "all three", "tutte", "todos", "toutes", "alle "))


def _fallback_spoken(kind: str, piece: str, correct: str) -> str:
    if kind == "natural":
        return piece
    if kind in {"completion", "grammar"} and "___" in piece and correct:
        return piece.replace("___", correct, 1)
    if kind == "vocabulary":
        return piece
    if kind == "listening":
        return piece
    return correct or piece
