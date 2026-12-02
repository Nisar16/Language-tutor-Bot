"""An English line for an Italian example that arrived without one.

The card always shows both languages. When the lesson stored only the Italian
sentence, the everyday words are turned into a short English line. A sentence
that already has a translation is left as it is.
"""

from __future__ import annotations

import re
import unicodedata


def pair_example(example: str, target: str, gloss: str) -> tuple[str, str]:
    """Italian sentence and its English line."""
    italian, _, english = " ".join(example.split()).partition("||")
    italian = italian.strip()
    english = english.strip()
    if not italian:
        return "", ""
    if not english:
        english = _plain_english(italian, target, gloss)
    return italian, english


def _plain_english(italian: str, target: str, gloss: str) -> str:
    raw = re.findall(r"[^\s]+", italian)
    pieces: list[str] = []
    index = 0
    while index < len(raw):
        word, comma, mark = _split_token(raw[index])
        key = _key(word)
        if key == "non" and index + 1 < len(raw):
            nxt, nxt_comma, nxt_mark = _split_token(raw[index + 1])
            verb = _VERBS.get(_key(nxt))
            if verb:
                pieces.append(verb + " not" + ("," if nxt_comma else ""))
                if nxt_mark:
                    pieces.append(nxt_mark)
                index += 2
                continue
        if key in _DEGREE and index + 1 < len(raw):
            nxt, nxt_comma, nxt_mark = _split_token(raw[index + 1])
            describing = _ADJECTIVES.get(_key(nxt))
            if describing:
                pieces.append(_DEGREE[key] + " " + describing + ("," if nxt_comma else ""))
                if nxt_mark:
                    pieces.append(nxt_mark)
                index += 2
                continue
        said = "is" if word.casefold() in {"è", "é"} else _LEXICON.get(key)
        if said is None and key == _key(target):
            said = gloss.split("/")[0].strip()
        if not said:
            return ""
        pieces.append(said + ("," if comma else ""))
        if mark:
            pieces.append(mark)
        index += 1
    text = ""
    for piece in pieces:
        if piece in ".!?":
            text = text.rstrip() + piece
        elif text:
            text += " " + piece
        else:
            text = piece
    if not text:
        return ""
    return text[0].upper() + text[1:]


def _split_token(token: str) -> tuple[str, bool, str]:
    mark = token[-1] if token and token[-1] in ".!?" else ""
    body = token[:-1] if mark else token
    comma = body.endswith(",")
    word = body[:-1] if comma else body
    return word, comma, mark


def _key(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in normalized if not unicodedata.combining(char))
    return "".join(char for char in plain.casefold() if char.isalpha() or char == "'")


_VERBS = {
    "sono": "I am",
    "sei": "you are",
    "e": "is",
    "siamo": "we are",
    "siete": "you are",
    "ho": "I have",
    "hai": "you have",
    "ha": "has",
    "vado": "I go",
    "vai": "you go",
    "va": "goes",
    "posso": "I can",
    "puoi": "you can",
    "puo": "can",
    "voglio": "I want",
    "vuoi": "you want",
    "vuole": "wants",
    "faccio": "I do",
    "fai": "you do",
    "fa": "does",
    "mangio": "I eat",
    "bevo": "I drink",
    "prendo": "I take",
    "leggo": "I read",
    "dormo": "I sleep",
    "riposo": "I rest",
    "vorrei": "I would like",
    "arrivo": "I arrive",
    "arrivi": "you arrive",
    "arriva": "arrives",
    "arriviamo": "we arrive",
    "parto": "I leave",
    "parti": "you leave",
    "parte": "leaves",
    "esco": "I go out",
    "esci": "you go out",
    "esce": "goes out",
    "resto": "I stay",
    "entro": "I come in",
    "chiamo": "I call",
    "chiama": "calls",
    "parlo": "I speak",
    "parla": "speaks",
    "abito": "I live",
    "vivo": "I live",
}

_LEXICON = {
    **_VERBS,
    "il": "the",
    "lo": "the",
    "la": "the",
    "i": "the",
    "gli": "the",
    "le": "the",
    "un": "a",
    "uno": "a",
    "una": "a",
    "di": "of",
    "a": "to",
    "da": "from",
    "in": "in",
    "con": "with",
    "su": "on",
    "per": "for",
    "e": "and",
    "o": "or",
    "ma": "but",
    "non": "not",
    "che": "that",
    "io": "I",
    "tu": "you",
    "lui": "he",
    "lei": "she",
    "noi": "we",
    "voi": "you",
    "qui": "here",
    "li": "there",
    "ora": "now",
    "adesso": "now",
    "oggi": "today",
    "domani": "tomorrow",
    "sempre": "always",
    "mai": "never",
    "ancora": "still",
    "gia": "already",
    "molto": "very",
    "poco": "little",
    "piu": "more",
    "meno": "less",
    "tanto": "so much",
    "troppo": "too much",
    "appena": "as soon as",
    "cosi": "like this",
    "si": "yes",
    "no": "no",
    "grazie": "thank you",
    "casa": "home",
    "caffe": "coffee",
    "te": "tea",
    "acqua": "water",
    "vino": "wine",
    "pane": "bread",
    "latte": "milk",
    "zucchero": "sugar",
    "libro": "book",
    "cinema": "cinema",
    "amico": "friend",
    "amici": "friends",
    "tempo": "time",
    "giorno": "day",
    "sera": "evening",
    "mattina": "morning",
    "rumore": "noise",
    "soldi": "money",
    "letto": "bed",
    "mare": "sea",
    "film": "film",
    "pizza": "pizza",
    "pasta": "pasta",
    "stanco": "tired",
    "stanca": "tired",
    "tardi": "late",
    "pronto": "ready",
    "bello": "nice",
    "bella": "nice",
    "grande": "big",
    "piccolo": "small",
    "buono": "good",
    "buona": "good",
    "questo": "this",
    "questa": "this",
    "quello": "that",
    "quella": "that",
    "caldo": "hot",
    "calda": "hot",
    "freddo": "cold",
    "fredda": "cold",
}


_DEGREE = {
    "troppo": "too",
    "tanto": "so",
    "molto": "very",
    "poco": "a little",
}

_ADJECTIVES = {
    "caldo": "hot",
    "calda": "hot",
    "freddo": "cold",
    "fredda": "cold",
    "stanco": "tired",
    "stanca": "tired",
    "bello": "nice",
    "bella": "nice",
    "grande": "big",
    "piccolo": "small",
    "buono": "good",
    "buona": "good",
    "pronto": "ready",
    "caro": "expensive",
    "cara": "expensive",
    "lungo": "long",
    "lunga": "long",
    "difficile": "hard",
    "facile": "easy",
}
