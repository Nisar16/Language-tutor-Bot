"""Turn a one-sided comparison into two parallel columns.

The topic stays ordinary language. The model often answers with one side
per line. These rows are built from that topic so the check can pass.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from language_tutor.schema import Character, Lesson, Line, VocabItem

_WORD = re.compile(r"[a-zàèéìòù]+", re.IGNORECASE)

_FAMILIES = {
    "andare": {"andare", "vado", "vai", "va", "andiamo", "andate", "vanno", "andato", "andata", "andati"},
    "venire": {"venire", "vengo", "vieni", "viene", "veniamo", "venite", "vengono", "venuto", "venuta", "venuti"},
}

_PRESENT = {
    "andare": ("vado", "vai", "va", "andiamo", "andate", "vanno"),
    "venire": ("vengo", "vieni", "viene", "veniamo", "venite", "vengono"),
    "essere": ("sono", "sei", "è", "siamo", "siete", "sono"),
    "avere": ("ho", "hai", "ha", "abbiamo", "avete", "hanno"),
    "fare": ("faccio", "fai", "fa", "facciamo", "fate", "fanno"),
    "dire": ("dico", "dici", "dice", "diciamo", "dite", "dicono"),
    "uscire": ("esco", "esci", "esce", "usciamo", "uscite", "escono"),
    "bere": ("bevo", "bevi", "beve", "beviamo", "bevete", "bevono"),
    "stare": ("sto", "stai", "sta", "stiamo", "state", "stanno"),
    "partire": ("parto", "parti", "parte", "partiamo", "partite", "partono"),
    "sapere": ("so", "sai", "sa", "sappiamo", "sapete", "sanno"),
}

_PARTICIPLE = {
    "andare": "andato",
    "venire": "venuto",
    "essere": "stato",
    "fare": "fatto",
    "dire": "detto",
    "vedere": "visto",
    "bere": "bevuto",
    "avere": "avuto",
    "aprire": "aperto",
    "uscire": "uscito",
}

_ESSERE = {
    "andare",
    "venire",
    "arrivare",
    "partire",
    "uscire",
    "entrare",
    "cadere",
    "tornare",
    "restare",
    "essere",
    "stare",
    "rimanere",
}

_BASE = {
    "lavorare": "work",
    "andare": "go",
    "venire": "come",
    "mangiare": "eat",
    "parlare": "speak",
    "credere": "believe",
    "sapere": "know",
    "conoscere": "know",
    "pensare": "think",
    "dormire": "sleep",
    "vedere": "see",
    "fare": "do",
    "essere": "be",
    "avere": "have",
    "dire": "say",
    "bere": "drink",
    "aprire": "open",
    "partire": "leave",
    "arrivare": "arrive",
    "finire": "finish",
    "pulire": "clean",
    "vendere": "sell",
    "comprare": "buy",
    "studiare": "study",
    "entrare": "enter",
    "uscire": "exit",
    "cadere": "fall",
    "tornare": "return",
    "restare": "stay",
    "rimanere": "remain",
    "stare": "stay",
}

_PAST_EN = {
    "work": "worked",
    "go": "went",
    "come": "came",
    "eat": "ate",
    "speak": "spoke",
    "believe": "believed",
    "think": "thought",
    "sleep": "slept",
    "see": "saw",
    "do": "did",
    "be": "was",
    "have": "had",
    "say": "said",
    "drink": "drank",
    "open": "opened",
    "leave": "left",
    "arrive": "arrived",
    "finish": "finished",
    "clean": "cleaned",
    "sell": "sold",
    "buy": "bought",
    "study": "studied",
    "enter": "entered",
    "exit": "exited",
    "fall": "fell",
    "return": "returned",
    "stay": "stayed",
    "remain": "remained",
}

_BARE_IRE = {"dorm", "part", "sent", "apr", "segu", "offr", "usc"}

_PEOPLE = (
    ("io", "I", False),
    ("tu", "you", False),
    ("lui/lei", "he/she", True),
    ("noi", "we", False),
    ("voi", "you all", False),
    ("loro", "they", False),
)

def prepare_compare(lesson: Lesson, topic: str, kind: str = "") -> Lesson:
    """Keep a paired lesson, or build parallel rows when each line has one side."""
    if lesson.mode != "compare":
        return lesson
    lesson = _build_compare(lesson, topic, kind)
    if kind in {"pp", "pf", "situation"}:
        return _mark_compare(lesson, kind)
    return lesson


def _mark_compare(lesson: Lesson, kind: str) -> Lesson:
    """The picture reads this. pp writes Past vs present. pf writes Present to future."""
    setting = lesson.setting.strip()
    token = f"compare={kind}"
    if token in setting:
        return lesson
    return replace(lesson, setting=f"{setting} {token}".strip())


def _first_infinitive(text: str) -> str | None:
    for word in _WORD.findall(text.casefold()):
        if len(word) > 3 and word.endswith(("are", "ere", "ire")):
            return word
    return None


def _build_compare(lesson: Lesson, topic: str, kind: str = "") -> Lesson:
    """The rows for one comparison. pp and pf build a tense chart from the verb."""
    if kind == "situation":
        lesson = _situation_headings(lesson, topic)
        return _stamp_plan(lesson, topic, keep_unlabeled=True, force="situation")
    lesson = _ensure_headings(lesson, topic)
    verb = _chart_verb(topic, lesson)
    if not verb and kind in {"pp", "pf"}:
        verb = _first_infinitive(f"{topic} {lesson.topic}")
    if verb and kind == "pf":
        focus, vocabulary, rows = _past_future_rows(verb, lesson)
        speaker, characters = _speaking_teacher(lesson)
        lesson = replace(
            lesson,
            grammar_focus=focus,
            vocabulary=vocabulary,
            characters=characters,
            lines=[
                Line(index, speaker, target, learner, "", 2.4, "target")
                for index, (target, learner) in enumerate(rows, start=1)
            ],
        )
        return _stamp_plan(lesson, topic, keep_unlabeled=False, force="sentence")
    if verb:
        focus, vocabulary, rows = _tense_rows(verb, lesson)
        speaker, characters = _speaking_teacher(lesson)
        lesson = replace(
            lesson,
            grammar_focus=focus,
            vocabulary=vocabulary,
            characters=characters,
            lines=[
                Line(index, speaker, target, learner, "", 2.4, "target")
                for index, (target, learner) in enumerate(rows, start=1)
            ],
        )
        return _stamp_plan(lesson, topic, keep_unlabeled=False)
    if not _needs_pairs(lesson):
        lesson = _apply_topic_order(lesson, topic)
        return _stamp_plan(lesson, topic, keep_unlabeled=True)
    built = _known_rows(lesson, topic)
    if built is None:
        built = _zip_rows(lesson, topic)
    if built is None:
        return _stamp_plan(lesson, topic, keep_unlabeled=True)
    focus, vocabulary, rows = built
    speaker, characters = _speaking_teacher(lesson)
    lesson = replace(
        lesson,
        grammar_focus=focus,
        vocabulary=vocabulary,
        characters=characters,
        lines=[
            Line(index, speaker, target, learner, "", 2.4, "target")
            for index, (target, learner) in enumerate(rows, start=1)
        ],
    )
    return _stamp_plan(lesson, topic, keep_unlabeled=False)


def _speaking_teacher(lesson: Lesson) -> tuple[str, list[Character]]:
    """The rebuilt rows use the teacher who is already in the lesson."""
    for character in lesson.characters:
        if character.role == "teacher":
            return character.id, list(lesson.characters)
    people = list(lesson.characters)
    people.append(Character("teacher", "Luca", "teacher", "A calm tutor.", "teacher_warm"))
    return "teacher", people


def _chart_verb(topic: str, lesson: Lesson) -> str | None:
    """Present versus the past word of the same verb. Other comparisons stay on their own path."""
    pair = _topic_pair(topic) or _topic_pair(lesson.topic)
    if pair is not None:
        names = {_normalize_side(pair[0]), _normalize_side(pair[1])}
        if names == {"andare", "venire"} or names == {"sapere", "conoscere"}:
            return None
    return _tense_verb(topic, lesson)


def _needs_pairs(lesson: Lesson) -> bool:
    return any("||" not in line.target or "||" not in line.learner for line in lesson.lines)


def _situation_headings(lesson: Lesson, topic: str) -> Lesson:
    """Two topic words become the two headings. A heading that still says both words is split."""
    pair = _topic_pair(topic) or _topic_pair(lesson.topic)
    parts = [part.strip() for part in lesson.grammar_focus.split("||")]
    if (
        pair is not None
        and len(parts) >= 2
        and parts[0]
        and parts[1]
        and parts[0].casefold() != parts[1].casefold()
        and " vs " not in parts[0].casefold()
        and " vs " not in parts[1].casefold()
    ):
        return lesson
    if pair is None:
        return _ensure_headings(lesson, topic)
    left_gloss = parts[2] if len(parts) > 2 and parts[2] and " vs " not in parts[2].casefold() else _model_gloss(lesson, pair[0])
    right_gloss = parts[3] if len(parts) > 3 and parts[3] and " vs " not in parts[3].casefold() else _model_gloss(lesson, pair[1])
    return replace(
        lesson,
        grammar_focus=f"{_title(pair[0])} || {_title(pair[1])} || {left_gloss} || {right_gloss}",
    )


def _ensure_headings(lesson: Lesson, topic: str) -> Lesson:
    """The two words in 'left vs right' are the headings when the model wrote a sentence instead."""
    parts = [part.strip() for part in lesson.grammar_focus.split("||")]
    if len(parts) >= 2 and parts[0] and parts[1]:
        return lesson
    pair = _topic_pair(topic) or _topic_pair(lesson.topic) or _topic_pair(lesson.grammar_focus)
    if pair is None:
        return lesson
    left_gloss = _model_gloss(lesson, pair[0])
    right_gloss = _model_gloss(lesson, pair[1])
    return replace(
        lesson,
        grammar_focus=f"{_title(pair[0])} || {_title(pair[1])} || {left_gloss} || {right_gloss}",
    )


def _known_rows(lesson: Lesson, topic: str) -> tuple | None:
    """Present and past can be built from the verb. Every other pair stays with the model."""
    verb = _tense_verb(topic, lesson)
    if verb:
        return _tense_rows(verb, lesson)
    return None


def _normalize_side(word: str) -> str:
    key = word.casefold().strip(" .!?")
    return _ALIASES.get(key, key)


def apply_presentation(lesson: Lesson, data: dict) -> Lesson | None:
    """The second model call chooses the words, the short gloss, and the pair on screen."""
    parts = [part.strip() for part in str(data.get("grammar_focus", "")).split("||")]
    if len(parts) < 4 or not all(parts[:4]):
        return None
    parts[2] = _clip_words(parts[2], 6)
    parts[3] = _clip_words(parts[3], 6)
    chosen: list[tuple[str, str, str]] = []
    for item in data.get("lines") or []:
        if not isinstance(item, dict):
            continue
        target = " ".join(str(item.get("target", "")).split())
        learner = " ".join(str(item.get("learner", "")).split())
        if "||" not in target or "||" not in learner:
            continue
        left, right = [side.strip() for side in target.split("||", 1)]
        if not left or not right:
            continue
        left, right = _clip_words(left, 8), _clip_words(right, 8)
        learner_sides = [side.strip() for side in learner.split("||", 1)]
        if len(learner_sides) < 2 or not learner_sides[0] or not learner_sides[1]:
            continue
        target = f"{left} || {right}"
        learner = f"{_clip_words(learner_sides[0], 12)} || {_clip_words(learner_sides[1], 12)}"
        chosen.append((target, learner, _moment_use(item)))
    if not chosen:
        return None
    seen = {pair[:2] for pair in chosen}
    for line in lesson.lines:
        pair = (" ".join(line.target.split()), " ".join(line.learner.split()))
        if "||" in pair[0] and "||" in pair[1] and pair not in seen:
            chosen.append((pair[0], pair[1], line.learning_point))
            seen.add(pair)
    line_items = [item for item in (data.get("lines") or []) if isinstance(item, dict)]
    situation = bool(
        str(data.get("use_left", "")).strip()
        or str(data.get("use_right", "")).strip()
        or any(str(item.get("use_left", "")).strip() or str(item.get("use_right", "")).strip() for item in line_items)
    )
    if len(chosen) < (2 if situation else 4):
        return None
    if situation:
        chosen = chosen[:2]
    speaker, characters = _speaking_teacher(lesson)
    incoming = {
        "use_left": " ".join(str(data.get("use_left", "")).split()),
        "use_right": " ".join(str(data.get("use_right", "")).split()),
    }
    recap = []
    for item in lesson.recap:
        low = item.lower()
        if low.startswith(("left_key:", "right_key:")):
            continue
        if low.startswith("use_left:") and incoming["use_left"]:
            continue
        if low.startswith("use_right:") and incoming["use_right"]:
            continue
        recap.append(item)
    for label in ("left_key", "right_key"):
        text = " ".join(str(data.get(label, "")).split())
        if text and len(text.split()) <= 8:
            recap.append(f"{label}: {text}")
    for label, text in incoming.items():
        short = _one_use(text)
        if short:
            recap.append(f"{label}: {short}")
    return replace(
        lesson,
        grammar_focus=" || ".join(parts[:4]),
        characters=characters,
        recap=recap,
        lines=[
            Line(index, speaker, target, learner, point, 2.4, "target")
            for index, (target, learner, point) in enumerate(chosen[:8], start=1)
        ],
    )


# Small closed-class words. They hold a sentence shape and are not the situation.
_FUNCTION = {
    "a", "an", "the", "i", "you", "he", "she", "we", "they", "me", "him", "her", "us", "them",
    "my", "your", "his", "our", "their", "to", "of", "in", "on", "at", "for", "with", "and", "or",
    "but", "is", "am", "are", "was", "be", "do", "does", "not", "it", "this", "that", "about",
    "il", "lo", "la", "gli", "le", "un", "uno", "una", "di", "da", "con", "su", "per", "tra", "fra",
    "e", "o", "ma", "io", "tu", "lui", "lei", "noi", "voi", "loro", "mi", "ti", "ci", "vi", "si",
    "mio", "mia", "miei", "mie", "tuo", "tua", "suo", "sua", "non", "che", "del", "della", "dei",
    "delle", "al", "alla", "nel", "nella",
    "el", "los", "las", "de", "y", "en", "por", "para", "yo", "él", "ella", "su", "no",
    "les", "une", "des", "du", "et", "ou", "dans", "avec", "je", "nous", "vous", "mon", "ma",
    "ton", "ta", "son", "sa", "ne", "pas",
    "der", "die", "das", "ein", "eine", "und", "oder", "im", "auf", "mit", "zu", "ich", "du",
    "er", "sie", "wir", "ihr", "mein", "dein", "nicht", "den", "dem",
}


def same_example_context(left: str, right: str) -> bool:
    """True when the two examples are one moment told twice."""
    one, two = _example_words(left), _example_words(right)
    if len(one) < 3 or len(two) < 3:
        return False
    if abs(len(one) - len(two)) <= 3 and _lcs_len(one, two) / min(len(one), len(two)) >= 0.62:
        return True
    content_one = {word for word in one if word not in _FUNCTION}
    content_two = {word for word in two if word not in _FUNCTION}
    if content_one and content_two:
        shared = content_one & content_two
        if len(shared) / min(len(content_one), len(content_two)) >= 0.5:
            return True
    return False


def examples_share_context(lesson: Lesson) -> bool:
    """A situation pair shares a context when either language retells the same moment."""
    for line in lesson.lines:
        target = [side.strip() for side in str(line.target).split("||", 1)]
        learner = [side.strip() for side in str(line.learner).split("||", 1)]
        if len(target) == 2 and same_example_context(target[0], target[1]):
            return True
        if len(learner) == 2 and same_example_context(learner[0], learner[1]):
            return True
    return False


def _example_words(text: str) -> list[str]:
    return [word.casefold() for word in re.findall(r"[^\W\d_]+", str(text), flags=re.UNICODE)]


def _lcs_len(one: list[str], two: list[str]) -> int:
    previous = [0] * (len(two) + 1)
    for word in one:
        current = [0]
        for index, other in enumerate(two, start=1):
            if word == other:
                current.append(previous[index - 1] + 1)
            else:
                current.append(max(current[-1], previous[index]))
        previous = current
    return previous[-1]


def _basic_rows(lesson: Lesson, topic: str) -> tuple | None:
    """Any two named things still become four paired rows."""
    pair = _topic_pair(topic) or _topic_pair(lesson.topic)
    if pair is None:
        return None
    left, right = _title(_normalize_side(pair[0])), _title(_normalize_side(pair[1]))
    left_en = _model_gloss(lesson, pair[0]) or _model_gloss(lesson, left) or left
    right_en = _model_gloss(lesson, pair[1]) or _model_gloss(lesson, right) or right
    if _is_infinitive(left) and _is_infinitive(right):
        return _two_verb_rows(left.casefold(), right.casefold(), left_en, right_en)
    rows = [
        (f"{left}. || {right}.", f"{left_en}. || {right_en}."),
        (f"Dico {left.lower()}. || Dico {right.lower()}.", f"I say {left_en}. || I say {right_en}."),
        (f"Senti {left.lower()}? || Senti {right.lower()}?", f"Do you hear {left_en}? || Do you hear {right_en}?"),
        (f"Non dico {right.lower()}. || Dico {left.lower()}.", f"I do not say {right_en}. || I say {left_en}."),
    ]
    focus = f"{left} || {right} || {left_en} || {right_en}"
    vocabulary = _vocabulary(lesson, left, right, left_en, right_en)
    return focus, vocabulary, rows


def _is_infinitive(word: str) -> bool:
    key = word.casefold()
    return len(key) > 3 and key.endswith(("are", "ere", "ire"))


def _two_verb_rows(left: str, right: str, left_en: str, right_en: str) -> tuple:
    people = (("Io", 0, "I", False), ("Tu", 1, "you", False), ("Lei", 2, "she", True), ("Noi", 3, "we", False))
    left_forms = _present_forms(left)
    right_forms = _present_forms(right)
    rows = []
    for label, index, who, third in people:
        en_left = _english_present(_english_base_word(left, left_en), who, third)
        en_right = _english_present(_english_base_word(right, right_en), who, third)
        rows.append((f"{label} {left_forms[index]}. || {label} {right_forms[index]}.", f"{en_left}. || {en_right}."))
    focus = f"{_title(left)} || {_title(right)} || {left_en} || {right_en}"
    vocabulary = [
        VocabItem(left, left_en),
        VocabItem(right, right_en),
        VocabItem("io", "I"),
    ]
    return focus, vocabulary, rows


def _english_base_word(verb: str, gloss: str) -> str:
    if verb in _BASE:
        return _BASE[verb]
    if gloss.casefold().startswith("to ") and len(gloss.split()) > 1:
        return gloss.split()[1].casefold()
    return verb


def _tense_verb(topic: str, lesson: Lesson) -> str | None:
    low = f"{topic} {lesson.topic}".casefold()
    if "present" in low and "past" in low:
        for word in _WORD.findall(low):
            if word.endswith(("are", "ere", "ire")) and len(word) > 3:
                return word
    pair = _topic_pair(topic) or _topic_pair(lesson.topic)
    if pair is not None:
        infinitive = _infinitive_of(pair[0], pair[1])
        if infinitive:
            return infinitive
    parts = [part.strip() for part in lesson.grammar_focus.split("||")]
    if len(parts) >= 2:
        return _infinitive_of(parts[0], parts[1])
    return None


def _infinitive_of(left: str, right: str) -> str | None:
    one, two = left.casefold(), right.casefold()
    for word in (one, two):
        if word.endswith(("are", "ere", "ire")) and len(word) > 3:
            other = two if word == one else one
            if other == _participle(word) or other.endswith(("ato", "uto", "ito")):
                return word
    return _stem_infinitive(one, two)


def _stem_infinitive(left: str, right: str) -> str | None:
    """Lavoro and lavorato are the same verb. The infinitive is not stored in a list."""
    endings = (("ato", "are"), ("uto", "ere"), ("ito", "ire"))
    for word, other in ((left, right), (right, left)):
        for ending, infinitive_ending in endings:
            if word.endswith(ending) and len(word) > len(ending) + 2:
                stem = word[: -len(ending)]
                if other.startswith(stem) and other != word:
                    return stem + infinitive_ending
    return None


_CHART_PEOPLE = (
    ("Io", "I", False, 0),
    ("Tu", "you", False, 1),
    ("Lui", "he", True, 2),
    ("Lei", "she", True, 2),
    ("Noi", "we", False, 3),
    ("Voi", "you all", False, 4),
    ("Loro", "they", False, 5),
)


def _past_future_rows(verb: str, lesson: Lesson) -> tuple:
    """All seven people. Present on the left, future on the right."""
    present = _present_forms(verb)
    future = _future_forms(verb)
    base = _english_base(verb, lesson)
    gloss = f"to {base}" if base else _model_gloss(lesson, verb)
    rows = []
    for _slot, (label, who, third, index) in enumerate(_CHART_PEOPLE):
        en_now = _english_present(base, who, third) if base else who
        en_next = f"{who} will {base}" if base else who
        rows.append(
            (
                f"{label} {present[index]} || {label} {future[index]}",
                f"{en_now} || {en_next}",
            )
        )
    focus = f"{_title(verb)} || {_title(future[0])} || {gloss} || {'will ' + base if base else future[0]}"
    vocabulary = [
        VocabItem(verb, gloss or verb),
        VocabItem(present[0], gloss or present[0]),
        VocabItem(future[0], f"will {base}" if base else gloss or future[0]),
    ]
    return focus, vocabulary, rows


def _tense_rows(verb: str, lesson: Lesson) -> tuple:
    """All seven people. Present on the left, past on the right. English stays on the card."""
    participle = _participle(verb)
    present = _present_forms(verb)
    base = _english_base(verb, lesson)
    past_en = _PAST_EN.get(base, f"{base}ed" if base else "")
    gloss = f"to {base}" if base else _model_gloss(lesson, verb)
    past_gloss = past_en or _model_gloss(lesson, participle) or participle
    rows = []
    for slot, (label, who, third, index) in enumerate(_CHART_PEOPLE):
        en_now = _english_present(base, who, third) if base else who
        en_then = _english_past(base, who, past_en) if past_en else who
        rows.append(
            (
                f"{label} {present[index]} || {_past_side(verb, participle, label, slot)}",
                f"{en_now} || {en_then}",
            )
        )
    focus = f"{_title(verb)} || {_title(participle)} || {gloss} || {past_gloss}"
    helper = "essere" if verb in _ESSERE else "avere"
    vocabulary = [
        VocabItem(verb, gloss or verb),
        VocabItem(participle, past_gloss or participle),
        VocabItem(helper, "to be" if helper == "essere" else "to have"),
    ]
    return focus, vocabulary, rows


def _past_side(verb: str, participle: str, label: str, slot: int) -> str:
    if verb in _ESSERE:
        helpers = ("sono", "sei", "è", "è", "siamo", "siete", "sono")
        word = participle
        if word.endswith("o"):
            if slot == 3:
                word = f"{word[:-1]}a"
            elif slot >= 4:
                word = f"{word[:-1]}i"
        return f"{label} {helpers[slot]} {word}"
    helpers = ("ho", "hai", "ha", "ha", "abbiamo", "avete", "hanno")
    return f"{label} {helpers[slot]} {participle}"


def _zip_rows(lesson: Lesson, topic: str) -> tuple | None:
    pair = _topic_pair(topic) or _topic_pair(lesson.topic)
    headings = [part.strip() for part in lesson.grammar_focus.split("||")]
    if pair is None and len(headings) >= 2 and headings[0] and headings[1]:
        pair = (headings[0], headings[1])
    if pair is None:
        return None
    left_name, right_name = pair
    left_lines: list[Line] = []
    right_lines: list[Line] = []
    for line in lesson.lines:
        side = _closer_side(line, left_name, right_name)
        if side == "left":
            left_lines.append(line)
        elif side == "right":
            right_lines.append(line)
    count = min(len(left_lines), len(right_lines), 4)
    if count < 4:
        return None
    rows = [
        (
            f"{left_lines[index].target.strip()} || {right_lines[index].target.strip()}",
            f"{left_lines[index].learner.strip()} || {right_lines[index].learner.strip()}",
        )
        for index in range(count)
    ]
    left_gloss = headings[2] if len(headings) > 2 else _model_gloss(lesson, left_name)
    right_gloss = headings[3] if len(headings) > 3 else _model_gloss(lesson, right_name)
    focus = f"{_title(left_name)} || {_title(right_name)} || {left_gloss} || {right_gloss}"
    vocabulary = _vocabulary(lesson, left_name, right_name, left_gloss, right_gloss)
    return focus, vocabulary, rows


def _apply_topic_order(lesson: Lesson, topic: str) -> Lesson:
    pair = _topic_pair(topic) or _topic_pair(lesson.topic)
    if pair is None:
        return lesson
    parts = [part.strip() for part in lesson.grammar_focus.split("||")]
    if len(parts) < 2:
        return lesson
    left_name, right_name = pair
    if _same(parts[0], left_name) and _same(parts[1], right_name):
        return lesson
    if not (_same(parts[0], right_name) and _same(parts[1], left_name)):
        return lesson
    swapped = [parts[1], parts[0]]
    if len(parts) > 3:
        swapped.extend([parts[3], parts[2]])
    elif len(parts) > 2:
        swapped.append(parts[2])
    lines = []
    for line in lesson.lines:
        target = _swap_pair(line.target)
        learner = _swap_pair(line.learner)
        lines.append(replace(line, target=target, learner=learner))
    return replace(lesson, grammar_focus=" || ".join(swapped), lines=lines)


def _topic_pair(topic: str) -> tuple[str, str] | None:
    text = " ".join(topic.split())
    low = text.casefold()
    for sep in (" || ", " | ", " vs ", " versus "):
        at = low.find(sep)
        if at > 0:
            right = text[at + len(sep) :].strip()
            left = text[:at].strip()
            if left and right:
                return left, right
    return None


def _closer_side(line: Line, left_name: str, right_name: str) -> str | None:
    if line.target.strip().casefold() in {left_name.casefold(), right_name.casefold()}:
        return None
    words = set(_WORD.findall(f"{line.target} {line.learner}".casefold()))
    left_score = len(words & _family(left_name))
    right_score = len(words & _family(right_name))
    if left_score > right_score:
        return "left"
    if right_score > left_score:
        return "right"
    return None


def _family(name: str) -> set[str]:
    key = name.casefold()
    if key in _FAMILIES:
        return set(_FAMILIES[key])
    stem = key[:4] if len(key) >= 4 else key
    return {key, stem}


_FUTURE = {
    "essere": ("sarò", "sarai", "sarà", "saremo", "sarete", "saranno"),
    "avere": ("avrò", "avrai", "avrà", "avremo", "avrete", "avranno"),
    "andare": ("andrò", "andrai", "andrà", "andremo", "andrete", "andranno"),
    "fare": ("farò", "farai", "farà", "faremo", "farete", "faranno"),
    "dare": ("darò", "darai", "darà", "daremo", "darete", "daranno"),
    "stare": ("starò", "starai", "starà", "staremo", "starete", "staranno"),
    "bere": ("berrò", "berrai", "berrà", "berremo", "berrete", "berranno"),
    "venire": ("verrò", "verrai", "verrà", "verremo", "verrete", "verranno"),
    "dire": ("dirò", "dirai", "dirà", "diremo", "direte", "diranno"),
    "vedere": ("vedrò", "vedrai", "vedrà", "vedremo", "vedrete", "vedranno"),
    "sapere": ("saprò", "saprai", "saprà", "sapremo", "saprete", "sapranno"),
}


def _future_forms(verb: str) -> tuple[str, ...]:
    """The six future branches. Irregulars stay listed. The rest follow the ending."""
    if verb in _FUTURE:
        return _FUTURE[verb]
    stem, ending = verb[:-3], verb[-3:]
    if ending == "are":
        if stem.endswith(("ci", "gi")):
            stem = stem[:-1]
        elif stem.endswith(("c", "g")):
            stem = stem + "h"
        root = stem + "er"
    elif ending == "ere":
        root = stem + "er"
    else:
        root = stem + "ir"
    return (root + "ò", root + "ai", root + "à", root + "emo", root + "ete", root + "anno")


def _present_forms(verb: str) -> tuple[str, ...]:
    if verb in _PRESENT:
        return _PRESENT[verb]
    stem, ending = verb[:-3], verb[-3:]
    if ending == "are":
        # mangiare keeps one i. cercare and pagare take an h before i.
        if stem.endswith("i"):
            tu, noi = stem, stem[:-1] + "iamo"
        elif stem.endswith(("c", "g")):
            tu, noi = stem + "hi", stem + "hiamo"
        else:
            tu, noi = stem + "i", stem + "iamo"
        return (stem + "o", tu, stem + "a", noi, stem + "ate", stem + "ano")
    if ending == "ere":
        return (stem + "o", stem + "i", stem + "e", stem + "iamo", stem + "ete", stem + "ono")
    isc = stem not in _BARE_IRE
    if isc:
        return (stem + "isco", stem + "isci", stem + "isce", stem + "iamo", stem + "ite", stem + "iscono")
    return (stem + "o", stem + "i", stem + "e", stem + "iamo", stem + "ite", stem + "ono")


def _past_forms(verb: str, participle: str) -> tuple[str, ...]:
    if verb in _ESSERE:
        plural = f"{participle[:-1]}i" if participle.endswith("o") else participle
        return (
            f"sono {participle}",
            f"sei {participle}",
            f"è {participle}",
            f"siamo {plural}",
            f"siete {plural}",
            f"sono {plural}",
        )
    return (
        f"ho {participle}",
        f"hai {participle}",
        f"ha {participle}",
        f"abbiamo {participle}",
        f"avete {participle}",
        f"hanno {participle}",
    )


def _participle(verb: str) -> str:
    if verb in _PARTICIPLE:
        return _PARTICIPLE[verb]
    ending = verb[-3:]
    new = {"are": "ato", "ere": "uto", "ire": "ito"}.get(ending, "ato")
    return f"{verb[:-3]}{new}"


def _english_base(verb: str, lesson: Lesson) -> str:
    if verb in _BASE:
        return _BASE[verb]
    gloss = _model_gloss(lesson, verb)
    if gloss.casefold().startswith("to "):
        return gloss.split()[1].casefold() if len(gloss.split()) > 1 else ""
    return ""


def _english_past(base: str, who: str, past_en: str) -> str:
    word = past_en
    if base == "be":
        word = "was" if who in {"I", "he/she"} else "were"
    return f"{who} {word}"


def _english_present(base: str, who: str, third: bool) -> str:
    if not third:
        return f"{who} {base}"
    if base == "be":
        word = "is"
    elif base == "have":
        word = "has"
    elif base == "go":
        word = "goes"
    elif base == "do":
        word = "does"
    elif base.endswith(("s", "sh", "ch", "x", "o")):
        word = f"{base}es"
    else:
        word = f"{base}s"
    return f"{who} {word}"


def _model_gloss(lesson: Lesson, word: str) -> str:
    key = word.casefold()
    for line in lesson.lines:
        if line.target.strip().casefold() == key and "||" not in line.learner:
            return line.learner.strip()
    for item in lesson.vocabulary:
        if item.target.strip().casefold() == key:
            return item.learner.strip()
    return ""


def _vocabulary(lesson: Lesson, left: str, right: str, left_gloss: str, right_gloss: str) -> list[VocabItem]:
    items = [
        VocabItem(left, left_gloss or left),
        VocabItem(right, right_gloss or right),
    ]
    for item in lesson.vocabulary:
        if item.target.casefold() not in {left.casefold(), right.casefold()}:
            items.append(item)
        if len(items) >= 3:
            break
    if len(items) < 3:
        items.append(VocabItem("qui", "here"))
    return items[:3]


def _swap_pair(text: str) -> str:
    if "||" not in text:
        return text
    left, right = text.split("||", 1)
    return f"{right.strip()} || {left.strip()}"


def _same(left: str, right: str) -> bool:
    return left.casefold().strip(" .") == right.casefold().strip(" .")


def _moment_use(item: dict) -> str:
    """The two 12-word uses for one comparison moment."""
    left = _one_use(str(item.get("use_left", "")))
    right = _one_use(str(item.get("use_right", "")))
    if left and right:
        return f"{left} || {right}"
    point = " ".join(str(item.get("learning_point", "")).split())
    if "||" not in point:
        return ""
    left, right = [side.strip() for side in point.split("||", 1)]
    left, right = _one_use(left), _one_use(right)
    if left and right:
        return f"{left} || {right}"
    return ""


def _one_use(text: str, limit: int = 8) -> str:
    """The on-screen use is one short sentence."""
    clean = " ".join(str(text).split())
    if not clean:
        return ""
    first = clean.split(".")[0].strip(" .!?")
    words = first.split()
    if len(words) > limit:
        first = " ".join(words[:limit])
    return first


def _clip_words(text: str, limit: int) -> str:
    words = text.split()
    if len(words) <= limit:
        return text.strip()
    return " ".join(words[:limit])


def _title(word: str) -> str:
    text = word.strip()
    if not text:
        return text
    return text[:1].upper() + text[1:]


TEMPLATES = {"table", "situation", "intention", "sentence", "overlap"}

_MOVEMENT = {"andare", "venire", "portare", "prendere"}
_FORMAL = {"tu", "lei", "ciao", "salve", "buongiorno", "buonasera", "scusa", "scusi"}
_OVERLAP = {frozenset({"sapere", "conoscere"})}
_ALIASES = {"conocere": "conoscere", "conosere": "conoscere"}


@dataclass(frozen=True)
class ComparePlan:
    template: str
    hook: str
    difference: str
    mistake: str
    takeaway: str


def read_plan(lesson: Lesson) -> ComparePlan:
    """The picture and the voice read this. A missing label gets a short default."""
    template = choose_template(lesson, lesson.topic, _explicit_template(lesson.setting))
    hook, difference, mistake, takeaway = _resolved_notes(lesson, template)
    return ComparePlan(template, hook, difference, mistake, takeaway)


def choose_template(lesson: Lesson, topic: str, explicit: str) -> str:
    setting = str(getattr(lesson, "setting", ""))
    if "compare=pp" in setting or "compare=pf" in setting:
        return "sentence"
    if "compare=situation" in setting:
        return "situation"
    forced = classify_lesson(lesson, topic)
    if forced in {"situation", "sentence"}:
        return forced
    if explicit in TEMPLATES:
        return explicit
    return forced


def classify_lesson(lesson: Lesson, topic: str) -> str:
    pair = _topic_pair(topic) or _topic_pair(lesson.topic)
    names = {_normalize_side(side) for side in pair} if pair else set()
    if not names:
        parts = [_normalize_side(part.strip()) for part in lesson.grammar_focus.split("||")]
        if len(parts) >= 2:
            names = {parts[0], parts[1]}
    if names == {"andare", "venire"} or (len(names) == 2 and names <= _MOVEMENT):
        return "situation"
    if _tense_verb(topic, lesson):
        return "sentence"
    if names & _FORMAL:
        return "intention"
    if frozenset(names) in _OVERLAP:
        return "overlap"
    return "table"


def _stamp_plan(lesson: Lesson, topic: str, keep_unlabeled: bool = True, force: str = "") -> Lesson:
    explicit = _explicit_template(lesson.setting)
    template = force if force in TEMPLATES else choose_template(lesson, topic, explicit)
    hook, difference, mistake, takeaway = _resolved_notes(lesson, template, keep_unlabeled)
    kept = [
        item for item in lesson.recap
        if item.lower().startswith(("use_left:", "use_right:"))
    ]
    return replace(
        lesson,
        setting=f"template={template}",
        recap=[
            f"hook: {hook}",
            f"difference: {difference}",
            f"mistake: {mistake}",
            f"takeaway: {takeaway}",
            *kept,
        ],
    )


def _explicit_template(setting: str) -> str:
    aliases = {"a": "table", "b": "situation", "c": "intention", "d": "sentence", "e": "overlap"}
    for part in setting.replace(";", " ").split():
        if part.lower().startswith("template="):
            name = part.split("=", 1)[1].strip().lower()
            return aliases.get(name, name if name in TEMPLATES else "")
    return ""


def _resolved_notes(lesson: Lesson, template: str, keep_unlabeled: bool = True) -> tuple[str, str, str, str]:
    found = {label: _labeled(lesson.recap, label) for label in ("hook", "difference", "mistake", "takeaway")}
    defaults = _default_notes(lesson, template)
    unlabeled = [item.strip() for item in lesson.recap if item.strip() and ":" not in item[:12]]
    if keep_unlabeled and not found["difference"] and unlabeled:
        found["difference"] = unlabeled[0]
    return tuple(found[label] or defaults[label] for label in ("hook", "difference", "mistake", "takeaway"))


def _labeled(recap: list[str], label: str) -> str:
    prefix = f"{label}:"
    for item in recap:
        text = item.strip()
        if text.lower().startswith(prefix):
            return text.split(":", 1)[1].strip()
    return ""


def _default_notes(lesson: Lesson, template: str) -> dict[str, str]:
    parts = [part.strip() for part in lesson.grammar_focus.split("||")]
    left = parts[0] if parts else "One"
    right = parts[1] if len(parts) > 1 else "the other"
    pair = {left.casefold(), right.casefold()}
    if template == "situation" and pair == {"andare", "venire"}:
        return {
            "hook": "Your friend says come over. Do you answer vengo, or vado?",
            "difference": "Venire moves toward a person, or here. Andare moves toward another place.",
            "mistake": "Vado qui points at the place you are already in. Say vengo qui.",
            "takeaway": "Toward a person, or here: venire. Toward another place: andare.",
        }
    if template == "sentence":
        helper = "sono" if left.casefold() in _ESSERE or _tense_verb(lesson.topic, lesson) in _ESSERE else "ho"
        now = left.lower()
        verb = _tense_verb(lesson.topic, lesson)
        if verb:
            now = _present_forms(verb)[0]
            if verb in _ESSERE:
                helper = "sono"
        return {
            "hook": f"Can {now} and {right.lower()} trade places? One of them cannot stand alone.",
            "difference": f"{left} is now. {right} is the past word, and it needs {helper}.",
            "mistake": f"{right} alone is not the sentence. Say {helper} {right.lower()}.",
            "takeaway": f"Now: {now}. Before: {helper} {right.lower()}.",
        }
    if template == "intention":
        return {
            "hook": f"{left} and {right} can both fit a conversation. The relationship decides.",
            "difference": f"Use {left} when the situation is closer. Use {right} when it is more careful.",
            "mistake": "Swapping them is often still Italian, and it can sound rude or odd.",
            "takeaway": f"Closer: {left}. More careful: {right}.",
        }
    if template == "overlap" and {_normalize_side(left), _normalize_side(right)} == {"sapere", "conoscere"}:
        return {
            "hook": "English uses one word, to know. Italian uses two.",
            "difference": "Sapere is for a fact or a skill. Conoscere is for a person or a place.",
            "mistake": "Conosco la risposta is unusual. Say so la risposta.",
            "takeaway": "A fact: so. A person or a place: conosco.",
        }
    if template == "overlap":
        return {
            "hook": f"{left} and {right} share a meaning, and then they split.",
            "difference": "The overlap is real. Each row is a case that does not swap.",
            "mistake": "A shared English word does not mean the Italian words are the same.",
            "takeaway": "Same idea, different job. Keep the row that matches the situation.",
        }
    return {
        "hook": f"Learners mix up {left} and {right}.",
        "difference": f"{left} and {right} are close. The sentence shows which one fits.",
        "mistake": "Do not pick a side only because the English looks similar.",
        "takeaway": f"Say {left} for its job, and {right} for the other.",
    }
