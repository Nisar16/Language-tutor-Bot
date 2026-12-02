"""A picture of the two people in the place the dialogue is about.

A coffee order is a barista and a customer at a café, not a cup by itself.
A table order is a waiter and a customer, with the restaurant behind them.
Two friends, a family, or two ordinary people keep those roles. They are not turned into staff.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from language_tutor.schema import Lesson, Line

_IMAGE_MODELS = (
    "gemini-2.5-flash-image",
    "gemini-3.1-flash-image",
)
_CASTS = Path(__file__).resolve().parent / "assets" / "dialogue"

@dataclass(frozen=True)
class Scene:
    key: str
    title: str
    query: str
    people: str
    background: str
    words: tuple[str, ...]


# The words are counted in the spoken lines. A title match is weaker than a line match.
SCENES = (
    Scene("gym", "A gym", "two people training in a gym", "the same young woman and the same young man training together", "a gym, with equipment behind them", ("palestra", "gym", "allenamento", "workout")),
    Scene("beach", "The beach", "two people at the beach", "the same young woman and the same young man at the seaside", "a sunny beach behind them", ("spiaggia", "mare", "beach", "nuoto")),
    Scene("formal", "A formal evening", "two people dressed for a formal evening", "the same young woman and the same young man dressed for the evening", "a formal room behind them", ("matrimonio", "elegante", "cravatta", "wedding")),
    Scene("cafe", "A café", "barista customer cafe counter", "the same young woman behind the counter as the barista and the same young man standing in front as the customer", "an Italian café, with the coffee machine, cups, and the café room behind them", ("caffè", "caffe", "cappuccino", "cornetto", "barista", "coffee", "espresso", "cafe", "caffetteria")),
    Scene("restaurant", "A restaurant", "waiter customer restaurant", "the same young woman, serving as the waiter, and the same young man seated as the customer", "an Italian restaurant, with other tables, chairs, and warm lights behind them", ("pizza", "menù", "menu", "cameriere", "ristorante", "tavolo", "waiter", "pasta", "conto")),
    Scene("shop", "A clothing shop", "shop assistant customer clothing shop", "a shop assistant and a customer", "an Italian clothing shop, with racks of clothes behind them", ("vestito", "taglia", "camicia", "scarpe", "negozio", "clothes", "size", "shirt", "jacket")),
    Scene("supermarket", "A supermarket", "shopper supermarket aisle staff", "a shopper and a supermarket worker", "an Italian supermarket aisle, with shelves of products behind them", ("supermercato", "corsia", "scaffale", "supermarket", "aisle")),
    Scene("station", "A railway station", "ticket clerk passenger railway station", "a ticket clerk and a passenger", "an Italian railway station, with the ticket hall and platforms behind them", ("treno", "biglietto", "binario", "stazione", "train", "ticket", "platform", "station")),
    Scene("street", "An Italian street", "two people asking directions Italian street", "two people, one asking the way and one pointing", "an Italian street, with buildings and the pavement behind them", ("dov'è", "dove", "sinistra", "destra", "dritto", "directions", "street", "left", "straight")),
    Scene("office", "An office", "two colleagues office desk", "two colleagues", "an office, with desks and windows behind them", ("ufficio", "riunione", "collega", "office", "meeting", "colleague")),
    Scene("phone", "A phone call", "person on the phone indoors", "one person holding a phone and the other person across a desk", "a quiet indoor room behind them", ("telefono", "appuntamento", "pronto", "phone", "appointment")),
    Scene("home", "At home", "two people talking in a kitchen", "two people from the same household", "an Italian home kitchen behind them", ("casa", "cucina", "famiglia", "mamma", "home", "kitchen", "family")),
    Scene("weather", "Outdoors", "two people talking outdoors square", "two people standing together", "an outdoor Italian square behind them", ("tempo", "piove", "pioggia", "ombrello", "cappotto", "sole", "weather", "rain", "umbrella", "sunny")),
    Scene("help", "Asking for help", "person asking for help Italian street", "one person asking for help and another person listening", "an Italian street behind them", ("aiuto", "problema", "perso", "help", "problem", "lost")),
    Scene("greeting", "Meeting someone", "two people greeting Italian street", "two people meeting and greeting each other", "an Italian street behind them", ("ciao", "piacere", "mi chiamo", "come ti chiami", "come stai", "hello", "my name")),
)


@dataclass(frozen=True)
class Context:
    """One reading of the talk. The people, the room, and the clothes all use this."""

    place: str
    roles: str


def context_for(lesson: Lesson) -> Context:
    """Who they are and where they are, taken from what they actually do."""
    text = _spoken(lesson)
    return Context(_place(lesson, text), _roles(text))


def scene_for(lesson: Lesson) -> Scene:
    """The room in that reading. A food they only mention does not move the room."""
    key = context_for(lesson).place
    for scene in SCENES:
        if scene.key == key:
            return scene
    return Scene(
        "talk",
        "The conversation",
        "two people talking Italian street",
        "two people talking face to face",
        "an Italian street behind them",
        (),
    )


def picture_brief(lesson: Lesson) -> str:
    """Who is in the frame, and the room behind them. Both have to be visible."""
    scene = scene_for(lesson)
    bond = bond_for(lesson)
    people = _people(scene, bond)
    return (
        "A still from a colorful 2D animated film. "
        f"{people.capitalize()}. "
        "Both people are fully visible from head to waist and are looking at each other. "
        f"The background is {scene.background}. "
        f"{outfits(lesson)} "
        f"{_action(_spoken(lesson), bond)} "
        "No text, no watermark, no logo, no collage."
    )


def scene_photo(lesson: Lesson, cache: Path) -> Image.Image | None:
    """The two people in that place. A picture made for this exact talk is reused."""
    brief = picture_brief(lesson)
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / f"{hashlib.sha1(brief.encode('utf-8')).hexdigest()[:16]}.jpg"
    if path.is_file():
        try:
            return Image.open(path).convert("RGB")
        except OSError:
            path.unlink(missing_ok=True)
    ready = cast_photo(picture_key(lesson))
    if ready is not None:
        return ready
    if _generate(brief, path):
        try:
            return Image.open(path).convert("RGB")
        except OSError:
            return None
    return None


def cast_photo(key: str) -> Image.Image | None:
    """The made picture for this place: both people, and the room behind them."""
    return _open(_CASTS / f"{key}.jpg") or _open(_CASTS / f"{key}-1.jpg")


_BEAT_LABEL = {
    "greet": "They meet",
    "ask": "A question",
    "talk": "They talk",
    "order": "The order",
    "point": "The way",
    "serve": "Here it is",
    "price": "The price",
    "thanks": "Thank you",
    "bye": "Goodbye",
}


def moment_for(line: Line) -> str:
    """What this line is doing, so the picture can change with the talk."""
    text = f"{line.target} {line.learner} {line.learning_point}".lower()
    food = _any(text, ("vorrei", "pizza", "caffè", "caffe", "cappuccino", "cornetto", "menu", "menù"))
    asking = _any(text, ("qual", "quale", "dove", "quando", "quanto", "scusi"))
    if _any(text, ("euro", "costa", "conto", "prezzo")) or "price" in text:
        return "price"
    if _any(text, ("arrivederci", "goodbye")) or _has(text, "a dopo") or _has(text, "buona giornata"):
        return "bye"
    if _any(text, ("buongiorno", "buonasera", "ciao", "piacere", "hello", "mi chiamo", "come ti chiami", "come stai")) and not food and not asking:
        return "greet"
    if _any(text, ("dritto", "sinistra", "destra", "straight")):
        return "point"
    if asking or "binario" in text or "?" in text:
        return "ask"
    if _any(text, ("grazie", "thank", "prego")) and not food:
        return "thanks"
    if _any(text, ("ecco",)) or "here you" in text:
        return "serve"
    if food or _any(text, ("desidera", "tavolo")) or "would like" in text:
        return "order"
    if _any(text, ("dritto", "sinistra", "destra", "straight")):
        return "point"
    if _any(text, ("dove", "quanto", "scusi", "where")):
        return "ask"
    return "talk"


def choose_beat(moment: str, previous: int | None, count: int) -> int:
    """The frame for this moment. A later order shows the food, not the greeting again."""
    if count <= 0:
        return 0
    if moment == "bye":
        want = count - 1
    elif moment == "thanks":
        want = max(0, count - 2)
    elif moment == "price":
        want = min(1, count - 1)
    elif moment == "point":
        want = min(1, count - 1)
    elif moment == "serve" or (moment == "order" and previous not in {None, 0}):
        want = min(2, count - 1)
    elif moment == "ask":
        want = min(1, count - 1)
    elif moment == "greet":
        want = 0
    else:
        want = min(1, count - 1)
    if previous is not None and want == previous and previous + 1 < count:
        return previous + 1
    return want


def picture_key(lesson: Lesson) -> str:
    """The picture for this exact reading. Staff clothes only when someone is working."""
    place = scene_for(lesson).key
    roles = bond_for(lesson)
    kind = dress_key(lesson)
    folder = _DRESS_FOLDERS.get(kind, "")
    if folder and not (kind == "rain" and roles == "service") and _beat_count(folder):
        return folder
    if roles == "service" and place in _SERVICE_PLACES:
        return place
    if roles == "family" and place in {"home", "talk"} and _beat_count("home"):
        return "home"
    if roles == "colleagues" and place in {"office", "talk"} and _beat_count("office"):
        return "office"
    if roles in {"friends", "peers"} and _beat_count(f"{place}-friends"):
        return f"{place}-friends"
    if place in _PEER_PLACES and _beat_count(place):
        return place
    if roles == "strangers" and _beat_count("street"):
        return "street"
    if _beat_count("talk"):
        return "talk"
    return place


def bond_for(lesson: Lesson) -> str:
    """How these two people know each other. A staff role needs a real service line."""
    return context_for(lesson).roles


def turn_picture(lesson: Lesson, line: Line, previous: int | None) -> tuple[Image.Image | None, str, int]:
    """The animated frame for this line, plus a short label for that moment."""
    scene = scene_for(lesson)
    key = picture_key(lesson)
    moment = moment_for(line)
    count = _beat_count(key)
    if count <= 0:
        return cast_photo(key) or cast_photo(scene.key), scene.title, -1
    beat = choose_beat(moment, previous if previous is not None and previous >= 0 else None, count)
    image = _open(_CASTS / f"{key}-{beat + 1}.jpg") or cast_photo(key) or cast_photo(scene.key)
    return image, _BEAT_LABEL.get(moment, scene.title), beat


def _beat_count(key: str) -> int:
    count = 0
    while (_CASTS / f"{key}-{count + 1}.jpg").is_file():
        count += 1
    return count


def _open(path: Path) -> Image.Image | None:
    if not path.is_file():
        return None
    try:
        return Image.open(path).convert("RGB")
    except OSError:
        return None


def _any(text: str, words: tuple[str, ...]) -> bool:
    return any(_has(text, word) for word in words)


def _spoken(lesson: Lesson) -> str:
    return " ".join(f"{line.target} {line.learner} {line.learning_point}" for line in lesson.lines).lower()


_SERVICE_PLACES = {"cafe", "restaurant", "shop", "supermarket", "station"}
_PEER_PLACES = {"home", "office", "street", "greeting", "talk", "weather", "help", "phone"}

_CLOTHES = ("taglia", "camicia", "scarpe", "giacca", "vestito", "jacket", "shirt", "talla", "chaqueta")
_STAFF = (
    "conto", "cameriere", "barista", "scontrino", "taglia", "biglietto",
    "desidera", "desidero", "cuenta", "camarero", "talla", "billete", "probar",
    "addition", "serveur", "taille", "rechnung", "kellner", "fahrkarte", "größe", "anprobieren",
    "waiter", "the bill", "try it on", "how much", "quanto costa", "cuanto cuesta", "cuánto cuesta",
    "looking for", "busco", "cerco",
)
_ORDER = ("vorrei", "je voudrais", "would like", "ich hätte", "quisiera")
_FRIENDS = (
    "andiamo", "stasera", "insieme", "amico", "amica", "ti va", "usciamo", "ci vediamo",
    "che fai", "volentieri", "let's", "tonight", "together", "friend",
    "vamos", "quedamos", "amigo", "amiga", "ensemble", "ce soir",
    "zusammen", "heute abend", "freund",
)
_FAMILY = (
    "mamma", "papà", "papa", "fratello", "sorella", "famiglia", "nonna", "nonno",
    "mamá", "madre", "padre", "mère", "mutter", "family", "familia",
)
_WORK = ("ufficio", "riunione", "collega", "oficina", "reunión", "bureau", "büro", "office", "meeting", "colleague")
_STRANGER = ("scusi", "mi scusi", "dov'è", "excuse me", "où est", "entschuldigung", "wo ist", "perdido", "lost", "directions")

_BOND_PEOPLE = {
    "friends": "the same young woman and the same young man as two friends, neither of them staff",
    "family": "the same young woman and the same young man as two people from the same household",
    "colleagues": "the same young woman and the same young man as two colleagues",
    "strangers": "the same young woman and the same young man as two ordinary people who just met",
    "peers": "the same young woman and the same young man as two ordinary people",
}


_GYM = ("palestra", "gym", "allenamento", "workout")
_BEACH = ("spiaggia", "mare", "beach", "nuoto")
_RAIN = ("piove", "pioggia", "ombrello", "cappotto", "rain", "umbrella", "freddo", "inverno")
_FORMAL = ("matrimonio", "elegante", "cravatta", "wedding", "gala")
_DRESS_FOLDERS = {"gym": "gym", "beach": "beach", "formal": "formal", "rain": "weather-rain"}


def dress_key(lesson: Lesson) -> str:
    """Clothes that replace the usual outfit. A jacket in a shop is not a formal evening."""
    text = f"{_spoken(lesson)} {lesson.topic} {lesson.setting}".lower()
    if _hits(text, _GYM):
        return "gym"
    if _hits(text, _BEACH):
        return "beach"
    if _hits(text, _RAIN) and not _hits(text, _CLOTHES):
        return "rain"
    if _hits(text, _FORMAL) and not _hits(text, _CLOTHES) and bond_for(lesson) != "service":
        return "formal"
    return ""


def _place(lesson: Lesson, text: str) -> str:
    """The room. What they do beats the setting. A food they only name does not count."""
    blob = f"{text} {lesson.topic} {lesson.setting}".lower()
    if _hits(blob, _GYM):
        return "gym"
    if _hits(blob, _BEACH):
        return "beach"
    if _hits(text, _RAIN) and not _hits(text, _CLOTHES):
        return "weather"
    if _hits(blob, _FORMAL) and not _hits(text, _CLOTHES) and not _hits(text, _STAFF):
        return "formal"
    done = _place_from_actions(text)
    named = _place_named(lesson.setting) or _place_named(lesson.topic)
    if done and named and done != named:
        return done
    return done or named or "talk"


def _place_from_actions(text: str) -> str:
    coffee = _hits(text, ("caffè", "caffe", "café", "cappuccino", "cornetto", "espresso", "coffee", "banco"))
    dining = _hits(text, ("menù", "menu", "cameriere", "conto", "ristorante", "trattoria"))
    if _hits(text, ("tavolo",)) and not coffee:
        dining += 1
    meal = _hits(text, ("pizza", "pasta")) and _hits(text, _ORDER)
    if coffee and not dining and not meal:
        return "cafe"
    if dining or meal:
        return "restaurant"
    if coffee:
        return "cafe"
    if _hits(text, _CLOTHES) or _hits(text, ("negozio", "boutique", "probar", "try it on")):
        return "shop"
    if _hits(text, ("biglietto", "binario", "stazione", "treno", "ticket", "platform", "train", "station")):
        return "station"
    if _hits(text, ("supermercato", "supermarket", "corsia", "aisle")):
        return "supermarket"
    if _hits(text, _WORK):
        return "office"
    if _hits(text, _FAMILY) or _hits(text, ("casa", "cucina", "kitchen", "home")):
        return "home"
    if _hits(text, ("dritto", "sinistra", "destra", "dov'è", "straight", "directions")):
        return "street"
    return ""


def _place_named(text: str) -> str:
    lowered = text.lower()
    if _hits(lowered, ("caffè", "caffe", "café", "cafe", "bar", "coffee")):
        return "cafe"
    if _hits(lowered, ("ristorante", "restaurant", "trattoria", "pizzeria")):
        return "restaurant"
    if _hits(lowered, ("negozio", "shop", "boutique")):
        return "shop"
    if _hits(lowered, ("stazione", "station", "platform")):
        return "station"
    if _hits(lowered, ("supermercato", "supermarket")):
        return "supermarket"
    if _hits(lowered, ("ufficio", "office")):
        return "office"
    if _hits(lowered, ("casa", "cucina", "kitchen", "home")):
        return "home"
    if _hits(lowered, ("strada", "street", "piazza")):
        return "street"
    return ""


def _roles(text: str) -> str:
    """Friends need mutual informal speech. Staff needs a person who is working."""
    friends = _hits(text, _FRIENDS) or _has(text, "tu") or _has(text, "vuoi") or _has(text, "tuo") or _has(text, "tua")
    staff = _hits(text, _STAFF)
    if _hits(text, _FAMILY) and not staff:
        return "family"
    if _hits(text, _WORK) and not staff:
        return "colleagues"
    if staff and friends:
        clerk = _hits(text, ("desidera", "desidero", "cameriere", "barista", "conto", "scontrino", "taglia", "biglietto", "waiter"))
        return "service" if clerk else "friends"
    if staff or (_hits(text, _ORDER) and not friends):
        return "service"
    if friends:
        return "friends"
    if _hits(text, _STRANGER):
        return "strangers"
    return "peers"


def outfits(lesson: Lesson) -> str:
    """What each person wears. Both follow the place and the talk."""
    kind = dress_key(lesson)
    bond = bond_for(lesson)
    place = scene_for(lesson).key
    if kind == "gym":
        return "The woman wears a fitted athletic top and leggings. The man wears a t-shirt and shorts. Neither wears a jacket or an apron."
    if kind == "beach":
        return "The woman wears a light summer dress. The man wears a light open shirt. Neither wears a coat or an apron."
    if kind == "formal":
        return "The woman wears a simple evening dress. The man wears a collared shirt. Neither wears a zip jacket or an apron."
    if kind == "rain":
        return "The woman wears a belted coat. The man wears a dark raincoat. Both are dressed for the rain, and neither wears an apron."
    if bond == "service" and place == "cafe":
        return "The woman wears a cream shirt and a charcoal apron, as the barista. The man wears a navy jacket, as the customer."
    if bond == "service" and place == "restaurant":
        return "The woman wears a shirt and a charcoal apron, as the waiter. The man wears a navy jacket, seated as the customer."
    if bond == "service" and place == "shop":
        return "The woman wears a shop apron over a warm shirt. The man wears a navy jacket, as the customer."
    if bond == "service" and place == "station":
        return "The woman wears a station uniform. The man wears a navy jacket and carries a bag, as the passenger."
    if bond == "service" and place == "supermarket":
        return "The woman wears a supermarket uniform. The man wears a navy jacket, as the shopper."
    if bond == "family" or place == "home":
        return "Both wear relaxed clothes for home. The man wears a simple shirt. A kitchen apron appears only if they are cooking."
    if bond == "colleagues" or place == "office":
        return "The woman wears a blouse. The man wears a collared shirt. Both look ready for work, and neither wears an apron."
    if bond == "friends" and place == "cafe":
        return "The woman wears a blouse and a skirt. The man wears a navy jacket. Both sit at a café table as friends. Neither wears an apron, and neither stands behind the counter."
    if bond == "friends" and place == "restaurant":
        return "The woman wears a blouse. The man wears a navy jacket. Both sit at a restaurant table as friends. Neither wears an apron."
    if bond == "friends" and place == "shop":
        return "The woman wears a blouse. The man wears a navy jacket. Both are customers looking at clothes. Neither wears a shop apron."
    if bond == "friends":
        return "The woman wears a blouse and a skirt. The man wears a navy jacket. Both are dressed as friends, and neither wears an apron or a uniform."
    return "Both wear everyday clothes that fit this place. Neither wears a uniform unless one of them is working."


def _people(scene: Scene, bond: str) -> str:
    if bond == "service" or bond not in _BOND_PEOPLE or scene.key in {"gym", "beach", "formal", "weather"}:
        return scene.people
    return _BOND_PEOPLE[bond]


def _hits(text: str, words: tuple[str, ...]) -> int:
    return sum(1 for word in words if _has(text, word))


def _action(spoken: str, bond: str = "service") -> str:
    if bond == "friends":
        return "They are friends in the middle of this conversation, not a worker and a customer."
    if bond == "family":
        return "They are family talking together, not a worker and a customer."
    if bond == "colleagues":
        return "They are colleagues talking together, not a worker and a customer."
    if bond in {"strangers", "peers"}:
        return "They are two ordinary people talking face to face, not a worker and a customer."
    if _has(spoken, "pizza"):
        return "The customer is ordering a pizza from the waiter."
    if any(_has(spoken, word) for word in ("caffè", "caffe", "coffee", "cappuccino", "espresso")):
        return "The customer is ordering a coffee from the barista."
    if any(_has(spoken, word) for word in ("biglietto", "ticket", "treno", "train")):
        return "The passenger is buying a train ticket from the clerk."
    if any(_has(spoken, word) for word in ("vestito", "camicia", "scarpe", "clothes", "shirt", "giacca", "chaqueta", "jacket")):
        return "The customer is looking at clothes with the assistant."
    return "They are in the middle of the conversation."


def _generate(brief: str, path: Path) -> bool:
    """Draw the two people in that room. The key stays in the environment."""
    from language_tutor.env_file import load_env

    root = Path(__file__).resolve().parents[2]
    load_env(root / ".env")
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return False
    body = json.dumps(
        {
            "contents": [{"role": "user", "parts": [{"text": brief}]}],
            "generationConfig": {"responseModalities": ["IMAGE"]},
        }
    ).encode("utf-8")
    for model in _IMAGE_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        request = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", "x-goog-api-key": key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        encoded = _image_data(payload)
        if not encoded:
            continue
        try:
            raw = base64.b64decode(encoded)
        except ValueError:
            continue
        path.write_bytes(raw)
        try:
            with Image.open(path) as image:
                image.verify()
        except OSError:
            path.unlink(missing_ok=True)
            continue
        path.with_suffix(".json").write_text(
            json.dumps({"source": "generated", "model": model, "brief": brief}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return True
    return False


def _image_data(payload: dict) -> str:
    for candidate in payload.get("candidates") or []:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            data = str(inline.get("data") or "")
            if data:
                return data
    return ""


def _has(text: str, word: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text) is not None
