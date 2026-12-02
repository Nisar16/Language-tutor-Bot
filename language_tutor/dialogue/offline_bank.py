"""Ready-made A1 lessons used when no language-model key is configured.

Glosses are English. A model is required for glosses in another learner language,
and for topics outside cafe, greetings, shopping, directions, and survival.
"""

from __future__ import annotations


def _pack(
    grammar: str,
    setting: str,
    vocab: list[tuple[str, str]],
    lines: list[tuple[str, str, str, str]],
    recap: list[str],
    quiz: list[tuple[str, str]],
) -> dict:
    return {
        "grammar_focus": grammar,
        "setting": setting,
        "vocabulary": vocab,
        "lines": lines,
        "recap": recap,
        "quiz": quiz,
    }


LOCALS = {
    "it": ("giulia", "Giulia", "Young woman with dark hair in a bun, white shirt, black apron.", "local_warm"),
    "de": ("lena", "Lena", "Young woman with blonde hair tied back, grey coat, red scarf.", "local_warm"),
    "es": ("lucia", "Lucía", "Young woman with curly dark hair, mustard sweater, small gold earrings.", "local_warm"),
    "fr": ("chloe", "Chloé", "Young woman with a short black bob, navy jacket, light blue scarf.", "local_warm"),
    "en": ("sam", "Sam", "Young man with short black hair, green hoodie, canvas tote bag.", "local_mid"),
}

ALEX = (
    "alex",
    "Alex",
    "Young man with short brown hair, blue jacket, and a small notebook.",
    "learner_mid",
)

TOPIC_RULES = (
    ("cafe", ("cafe", "coffee", "food", "restaurant", "order", "breakfast", "menu", "drink", "bar")),
    ("shopping", ("shop", "buy", "price", "market", "clothes", "discount")),
    ("directions", ("direction", "where", "station", "street", "map", "lost", "train")),
    ("greetings", ("greet", "hello", "name", "meet", "introduce", "goodbye")),
)

PACKS: dict[str, dict[str, dict]] = {
    "it": {
        "cafe": _pack(
            "Use vorrei to ask for something politely.",
            "a small Italian cafe counter",
            [("il caffè", "the coffee"), ("per favore", "please"), ("un cornetto", "a croissant"), ("grazie", "thank you")],
            [
                ("local", "Buongiorno! Cosa desidera?", "Good morning! What would you like?", "A polite cafe greeting."),
                ("learner", "Vorrei un caffè, per favore.", "I would like a coffee, please.", "Vorrei is the polite way to say you want something."),
                ("local", "Certo. Qualcos'altro?", "Of course. Anything else?", "Certo accepts the request."),
                ("learner", "Sì, un cornetto, grazie.", "Yes, a croissant, thank you.", "Un cornetto is a common breakfast order."),
                ("local", "Sono cinque euro.", "That is five euros.", "Prices use euro after the number."),
                ("learner", "Ecco a lei. Grazie mille!", "Here you are. Thank you very much!", "Grazie mille is stronger than grazie."),
            ],
            ["Vorrei plus the item is a polite request.", "Per favore and grazie belong in the same order.", "Sono cinque euro tells you the price."],
            [("How do you politely order a coffee?", "Vorrei un caffè, per favore."), ("How do you say thank you very much?", "Grazie mille.")],
        ),
        "greetings": _pack(
            "Introduce yourself with mi chiamo.",
            "a sunny street where two people meet",
            [("ciao", "hi"), ("mi chiamo", "my name is"), ("piacere", "nice to meet you"), ("come stai", "how are you")],
            [
                ("local", "Ciao! Come ti chiami?", "Hi! What is your name?", "Come ti chiami asks for a name."),
                ("learner", "Mi chiamo Alex. E tu?", "My name is Alex. And you?", "Mi chiamo introduces your name."),
                ("local", "Mi chiamo Giulia. Piacere.", "My name is Giulia. Nice to meet you.", "Piacere follows an introduction."),
                ("learner", "Piacere mio. Come stai?", "Nice to meet you too. How are you?", "Come stai checks how someone is."),
                ("local", "Sto bene, grazie. E tu?", "I am well, thanks. And you?", "Sto bene answers come stai."),
                ("learner", "Bene, grazie! A dopo.", "Fine, thanks! See you later.", "A dopo is a short goodbye."),
            ],
            ["Mi chiamo plus your name introduces you.", "Piacere means nice to meet you.", "Sto bene, grazie answers how are you."],
            [("How do you say your name?", "Mi chiamo Alex."), ("How do you say you are well?", "Sto bene, grazie.")],
        ),
        "shopping": _pack(
            "Ask a price with quanto costa.",
            "a small shop counter",
            [("quanto costa", "how much does it cost"), ("caro", "expensive"), ("uno sconto", "a discount"), ("lo prendo", "I will take it")],
            [
                ("learner", "Quanto costa questo?", "How much does this cost?", "Quanto costa asks the price."),
                ("local", "Costa dieci euro.", "It costs ten euros.", "Costa introduces the price."),
                ("learner", "È troppo caro.", "It is too expensive.", "Caro means expensive."),
                ("learner", "Posso avere uno sconto?", "Can I have a discount?", "Uno sconto is a discount."),
                ("local", "Va bene, otto euro.", "All right, eight euros.", "Va bene accepts the new price."),
                ("learner", "Perfetto. Lo prendo.", "Perfect. I will take it.", "Lo prendo closes the purchase."),
            ],
            ["Quanto costa asks the price.", "Troppo caro says it costs too much.", "Lo prendo means you will buy it."],
            [("How do you ask the price?", "Quanto costa questo?"), ("How do you say you will take it?", "Lo prendo.")],
        ),
        "directions": _pack(
            "Ask where a place is with dov'è.",
            "a street corner near a station",
            [("dov'è", "where is"), ("dritto", "straight ahead"), ("a sinistra", "on the left"), ("a piedi", "on foot")],
            [
                ("learner", "Scusi, dov'è la stazione?", "Excuse me, where is the station?", "Dov'è asks where something is."),
                ("local", "È dritto, poi a sinistra.", "It is straight ahead, then left.", "Dritto and a sinistra give the route."),
                ("learner", "È lontano?", "Is it far?", "Lontano asks about distance."),
                ("local", "No, cinque minuti a piedi.", "No, five minutes on foot.", "A piedi means on foot."),
                ("learner", "Grazie mille!", "Thank you very much!", "Grazie mille thanks the helper."),
                ("local", "Prego. Buona giornata!", "You are welcome. Have a good day!", "Prego answers thanks."),
            ],
            ["Dov'è la stazione asks for the station.", "Dritto, then a sinistra, gives the turn.", "A piedi means you can walk there."],
            [("How do you ask where the station is?", "Dov'è la stazione?"), ("How do you say on the left?", "A sinistra.")],
        ),
        "survival": _pack(
            "Use a few polite words before a longer conversation.",
            "two people facing each other on a plain background",
            [("ciao", "hi"), ("per favore", "please"), ("grazie", "thank you"), ("arrivederci", "goodbye")],
            [
                ("local", "Ciao!", "Hi!", "Ciao is an informal hello."),
                ("learner", "Buongiorno.", "Good morning.", "Buongiorno is a polite daytime hello."),
                ("local", "Per favore.", "Please.", "Per favore softens a request."),
                ("learner", "Grazie.", "Thank you.", "Grazie thanks someone."),
                ("local", "Prego.", "You are welcome.", "Prego answers grazie."),
                ("learner", "Arrivederci!", "Goodbye!", "Arrivederci is a polite goodbye."),
            ],
            ["Ciao and buongiorno both say hello.", "Per favore and grazie make a request polite.", "Arrivederci ends the talk."],
            [("How do you say please?", "Per favore."), ("How do you say goodbye?", "Arrivederci.")],
        ),
    },
    "de": {
        "cafe": _pack(
            "Use ich möchte to order politely.",
            "a small German cafe counter",
            [("der Kaffee", "the coffee"), ("bitte", "please"), ("das Croissant", "the croissant"), ("danke", "thank you")],
            [
                ("local", "Guten Morgen! Was möchten Sie?", "Good morning! What would you like?", "Was möchten Sie opens an order."),
                ("learner", "Ich möchte einen Kaffee, bitte.", "I would like a coffee, please.", "Ich möchte is a polite request."),
                ("local", "Gerne. Sonst noch etwas?", "With pleasure. Anything else?", "Sonst noch etwas offers more."),
                ("learner", "Ja, ein Croissant, danke.", "Yes, a croissant, thank you.", "Ein Croissant adds a second item."),
                ("local", "Das macht fünf Euro.", "That comes to five euros.", "Das macht states the total."),
                ("learner", "Hier, bitte. Vielen Dank!", "Here you are. Thank you very much!", "Vielen Dank is stronger than danke."),
            ],
            ["Ich möchte plus the item orders politely.", "Bitte and danke belong in the same order.", "Das macht fünf Euro is the total."],
            [("How do you order a coffee?", "Ich möchte einen Kaffee, bitte."), ("How do you say thank you very much?", "Vielen Dank.")],
        ),
        "greetings": _pack(
            "Introduce yourself with ich heiße.",
            "a street where two people meet",
            [("hallo", "hello"), ("ich heiße", "my name is"), ("freut mich", "nice to meet you"), ("wie geht's", "how are you")],
            [
                ("local", "Hallo! Wie heißt du?", "Hello! What is your name?", "Wie heißt du asks for a name."),
                ("learner", "Ich heiße Alex. Und du?", "My name is Alex. And you?", "Ich heiße introduces your name."),
                ("local", "Ich heiße Lena. Freut mich.", "My name is Lena. Nice to meet you.", "Freut mich follows an introduction."),
                ("learner", "Freut mich auch. Wie geht's?", "Nice to meet you too. How are you?", "Wie geht's checks how someone is."),
                ("local", "Gut, danke. Und dir?", "Good, thanks. And you?", "Gut, danke answers the question."),
                ("learner", "Auch gut. Bis später!", "Good as well. See you later!", "Bis später is a short goodbye."),
            ],
            ["Ich heiße plus your name introduces you.", "Freut mich means nice to meet you.", "Gut, danke answers how are you."],
            [("How do you say your name?", "Ich heiße Alex."), ("How do you say see you later?", "Bis später.")],
        ),
        "shopping": _pack(
            "Ask a price with wie viel kostet.",
            "a small shop counter",
            [("wie viel", "how much"), ("zu teuer", "too expensive"), ("der Rabatt", "the discount"), ("ich nehme", "I will take")],
            [
                ("learner", "Wie viel kostet das?", "How much does that cost?", "Wie viel kostet asks the price."),
                ("local", "Das kostet zehn Euro.", "That costs ten euros.", "Das kostet introduces the price."),
                ("learner", "Das ist zu teuer.", "That is too expensive.", "Zu teuer objects to the price."),
                ("learner", "Geht ein Rabatt?", "Is a discount possible?", "Ein Rabatt is a discount."),
                ("local", "Na gut, acht Euro.", "All right, eight euros.", "Na gut accepts the new price."),
                ("learner", "Perfekt. Ich nehme es.", "Perfect. I will take it.", "Ich nehme es closes the purchase."),
            ],
            ["Wie viel kostet das asks the price.", "Zu teuer says the price is too high.", "Ich nehme es means you will buy it."],
            [("How do you ask the price?", "Wie viel kostet das?"), ("How do you say you will take it?", "Ich nehme es.")],
        ),
        "directions": _pack(
            "Ask where a place is with wo ist.",
            "a street corner near a station",
            [("wo ist", "where is"), ("geradeaus", "straight ahead"), ("links", "left"), ("zu Fuß", "on foot")],
            [
                ("learner", "Entschuldigung, wo ist der Bahnhof?", "Excuse me, where is the station?", "Wo ist asks where something is."),
                ("local", "Geradeaus, dann links.", "Straight ahead, then left.", "Geradeaus and links give the route."),
                ("learner", "Ist es weit?", "Is it far?", "Weit asks about distance."),
                ("local", "Nein, fünf Minuten zu Fuß.", "No, five minutes on foot.", "Zu Fuß means on foot."),
                ("learner", "Vielen Dank!", "Thank you very much!", "Vielen Dank thanks the helper."),
                ("local", "Bitte. Schönen Tag noch!", "You are welcome. Have a nice day!", "Bitte answers thanks."),
            ],
            ["Wo ist der Bahnhof asks for the station.", "Geradeaus, dann links gives the turn.", "Zu Fuß means you can walk there."],
            [("How do you ask where the station is?", "Wo ist der Bahnhof?"), ("How do you say left?", "Links.")],
        ),
        "survival": _pack(
            "Use a few polite words before a longer conversation.",
            "two people facing each other on a plain background",
            [("hallo", "hello"), ("bitte", "please"), ("danke", "thank you"), ("tschüss", "bye")],
            [
                ("local", "Hallo!", "Hello!", "Hallo is a general hello."),
                ("learner", "Guten Tag.", "Good day.", "Guten Tag is a polite daytime hello."),
                ("local", "Bitte.", "Please.", "Bitte softens a request."),
                ("learner", "Danke.", "Thank you.", "Danke thanks someone."),
                ("local", "Bitte schön.", "You are welcome.", "Bitte schön answers danke."),
                ("learner", "Tschüss!", "Bye!", "Tschüss is an informal goodbye."),
            ],
            ["Hallo and guten Tag both say hello.", "Bitte and danke make a request polite.", "Tschüss ends the talk."],
            [("How do you say please?", "Bitte."), ("How do you say bye?", "Tschüss.")],
        ),
    },
    "es": {
        "cafe": _pack(
            "Use quisiera to order politely.",
            "a small Spanish cafe counter",
            [("el café", "the coffee"), ("por favor", "please"), ("un cruasán", "a croissant"), ("gracias", "thank you")],
            [
                ("local", "¡Buenos días! ¿Qué desea?", "Good morning! What would you like?", "¿Qué desea? opens an order."),
                ("learner", "Quisiera un café, por favor.", "I would like a coffee, please.", "Quisiera is a polite request."),
                ("local", "Claro. ¿Algo más?", "Of course. Anything else?", "¿Algo más? offers more."),
                ("learner", "Sí, un cruasán, gracias.", "Yes, a croissant, thank you.", "Un cruasán adds a second item."),
                ("local", "Son cinco euros.", "That is five euros.", "Son cinco euros states the price."),
                ("learner", "Aquí tiene. ¡Muchas gracias!", "Here you are. Thank you very much!", "Muchas gracias is stronger than gracias."),
            ],
            ["Quisiera plus the item orders politely.", "Por favor and gracias belong in the same order.", "Son cinco euros is the price."],
            [("How do you order a coffee?", "Quisiera un café, por favor."), ("How do you say thank you very much?", "Muchas gracias.")],
        ),
        "greetings": _pack(
            "Introduce yourself with me llamo.",
            "a street where two people meet",
            [("hola", "hi"), ("me llamo", "my name is"), ("mucho gusto", "nice to meet you"), ("cómo estás", "how are you")],
            [
                ("local", "¡Hola! ¿Cómo te llamas?", "Hi! What is your name?", "¿Cómo te llamas? asks for a name."),
                ("learner", "Me llamo Alex. ¿Y tú?", "My name is Alex. And you?", "Me llamo introduces your name."),
                ("local", "Me llamo Lucía. Mucho gusto.", "My name is Lucía. Nice to meet you.", "Mucho gusto follows an introduction."),
                ("learner", "Mucho gusto. ¿Cómo estás?", "Nice to meet you too. How are you?", "¿Cómo estás? checks how someone is."),
                ("local", "Estoy bien, gracias. ¿Y tú?", "I am well, thanks. And you?", "Estoy bien answers the question."),
                ("learner", "Bien, gracias. ¡Hasta luego!", "Well, thanks. See you later!", "Hasta luego is a short goodbye."),
            ],
            ["Me llamo plus your name introduces you.", "Mucho gusto means nice to meet you.", "Estoy bien, gracias answers how are you."],
            [("How do you say your name?", "Me llamo Alex."), ("How do you say see you later?", "Hasta luego.")],
        ),
        "shopping": _pack(
            "Ask a price with cuánto cuesta.",
            "a small shop counter",
            [("cuánto cuesta", "how much does it cost"), ("caro", "expensive"), ("un descuento", "a discount"), ("me lo llevo", "I will take it")],
            [
                ("learner", "¿Cuánto cuesta esto?", "How much does this cost?", "¿Cuánto cuesta? asks the price."),
                ("local", "Cuesta diez euros.", "It costs ten euros.", "Cuesta introduces the price."),
                ("learner", "Es demasiado caro.", "It is too expensive.", "Demasiado caro objects to the price."),
                ("learner", "¿Me hace un descuento?", "Can you give me a discount?", "Un descuento is a discount."),
                ("local", "Está bien, ocho euros.", "All right, eight euros.", "Está bien accepts the new price."),
                ("learner", "Perfecto. Me lo llevo.", "Perfect. I will take it.", "Me lo llevo closes the purchase."),
            ],
            ["¿Cuánto cuesta esto? asks the price.", "Demasiado caro says the price is too high.", "Me lo llevo means you will buy it."],
            [("How do you ask the price?", "¿Cuánto cuesta esto?"), ("How do you say you will take it?", "Me lo llevo.")],
        ),
        "directions": _pack(
            "Ask where a place is with dónde está.",
            "a street corner near a station",
            [("dónde está", "where is"), ("todo recto", "straight ahead"), ("a la izquierda", "on the left"), ("a pie", "on foot")],
            [
                ("learner", "Perdone, ¿dónde está la estación?", "Excuse me, where is the station?", "¿Dónde está? asks where something is."),
                ("local", "Todo recto y luego a la izquierda.", "Straight ahead and then on the left.", "Todo recto and a la izquierda give the route."),
                ("learner", "¿Está lejos?", "Is it far?", "Lejos asks about distance."),
                ("local", "No, cinco minutos a pie.", "No, five minutes on foot.", "A pie means on foot."),
                ("learner", "¡Muchas gracias!", "Thank you very much!", "Muchas gracias thanks the helper."),
                ("local", "De nada. ¡Buen día!", "You are welcome. Have a good day!", "De nada answers thanks."),
            ],
            ["¿Dónde está la estación? asks for the station.", "Todo recto, then a la izquierda, gives the turn.", "A pie means you can walk there."],
            [("How do you ask where the station is?", "¿Dónde está la estación?"), ("How do you say on the left?", "A la izquierda.")],
        ),
        "survival": _pack(
            "Use a few polite words before a longer conversation.",
            "two people facing each other on a plain background",
            [("hola", "hi"), ("por favor", "please"), ("gracias", "thank you"), ("adiós", "goodbye")],
            [
                ("local", "¡Hola!", "Hi!", "Hola is an informal hello."),
                ("learner", "Buenos días.", "Good morning.", "Buenos días is a polite morning hello."),
                ("local", "Por favor.", "Please.", "Por favor softens a request."),
                ("learner", "Gracias.", "Thank you.", "Gracias thanks someone."),
                ("local", "De nada.", "You are welcome.", "De nada answers gracias."),
                ("learner", "¡Adiós!", "Goodbye!", "Adiós ends the talk."),
            ],
            ["Hola and buenos días both say hello.", "Por favor and gracias make a request polite.", "Adiós ends the talk."],
            [("How do you say please?", "Por favor."), ("How do you say goodbye?", "Adiós.")],
        ),
    },
    "fr": {
        "cafe": _pack(
            "Use je voudrais to order politely.",
            "a small French cafe counter",
            [("le café", "the coffee"), ("s'il vous plaît", "please"), ("un croissant", "a croissant"), ("merci", "thank you")],
            [
                ("local", "Bonjour ! Vous désirez ?", "Hello! What would you like?", "Vous désirez opens an order."),
                ("learner", "Je voudrais un café, s'il vous plaît.", "I would like a coffee, please.", "Je voudrais is a polite request."),
                ("local", "Bien sûr. Et avec ceci ?", "Of course. And with that?", "Et avec ceci offers more."),
                ("learner", "Un croissant, s'il vous plaît.", "A croissant, please.", "Un croissant adds a second item."),
                ("local", "Ça fait cinq euros.", "That comes to five euros.", "Ça fait states the total."),
                ("learner", "Voilà. Merci beaucoup !", "Here you are. Thank you very much!", "Merci beaucoup is stronger than merci."),
            ],
            ["Je voudrais plus the item orders politely.", "S'il vous plaît and merci belong in the same order.", "Ça fait cinq euros is the total."],
            [("How do you order a coffee?", "Je voudrais un café, s'il vous plaît."), ("How do you say thank you very much?", "Merci beaucoup.")],
        ),
        "greetings": _pack(
            "Introduce yourself with je m'appelle.",
            "a street where two people meet",
            [("salut", "hi"), ("je m'appelle", "my name is"), ("enchanté", "nice to meet you"), ("ça va", "how are you")],
            [
                ("local", "Salut ! Comment tu t'appelles ?", "Hi! What is your name?", "Comment tu t'appelles asks for a name."),
                ("learner", "Je m'appelle Alex. Et toi ?", "My name is Alex. And you?", "Je m'appelle introduces your name."),
                ("local", "Je m'appelle Chloé. Enchantée.", "My name is Chloé. Nice to meet you.", "Enchantée follows an introduction."),
                ("learner", "Enchanté. Comment ça va ?", "Nice to meet you too. How are you?", "Comment ça va checks how someone is."),
                ("local", "Ça va bien, merci. Et toi ?", "I am well, thanks. And you?", "Ça va bien answers the question."),
                ("learner", "Bien, merci. À plus tard !", "Well, thanks. See you later!", "À plus tard is a short goodbye."),
            ],
            ["Je m'appelle plus your name introduces you.", "Enchanté means nice to meet you.", "Ça va bien, merci answers how are you."],
            [("How do you say your name?", "Je m'appelle Alex."), ("How do you say see you later?", "À plus tard.")],
        ),
        "shopping": _pack(
            "Ask a price with c'est combien.",
            "a small shop counter",
            [("c'est combien", "how much is it"), ("trop cher", "too expensive"), ("une réduction", "a discount"), ("je le prends", "I will take it")],
            [
                ("learner", "C'est combien ?", "How much is it?", "C'est combien asks the price."),
                ("local", "Ça coûte dix euros.", "It costs ten euros.", "Ça coûte introduces the price."),
                ("learner", "C'est trop cher.", "It is too expensive.", "Trop cher objects to the price."),
                ("learner", "Vous faites une réduction ?", "Do you give a discount?", "Une réduction is a discount."),
                ("local", "D'accord, huit euros.", "All right, eight euros.", "D'accord accepts the new price."),
                ("learner", "Parfait. Je le prends.", "Perfect. I will take it.", "Je le prends closes the purchase."),
            ],
            ["C'est combien asks the price.", "Trop cher says the price is too high.", "Je le prends means you will buy it."],
            [("How do you ask the price?", "C'est combien ?"), ("How do you say you will take it?", "Je le prends.")],
        ),
        "directions": _pack(
            "Ask where a place is with où est.",
            "a street corner near a station",
            [("où est", "where is"), ("tout droit", "straight ahead"), ("à gauche", "on the left"), ("à pied", "on foot")],
            [
                ("learner", "Pardon, où est la gare ?", "Excuse me, where is the station?", "Où est asks where something is."),
                ("local", "Tout droit, puis à gauche.", "Straight ahead, then left.", "Tout droit and à gauche give the route."),
                ("learner", "C'est loin ?", "Is it far?", "Loin asks about distance."),
                ("local", "Non, cinq minutes à pied.", "No, five minutes on foot.", "À pied means on foot."),
                ("learner", "Merci beaucoup !", "Thank you very much!", "Merci beaucoup thanks the helper."),
                ("local", "Je vous en prie. Bonne journée !", "You are welcome. Have a good day!", "Je vous en prie answers thanks."),
            ],
            ["Où est la gare asks for the station.", "Tout droit, puis à gauche, gives the turn.", "À pied means you can walk there."],
            [("How do you ask where the station is?", "Où est la gare ?"), ("How do you say on the left?", "À gauche.")],
        ),
        "survival": _pack(
            "Use a few polite words before a longer conversation.",
            "two people facing each other on a plain background",
            [("bonjour", "hello"), ("s'il vous plaît", "please"), ("merci", "thank you"), ("au revoir", "goodbye")],
            [
                ("local", "Bonjour !", "Hello!", "Bonjour is a polite hello."),
                ("learner", "Salut.", "Hi.", "Salut is an informal hello."),
                ("local", "S'il vous plaît.", "Please.", "S'il vous plaît softens a request."),
                ("learner", "Merci.", "Thank you.", "Merci thanks someone."),
                ("local", "De rien.", "You are welcome.", "De rien answers merci."),
                ("learner", "Au revoir !", "Goodbye!", "Au revoir ends the talk."),
            ],
            ["Bonjour and salut both say hello.", "S'il vous plaît and merci make a request polite.", "Au revoir ends the talk."],
            [("How do you say please?", "S'il vous plaît."), ("How do you say goodbye?", "Au revoir.")],
        ),
    },
    "en": {
        "cafe": _pack(
            "Use I would like to order politely.",
            "a small cafe counter",
            [("coffee", "coffee"), ("please", "please"), ("croissant", "croissant"), ("thank you", "thank you")],
            [
                ("local", "Good morning! What would you like?", "Good morning! What would you like?", "What would you like opens an order."),
                ("learner", "I would like a coffee, please.", "I would like a coffee, please.", "I would like is a polite request."),
                ("local", "Sure. Anything else?", "Sure. Anything else?", "Anything else offers more."),
                ("learner", "Yes, a croissant, thank you.", "Yes, a croissant, thank you.", "A croissant adds a second item."),
                ("local", "That is five euros.", "That is five euros.", "That is states the total."),
                ("learner", "Here you are. Thank you!", "Here you are. Thank you!", "Thank you closes the exchange."),
            ],
            ["I would like plus the item orders politely.", "Please and thank you belong in the same order.", "That is five euros is the price."],
            [("How do you order a coffee?", "I would like a coffee, please."), ("How do you say thanks?", "Thank you.")],
        ),
        "greetings": _pack(
            "Introduce yourself with my name is.",
            "a street where two people meet",
            [("hello", "hello"), ("my name is", "my name is"), ("nice to meet you", "nice to meet you"), ("how are you", "how are you")],
            [
                ("local", "Hi! What is your name?", "Hi! What is your name?", "What is your name asks for a name."),
                ("learner", "My name is Alex. And you?", "My name is Alex. And you?", "My name is introduces you."),
                ("local", "My name is Sam. Nice to meet you.", "My name is Sam. Nice to meet you.", "Nice to meet you follows an introduction."),
                ("learner", "Nice to meet you too. How are you?", "Nice to meet you too. How are you?", "How are you checks on someone."),
                ("local", "I am well, thanks. And you?", "I am well, thanks. And you?", "I am well answers the question."),
                ("learner", "Good, thanks. See you later!", "Good, thanks. See you later!", "See you later is a short goodbye."),
            ],
            ["My name is plus your name introduces you.", "Nice to meet you follows the name.", "I am well, thanks answers how are you."],
            [("How do you say your name?", "My name is Alex."), ("How do you say see you later?", "See you later.")],
        ),
        "shopping": _pack(
            "Ask a price with how much.",
            "a small shop counter",
            [("how much", "how much"), ("too expensive", "too expensive"), ("a discount", "a discount"), ("I will take it", "I will take it")],
            [
                ("learner", "How much is this?", "How much is this?", "How much asks the price."),
                ("local", "It costs ten euros.", "It costs ten euros.", "It costs introduces the price."),
                ("learner", "That is too expensive.", "That is too expensive.", "Too expensive objects to the price."),
                ("learner", "Can I have a discount?", "Can I have a discount?", "A discount lowers the price."),
                ("local", "All right, eight euros.", "All right, eight euros.", "All right accepts the new price."),
                ("learner", "Perfect. I will take it.", "Perfect. I will take it.", "I will take it closes the purchase."),
            ],
            ["How much is this asks the price.", "Too expensive says the price is too high.", "I will take it means you will buy it."],
            [("How do you ask the price?", "How much is this?"), ("How do you say you will buy it?", "I will take it.")],
        ),
        "directions": _pack(
            "Ask where a place is with where is.",
            "a street corner near a station",
            [("where is", "where is"), ("straight ahead", "straight ahead"), ("on the left", "on the left"), ("on foot", "on foot")],
            [
                ("learner", "Excuse me, where is the station?", "Excuse me, where is the station?", "Where is asks for a place."),
                ("local", "Straight ahead, then left.", "Straight ahead, then left.", "Straight ahead and left give the route."),
                ("learner", "Is it far?", "Is it far?", "Far asks about distance."),
                ("local", "No, five minutes on foot.", "No, five minutes on foot.", "On foot means walking."),
                ("learner", "Thank you very much!", "Thank you very much!", "Thank you very much thanks the helper."),
                ("local", "You are welcome. Have a good day!", "You are welcome. Have a good day!", "You are welcome answers thanks."),
            ],
            ["Where is the station asks for the station.", "Straight ahead, then left, gives the turn.", "On foot means you can walk there."],
            [("How do you ask where the station is?", "Where is the station?"), ("How do you say left?", "On the left.")],
        ),
        "survival": _pack(
            "Use a few polite words before a longer conversation.",
            "two people facing each other on a plain background",
            [("hello", "hello"), ("please", "please"), ("thank you", "thank you"), ("goodbye", "goodbye")],
            [
                ("local", "Hello!", "Hello!", "Hello starts the talk."),
                ("learner", "Good morning.", "Good morning.", "Good morning is a polite daytime hello."),
                ("local", "Please.", "Please.", "Please softens a request."),
                ("learner", "Thank you.", "Thank you.", "Thank you thanks someone."),
                ("local", "You are welcome.", "You are welcome.", "You are welcome answers thank you."),
                ("learner", "Goodbye!", "Goodbye!", "Goodbye ends the talk."),
            ],
            ["Hello and good morning both greet someone.", "Please and thank you make a request polite.", "Goodbye ends the talk."],
            [("How do you say please?", "Please."), ("How do you say goodbye?", "Goodbye.")],
        ),
    },
}


def match_scenario(topic: str) -> str:
    text = topic.lower()
    for name, words in TOPIC_RULES:
        if any(word in text for word in words):
            return name
    return "survival"
