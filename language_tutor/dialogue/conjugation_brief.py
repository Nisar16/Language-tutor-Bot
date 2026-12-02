"""What a conjugation lesson has to teach, for any verb the topic names."""

from __future__ import annotations

from language_tutor.schema import LessonRequest
from language_tutor.storyboard.shot_planner import LANGUAGE_NAMES


def conjugation_fields(request: LessonRequest) -> str:
    """The fields the model fills for this verb. Nothing is chosen from a stored list."""
    known = LANGUAGE_NAMES.get(request.learner_language, request.learner_language)
    taught = LANGUAGE_NAMES.get(request.target_language, request.target_language)
    if request.include_examples:
        examples = (
            "It titles the example card. It is not a grammar sentence and it has no period. "
            "The six examples are one scene, the scene named in setting. "
            "Each example uses that row's form inside a real sentence from that scene. "
            "They are not six copies of the row with one extra word. "
            "The example does not repeat the target. The table already shows the person and the form, such as tu parli. "
            "Do not write that person and that form again inside the example. "
            f"The fact is drawn on its row and on the example card. It is about this {taught} verb alone."
        )
    else:
        examples = (
            "There is no example card. It is not a grammar sentence and it has no period. "
            "Leave every example field empty. Do not write a sample sentence. "
            f"The fact is drawn on its row. It is about this {taught} verb alone."
        )
    return (
        "The six forms are the table. They are not the whole lesson. "
        f"Decide every fact from the topic. No stored list of {taught} verbs exists. "
        f"grammar_focus is only the short meaning in {known}, one or two words. "
        f"setting is the scene name only, two to four words in {known}. "
        f"{examples} "
        "learning_point is empty on a row that any similar verb could share. "
        "On a row that shows a fact true of this verb and wrong for a neighbour, "
        "learning_point is one to three words. "
        "When a few letters inside that form carry the fact, add || and those exact letters. "
        "The shape is: Soft c || ce. Use letters that appear in that row's target. "
        "Most rows have an empty learning_point. "
        "A row with no fact has an empty learning_point. At least one row has a fact. "
        "If people do not say this verb with the subject pronouns, write the real spoken forms in target. "
        "Do not force a subject pronoun onto a verb that is not said that way. "
        "Do not copy the instruction text from the JSON shape. A copied instruction is rejected."
    )
