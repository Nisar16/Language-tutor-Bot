"""Earlier words-lesson builder. The live gate is language_tutor.review.words.

The pipeline does not call this module. Kept so the built-in situation
lists remain readable. It is not a second review of the video.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from language_tutor.schema import Character, Lesson, LessonRequest, Line, QuizItem, VocabItem


class WordsLessonError(RuntimeError):
    """The word list would repeat an earlier lesson, or it has no teaching point."""


@dataclass(frozen=True)
class _Phrase:
    target: str
    learner: str
    point: str


@dataclass(frozen=True)
class WordsSituation:
    purpose_id: str
    topic: str
    outcome: str
    setting: str
    kind: str
    keywords: tuple[str, ...]
    lines: tuple[_Phrase, ...]
    recap: tuple[str, str, str]
    quiz: tuple[str, str]


@dataclass(frozen=True)
class WordsPlan:
    source_topic: str
    purpose_id: str
    topic: str
    outcome: str
    setting: str
    kind: str
    builtin: bool
    replaced_topic: bool
    note: str
    situation: WordsSituation | None = None


@dataclass(frozen=True)
class WordsReview:
    label: str
    blocked: bool
    message: str
    outcome: str
    purpose_id: str
    matches: tuple[str, ...] = ()


_GENERIC = {
    "words",
    "vocabulary",
    "vocab",
    "daily words",
    "daily used words",
    "daily use words",
    "common words",
    "common italian words",
    "useful words",
    "useful italian",
    "italian words",
    "basic words",
    "everyday words",
    "basic italian",
    "common italian",
}

_STOP = {
    "a",
    "an",
    "the",
    "to",
    "and",
    "or",
    "for",
    "of",
    "in",
    "on",
    "at",
    "you",
    "your",
    "when",
    "this",
    "that",
    "with",
    "say",
    "these",
    "those",
    "after",
    "before",
    "from",
    "into",
    "what",
    "how",
}

_GENERIC_POINT = (
    "useful word",
    "useful phrase",
    "common word",
    "common phrase",
    "daily word",
    "daily phrase",
    "basic word",
    "important word",
    "vocabulary word",
    "italian word",
)


def _norm(text: str) -> str:
    cleaned = "".join(ch if ch.isalnum() else " " for ch in text.casefold())
    return " ".join(cleaned.split())


def _content_tokens(text: str) -> set[str]:
    return {token for token in _norm(text).split() if token not in _STOP and len(token) > 2}


def _situations() -> tuple[WordsSituation, ...]:
    return (
        WordsSituation(
            purpose_id="cafe_order",
            topic="Order at a café",
            outcome="Ask for a drink and say when the order is finished.",
            setting="At a café counter, while the waiter waits for the order.",
            kind="situation",
            keywords=("caffè", "caffe", "cafe", "café", "coffee", "cappuccino", "cornetto", "ordering"),
            lines=(
                _Phrase("Un caffè, per favore.", "A coffee, please.", "Say this when the waiter asks what you want."),
                _Phrase("Un cappuccino, per favore.", "A cappuccino, please.", "Use this when you want coffee with milk."),
                _Phrase("Un cornetto, per favore.", "A croissant, please.", "Add this when you also want something to eat."),
                _Phrase("Per me un caffè.", "A coffee for me.", "Use this when you are one person in a group."),
                _Phrase("E un bicchiere d'acqua.", "And a glass of water.", "Add this after you have named the drink."),
                _Phrase("Basta così, grazie.", "That's all, thank you.", "Say this when you do not want anything else."),
            ),
            recap=(
                "Name the drink first, then per favore.",
                "Per me means the drink is for you.",
                "Basta così closes the order.",
            ),
            quiz=("What do you say when you do not want anything else?", "Basta così, grazie."),
        ),
        WordsSituation(
            purpose_id="cafe_pay",
            topic="Pay at a café",
            outcome="Ask for the bill and say how you are paying.",
            setting="At the café table, when the meal or the drink is finished.",
            kind="situation",
            keywords=("conto", "pagare", "scontrino", "bill", "receipt", "paying", "pay"),
            lines=(
                _Phrase("Il conto, per favore.", "The bill, please.", "Say this when you are ready to pay."),
                _Phrase("Quanto costa?", "How much is it?", "Ask this when you did not hear the price."),
                _Phrase("Posso pagare con la carta?", "Can I pay by card?", "Ask this before you take the card out."),
                _Phrase("Pago in contanti.", "I am paying in cash.", "Say this when you are using notes or coins."),
                _Phrase("Tenga il resto.", "Keep the change.", "Say this to the waiter after you hand over the money."),
                _Phrase("Lo scontrino, per favore.", "The receipt, please.", "Ask this when you want the paper receipt."),
            ),
            recap=(
                "Il conto asks for the bill.",
                "Say the method, card or cash, before you pay.",
                "Lo scontrino is the receipt.",
            ),
            quiz=("How do you ask for the bill?", "Il conto, per favore."),
        ),
        WordsSituation(
            purpose_id="station",
            topic="Buy a train ticket",
            outcome="Ask for a ticket and the platform at a station.",
            setting="At a train-station window, before you go to the platform.",
            kind="situation",
            keywords=("stazione", "treno", "train", "biglietto", "binario", "platform", "ticket"),
            lines=(
                _Phrase("Un biglietto per Roma, per favore.", "A ticket to Rome, please.", "Say this at the ticket window."),
                _Phrase("Solo andata.", "One way.", "Say this when you are not coming back."),
                _Phrase("Andata e ritorno.", "A return ticket.", "Say this when you want both directions."),
                _Phrase("A che ora parte?", "What time does it leave?", "Ask this about the train you want."),
                _Phrase("Qual è il binario?", "Which platform is it?", "Ask this so you know where to stand."),
                _Phrase("È in ritardo?", "Is it late?", "Ask this when the train is not there yet."),
            ),
            recap=(
                "Name the city after un biglietto per.",
                "Solo andata is one way. Andata e ritorno comes back.",
                "Il binario is the platform.",
            ),
            quiz=("How do you ask which platform it is?", "Qual è il binario?"),
        ),
        WordsSituation(
            purpose_id="clothes",
            topic="Buy a jacket",
            outcome="Ask for a size, try a jacket on, and decide to buy it.",
            setting="In a clothes shop, with one jacket in front of you.",
            kind="category",
            keywords=("vestit", "clothes", "giacca", "jacket", "taglia", "shirt", "shoes"),
            lines=(
                _Phrase("Cerco una giacca.", "I am looking for a jacket.", "Say this when you walk into the shop."),
                _Phrase("Avete una taglia media?", "Do you have a medium?", "Ask this when you know your size."),
                _Phrase("Posso provarla?", "Can I try it on?", "Ask this before the fitting room. The jacket is feminine, so it is la."),
                _Phrase("È troppo grande.", "It is too big.", "Say this when the size is wrong."),
                _Phrase("Ne avete un altro colore?", "Do you have another color?", "Ask this when you want the same jacket in a new color."),
                _Phrase("La prendo.", "I will take it.", "Say this when you have decided to buy the jacket."),
            ),
            recap=(
                "Cerco una giacca opens the search.",
                "Posso provarla asks to try the jacket on.",
                "La prendo means you are buying it.",
            ),
            quiz=("How do you say you will buy the jacket?", "La prendo."),
        ),
        WordsSituation(
            purpose_id="greetings",
            topic="Greet someone and leave",
            outcome="Open and close a polite conversation with someone you do not know.",
            setting="Meeting one person during the day, then leaving.",
            kind="situation",
            keywords=("saluto", "greeting", "greet", "buongiorno", "arrivederci", "piacere", "hello"),
            lines=(
                _Phrase("Buongiorno.", "Good morning.", "Say this to someone you do not know during the day."),
                _Phrase("Buonasera.", "Good evening.", "Say this from late afternoon onward."),
                _Phrase("Come si chiama?", "What is your name?", "Ask this formally when you have not met the person."),
                _Phrase("Piacere.", "Pleased to meet you.", "Say this just after you hear the name."),
                _Phrase("Come sta?", "How are you?", "Ask this formally after the greeting."),
                _Phrase("Arrivederci.", "Goodbye.", "Say this when you leave."),
            ),
            recap=(
                "Buongiorno is the daytime hello. Buonasera is later.",
                "Come si chiama is the formal question for a name.",
                "Arrivederci ends the meeting.",
            ),
            quiz=("How do you say goodbye politely?", "Arrivederci."),
        ),
        WordsSituation(
            purpose_id="pharmacy",
            topic="Ask for help at a pharmacy",
            outcome="Describe a small illness and ask how to take the medicine.",
            setting="At a pharmacy counter, talking to the pharmacist.",
            kind="situation",
            keywords=("farmacia", "pharmacy", "medicine", "mal di", "raffreddore"),
            lines=(
                _Phrase("Ho mal di testa.", "I have a headache.", "Say this when the pain is in your head."),
                _Phrase("Mi fa male la gola.", "My throat hurts.", "Say this when the pain is in your throat."),
                _Phrase("Avete qualcosa per il raffreddore?", "Do you have something for a cold?", "Ask this when you need a cold remedy."),
                _Phrase("Come si prende?", "How do I take it?", "Ask this before you leave the counter."),
                _Phrase("Prima o dopo i pasti?", "Before or after meals?", "Ask this so you know the timing."),
                _Phrase("Va bene, grazie.", "All right, thank you.", "Say this when you understand the instructions."),
            ),
            recap=(
                "Ho mal di testa names the headache.",
                "Come si prende asks for the dose.",
                "Prima o dopo i pasti checks the timing.",
            ),
            quiz=("How do you say you have a headache?", "Ho mal di testa."),
        ),
        WordsSituation(
            purpose_id="home",
            topic="Find things at home",
            outcome="Ask where something is and ask someone to open or close it.",
            setting="Inside a home, looking for a room or an object.",
            kind="environment",
            keywords=("cucina", "bagno", "household", "at home", "a casa", "home"),
            lines=(
                _Phrase("Dov'è il bagno?", "Where is the bathroom?", "Ask this when you are inside someone's home."),
                _Phrase("La cucina è di là.", "The kitchen is that way.", "Say this when you point to another room."),
                _Phrase("Le chiavi sono sul tavolo.", "The keys are on the table.", "Say this when someone cannot find the keys."),
                _Phrase("Puoi accendere la luce?", "Can you turn on the light?", "Ask this when the room is dark."),
                _Phrase("Apri la finestra, per favore.", "Open the window, please.", "Say this when you want air in the room."),
                _Phrase("Chiudi la porta, per favore.", "Close the door, please.", "Say this when the door was left open."),
            ),
            recap=(
                "Dov'è asks where a room is.",
                "Sul tavolo means on the table.",
                "Apri opens. Chiudi closes.",
            ),
            quiz=("How do you ask where the bathroom is?", "Dov'è il bagno?"),
        ),
        WordsSituation(
            purpose_id="directions",
            topic="Ask the way",
            outcome="Ask where a place is and check whether you go straight or turn.",
            setting="On a street, asking one person for a place.",
            kind="situation",
            keywords=("direzione", "direction", "dov'è", "dove", "street", "lost", "strada"),
            lines=(
                _Phrase("Scusi, dov'è la stazione?", "Excuse me, where is the station?", "Say this to a person in the street."),
                _Phrase("È lontano da qui?", "Is it far from here?", "Ask this after you hear the place."),
                _Phrase("Devo andare dritto?", "Do I go straight?", "Ask this when you want to check the first step."),
                _Phrase("Devo girare a sinistra?", "Do I turn left?", "Ask this before you turn."),
                _Phrase("Devo girare a destra?", "Do I turn right?", "Ask this when the other turn is possible."),
                _Phrase("È qui vicino?", "Is it nearby?", "Ask this when you think you can walk there."),
            ),
            recap=(
                "Scusi opens the question to a stranger.",
                "Dritto is straight. Sinistra is left. Destra is right.",
                "Qui vicino means you can walk there.",
            ),
            quiz=("How do you ask if you should go straight?", "Devo andare dritto?"),
        ),
        WordsSituation(
            purpose_id="market",
            topic="Buy food at the market",
            outcome="Ask for an amount of food and stop the seller when you have enough.",
            setting="At a market stall, pointing at the food.",
            kind="object",
            keywords=("mercato", "market", "frutta", "mele", "prosciutto", "kilo", "chilo"),
            lines=(
                _Phrase("Un chilo di mele, per favore.", "A kilo of apples, please.", "Say this when you want fruit by weight."),
                _Phrase("Due etti di prosciutto.", "Two hundred grams of ham.", "Say this at the deli counter."),
                _Phrase("Quanto costano?", "How much are they?", "Ask this when the price is for more than one."),
                _Phrase("È fresco?", "Is it fresh?", "Ask this about food you are about to buy."),
                _Phrase("Un po' di questo, per favore.", "A little of this, please.", "Say this when you point and want a small amount."),
                _Phrase("Va bene così.", "That's enough.", "Say this when you want the seller to stop."),
            ),
            recap=(
                "Un chilo is one kilogram. Due etti is two hundred grams.",
                "Quanto costano asks the price of more than one item.",
                "Va bene così stops the seller.",
            ),
            quiz=("How do you ask for a kilo of apples?", "Un chilo di mele, per favore."),
        ),
    )


def _by_id(purpose_id: str) -> WordsSituation | None:
    for situation in _situations():
        if situation.purpose_id == purpose_id:
            return situation
    return None


def _explicit_list(topic: str) -> bool:
    parts = [part.strip() for part in topic.replace(";", ",").split(",") if part.strip()]
    return len(parts) >= 3


def _generic_topic(topic: str) -> bool:
    folded = _norm(topic)
    if folded in _GENERIC:
        return True
    tokens = set(folded.split())
    if "words" not in tokens and "word" not in tokens and "vocabulary" not in tokens:
        return False
    return bool(tokens & {"daily", "common", "useful", "basic", "everyday", "italian", "words", "word", "vocabulary"})


def _match_situation(topic: str) -> WordsSituation | None:
    folded = topic.casefold().strip()
    for situation in _situations():
        if situation.topic.casefold() == folded:
            return situation
    # "Pay at a café" names the bill, so the café-order list must not take it.
    paying = any(word in folded for word in ("conto", "pagare", "scontrino", "bill", "receipt", "paying", "pay"))
    best: WordsSituation | None = None
    best_score = 0
    for situation in _situations():
        if paying and situation.purpose_id == "cafe_order":
            continue
        score = sum(len(word) for word in situation.keywords if word.casefold() in folded)
        if score > best_score:
            best = situation
            best_score = score
    return best


def _assignment_key(request: LessonRequest) -> str:
    return "|".join(
        (
            _norm(request.topic),
            request.target_language.casefold(),
            request.learner_language.casefold(),
            request.level.casefold(),
            str(request.length),
        )
    )


def _catalog_path(root: Path) -> Path:
    return root / "history" / "words" / "catalog.json"


def _assignment_path(root: Path) -> Path:
    return root / "history" / "words" / "assigned.json"


def load_words_history(root: Path) -> list[dict]:
    path = _catalog_path(root)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    lessons = data.get("lessons", [])
    return [item for item in lessons if isinstance(item, dict)]


def _load_assigned(root: Path) -> dict[str, str]:
    path = _assignment_path(root)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {}
    return {str(key): str(value) for key, value in data.items()}


def _italian_lesson(request: LessonRequest) -> bool:
    target = request.target_language.casefold().replace("_", "-")
    learner = request.learner_language.casefold().replace("_", "-")
    return target in {"it", "italian"} and learner in {"en", "english"}


def _custom_plan(request: LessonRequest) -> WordsPlan:
    return WordsPlan(
        source_topic=request.topic,
        purpose_id="custom:" + _norm(request.topic).replace(" ", "-")[:48],
        topic=request.topic.strip(),
        outcome="",
        setting="",
        kind="custom",
        builtin=False,
        replaced_topic=False,
        note="This topic keeps the words the model writes. The review still requires one outcome and a different reason on each line.",
    )


def unused_situations(root: Path) -> list[WordsSituation]:
    used = {str(item.get("purpose_id", "")) for item in load_words_history(root)}
    return [situation for situation in _situations() if situation.purpose_id not in used]


def plan_words(root: Path, request: LessonRequest) -> WordsPlan:
    """Choose the job for this words request. A saved topic keeps the same job."""
    if not _italian_lesson(request) or request.source_text.strip() or _explicit_list(request.topic):
        return _custom_plan(request)
    assigned = _load_assigned(root).get(_assignment_key(request), "")
    if assigned:
        situation = _by_id(assigned)
        if situation is not None:
            return _plan_from_situation(request, situation, assigned_again=True)
    situation = _match_situation(request.topic)
    if situation is not None:
        return _plan_from_situation(request, situation, assigned_again=False)
    if _generic_topic(request.topic) or _norm(request.topic) in {"words", "vocabulary", "vocab"}:
        remaining = unused_situations(root)
        if not remaining:
            raise WordsLessonError(
                "Every prepared daily situation already has a lesson. "
                "The sheet can stay. Name a new job the beginner actually does, and keep every phrase inside that job."
            )
        return _plan_from_situation(request, remaining[0], assigned_again=False)
    return _custom_plan(request)


def _plan_from_situation(request: LessonRequest, situation: WordsSituation, assigned_again: bool) -> WordsPlan:
    replaced = _norm(request.topic) != _norm(situation.topic)
    if assigned_again:
        note = (
            f"This request stays on “{situation.topic}”. "
            "Running it again rebuilds that lesson. It does not start a second word list."
        )
    elif replaced:
        note = (
            f"The topic “{request.topic.strip()}” is one job: {situation.outcome} "
            "The list is that job, not a general pile of daily words."
        )
    else:
        note = f"This lesson teaches one job: {situation.outcome}"
    return WordsPlan(
        source_topic=request.topic,
        purpose_id=situation.purpose_id,
        topic=situation.topic,
        outcome=situation.outcome,
        setting=situation.setting,
        kind=situation.kind,
        builtin=True,
        replaced_topic=replaced,
        note=note,
        situation=situation,
    )


def build_words_lesson(request: LessonRequest, plan: WordsPlan) -> Lesson:
    situation = plan.situation
    if situation is None:
        raise WordsLessonError("This topic has no prepared word list.")
    lines = [
        Line(
            index=index,
            speaker="teacher",
            target=phrase.target,
            learner=phrase.learner,
            learning_point=phrase.point,
            duration_sec=3.2,
            say_in="target",
            example="",
        )
        for index, phrase in enumerate(situation.lines, start=1)
    ]
    return Lesson(
        topic=situation.topic,
        learner_language=request.learner_language,
        target_language=request.target_language,
        level=request.level,
        style=request.style,
        mode="words",
        aspect_ratio="9:16",
        grammar_focus=situation.outcome,
        setting=situation.setting,
        gloss_language=request.learner_language,
        provider="words",
        characters=[Character("teacher", "Teacher", "teacher", "A calm tutor", "teacher_warm")],
        vocabulary=[VocabItem(phrase.target, phrase.learner) for phrase in situation.lines[:4]],
        lines=lines,
        recap=list(situation.recap),
        quiz=[QuizItem(situation.quiz[0], situation.quiz[1])],
    )


def _phrases(lesson: Lesson) -> list[str]:
    return [_norm(line.target) for line in lesson.lines if line.target.strip()]


def _generic_point(text: str) -> bool:
    folded = _norm(text)
    if len(folded.split()) < 4:
        return True
    return any(marker in folded for marker in _GENERIC_POINT)


def _generic_outcome(text: str) -> bool:
    folded = _norm(text)
    if len(folded.split()) < 6:
        return True
    return folded in _GENERIC or any(marker in folded for marker in _GENERIC_POINT)


def review_words(lesson: Lesson, history: list[dict], plan: WordsPlan) -> WordsReview:
    """Decide whether this word list is a new lesson or a repeat of an earlier one."""
    outcome = lesson.grammar_focus.strip()
    phrases = _phrases(lesson)
    points = [line.learning_point.strip() for line in lesson.lines]
    if _generic_outcome(outcome):
        return _blocked(
            "glossary",
            plan,
            outcome,
            "This lesson does not say what the beginner will be able to do. "
            f"The topic is “{lesson.topic}”. Write one outcome, such as asking for the bill, "
            "and keep every phrase inside that job. The sheet does not need to change.",
        )
    if len(phrases) != len(set(phrases)):
        return _blocked(
            "glossary",
            plan,
            outcome,
            "The same target-language phrase appears more than once. A repeated line is not a new word. "
            "Keep one line per phrase.",
        )
    missing = [line.index for line in lesson.lines if not line.learner.strip() or _norm(line.learner) == _norm(line.target)]
    if missing:
        return _blocked(
            "glossary",
            plan,
            outcome,
            f"Line {missing[0]} has no learner-language meaning that is different from the target line. "
            "The viewer needs the meaning on the card.",
        )
    weak = [line.index for line in lesson.lines if _generic_point(line.learning_point)]
    if weak or len({_norm(point) for point in points if point}) < 2:
        return _blocked(
            "glossary",
            plan,
            outcome,
            "The reasons are missing, too short, or the same on every line. "
            "Each phrase needs its own moment, such as when the waiter asks or when you are ready to pay. "
            "Do not write “useful word”. The pictures stay a word list.",
        )
    saved = _same_record(history, plan.purpose_id, phrases)
    if saved is not None:
        return WordsReview(
            label="saved",
            blocked=False,
            message=(
                f"This is the saved lesson “{saved.get('topic', plan.topic)}”. "
                "Running it again keeps the same phrases. It is not a second video. "
                + _next_jobs(history)
            ),
            outcome=outcome,
            purpose_id=plan.purpose_id,
        )
    similar: WordsReview | None = None
    for earlier in history:
        earlier_phrases = [str(item) for item in earlier.get("phrases", [])]
        if not earlier_phrases:
            continue
        title = str(earlier.get("topic", "an earlier video"))
        if earlier_phrases == phrases or set(earlier_phrases) == set(phrases):
            return _blocked(
                "same_list",
                plan,
                outcome,
                f"These phrases are already the lesson “{title}”. "
                "A new title on the same list is the same video. "
                + _next_jobs(history),
                (title,),
            )
        shared = [phrase for phrase in phrases if phrase in set(earlier_phrases)]
        if len(shared) >= 3 and len(shared) / max(1, len(phrases)) >= 0.5:
            shown = ", ".join(shared[:4])
            return _blocked(
                "swap",
                plan,
                outcome,
                f"This list repeats “{title}”. "
                f"{len(shared)} of the {len(phrases)} phrases are already in that lesson: {shown}. "
                "The new words do the same job. The sheet can stay. Teach a different job. "
                + _next_jobs(history),
                (title,),
            )
        if _same_experience(outcome, str(earlier.get("outcome", ""))) and shared:
            return _blocked(
                "swap",
                plan,
                outcome,
                f"The outcome repeats “{title}”: both lessons teach the same job, "
                "and they still share phrases. Change the job, not the background. "
                + _next_jobs(history),
                (title,),
            )
        if shared and similar is None:
            similar = WordsReview(
                label="similar_format",
                blocked=False,
                message=(
                    f"“{title}” already uses {', '.join(shared[:3])}. "
                    f"This lesson’s job is different: {outcome} "
                    "The shared sheet, the teacher, and the series header are the format. They are not the problem."
                ),
                outcome=outcome,
                purpose_id=plan.purpose_id,
                matches=(title,),
            )
    if similar is not None:
        return similar
    return WordsReview(
        label="distinct",
        blocked=False,
        message=(
            f"This lesson has its own job: {outcome} "
            "Each phrase has its own moment. The two-column sheet, the teacher, and the series header "
            "are the format, so they are not counted as repetition. "
            + (_next_jobs(history + [{"purpose_id": plan.purpose_id}]) if _generic_topic(plan.source_topic) else "")
        ),
        outcome=outcome,
        purpose_id=plan.purpose_id,
    )


def _same_record(history: list[dict], purpose_id: str, phrases: list[str]) -> dict | None:
    for item in history:
        earlier = [str(phrase) for phrase in item.get("phrases", [])]
        if item.get("purpose_id") == purpose_id and earlier == phrases:
            return item
    return None


def _same_experience(outcome: str, earlier: str) -> bool:
    left = _content_tokens(outcome)
    right = _content_tokens(earlier)
    if len(left) < 3 or len(right) < 3:
        return False
    shared = left & right
    smaller = min(len(left), len(right))
    return len(shared) >= 3 and len(shared) / smaller >= 0.7


def _blocked(
    label: str,
    plan: WordsPlan,
    outcome: str,
    message: str,
    matches: tuple[str, ...] = (),
) -> WordsReview:
    return WordsReview(
        label=label,
        blocked=True,
        message=message,
        outcome=outcome,
        purpose_id=plan.purpose_id,
        matches=matches,
    )


def _next_jobs(history: list[dict]) -> str:
    used = {str(item.get("purpose_id", "")) for item in history}
    names = [situation.topic for situation in _situations() if situation.purpose_id not in used]
    if not names:
        return "Name a new job that is not already in the word-list history."
    shown = ", ".join(names[:3])
    return f"A later video can teach a different job, such as {shown}."


def apply_words_review(root: Path, lesson: Lesson, plan: WordsPlan) -> WordsReview:
    review = review_words(lesson, load_words_history(root), plan)
    write_words_report(root, lesson, review)
    if review.blocked:
        raise WordsLessonError(review.message)
    return review


def write_words_report(root: Path, lesson: Lesson, review: WordsReview) -> Path:
    folder = root / "09_review"
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "stage": "words-review",
        "label": review.label,
        "blocked": review.blocked,
        "purpose_id": review.purpose_id,
        "topic": lesson.topic,
        "outcome": review.outcome,
        "message": review.message,
        "matches": list(review.matches),
        "phrases": [line.target for line in lesson.lines],
        "reasons": [line.learning_point for line in lesson.lines],
        "note": "This report is an editing check. It is not a YouTube monetization decision.",
    }
    (folder / "words.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        f"# Words review: {lesson.topic}",
        "",
        f"Label: {review.label}",
        "",
        review.message,
        "",
        f"Outcome: {review.outcome or lesson.grammar_focus}",
        "",
        "Phrases:",
    ]
    for line in lesson.lines:
        lines.append(f"- {line.target} — {line.learner}")
        if line.learning_point.strip():
            lines.append(f"  {line.learning_point.strip()}")
    if review.matches:
        lines.extend(["", "Earlier lessons: " + ", ".join(review.matches)])
    lines.extend(["", "This report is an editing check. It is not a YouTube monetization decision.", ""])
    path = folder / "words.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def remember_words(root: Path, conversation: dict) -> None:
    """Store a words lesson after the run, so the next topic can be compared with it."""
    if conversation.get("mode") != "words":
        return
    purpose_id = str(conversation.get("words_purpose", "")).strip()
    if not purpose_id:
        return
    phrases = [_norm(str(line.get("target", ""))) for line in conversation.get("lines", [])]
    phrases = [phrase for phrase in phrases if phrase]
    if not phrases:
        return
    history = load_words_history(root)
    record = {
        "purpose_id": purpose_id,
        "topic": conversation.get("topic", ""),
        "outcome": conversation.get("grammar_focus", ""),
        "setting": conversation.get("setting", ""),
        "phrases": phrases,
        "meanings": [str(line.get("learner", "")) for line in conversation.get("lines", [])],
        "reasons": [str(line.get("learning_point", "")) for line in conversation.get("lines", [])],
        "saved_on": date.today().isoformat(),
    }
    replaced = False
    for index, item in enumerate(history):
        if item.get("purpose_id") == purpose_id and item.get("phrases") == phrases:
            history[index] = record
            replaced = True
            break
    if not replaced:
        history.append(record)
    path = _catalog_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"lessons": history}, ensure_ascii=False, indent=2), encoding="utf-8")
    source = str(conversation.get("words_source_topic", "")).strip()
    if not source:
        return
    assigned = _load_assigned(root)
    key = "|".join(
        (
            _norm(source),
            str(conversation.get("target_language", "")).casefold(),
            str(conversation.get("learner_language", "")).casefold(),
            str(conversation.get("level", "A1")).casefold(),
            str(conversation.get("words_line_count", len(phrases))),
        )
    )
    assigned[key] = purpose_id
    _assignment_path(root).write_text(json.dumps(assigned, ensure_ascii=False, indent=2), encoding="utf-8")


def stamp_words_document(document: dict, plan: WordsPlan, line_count: int) -> dict:
    document["words_purpose"] = plan.purpose_id
    document["words_source_topic"] = plan.source_topic
    document["words_line_count"] = line_count
    document["words_kind"] = plan.kind
    return document
