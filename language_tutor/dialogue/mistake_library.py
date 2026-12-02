"""Verified mistakes English speakers make in Italian.

A line is here only when it is wrong for the meaning the learner intends.
A sentence that is valid in another context is not listed as incorrect.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Mistake:
    id: str
    category: str
    pattern: str
    level: str
    incorrect: str
    correct: str
    english: str
    explanation: str
    examples: tuple[str, ...]
    remember: str
    keywords: tuple[str, ...]


LIBRARY: tuple[Mistake, ...] = (
    Mistake(
        "IT-AGE-001", "verb", "age", "A1",
        "Io sono 25 anni.", "Ho 25 anni.", "I am 25 years old.",
        "Age uses avere, not essere.",
        ("Ho 18 anni.", "Mia sorella ha 22 anni.", "Quanti anni hai?"),
        "English says I am 25. Italian says Ho 25 anni.",
        ("age", "anni", "years", "old"),
    ),
    Mistake(
        "IT-AGE-002", "verb", "age", "A1",
        "Lei è 30 anni.", "Ha 30 anni.", "She is 30 years old.",
        "Age uses avere, not essere.",
        ("Ho 25 anni.", "Marco ha 40 anni.", "Quanti anni ha?"),
        "English says she is 30. Italian says Ha 30 anni.",
        ("age", "anni", "years"),
    ),
    Mistake(
        "IT-AGE-003", "verb", "age", "A1",
        "Quanti anni sei?", "Quanti anni hai?", "How old are you?",
        "The question of age uses avere.",
        ("Quanti anni ha?", "Ho 20 anni.", "Mia madre ha 50 anni."),
        "English says how old are you. Italian says Quanti anni hai?",
        ("age", "anni", "years", "old"),
    ),
    Mistake(
        "IT-AGE-004", "verb", "age", "A1",
        "Sono 18 anni.", "Ho 18 anni.", "I am 18 years old.",
        "Age uses avere, not essere.",
        ("Ho 25 anni.", "Lui ha 16 anni.", "Quanti anni hai?"),
        "English says I am 18. Italian says Ho 18 anni.",
        ("age", "anni", "years"),
    ),
    Mistake(
        "IT-HUNGER-001", "verb", "state", "A1",
        "Sono fame.", "Ho fame.", "I am hungry.",
        "Hunger uses avere, not essere.",
        ("Hai fame?", "Abbiamo fame.", "Il bambino ha fame."),
        "English says I am hungry. Italian says Ho fame.",
        ("hunger", "hungry", "fame"),
    ),
    Mistake(
        "IT-THIRST-001", "verb", "state", "A1",
        "Sono sete.", "Ho sete.", "I am thirsty.",
        "Thirst uses avere, not essere.",
        ("Hai sete?", "Abbiamo sete.", "Lei ha sete."),
        "English says I am thirsty. Italian says Ho sete.",
        ("thirst", "thirsty", "sete"),
    ),
    Mistake(
        "IT-HOT-001", "verb", "state", "A1",
        "Sono caldo.", "Ho caldo.", "I feel hot.",
        "For the feeling of heat, say ho caldo.",
        ("Hai caldo?", "Abbiamo caldo.", "Oggi ho molto caldo."),
        "English says I am hot. For the feeling, Italian says Ho caldo.",
        ("hot", "heat", "caldo", "temperature"),
    ),
    Mistake(
        "IT-COLD-001", "verb", "state", "A1",
        "Sono freddo.", "Ho freddo.", "I feel cold.",
        "For the feeling of cold, say ho freddo.",
        ("Hai freddo?", "Abbiamo freddo.", "Di notte ho freddo."),
        "English says I am cold. For the feeling, Italian says Ho freddo.",
        ("cold", "freddo", "temperature"),
    ),
    Mistake(
        "IT-FEAR-001", "verb", "state", "A2",
        "Sono paura.", "Ho paura.", "I am afraid.",
        "Fear uses avere, not essere.",
        ("Hai paura?", "Il bambino ha paura.", "Non ho paura."),
        "English says I am afraid. Italian says Ho paura.",
        ("fear", "afraid", "paura"),
    ),
    Mistake(
        "IT-SLEEP-001", "verb", "state", "A2",
        "Sono sonno.", "Ho sonno.", "I am sleepy.",
        "Sleepiness uses avere, not essere.",
        ("Hai sonno?", "Abbiamo sonno.", "Il bambino ha sonno."),
        "English says I am sleepy. Italian says Ho sonno.",
        ("sleep", "sleepy", "sonno"),
    ),
    Mistake(
        "IT-NEED-001", "verb", "state", "A2",
        "Sono bisogno di acqua.", "Ho bisogno di acqua.", "I need water.",
        "Need uses avere bisogno, not essere.",
        ("Ho bisogno di aiuto.", "Hai bisogno di un taxi?", "Abbiamo bisogno di tempo."),
        "English says I need. Italian says Ho bisogno di.",
        ("need", "bisogno"),
    ),
    Mistake(
        "IT-RIGHT-001", "verb", "state", "A2",
        "Sono ragione.", "Ho ragione.", "I am right.",
        "Being right uses avere ragione.",
        ("Hai ragione.", "Non ho ragione.", "Lei ha ragione."),
        "English says I am right. Italian says Ho ragione.",
        ("right", "ragione"),
    ),
    Mistake(
        "IT-ART-001", "article", "article", "A1",
        "La problema è grande.", "Il problema è grande.", "The problem is big.",
        "Problema is masculine: il problema.",
        ("Un problema.", "Questo problema.", "I problemi sono due."),
        "English says the problem. Italian says Il problema.",
        ("article", "problema", "problem"),
    ),
    Mistake(
        "IT-AGR-001", "agreement", "agreement", "A1",
        "Una ragazzo arriva.", "Un ragazzo arriva.", "A boy arrives.",
        "Ragazzo is masculine: un ragazzo.",
        ("Un amico.", "Il ragazzo.", "Due ragazzi."),
        "English says a boy. Italian says Un ragazzo.",
        ("agreement", "ragazzo", "boy", "gender"),
    ),
    Mistake(
        "IT-AGR-002", "agreement", "agreement", "A1",
        "I ragazzo giocano.", "I ragazzi giocano.", "The boys play.",
        "A masculine plural ends in i: i ragazzi.",
        ("Gli amici arrivano.", "I libri sono qui.", "Due ragazzi."),
        "English says the boys. Italian says I ragazzi.",
        ("agreement", "plural", "ragazzi"),
    ),
    Mistake(
        "IT-LIKE-001", "structure", "piace", "A1",
        "A me piace pizza.", "Mi piace la pizza.", "I like pizza.",
        "Piace needs the article: la pizza.",
        ("Mi piace il caffè.", "Mi piacciono le mele.", "Ti piace la pasta?"),
        "English says I like pizza. Italian says Mi piace la pizza.",
        ("piace", "like", "pizza", "structure"),
    ),
    Mistake(
        "IT-LIKE-002", "structure", "piace", "A1",
        "Io piaccio la pizza.", "Mi piace la pizza.", "I like pizza.",
        "The food is the subject: mi piace.",
        ("Mi piace il gelato.", "Ti piace Roma?", "Ci piace il mare."),
        "English says I like pizza. Italian says Mi piace la pizza.",
        ("piace", "like", "pizza"),
    ),
    Mistake(
        "IT-CONJ-001", "conjugation", "conjugation", "A1",
        "Tu ha fame.", "Tu hai fame.", "You are hungry.",
        "Tu takes hai, not ha.",
        ("Tu hai sete.", "Tu hai un libro.", "Tu hai ragione."),
        "English says you are hungry. Italian says Tu hai fame.",
        ("conjugation", "hai", "tu"),
    ),
    Mistake(
        "IT-CONJ-002", "conjugation", "conjugation", "A1",
        "Loro va a casa.", "Loro vanno a casa.", "They go home.",
        "Loro takes vanno, not va.",
        ("Loro hanno fame.", "Noi andiamo.", "Voi andate."),
        "English says they go home. Italian says Loro vanno a casa.",
        ("conjugation", "vanno", "loro"),
    ),
    Mistake(
        "IT-PREP-001", "preposition", "preposition", "A1",
        "Vado a Italia.", "Vado in Italia.", "I go to Italy.",
        "A country uses in, not a.",
        ("Vivo in Francia.", "Andiamo in Spagna.", "Lui è in Italia."),
        "English says to Italy. Italian says in Italia.",
        ("preposition", "italia", "country", "in"),
    ),
    Mistake(
        "IT-PREP-002", "preposition", "preposition", "B1",
        "Dipende di te.", "Dipende da te.", "It depends on you.",
        "Dipendere uses da, not di.",
        ("Dipende dal tempo.", "Dipende da Marco.", "Non dipende da me."),
        "English says depends on you. Italian says Dipende da te.",
        ("preposition", "dipende", "depend"),
    ),
    Mistake(
        "IT-PHOTO-001", "expression", "expression", "A2",
        "Prendo una foto.", "Faccio una foto.", "I take a photo.",
        "A photo uses fare, not prendere.",
        ("Facciamo una foto.", "Puoi fare una foto?", "Ho fatto una foto."),
        "English says take a photo. Italian says Faccio una foto.",
        ("photo", "foto", "picture", "expression"),
    ),
    Mistake(
        "IT-MEAL-001", "expression", "expression", "A2",
        "Prendo la colazione.", "Faccio colazione.", "I have breakfast.",
        "Breakfast uses fare colazione.",
        ("Faccio colazione alle otto.", "Facciamo colazione.", "Hai fatto colazione?"),
        "English says have breakfast. Italian says Faccio colazione.",
        ("breakfast", "colazione", "meal"),
    ),
    Mistake(
        "IT-PRON-001", "pronoun", "pronoun", "A2",
        "Ho detto lui la verità.", "Gli ho detto la verità.", "I told him the truth.",
        "Tell him uses gli, not lui alone.",
        ("Gli parlo.", "Le ho detto di sì.", "Gli telefono stasera."),
        "English says I told him. Italian says Gli ho detto.",
        ("pronoun", "lui", "gli", "clitic"),
    ),
    Mistake(
        "IT-TENSE-001", "tense", "tense", "A2",
        "Ieri vado al mercato.", "Ieri sono andato al mercato.", "Yesterday I went to the market.",
        "Ieri needs the past, not vado.",
        ("Ieri ho mangiato.", "Ieri siamo usciti.", "Ieri ha piovuto."),
        "English says yesterday I went. Italian says Ieri sono andato.",
        ("tense", "ieri", "past", "yesterday"),
    ),
    Mistake(
        "IT-WORD-001", "vocabulary", "false-friend", "B1",
        "Lui è sensibile.", "Lui è ragionevole.", "He is sensible.",
        "Sensibile means sensitive, not sensible.",
        ("Una persona sensibile.", "Lui è ragionevole.", "È una scelta sensata."),
        "English sensible is not Italian sensibile.",
        ("sensibile", "sensible", "sensitive", "false"),
    ),
)


_RANK = {"A1": 1, "A2": 2, "B1": 3, "B2": 4}
_BROAD = {"", "common", "common mistakes", "mistakes", "beginner", "beginner mistakes", "what not to say"}


def level_rank(level: str) -> int:
    token = "".join(char for char in level.upper() if char.isalnum())
    for name in ("C2", "C1", "B2", "B1", "A2", "A1"):
        if token.startswith(name):
            return _RANK.get(name, 1)
    return 1


def fits_level(mistake: Mistake, level: str) -> bool:
    """A1 stays with A1. A higher level may use that level and the one below."""
    rank = level_rank(level)
    item = _RANK.get(mistake.level, 1)
    if rank <= 1:
        return item <= 1
    return item <= rank and item >= rank - 1


def topic_is_broad(topic: str) -> bool:
    return " ".join(topic.split()).casefold() in _BROAD


def matches_topic(mistake: Mistake, topic: str) -> bool:
    text = " ".join(topic.split()).casefold()
    if not text or topic_is_broad(topic):
        return False
    hay = " ".join((mistake.category, mistake.pattern, *mistake.keywords)).casefold()
    return any(word in hay.split() or word in hay for word in text.split() if len(word) > 2)


def select_mistakes(topic: str, level: str, count: int, seen: set[str] | None = None) -> list[Mistake]:
    """Distinct verified mistakes. A broad lesson does not repeat one pattern."""
    seen = seen or set()
    count = max(1, count)
    pool = [item for item in LIBRARY if fits_level(item, level)] or list(LIBRARY)
    named = [item for item in pool if matches_topic(item, topic)]
    group = named or pool
    spread = not named
    unseen = [item for item in group if item.id not in seen]
    source = unseen or group
    if spread:
        seen_patterns = {item.pattern for item in LIBRARY if item.id in seen}
        fresh = [item for item in source if item.pattern not in seen_patterns]
        if fresh:
            source = fresh
    chosen: list[Mistake] = []
    used: set[str] = set()
    for item in source:
        if spread and item.pattern in used:
            continue
        chosen.append(item)
        used.add(item.pattern)
        if len(chosen) == count:
            return chosen
    for item in source:
        if item in chosen:
            continue
        chosen.append(item)
        if len(chosen) == count:
            break
    return chosen
