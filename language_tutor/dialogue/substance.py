"""The part of every lesson that has to change with the topic.

A mode may keep one sheet. The words on that sheet come from the model.
"""

from __future__ import annotations

from language_tutor.schema import LessonRequest
from language_tutor.storyboard.shot_planner import LANGUAGE_NAMES


def substance(request: LessonRequest) -> str:
    """Tell the model that this topic, not a stored list, decides the lesson."""
    taught = LANGUAGE_NAMES.get(request.target_language, request.target_language)
    known = LANGUAGE_NAMES.get(request.learner_language, request.learner_language)
    shared = (
        f"Nothing in this lesson is chosen from a stored list of {taught} words. "
        f"Decide the meanings, the examples, and the facts from the topic. "
        f"A label, a scene, or a fact that would fit a different topic is wrong. "
        f"Write those facts in {known}, short enough to sit on a card. "
    )
    extra = {
        "dialogue": "Each spoken turn could only happen in this situation.",
        "words": "The label is the hidden difference for that line. The meaning stays in the learner field.",
        "conjugation": "The scene name is setting. The row label is learning_point, empty when the row is ordinary.",
        "past": "The verbs named in the topic are the ones in the steps.",
        "pattern": "The repeated frame stays. Each new word is one this topic actually uses, and learning_point says why that word.",
        "qa": "Every question belongs to this topic. An answer is the short line a person would say.",
        "story": "The events happen only in this topic. Do not retell a story that would fit any topic.",
        "explanation": "The rule is true of this topic and wrong for a neighbour. The examples prove that rule.",
        "compare": "The difference is the one this topic names. Each row changes only that difference.",
        "mistakes": (
            "Each line is a mistake learners of this language pair usually make in this topic. "
            "The correct line is what a native says. "
            "Do not reuse one pattern with a new noun just to fill the count."
        ),
        "quiz": "Each line is one question about this topic. The correct choice is true in the language being taught.",
        "lives": "Every line is a different expression of this one word. The picture and the sentence belong to that expression.",
    }
    return shared + extra.get(request.mode, "Every line belongs to this topic.")
