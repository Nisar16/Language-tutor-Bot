"""The words prompt contract.

Every words line has to come back as the same four pieces, matched to the
kind of item the topic asked for. The first sentence of the learning point
is the short label on the example card.
"""

from __future__ import annotations

from language_tutor.review.words import classify_topic
from language_tutor.schema import LessonRequest
from language_tutor.storyboard.shot_planner import LANGUAGE_NAMES


def words_fields(request: LessonRequest) -> str:
    """Exact fields for this words topic, so a chunk and a single word are not written the same way."""
    brief = classify_topic(request.topic)
    taught = LANGUAGE_NAMES.get(request.target_language, request.target_language)
    known = LANGUAGE_NAMES.get(request.learner_language, request.learner_language)
    shared = (
        f"Return four exact pieces for every line, and nothing extra in those fields. "
        f"target is only the item being taught, in {taught}. "
        f"learner is the meaning in {known}, in two to four words a person would actually say. "
        "It is not a grammar label and it is not a sentence. "
        f"example is one natural {taught} sentence that uses that item, then || , then the {known} sentence with the same facts and no extra idea. "
        f"Take three looks before you write a label. "
        f"As a senior {taught} teacher, name what a learner at {request.level} cannot see from the {known} side alone. "
        f"As an analyst, compare the lines as one set. Group them by the {known} word they share. Then group them by the {taught} word they actually use. Where those groups do not match, that split is the lesson. "
        "As a psychologist, name the assumption a person will make because the learner-language side looks the same, and the line where that assumption becomes false. "
        f"Then act as a student of {taught} at {request.level}. First assess the lesson as a whole. Then decide whether the lines are relatable to each other. "
        "They are relatable when they share a word, a scene, or a mix-up, so each line changes what the others mean. "
        "They are not relatable when each line would teach the same thing if the others were removed. "
        "The exact label is the hidden difference. "
        "It is one complete rule: exact, because it names the target word this line uses, and generic, because it names the situation that word covers. "
        "The same rule fits every line in that group, not only this sentence. "
        "It is true of this line, false for a line in another group, and not visible in the learner-language meaning. "
        "First look at the whole lesson and decide whether the lines have a relationship. "
        "Then name the first confusion that relationship produces. "
        "The label is the rule that removes that confusion. "
        "Lines that share the confusion and the same target word share that label. "
        "When the lines have no relationship, the label is the best catch for that one line, the short rule that makes it easier to understand. "
        "A label that only repeats the shared learner-language word does not remove the confusion. "
        "A label that fits a line from another group is too wide. "
        "This is the method for any topic. Do not reuse a label written for a different lesson. "
        "learning_point is two sentences. "
        "The audience sees only the first sentence. That sentence is the catch. "
        "When the lesson splits, that sentence is about four to eight words. When a line stands alone, it may be shorter. "
        "The meaning is already in learner, so the label must not repeat it and must not say that the word means something. "
        "It still fits if the example is swapped for another true one. "
        "It names the kind of situation the word covers. It does not name one object from this sentence alone, such as one bus or one name. "
        "Do not write beginner, learner, student, say, says, or means in that sentence. "
        "Shape of the method, not a stored answer. Magari is Possibility, because maybe is already the meaning. "
        "I do, next to I eat and I sleep, is Daily tasks, not What you do, because the same form covers homework, sport, and a shower. "
        "Those sentences are only a shape. Teach the topic's own sentences, not those sample words. "
        "The second sentence covers that same use and contains instead of followed by the exact wrong form. "
        "It does not retell the example, and it is not shown on the label. "
        "Lines in one group may share the first sentence. Lines in different groups must not. "
        "When several sentences reuse one learner-language word, each sentence is its own line, in that order. "
        "That word can be more than one word in the language being taught. "
        "Lines that stay true when their objects are swapped are the same event. Lines that become false are a different event. "
        "Do not force one target word onto both events. The label marks which event this line is. "
        "A line whose target would be false for that sentence is rejected. "
    )
    return shared + _BY_KIND[brief["kind"]]


_BY_KIND = {
    "list": (
        "The topic names the items. Teach those items first, in that order. "
        "Match each line to the shape of that item. "
        "A chunk such as I do stays the person plus the form on the target line, and learner is that same chunk. "
        "A single word stays one word, and learner is one word, or two when one word would be the wrong partner. "
        "A longer phrase stays that phrase. "
        "When the topic item is a whole sentence, target is that whole sentence in the language being taught. "
        "Do not reduce those sentences to one shared verb. "
        "The verb that makes the sentence true is written in target. "
        "A different verb that appears only in the example does not count. "
        "The example is a new sentence, not a copy of the target. "
        "When speakers normally leave the subject pronoun out, leave it out in the example and keep it on the target line. "
        "The label is the situation you use the chunk for. I do, even in a breakfast sentence, is Daily tasks, not What you do and not At breakfast, because the same form covers homework, sport, and a shower. "
        "That breakfast sentence is only a shape. The lesson uses the topic, not those sample words. "
        "I eat is Meals. I run is Exercise. I sleep is Rest. "
        "The second sentence names the infinitive they must not say."
    ),
    "collection": (
        "Every line belongs to this one family. "
        "A single word gets one meaning in learner. Its label is the situation you use it in, such as Ordering for coffee, not Coffee and not A drink. "
        "The second sentence names the neighbour word it is mixed with. "
        "A chunk gets its overall use in the first sentence and the infinitive after instead of. "
        "A longer phrase keeps that phrase as the target. "
        "Do not add a greeting, a time word, or a place word unless the family itself is that kind of word."
    ),
    "expression": (
        "Every line teaches this one expression, not a list of other words. "
        "learner is the short meaning, such as maybe. "
        "The first sentence is the use, such as Possibility, and it stays true for every use, not for one sample sentence. "
        "Do not write that the word means the label. "
        "The second sentence says the use and, after instead of, the word people say when they mean this one. "
        "You decide whether this word needs one example or two. "
        "Two uses stay on one line. Write them in the example as "
        "Use || sentence || translation ## Use || sentence || translation."
    ),
    "situation": (
        "Each line is something a person says to do this job. "
        "The first sentence names the moment you need the line, such as Paying, not a copy of the meaning and not one detail of the sample sentence. "
        "learner is what that line means. "
        "The example is the line they say, then || , then that meaning in a full sentence. "
        "The second sentence names the moment and, after instead of, the wrong or rude line."
    ),
    "generic": (
        "The topic does not name a moment. Choose one real job and teach only the phrases for that job. "
        "Name that job in grammar_focus. "
        "The first sentence names the moment you need the line, in one to three words. It is not a copy of the meaning. "
        "learner is what the line means. "
        "The example is the line they say, then || , then that meaning. "
        "The second sentence names the moment and, after instead of, the wrong line. "
        "Do not return an unrelated verb list."
    ),
}
