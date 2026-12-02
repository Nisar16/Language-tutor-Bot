import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from language_tutor.dialogue.prompts import build_prompt
from language_tutor.env_file import load_env
from language_tutor.dialogue.model_router import (
    KEY_NAMES,
    ModelRoute,
    collect_routes,
    find_working_route,
    key_warnings,
    post_json_retry,
    race_posts,
    route_failure_message,
    walk_routes,
)
from language_tutor.dialogue.providers import (
    LessonError,
    LlmLessonProvider,
    OfflineLessonProvider,
    _fill_vocabulary,
    canonical_language,
    resolve_provider,
)
from language_tutor.dialogue.validate import validate_lesson, validate_storyboard
from language_tutor.pipeline import _spoken_lines, create_conversation, create_storyboard, create_video, create_voice, run
from language_tutor.video.assemble import picture_length, render_video
from language_tutor.request_file import load_request
from language_tutor.schema import Character, Lesson, LessonRequest, Line, QuizItem, VocabItem
from language_tutor.render.frames import render_frames
from language_tutor.storyboard.director import accept_direction, direct_storyboard, director_brief
from language_tutor.storyboard.shot_planner import plan_shots
from language_tutor.utils.cache import load_bundle, request_key, save_bundle


def _explanation_lesson() -> Lesson:
    return Lesson(
        topic="Instead of scusa",
        learner_language="en",
        target_language="it",
        level="A1",
        style="",
        mode="explanation",
        aspect_ratio="9:16",
        grammar_focus="Choosing an apology",
        setting="A tutor explains at a desk",
        gloss_language="en",
        provider="test",
        characters=[Character("teacher", "Teacher", "teacher", "A calm tutor", "teacher_warm")],
        vocabulary=[
            VocabItem("mi dispiace", "I'm sorry"),
            VocabItem("colpa mia", "my fault"),
            VocabItem("scusa", "sorry"),
        ],
        lines=[
            Line(
                1,
                "teacher",
                "Mi dispiace",
                "When you are truly sorry, say mi dispiace.",
                "sincere",
                4.0,
                "learner",
                "Mi dispiace, ho sbagliato.",
            ),
            Line(2, "teacher", "Colpa mia!", "For a small slip, say colpa mia.", "casual", 3.5, "learner", ""),
        ],
        recap=["Use mi dispiace for real regret.", "Use colpa mia for a small slip."],
        quiz=[QuizItem("How do you say you are truly sorry?", "Mi dispiace")],
    )


def _blue_pixels(image: Image.Image) -> int:
    count = 0
    for red, green, blue in image.getdata():
        if blue > 150 and blue > red + 40 and blue > green + 20:
            count += 1
    return count


def _orange_pixels(image: Image.Image) -> int:
    return _orange_side(image, right=False) + _orange_side(image, right=True)


def _orange_side(image: Image.Image, right: bool) -> int:
    count = 0
    width = image.width
    midpoint = width // 2
    for index, (red, green, blue) in enumerate(image.getdata()):
        on_right = index % width >= midpoint
        if on_right != right:
            continue
        if red > 180 and green < 170 and blue < 90 and red > green + 40:
            count += 1
    return count


def _request(**overrides) -> LessonRequest:
    data = dict(
        topic="ordering coffee at a cafe",
        target_language="it",
        learner_language="en",
        learner_name="Alex",
        provider="offline",
    )
    data.update(overrides)
    return LessonRequest(**data)


class ConversationTests(unittest.TestCase):
    def test_dialogue_card_speaks_the_line_and_shows_the_meaning(self) -> None:
        from language_tutor.render.dialogue_board import dialogue_frames
        from language_tutor.storyboard.shot_planner import plan_shots

        request = _request(topic="restaurant", mode="dialogue", length=5)
        lesson, _notes = OfflineLessonProvider().generate(request, build_prompt(request))
        board = plan_shots(lesson)
        with TemporaryDirectory() as folder:
            frames = dialogue_frames(lesson, board, Path(folder), "Learn Italian", with_photo=False)
        self.assertEqual(frames[0]["voice"], "Buongiorno! Cosa desidera?")
        self.assertNotIn("Good morning", frames[0]["voice"])
        self.assertEqual(frames[0]["language"], "it")
        self.assertEqual(frames[1]["voice"], "Vorrei un caffè, per favore.")
        prompt = build_prompt(request)
        self.assertIn("They take turns", prompt.user)
        self.assertIn("not spoken", prompt.user)
        self.assertIn("formal with a stranger", prompt.user)
        self.assertIn("young man", prompt.user)
        self.assertIn("young woman", prompt.user)
        self.assertIn("Leave the quiz list empty", prompt.user)
        self.assertIn("word = meaning", prompt.user)
        self.assertIn("Do not leave it empty", prompt.user)
        self.assertNotIn("or empty when the previous line", prompt.user)
        from language_tutor.render.dialogue_board import _plain_english

        self.assertEqual(
            _plain_english("Perfect, I'll try it on right away. (provo = I try)"),
            "Perfect, I'll try it on right away.",
        )
        from language_tutor.dialogue.validate import validate_lesson

        kept_quiz = list(lesson.quiz)
        lesson.quiz = []
        quiz_errors = validate_lesson(lesson, include_quiz=True).errors
        lesson.quiz = kept_quiz
        self.assertFalse(any("quiz item" in error for error in quiz_errors))
        from language_tutor.render.dialogue_scene import scene_for

        from language_tutor.render.dialogue_scene import picture_brief

        cafe = scene_for(lesson)
        self.assertEqual(cafe.key, "cafe")
        from language_tutor.render.dialogue_scene import bond_for, picture_key

        self.assertEqual(bond_for(lesson), "service")
        self.assertEqual(picture_key(lesson), "cafe")
        brief = picture_brief(lesson)
        self.assertIn("barista", brief)
        self.assertIn("customer", brief)
        self.assertIn("café", brief)
        opening = lesson.lines[0]
        ordered = lesson.lines[1]
        pizza = lesson
        pizza.lines = [
            type(lesson.lines[0])(1, "local", "Avete un tavolo per due?", "Do you have a table for two?", "A table request.", 2.4),
            type(lesson.lines[0])(2, "learner", "Vorrei una pizza, per favore.", "I would like a pizza, please.", "Ordering food.", 2.4),
        ]
        pizza.topic = "restaurant"
        food = scene_for(pizza)
        self.assertEqual(food.key, "restaurant")
        self.assertNotEqual(food.key, cafe.key)
        table = picture_brief(pizza)
        self.assertIn("waiter", table)
        self.assertIn("customer", table)
        self.assertIn("restaurant", table)
        from language_tutor.render.dialogue_scene import cast_photo, choose_beat, moment_for

        self.assertEqual(moment_for(opening), "greet")
        self.assertEqual(moment_for(ordered), "order")
        self.assertNotEqual(choose_beat("greet", None, 4), choose_beat("order", 0, 4))
        cafe_photo = cast_photo("cafe")
        table_photo = cast_photo("restaurant")
        self.assertIsNotNone(cafe_photo)
        self.assertIsNotNone(table_photo)
        self.assertGreater(cafe_photo.width, 400)
        self.assertGreater(table_photo.width, 400)
        friends = Lesson(
            topic="cinema",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="dialogue",
            aspect_ratio="9:16",
            grammar_focus="Two friends make a plan.",
            setting="An Italian street",
            gloss_language="en",
            provider="test",
            characters=lesson.characters,
            vocabulary=lesson.vocabulary[:3],
            lines=[
                Line(1, "learner", "Ciao! Andiamo al cinema stasera?", "Hi! Shall we go to the cinema tonight?", "A plan", 3.0, "target"),
                Line(2, "local", "Sì, volentieri. Ci vediamo alle otto.", "Yes, gladly. See you at eight.", "Agreeing", 3.0, "target"),
                Line(3, "learner", "Perfetto, andiamo insieme.", "Perfect, let's go together.", "Confirming", 3.0, "target"),
                Line(4, "local", "A dopo!", "See you later!", "Goodbye", 3.0, "target"),
            ],
            recap=["Invite a friend.", "Agree on a time."],
        )
        self.assertEqual(bond_for(friends), "friends")
        friend_brief = picture_brief(friends)
        self.assertIn("friends", friend_brief)
        self.assertNotIn("barista", friend_brief)
        self.assertNotIn("waiter", friend_brief)
        self.assertNotEqual(picture_key(friends), "cafe")
        cafe_friends = Lesson(
            topic="coffee",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="dialogue",
            aspect_ratio="9:16",
            grammar_focus="Two friends meet for coffee.",
            setting="A café table",
            gloss_language="en",
            provider="test",
            characters=lesson.characters,
            vocabulary=lesson.vocabulary[:3],
            lines=[
                Line(1, "learner", "Andiamo a prendere un caffè insieme?", "Shall we go for a coffee together?", "A plan", 3.0, "target"),
                Line(2, "local", "Sì, ti va alle cinque?", "Yes, does five work for you?", "A time", 3.0, "target"),
                Line(3, "learner", "Perfetto, ci vediamo lì.", "Perfect, I'll see you there.", "Agreeing", 3.0, "target"),
                Line(4, "local", "A dopo!", "See you later!", "Goodbye", 3.0, "target"),
            ],
            recap=["Invite a friend for coffee.", "Set a time."],
        )
        self.assertEqual(bond_for(cafe_friends), "friends")
        self.assertEqual(scene_for(cafe_friends).key, "cafe")
        self.assertNotIn("barista", picture_brief(cafe_friends))
        self.assertIn("blouse", picture_brief(cafe_friends))
        self.assertNotEqual(picture_key(cafe_friends), "cafe")
        gym = Lesson(
            topic="gym",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="dialogue",
            aspect_ratio="9:16",
            grammar_focus="Two friends train.",
            setting="A gym",
            gloss_language="en",
            provider="test",
            characters=lesson.characters,
            vocabulary=lesson.vocabulary[:3],
            lines=[
                Line(1, "learner", "Andiamo in palestra?", "Shall we go to the gym?", "A plan", 3.0, "target"),
                Line(2, "local", "Sì, porto le scarpe.", "Yes, I'll bring my shoes.", "Agreeing", 3.0, "target"),
                Line(3, "learner", "Perfetto.", "Perfect.", "Confirming", 3.0, "target"),
                Line(4, "local", "A dopo!", "See you later!", "Goodbye", 3.0, "target"),
            ],
            recap=["Invite a friend to train.", "Agree."],
        )
        self.assertIn("athletic", picture_brief(gym))
        self.assertIn("shorts", picture_brief(gym))
        self.assertEqual(picture_key(gym), "gym")
        rain = Lesson(
            topic="rain",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="dialogue",
            aspect_ratio="9:16",
            grammar_focus="Two people talk in the rain.",
            setting="A wet street",
            gloss_language="en",
            provider="test",
            characters=lesson.characters,
            vocabulary=lesson.vocabulary[:3],
            lines=[
                Line(1, "learner", "Piove molto oggi.", "It is raining a lot today.", "The weather", 3.0, "target"),
                Line(2, "local", "Sì, prendi l'ombrello.", "Yes, take the umbrella.", "Advice", 3.0, "target"),
                Line(3, "learner", "Ho il cappotto.", "I have my coat.", "Ready", 3.0, "target"),
                Line(4, "local", "Andiamo insieme.", "Let's go together.", "A plan", 3.0, "target"),
            ],
            recap=["Talk about the rain.", "Take a coat."],
        )
        self.assertIn("coat", picture_brief(rain))
        self.assertEqual(picture_key(rain), "weather-rain")
        food_talk = Lesson(
            topic="Talking about your favorite food",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="dialogue",
            aspect_ratio="9:16",
            grammar_focus="Use mi piace to express liking food.",
            setting="A small café counter",
            gloss_language="en",
            provider="test",
            characters=lesson.characters,
            vocabulary=lesson.vocabulary[:3],
            lines=[
                Line(1, "local", "Ciao Alex, come stai?", "Hi Alex, how are you?", "A greeting", 3.0, "target"),
                Line(2, "learner", "Bene, grazie. E tu?", "Good, thanks. And you?", "A reply", 3.0, "target"),
                Line(3, "local", "Anche io. Cosa vuoi bere?", "Me too. What do you want to drink?", "A drink", 3.0, "target"),
                Line(4, "learner", "Un caffè, per favore.", "A coffee, please.", "The order", 3.0, "target"),
                Line(5, "local", "Qual è il tuo cibo preferito?", "What is your favorite food?", "A question", 3.0, "target"),
                Line(6, "learner", "A me piace la pizza.", "I like pizza.", "A favorite", 3.0, "target"),
            ],
            recap=["Ask a friend.", "Name a favorite food."],
        )
        self.assertEqual(scene_for(food_talk).key, "cafe")
        self.assertEqual(bond_for(food_talk), "friends")
        self.assertEqual(picture_key(food_talk), "cafe-friends")
        food_brief = picture_brief(food_talk)
        self.assertNotIn("barista", food_brief)
        self.assertNotIn("waiter", food_brief)
        self.assertIn("table", food_brief)
        self.assertIn("café", food_brief)

    def test_every_taught_line_keeps_its_translation(self) -> None:
        spanish = build_prompt(_request(topic="shopping a jacket", mode="dialogue", target_language="es", learner_language="en"))
        self.assertIn("Spanish", spanish.user)
        self.assertIn("complete English", spanish.user)
        self.assertIn("including the other speaker", spanish.user)
        for mode in ("words", "conjugation", "pattern", "qa", "story", "explanation"):
            prompt = build_prompt(_request(mode=mode, target_language="fr", learner_language="en", topic="bonjour", length=6))
            self.assertIn("Do not leave it empty", prompt.user, mode)
            self.assertNotIn("or empty when the previous line", prompt.user, mode)
        german_past = build_prompt(_request(mode="past", target_language="de", learner_language="en", topic="past"))
        self.assertIn("Do not leave it blank", german_past.user)
        lesson = Lesson(
            topic="shopping a jacket",
            learner_language="en",
            target_language="es",
            level="A1",
            style="whiteboard",
            mode="dialogue",
            aspect_ratio="9:16",
            grammar_focus="You can ask to see a jacket.",
            setting="A clothing shop",
            gloss_language="en",
            provider="test",
            characters=[
                Character("learner", "Alex", "learner", "A young man.", "learner_mid"),
                Character("local", "Sofia", "local", "A young woman.", "local_warm"),
            ],
            vocabulary=[
                VocabItem("chaqueta", "jacket"),
                VocabItem("azul", "blue"),
                VocabItem("probar", "to try on"),
            ],
            lines=[
                Line(1, "learner", "Hola, busco una chaqueta.", "Hello, I am looking for a jacket.", "A greeting", 3.0, "target"),
                Line(2, "local", "¿Qué tal esta chaqueta azul?", "", "An offer", 3.0, "target"),
                Line(3, "learner", "Es muy bonita.", "It is very pretty.", "A reaction", 3.0, "target"),
                Line(4, "local", "¿Quieres probarla?", "¿Quieres probarla?", "A fitting", 3.0, "target"),
            ],
            recap=["Ask for a jacket.", "Answer the offer."],
        )
        errors = validate_lesson(lesson, include_quiz=False).errors
        self.assertTrue(any("Line 2 needs the complete en translation" in error for error in errors))
        self.assertTrue(any("Line 4 repeats the target language" in error for error in errors))
        lesson.lines[1].learner = "How about this blue jacket?"
        lesson.lines[3].learner = "Do you want to try it on?"
        self.assertEqual(validate_lesson(lesson, include_quiz=False).errors, [])

    def test_cafe_italian_conversation(self) -> None:
        request = _request()
        lesson, notes = OfflineLessonProvider().generate(request, build_prompt(request))
        self.assertEqual(lesson.target_language, "it")
        self.assertEqual(len(lesson.lines), 6)
        self.assertEqual(notes, [])
        self.assertIn("vorrei", lesson.grammar_focus.lower())
        self.assertTrue(validate_lesson(lesson).ok)
        self.assertEqual(lesson.lines[1].speaker, "learner")

    def test_custom_names_enter_the_conversation(self) -> None:
        request = _request(topic="saying hello and giving your name", learner_name="Nora", local_name="Marco")
        lesson, _notes = OfflineLessonProvider().generate(request, build_prompt(request))
        spoken = " ".join(line.target for line in lesson.lines)
        self.assertIn("Nora", spoken)
        self.assertIn("Marco", spoken)
        self.assertEqual(lesson.characters[0].name, "Nora")
        self.assertEqual(lesson.characters[1].name, "Marco")

    def test_prompt_carries_the_input_file_fields(self) -> None:
        prompt = build_prompt(_request(extra_instructions="Keep every line polite."))
        self.assertIn("ordering coffee at a cafe", prompt.user)
        self.assertIn("Keep every line polite.", prompt.user)
        self.assertEqual(prompt.brief["target_language"], "it")
        self.assertNotIn("shot", prompt.system.lower())

    def test_conjugation_prompt_lists_every_italian_person(self) -> None:
        prompt = build_prompt(_request(topic="avere", mode="conjugation", length=8))
        self.assertIn("Number of lines: 6", prompt.user)
        self.assertIn("io, tu, lui/lei, noi, voi, loro", prompt.user)
        self.assertIn("io vedo", prompt.user)
        self.assertIn("such as 'see'", prompt.user)
        self.assertIn("Do not add extra lines", prompt.user)
        self.assertIn("No stored list", prompt.user)
        self.assertIn("scene name only", prompt.user)
        self.assertIn('"id": "teacher"', prompt.user)
        shown = build_prompt(_request(topic="avere", mode="conjugation", length=8, include_examples=True))
        self.assertIn("does not repeat the target", shown.user)
        hidden = build_prompt(_request(topic="avere", mode="conjugation", length=8, include_examples=False))
        self.assertIn("Leave every example field empty", hidden.user)
        self.assertNotIn("six examples", hidden.user)
        self.assertIn("The topic is only the infinitive", prompt.user)
        sentence = build_prompt(_request(topic="Io vedo il mare", mode="conjugation", length=6))
        self.assertIn("whole sentence", sentence.user)
        self.assertIn("Do not reduce the line to the bare verb", sentence.user)
        self.assertNotIn("The topic is only the infinitive", sentence.user)
        from language_tutor.dialogue.conjugation_point import conjugation_gaps

        bare = Lesson(
            topic="Io vedo il mare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="conjugation",
            aspect_ratio="9:16",
            grammar_focus="see",
            setting="At the window",
            gloss_language="en",
            provider="test",
            lines=[Line(1, "teacher", "io vedo", "I see", "With the eyes", 2.4)],
        )
        self.assertIn("only the verb", " ".join(conjugation_gaps(bare, topic="Io vedo il mare", require_examples=False)))
        full = Lesson(
            topic="Io vedo il mare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="conjugation",
            aspect_ratio="9:16",
            grammar_focus="see",
            setting="At the window",
            gloss_language="en",
            provider="test",
            lines=[Line(1, "teacher", "io vedo il mare", "I see the sea", "With the eyes", 2.4)],
        )
        self.assertNotIn("only the verb", " ".join(conjugation_gaps(full, topic="Io vedo il mare", require_examples=False)))

    def test_a_verb_point_is_spoken_in_the_learner_language(self) -> None:
        from language_tutor.dialogue.conjugation_point import row_note, scene_name
        from language_tutor.render.frames import _conjugation_frames

        self.assertEqual(row_note("With someone || con"), ("With someone", "con"))
        self.assertEqual(row_note("Parlo. Parlare con is how you say who you speak with."), ("", ""))
        self.assertEqual(scene_name("A conversation"), "A conversation")
        self.assertEqual(scene_name("Parlo. Parlare con is how you say who you speak with."), "")
        lesson = Lesson(
            topic="fare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="conjugation",
            aspect_ratio="9:16",
            grammar_focus="do",
            setting="A morning",
            gloss_language="en",
            provider="test",
            lines=[
                Line(1, "teacher", "io faccio", "I do", "Daily tasks || cc", 2.4),
                Line(2, "teacher", "tu fai", "you do", "", 2.4),
            ],
        )
        with TemporaryDirectory() as folder:
            frames = _conjugation_frames(lesson, Path(folder))
        voices = [(frame["voice"], frame["language"]) for frame in frames if frame["voice"]]
        self.assertEqual(voices[0], ("io faccio", "it"))
        self.assertNotIn("fare", [voice for voice, _language in voices])
        self.assertTrue(all("Faccio, not fo" not in voice for voice, _language in voices))
        spoken = Lesson(
            topic="Io vedo il mare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="conjugation",
            aspect_ratio="9:16",
            grammar_focus="see",
            setting="At the window",
            gloss_language="en",
            provider="test",
            lines=[
                Line(1, "teacher", "vedo il mare dalla finestra", "I see the sea from the window", "", 2.4),
                Line(2, "teacher", "tu vedi il mare dalla finestra", "you see the sea from the window", "", 2.4),
            ],
        )
        with TemporaryDirectory() as folder:
            said = _conjugation_frames(spoken, Path(folder), include_examples=False)
        said_voices = [frame["voice"] for frame in said if frame["voice"]]
        self.assertEqual(said_voices, ["io vedo il mare dalla finestra", "tu vedi il mare dalla finestra"])

    def test_each_verb_keeps_its_own_rows_and_one_scene(self) -> None:
        fare = build_prompt(LessonRequest(topic="fare", mode="conjugation", target_language="it", learner_language="en", length=6, include_examples=True))
        parlare = build_prompt(LessonRequest(topic="parlare", mode="conjugation", target_language="it", learner_language="en", length=6, include_examples=True))
        dialogue = build_prompt(LessonRequest(topic="ordering coffee", mode="dialogue", target_language="it", learner_language="en"))
        for prompt in (fare, parlare, dialogue):
            self.assertIn("stored list", prompt.user)
        self.assertIn("scene name only", fare.user)
        self.assertIn("does not repeat the target", fare.user)
        self.assertIn("Do not copy the instruction text", fare.user)
        self.assertIn("empty", fare.user)
        self.assertNotIn("Daily tasks", fare.user)
        self.assertNotIn("mi piace", fare.user)

    def test_a_table_with_no_fact_is_rejected(self) -> None:
        from language_tutor.dialogue.conjugation_point import conjugation_gaps

        thin = Lesson(
            topic="parlare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="conjugation",
            aspect_ratio="9:16",
            grammar_focus="one sentence",
            setting="daily simple talk",
            gloss_language="en",
            provider="test",
            lines=[
                Line(1, "teacher", "io parlo", "I speak", "", 2.4, "target", "io parlo italiano || I speak Italian"),
                Line(2, "teacher", "tu parli", "you speak", "", 2.4, "target", "tu parli bene || You speak well"),
            ],
        )
        gaps = " ".join(conjugation_gaps(thin))
        self.assertIn("short meaning", gaps)
        self.assertIn("real scene", gaps)
        self.assertIn("only a table", gaps)
        self.assertIn("repeats the table form", gaps)
        taught = Lesson(
            topic="parlare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="conjugation",
            aspect_ratio="9:16",
            grammar_focus="to speak",
            setting="On the phone",
            gloss_language="en",
            provider="test",
            lines=[
                Line(
                    1,
                    "teacher",
                    "io parlo",
                    "I speak",
                    "",
                    2.4,
                    "target",
                    "Parlo con Marco al telefono. || I speak with Marco on the phone.",
                ),
                Line(
                    2,
                    "teacher",
                    "tu parli",
                    "you speak",
                    "With someone",
                    2.4,
                    "target",
                    "Parli con me adesso. || You are speaking with me now.",
                ),
            ],
        )
        self.assertEqual(conjugation_gaps(taught), [])
        repeated = Lesson(
            topic="parlare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="conjugation",
            aspect_ratio="9:16",
            grammar_focus="to speak.",
            setting="On the phone.",
            gloss_language="en",
            provider="test",
            lines=[
                Line(1, "teacher", "io parlo", "I speak", "", 2.4, "target", "io parlo con Marco. || I speak with Marco."),
                Line(
                    2,
                    "teacher",
                    "tu parli",
                    "you speak",
                    "With someone. Used with a person.",
                    2.4,
                    "target",
                    "tu parli con me. || You speak with me.",
                ),
            ],
        )
        from language_tutor.dialogue.conjugation_point import settle_conjugation

        settle_conjugation(repeated)
        self.assertEqual(repeated.grammar_focus, "to speak")
        self.assertEqual(repeated.setting, "On the phone")
        self.assertEqual(repeated.lines[0].example, "Parlo con Marco. || I speak with Marco.")
        self.assertEqual(repeated.lines[1].learning_point, "With someone")
        self.assertNotIn("tu parli", repeated.lines[1].example.casefold())
        self.assertEqual(conjugation_gaps(repeated), [])

    def test_a_conjugation_example_leaves_when_the_next_person_starts(self) -> None:
        from language_tutor.render.frames import _conjugation_frames
        from language_tutor.schema import Lesson, Line

        lesson = Lesson(
            topic="vedere",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="conjugation",
            aspect_ratio="9:16",
            grammar_focus="see",
            setting="",
            gloss_language="en",
            provider="test",
            lines=[
                Line(1, "teacher", "io vedo", "I see", "", 2.4, example="Vedo il mare. || I see the sea."),
                Line(2, "teacher", "tu vedi", "you see", "", 2.4, example="Vedi la casa. || You see the house."),
                Line(3, "teacher", "Io vedo un gatto.", "I see a cat.", "", 2.4),
            ],
        )
        with TemporaryDirectory() as folder:
            frames = _conjugation_frames(lesson, Path(folder), include_examples=True)
        voices = [(frame["voice"], frame["language"]) for frame in frames if frame["voice"]]
        self.assertEqual(
            voices,
            [
                ("io vedo", "it"),
                ("Vedo il mare.", "it"),
                ("tu vedi", "it"),
                ("Vedi la casa.", "it"),
            ],
        )
        self.assertNotIn("Io vedo un gatto.", [frame["voice"] for frame in frames])
        self.assertEqual(len(frames), 4)
        from language_tutor.render.guests import GUESTS
        from language_tutor.render.places import PLACES

        self.assertIn(frames[0]["place"], PLACES)
        self.assertEqual(frames[0]["guest"], "")
        spoken_examples = [frame for frame in frames if frame["voice"] in {"Vedo il mare.", "Vedi la casa."}]
        self.assertEqual(len(spoken_examples), 2)
        self.assertTrue(all(frame["guest"] in GUESTS for frame in spoken_examples))
        self.assertTrue(all(frame["place"] == frames[0]["place"] for frame in frames))
        bare = Lesson(
            topic="lavorare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="conjugation",
            aspect_ratio="9:16",
            grammar_focus="work",
            setting="",
            gloss_language="en",
            provider="test",
            lines=[
                Line(1, "teacher", "lavoro", "I work", "", 2.4, example="Lavoro in ufficio. || I work in the office."),
                Line(2, "teacher", "lavori", "you work", "", 2.4, example="Lavori qui? || Do you work here?"),
                Line(3, "teacher", "lavora", "he/she works", "", 2.4),
            ],
        )
        with TemporaryDirectory() as folder:
            bare_frames = _conjugation_frames(bare, Path(folder), include_examples=True)
        bare_voices = [frame["voice"] for frame in bare_frames if frame["voice"]]
        self.assertEqual(bare_voices, ["io lavoro", "Lavoro in ufficio.", "tu lavori", "Lavori qui?", "lui o lei lavora"])
        with TemporaryDirectory() as folder:
            quiet = _conjugation_frames(bare, Path(folder), include_examples=False)
        quiet_voices = [frame["voice"] for frame in quiet if frame["voice"]]
        self.assertEqual(quiet_voices, ["io lavoro", "tu lavori", "lui o lei lavora"])
        self.assertTrue(all(frame["guest"] == "" for frame in quiet))

    def test_pasted_wording_is_given_to_the_prompt(self) -> None:
        pasted = "Alex: I want a coffee.\nGiulia: Anything else?"
        prompt = build_prompt(_request(source_text=pasted))
        self.assertIn("I want a coffee.", prompt.user)
        self.assertIn("The learner pasted a hint.", prompt.user)
        self.assertIn("same way you would with no paste", prompt.user)
        self.assertIn(prompt.brief["topic"], prompt.user)
        self.assertIn(prompt.brief["mode"], prompt.user)
        from language_tutor.dialogue.providers import _chosen_lesson_mode, _chosen_topic

        request = _request(source_text=pasted, topic="salire vs scendere", mode="compare", style="whiteboard")
        self.assertEqual(_chosen_topic({"topic": "something else"}, request), "salire vs scendere")
        self.assertEqual(_chosen_lesson_mode({"mode": "dialogue"}, request), "compare")
        self.assertIn("One line, one spoken language.", prompt.user)
        self.assertTrue(prompt.brief["has_source_text"])

    def test_outside_source_decides_whether_the_paste_is_the_whole_lesson(self) -> None:
        from language_tutor.dialogue.prompts import hint_limit, lesson_length, source_pairs

        paste = "Io mai mangio carne\tNon mangio mai carne\nIo già ho mangiat Ho già mangiato"
        pairs = source_pairs(paste)
        self.assertEqual(pairs[0], ("Io mai mangio carne", "Non mangio mai carne"))
        self.assertEqual(pairs[1], ("Io già ho mangiat", "Ho già mangiato"))
        closed = _request(topic="order", mode="mistakes", length=4, source_text=paste, outside_source=False)
        self.assertEqual(lesson_length(closed), 4)
        self.assertEqual(hint_limit(closed), 2)
        prompt = build_prompt(closed)
        self.assertIn("outside_source is off", prompt.user)
        self.assertIn("Do not go broader than the hint", prompt.user)
        self.assertIn("Number of lines: 2", prompt.user)
        self.assertIn("The word order is not the subject", prompt.user)
        self.assertIn("same way you would with no paste", prompt.user)
        self.assertIn("what not to say", prompt.user)
        opened = _request(topic="order", mode="mistakes", length=4, source_text=paste, outside_source=True)
        opened_prompt = build_prompt(opened)
        self.assertIn("outside_source is on", opened_prompt.user)
        self.assertIn("go broader than the hint", opened_prompt.user)
        self.assertIsNone(hint_limit(opened))
        self.assertIn("Number of lines: 4", opened_prompt.user)

    def test_source_file_is_read_when_the_json_field_is_empty(self) -> None:
        with TemporaryDirectory() as folder:
            folder_path = Path(folder)
            request_path = folder_path / "request.json"
            request_path.write_text(
                json.dumps(
                    {
                        "topic": "cafe",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "dialogue",
                        "line_count": 6,
                        "provider": "offline",
                        "source_text": "",
                    }
                ),
                encoding="utf-8",
            )
            (folder_path / "source.txt").write_text(
                "# comment\n\nMarco: Where is the station?\n",
                encoding="utf-8",
            )
            request = load_request(request_path)
        self.assertIn("Where is the station?", request.source_text)

    def test_an_explanation_is_spoken_once(self) -> None:
        line = Line(
            1,
            "teacher",
            "mi dispiace",
            "If you are truly sorry, say mi dispiace.",
            "the phrase to use",
            3.0,
            "learner",
        )
        self.assertEqual(
            _spoken_lines("Teacher", line),
            ["Teacher: If you are truly sorry, say mi dispiace."],
        )

    def test_an_example_stays_with_its_phrase(self) -> None:
        line = Line(
            1,
            "teacher",
            "ci sta",
            "That works.",
            "the phrase to use",
            3.0,
            "target",
            "Andiamo a prendere un caffè? — Sì, ci sta!",
        )
        self.assertEqual(
            _spoken_lines("Teacher", line),
            [
                "Teacher: ci sta",
                "  That works.",
                "  Example: Andiamo a prendere un caffè? — Sì, ci sta!",
            ],
        )

    def test_short_vocabulary_is_filled_from_the_lines(self) -> None:
        filled = _fill_vocabulary(
            [VocabItem("vado", "I go")],
            [
                Line(1, "teacher", "vai", "you go", "tu", 3.0, "target"),
                Line(2, "teacher", "va", "he goes", "lui", 3.0, "target"),
            ],
        )
        self.assertEqual([item.target for item in filled], ["vado", "vai", "va"])

    def test_a_topic_list_is_kept_and_only_spelling_may_change(self) -> None:
        topic = "[drink,i drink coffee,i dranked coffee yesteday]"
        prompt = build_prompt(_request(topic=topic, mode="words", length=6))
        self.assertIn("Take each item as it is", prompt.user)
        self.assertIn("correct spelling and grammar", prompt.user)
        self.assertIn("i dranked coffee yesteday", prompt.user)
        self.assertIn("Number of lines: 3", prompt.user)
        self.assertNotIn("fill the rest", prompt.user)
        plain = build_prompt(_request(topic="daily actions", mode="words"))
        self.assertIn("fill the rest", plain.user)
        from language_tutor.dialogue.prompts import topic_subjects
        from language_tutor.dialogue.quiz_cards import situation_plan, vocabulary_plan

        self.assertEqual(topic_subjects("train station, gym"), ["train station", "gym"])
        self.assertEqual(topic_subjects("gym, cafe"), ["gym", "cafe"])
        self.assertEqual(topic_subjects("[drink, coffee]"), [])
        self.assertEqual(topic_subjects("andare vs venire"), [])
        several = build_prompt(_request(topic="train station, gym", mode="dialogue", length=4))
        self.assertIn("Cover every subject", several.user)
        self.assertIn("1. train station", several.user)
        self.assertIn("2. gym", several.user)
        places = build_prompt(_request(topic="gym, cafe", mode="story", length=4))
        self.assertIn("Cover every subject", places.user)
        words = build_prompt(_request(topic="Magari, comunque, infatti", mode="quiz", quiz="vocabulary", length=6))
        self.assertNotIn("Cover every subject", words.user)
        quiz = build_prompt(_request(topic="train station, gym", mode="quiz", quiz="listening", length=4))
        self.assertIn("Cover every subject", quiz.user)
        self.assertIn("Number of lines: 4", quiz.user)
        self.assertEqual(vocabulary_plan("train station, gym", "A1").kind, "theme")
        self.assertEqual(vocabulary_plan("Magari, comunque, infatti", "A2").kind, "exact")
        self.assertEqual(situation_plan("train station, gym", "A1").kind, "theme")

    def test_words_prompt_asks_for_sayable_chunks(self) -> None:
        prompt = build_prompt(_request(topic="daily actions", mode="words"))
        self.assertIn("I go", prompt.user)
        self.assertIn("I eat", prompt.user)
        self.assertIn("I sleep", prompt.user)
        self.assertIn("Take the topic seriously", prompt.user)
        self.assertIn("daily actions", prompt.user)
        self.assertIn("best beginner phrases", prompt.user)

    def test_compare_mode_speaks_italian_and_keeps_english_on_the_card(self) -> None:
        from language_tutor.dialogue.prompts import chosen_mode
        from language_tutor.render.compare_board import _ending_split, compare_frames

        self.assertEqual(chosen_mode("vs", "dialogue"), "compare")
        prompt = build_prompt(_request(topic="andare vs venire", mode="compare", length=6))
        self.assertIn("andare vs venire", prompt.user)
        self.assertIn("same sentence frame", prompt.user)
        self.assertIn("Do not put one side on its own line", prompt.user)
        self.assertIn("Left || Right || left English || right English", prompt.user)
        self.assertIn("left sentence || right sentence", prompt.user)
        self.assertNotIn("word list is only the word", prompt.user)
        self.assertIn("template=situation", prompt.user)
        self.assertIn("not a conjugation", prompt.user)
        self.assertEqual(_ending_split("Lavorare", "Lavorato"), ("Lavor", "are", "Lavor", "ato"))
        self.assertIsNone(_ending_split("Andare", "Venire"))
        lesson = Lesson(
            topic="lavorare present and past",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="compare",
            aspect_ratio="9:16",
            grammar_focus="Lavorare || Lavorato || to work || worked",
            setting="A tutor compares the present and the past.",
            gloss_language="en",
            provider="test",
            lines=[
                Line(1, "teacher", "io lavoro || ho lavorato", "I work || I worked", "io", 2.4, "target"),
                Line(2, "teacher", "tu lavori || hai lavorato", "you work || you worked", "tu", 2.4, "target"),
            ],
        )
        with TemporaryDirectory() as folder:
            frames = compare_frames(lesson, Path(folder), "Learn Italian A1 in 20 days", gender="female")
            from PIL import Image

            mark = Image.open(frames[0]["path"]).convert("RGB")
            badge = mark.crop((58, 62, 214, 218))
            self.assertLess(min(pixel[0] for pixel in badge.getdata()), 80)
            chip = mark.crop((800, 100, 1040, 180))
            self.assertTrue(any(red > 180 and green < 80 for red, green, blue in chip.getdata()))
        voices = [frame["voice"] for frame in frames if frame["language"] == "it"]
        self.assertEqual(voices[0], "Io lavoro oggi.")
        self.assertEqual(voices[1], "Ho lavorato ieri.")
        self.assertEqual(voices[2], "Tu lavori oggi.")
        self.assertEqual(voices[3], "Hai lavorato ieri.")
        self.assertGreater(len(frames), 4)
        italian = [frame for frame in frames if frame["language"] == "it"]
        from language_tutor.render.guests import GUESTS

        self.assertIn(italian[0]["guest"], GUESTS)
        self.assertIn(italian[1]["guest"], GUESTS)
        self.assertNotEqual(italian[0]["guest"], italian[1]["guest"])
        self.assertNotEqual(italian[2]["guest"], italian[3]["guest"])
        self.assertTrue(all(frame["speaker_gender"] == "female" for frame in italian[:4]))
        self.assertEqual(frames[0]["language"], "en")
        self.assertTrue(any(frame["voice"].startswith("Your turn.") for frame in frames))
        self.assertTrue(any(frame["duration_sec"] >= 4 for frame in frames))
        self.assertTrue(all(frame.get("gesture") for frame in frames))
        self.assertTrue(all("I work" not in frame["voice"] and "you work" not in frame["voice"] for frame in frames))
        self.assertTrue(all(frame["language"] == "it" for frame in italian))
        self.assertTrue(all(frame.get("place") for frame in frames))
        from language_tutor.render.places import PLACES

        self.assertIn(frames[0]["place"], PLACES)
        from language_tutor.dialogue.validate import validate_lesson
        from language_tutor.schema import Character, VocabItem

        broken = Lesson(
            topic="venire vs andare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="compare",
            aspect_ratio="9:16",
            grammar_focus="Venire || Andare || to come || to go",
            setting="A tutor compares the two verbs.",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Luca", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[
                VocabItem("venire", "to come"),
                VocabItem("andare", "to go"),
                VocabItem("qui", "here"),
            ],
            recap=["Venire comes toward you. Andare goes away.", "Use qui for venire and lì for andare."],
            lines=[
                Line(1, "teacher", "venire", "to come", "one side", 2.4, "target"),
                Line(2, "teacher", "andare", "to go", "other side", 2.4, "target"),
                Line(3, "teacher", "vengo", "I come", "form", 2.4, "target"),
                Line(4, "teacher", "vado", "I go", "form", 2.4, "target"),
            ],
        )
        check = validate_lesson(broken, include_quiz=False)
        self.assertTrue(any("both sides" in error for error in check.errors))
        from language_tutor.dialogue.compare_pairs import prepare_compare

        fixed = prepare_compare(broken, "venire vs andare")
        self.assertEqual(fixed.lines[0].target, "venire")
        self.assertNotIn("Vieni qui", fixed.lines[0].target)
        self.assertTrue(fixed.setting.startswith("template=situation"))
        self.assertTrue(any("both sides" in error for error in validate_lesson(fixed, include_quiz=False).errors))
        from language_tutor.dialogue.compare_pairs import apply_presentation

        shown = apply_presentation(
            Lesson(
                topic="entrare vs uscire",
                learner_language="en",
                target_language="it",
                level="A1",
                style="whiteboard",
                mode="compare",
                aspect_ratio="9:16",
                grammar_focus="Entrare || Uscire || to enter || to go out",
                setting="template=situation",
                gloss_language="en",
                provider="test",
                characters=[Character("teacher", "Luca", "teacher", "A calm tutor.", "teacher_warm")],
                vocabulary=[
                    VocabItem("entrare", "to enter"),
                    VocabItem("uscire", "to go out"),
                    VocabItem("casa", "home"),
                ],
                recap=["hook: Which door?", "difference: In or out.", "mistake: Same door.", "takeaway: Enter in. Go out."],
                lines=[
                    Line(1, "teacher", "Entro. || Esco.", "I come in. || I go out.", "", 2.4, "target"),
                    Line(2, "teacher", "Entra in casa. || Esce di casa.", "She comes in. || She goes out.", "", 2.4, "target"),
                    Line(3, "teacher", "Entriamo. || Usciamo.", "We come in. || We go out.", "", 2.4, "target"),
                    Line(4, "teacher", "Entrano. || Escono.", "They come in. || They go out.", "", 2.4, "target"),
                ],
            ),
            {
                "grammar_focus": "Entrare || Uscire || to enter || to go out",
                "left_key": "Go in",
                "right_key": "Go out",
                "use_left": "Use entrare when you go into a place. If you are leaving, entrare is the wrong word.",
                "use_right": "Use uscire when you leave a place. If you are going in, uscire is the wrong word.",
                "lines": [
                    {"target": "Entro in casa. || Esco di casa.", "learner": "I come in. || I go out."},
                    {"target": "Entra. || Esce.", "learner": "Come in. || Go out."},
                    {"target": "Entriamo. || Usciamo.", "learner": "We come in. || We go out."},
                    {"target": "Entrano qui. || Escono.", "learner": "They come in. || They go out."},
                ],
            },
        )
        self.assertEqual(shown.lines[0].target, "Entro in casa. || Esco di casa.")
        self.assertTrue(any(item.startswith("left_key:") for item in shown.recap))
        self.assertTrue(any(item.startswith("use_left:") for item in shown.recap))
        with TemporaryDirectory() as folder:
            pair_frames = compare_frames(shown, Path(folder), "Learn Italian A1 in 20 days")
        voices = [frame["voice"] for frame in pair_frames if frame["voice"]]
        self.assertEqual(len(shown.lines), 2)
        self.assertFalse(any(frame.get("slide") for frame in pair_frames))
        self.assertEqual(voices[0], "Entrare.")
        self.assertEqual(voices[1], "Uscire.")
        self.assertEqual(voices[2], "Entro in casa.")
        self.assertEqual(voices[3], "Esco di casa.")
        self.assertEqual(len(voices), 6)
        self.assertNotIn("Watch Entrare.", voices)
        self.assertNotIn("Entrano qui.", voices)
        self.assertNotIn("Venire.", voices)
        self.assertTrue(any(frame.get("guest") for frame in pair_frames))
        self.assertTrue(all(frame.get("place") for frame in pair_frames))
        tense = prepare_compare(
            Lesson(
                topic="lavorare present and past",
                learner_language="en",
                target_language="it",
                level="A1",
                style="whiteboard",
                mode="compare",
                aspect_ratio="9:16",
                grammar_focus="present and past",
                setting="A tutor compares the present and the past.",
                gloss_language="en",
                provider="test",
                characters=[Character("teacher", "Luca", "teacher", "A calm tutor.", "teacher_warm")],
                vocabulary=[VocabItem("lavorare", "to work"), VocabItem("lavorato", "worked"), VocabItem("ho", "I have")],
                recap=["One side.", "Other side."],
                lines=[Line(1, "teacher", "lavorare", "to work", "", 2.4, "target")],
            ),
            "lavorare present and past",
        )
        self.assertEqual(tense.lines[0].target, "Io lavoro || Io ho lavorato")
        self.assertEqual(tense.lines[0].learner, "I work || I worked")
        self.assertEqual(tense.lines[2].target, "Lui lavora || Lui ha lavorato")
        self.assertEqual(tense.lines[3].target, "Lei lavora || Lei ha lavorato")
        self.assertEqual(tense.lines[3].learner, "she works || she worked")
        self.assertEqual(tense.lines[6].target, "Loro lavorano || Loro hanno lavorato")
        self.assertEqual(len(tense.lines), 7)
        self.assertTrue(tense.setting.startswith("template=sentence"))
        spoken = prepare_compare(
            Lesson(
                topic="lavoro vs lavorato",
                learner_language="en",
                target_language="it",
                level="A1",
                style="whiteboard",
                mode="compare",
                aspect_ratio="9:16",
                grammar_focus="work",
                setting="",
                gloss_language="en",
                provider="test",
                characters=[Character("teacher", "Luca", "teacher", "A calm tutor.", "teacher_warm")],
                vocabulary=[VocabItem("lavoro", "I work"), VocabItem("lavorato", "worked"), VocabItem("ho", "I have")],
                recap=["One side.", "Other side."],
                lines=[Line(1, "teacher", "lavoro", "I work", "", 2.4, "target")],
            ),
            "lavoro vs lavorato",
        )
        self.assertTrue(spoken.setting.startswith("template=sentence"))
        self.assertIn("ho lavorato", spoken.lines[0].target.casefold())
        self.assertTrue(any(item.startswith("mistake:") for item in tense.recap))
        mixed = prepare_compare(
            Lesson(
                topic="sapere vs conocere",
                learner_language="en",
                target_language="it",
                level="A1",
                style="whiteboard",
                mode="compare",
                aspect_ratio="9:16",
                grammar_focus="sapere",
                setting="A tutor compares two words.",
                gloss_language="en",
                provider="test",
                characters=[Character("teacher", "Luca", "teacher", "A calm tutor.", "teacher_warm")],
                vocabulary=[
                    VocabItem("sapere", "to know"),
                    VocabItem("conocere", "to know"),
                    VocabItem("risposta", "answer"),
                ],
                recap=["one", "two"],
                lines=[
                    Line(1, "teacher", "sapere", "to know", "", 2.4, "target"),
                    Line(2, "teacher", "so", "I know", "", 2.4, "target"),
                    Line(3, "teacher", "conocere", "to know", "", 2.4, "target"),
                    Line(4, "teacher", "conosco", "I know", "", 2.4, "target"),
                ],
            ),
            "sapere vs conocere",
        )
        self.assertTrue(mixed.setting.startswith("template=overlap"))
        self.assertEqual(mixed.lines[0].target, "sapere")
        self.assertNotIn("So la risposta", mixed.lines[0].target)
        headed = prepare_compare(
            Lesson(
                topic="salire vs scendere",
                learner_language="en",
                target_language="it",
                level="A1",
                style="whiteboard",
                mode="compare",
                aspect_ratio="9:16",
                grammar_focus="the difference between the two verbs",
                setting="A tutor compares two verbs.",
                gloss_language="en",
                provider="test",
                characters=[Character("teacher", "Luca", "teacher", "A calm tutor.", "teacher_warm")],
                vocabulary=[
                    VocabItem("salire", "to go up"),
                    VocabItem("scendere", "to go down"),
                    VocabItem("scale", "stairs"),
                ],
                recap=["one", "two"],
                lines=[
                    Line(1, "teacher", "salire", "to go up", "", 2.4, "target"),
                    Line(2, "teacher", "scendere", "to go down", "", 2.4, "target"),
                    Line(3, "teacher", "Salgo.", "I go up.", "", 2.4, "target"),
                    Line(4, "teacher", "Scendo.", "I go down.", "", 2.4, "target"),
                ],
            ),
            "salire vs scendere",
        )
        self.assertTrue(headed.grammar_focus.startswith("Salire || Scendere"))
        self.assertEqual(headed.lines[0].target, "salire")
        from language_tutor.dialogue.providers import _fold_compare_row

        folded = _fold_compare_row("Vengo qui.", "I come here.", "Vado lì. || I go there.")
        self.assertEqual(folded, ("Vengo qui. || Vado lì.", "I come here. || I go there."))
        slashed = _fold_compare_row("io lavoro / ho lavorato", "I work / I worked", "")
        self.assertEqual(slashed, ("io lavoro || ho lavorato", "I work || I worked"))

    def test_pp_compare_names_past_vs_present_above_the_chart(self) -> None:
        from PIL import Image

        from language_tutor.dialogue.compare_pairs import prepare_compare
        from language_tutor.render.compare_board import HEIGHT, WIDTH, _paint_pp_title, compare_frames

        lesson = Lesson(
            topic="lavorare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="compare",
            aspect_ratio="9:16",
            grammar_focus="work",
            setting="A tutor compares the present and the past.",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Luca", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[VocabItem("lavorare", "to work"), VocabItem("lavorato", "worked"), VocabItem("ho", "I have")],
            recap=["One side.", "Other side."],
            lines=[Line(1, "teacher", "lavorare", "to work", "", 2.4, "target")],
        )
        marked = prepare_compare(lesson, "lavorare", kind="pp")
        plain = prepare_compare(lesson, "lavorare vs lavorato")
        self.assertIn("compare=pp", marked.setting)
        self.assertTrue(marked.setting.startswith("template=sentence"))
        self.assertIn("ho lavorato", marked.lines[0].target.casefold())
        self.assertNotIn("compare=pp", plain.setting)
        prompt = build_prompt(
            LessonRequest(
                topic="lavorare vs lavorato",
                mode="compare",
                compare="pp",
                target_language="it",
                learner_language="en",
            )
        )
        self.assertIn("Past vs present", prompt.user)
        with TemporaryDirectory() as folder:
            pictures = compare_frames(marked, Path(folder), "Learn Italian A1 in 20 days")
        self.assertEqual(pictures[0]["language"], "it")
        self.assertIn("oggi", pictures[0]["voice"].casefold())
        self.assertTrue(pictures)
        self.assertTrue(all(frame["language"] == "it" for frame in pictures))
        self.assertFalse(any(frame["voice"].startswith("Your turn.") for frame in pictures))
        self.assertIn("ieri", pictures[-1]["voice"].casefold())
        from language_tutor.render.compare_board import _person_lines

        entered = _person_lines(
            ("Tu entri", "Tu sei entrato", "you", "you"),
            "pp",
            ("Entrare", "Entrato", "entrare", "entrato"),
        )
        self.assertEqual(entered[0][0], "You enter today")
        self.assertEqual(entered[1][0], "You entered yesterday")
        self.assertEqual(entered[0][1], "Tu entri oggi")
        self.assertEqual(entered[1][1], "Tu sei entrato ieri")
        ahead = _person_lines(
            ("Lei entra", "Lei entrerà", "she", "she"),
            "pf",
            ("Entrare", "Entrerà", "entrare", "entrerà"),
        )
        self.assertEqual(ahead[0][0], "She enters today")
        self.assertEqual(ahead[1][0], "She will enter tomorrow")
        kept = _person_lines(
            ("io lavoro", "ho lavorato", "I work", "I worked"),
            "",
            ("Lavorare", "Lavorato", "to work", "worked"),
        )
        self.assertEqual(kept[0][0], "I work today")
        self.assertEqual(kept[1][0], "I worked yesterday")
        image = Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255))
        _paint_pp_title(image)
        band = image.crop((0, 230, WIDTH, 310))
        self.assertTrue(any(pixel != (255, 255, 255) for pixel in band.getdata()))

    def test_pf_compare_names_past_vs_future_above_the_chart(self) -> None:
        from PIL import Image

        from language_tutor.dialogue.compare_pairs import _future_forms, prepare_compare
        from language_tutor.render.compare_board import HEIGHT, WIDTH, _paint_pp_title, compare_frames
        from language_tutor.request_file import _compare_kind

        self.assertEqual(_compare_kind("pf"), "pf")
        self.assertEqual(_compare_kind("past vs future"), "pf")
        self.assertEqual(_future_forms("lavorare")[0], "lavorerò")
        self.assertEqual(_future_forms("mangiare")[0], "mangerò")
        self.assertEqual(_future_forms("essere")[0], "sarò")
        self.assertEqual(_future_forms("andare")[0], "andrò")
        lesson = Lesson(
            topic="lavorare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="compare",
            aspect_ratio="9:16",
            grammar_focus="work",
            setting="A tutor compares the past and the future.",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Luca", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[VocabItem("lavorare", "to work"), VocabItem("lavorato", "worked")],
            recap=["One side.", "Other side."],
            lines=[Line(1, "teacher", "lavorare", "to work", "", 2.4, "target")],
        )
        marked = prepare_compare(lesson, "lavorare", kind="pf")
        self.assertIn("compare=pf", marked.setting)
        self.assertTrue(marked.setting.startswith("template=sentence"))
        self.assertIn("io lavoro", marked.lines[0].target.casefold())
        self.assertIn("lavorerò", marked.lines[0].target.casefold())
        self.assertNotIn("ho lavorato", marked.lines[0].target.casefold())
        self.assertTrue(marked.grammar_focus.startswith("Lavorare ||"))
        prompt = build_prompt(
            LessonRequest(
                topic="lavorare",
                mode="compare",
                compare="pf",
                target_language="it",
                learner_language="en",
            )
        )
        self.assertIn("Present to future", prompt.user)
        with TemporaryDirectory() as folder:
            pictures = compare_frames(marked, Path(folder), "Learn Italian A1 in 20 days")
        self.assertEqual(pictures[0]["language"], "it")
        self.assertIn("oggi", pictures[0]["voice"].casefold())
        self.assertIn("lavoro", pictures[0]["voice"].casefold())
        self.assertIn("domani", pictures[1]["voice"].casefold())
        self.assertTrue(all(frame["language"] == "it" for frame in pictures))
        self.assertFalse(any(frame["voice"].startswith("Your turn.") for frame in pictures))
        self.assertIn("domani", pictures[-1]["voice"].casefold())
        image = Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255))
        _paint_pp_title(image, "pf")
        band = image.crop((0, 230, WIDTH, 310))
        self.assertTrue(any(pixel != (255, 255, 255) for pixel in band.getdata()))

    def test_a_headline_sits_under_the_logo_and_the_lesson_starts_below_it(self) -> None:
        from PIL import ImageDraw

        from language_tutor.render.frames import HEIGHT, WIDTH, stamp_headline

        page = Image.new("RGB", (WIDTH, HEIGHT), (245, 236, 220))
        draw = ImageDraw.Draw(page)
        draw.rectangle((80, 226, 400, 294), fill=(20, 96, 230))
        draw.rectangle((70, 200, 200, 217), fill=(24, 54, 24))
        same = stamp_headline(page.copy(), "")
        self.assertEqual(same.getpixel((100, 250)), (20, 96, 230))
        titled = stamp_headline(page, "Learn Italian by Love")
        self.assertNotEqual(titled.getpixel((100, 250)), (20, 96, 230))
        self.assertTrue(any(titled.getpixel((100, y)) == (20, 96, 230) for y in range(420, 900)))
        below = titled.crop((0, 218, WIDTH, HEIGHT))
        self.assertFalse(any(pixel == (24, 54, 24) for pixel in below.getdata()))
        band = [pixel for pixel in titled.crop((0, 250, WIDTH, 460)).getdata()]
        self.assertTrue(any(pixel != (245, 236, 220) for pixel in band))

    def test_situation_compare_uses_the_two_topic_words(self) -> None:
        from language_tutor.dialogue.compare_pairs import prepare_compare
        from language_tutor.request_file import _compare_kind

        self.assertEqual(_compare_kind("situation"), "situation")
        lesson = Lesson(
            topic="salire vs scendere",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="compare",
            aspect_ratio="9:16",
            grammar_focus="salire vs scendere || salire vs scendere || to go up || to go down",
            setting="A tutor compares the two words.",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Luca", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[VocabItem("salire", "to go up"), VocabItem("scendere", "to go down")],
            recap=[
                "hook: Which way?",
                "difference: Up or down.",
                "mistake: The wrong way.",
                "takeaway: Up, then down.",
                "use_left: Use salire when you go up. If you are going down, salire is the wrong word.",
                "use_right: Use scendere when you go down. If you are going up, scendere is the wrong word.",
            ],
            lines=[
                Line(1, "teacher", "Salgo le scale. || Scendo le scale.", "I go up the stairs. || I go down the stairs.", "", 2.4, "target"),
            ],
        )
        marked = prepare_compare(lesson, "salire vs scendere", kind="situation")
        self.assertIn("compare=situation", marked.setting)
        self.assertTrue(marked.setting.startswith("template=situation"))
        self.assertTrue(marked.grammar_focus.startswith("Salire || Scendere"))
        prompt = build_prompt(
            LessonRequest(
                topic="venire vs andare",
                mode="compare",
                compare="situation",
                target_language="it",
                learner_language="en",
            )
        )
        self.assertIn("two words", prompt.user)
        self.assertIn("template=situation", prompt.user)
        self.assertIn("use_left", prompt.user)
        self.assertIn("at most 8 words", prompt.user)
        self.assertIn("not a sentence", prompt.user)
        self.assertIn("only the word swapped", prompt.user)
        self.assertIn("must be different contexts", prompt.user)
        self.assertIn("different place", prompt.user)
        self.assertIn("own use", prompt.user)
        self.assertNotIn("one shared scene", prompt.user)
        self.assertNotIn("do not have to share a category", prompt.user)
        from language_tutor.dialogue.compare_pairs import same_example_context

        self.assertTrue(same_example_context("You are my love, I love you.", "You are a dear friend, I love you."))
        self.assertTrue(same_example_context("Salgo le scale.", "Scendo le scale."))
        self.assertFalse(same_example_context("Ti amo da sempre.", "Voglio bene al mio cane."))
        self.assertFalse(same_example_context("Salgo le scale.", "Il prezzo scende ogni giorno."))
        self.assertIn("real difference", prompt.user)
        self.assertTrue(any(item.startswith("use_left:") for item in marked.recap))
        self.assertTrue(any(item.startswith("use_right:") for item in marked.recap))
        from language_tutor.render.compare_board import _pair_uses
        from language_tutor.dialogue.compare_pairs import read_plan

        both = _pair_uses(marked, "Salire", "Scendere", read_plan(marked))
        self.assertTrue(both[0])
        self.assertTrue(both[1])
        keys_only = Lesson(
            topic="salire vs scendere",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="compare",
            aspect_ratio="9:16",
            grammar_focus="Salire || Scendere || to go up || to go down",
            setting="template=situation",
            gloss_language="en",
            provider="test",
            recap=["left_key: Going up", "right_key: Going down"],
            lines=[Line(1, "teacher", "Salgo. || Scendo.", "I go up. || I go down.", "", 2.4, "target")],
        )
        labeled = _pair_uses(keys_only, "Salire", "Scendere", read_plan(keys_only))
        self.assertEqual(labeled, ("Going up", "Going down"))
        one_side = Lesson(
            topic="salire vs scendere",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="compare",
            aspect_ratio="9:16",
            grammar_focus="Salire || Scendere || to go up || to go down",
            setting="template=situation",
            gloss_language="en",
            provider="test",
            recap=["use_left: Going up"],
            lines=[Line(1, "teacher", "Salgo. || Scendo.", "I go up. || I go down.", "Going up || Going down", 2.4, "target")],
        )
        filled = _pair_uses(one_side, "Salire", "Scendere", read_plan(one_side))
        self.assertEqual(filled, ("Going up", "Going down"))
        from language_tutor.render.compare_board import _situation_glosses, compare_frames

        self.assertEqual(_situation_glosses(marked, "Salire", "Scendere", ("Salire", "Scendere", "to go up", "to go down")), ("To go up", "To go down"))
        with TemporaryDirectory() as folder:
            wide_frames = compare_frames(marked, Path(folder), "Learn Italian A1 in 20 days", wide=True)
            with Image.open(wide_frames[0]["path"]) as image:
                self.assertEqual(image.size, (1920, 1080))
                self.assertNotEqual(image.getpixel((240, 360)), image.getpixel((1400, 520)))

    def test_a_run_stops_after_the_pictures(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            request_dir = root / "01_input"
            request_dir.mkdir()
            (request_dir / "request.json").write_text(
                json.dumps(
                    {
                        "topic": "ordering coffee at a cafe",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "dialogue",
                        "line_count": 6,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            result = run(root)
        self.assertEqual(result["stop_after"], "frames")
        self.assertEqual(result["next_stage"], "voice")
        self.assertIn("frames", result)
        self.assertNotIn("voice", result)
        self.assertNotIn("stop_after", _request().to_dict())

    def test_upload_text_names_the_lesson_and_the_beginner(self) -> None:
        from language_tutor.publish.metadata import adopt_reply, local_metadata

        lesson = Lesson(
            topic="sapere vs conoscere",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="compare",
            aspect_ratio="9:16",
            grammar_focus="Sapere || Conoscere || to know a fact || to know a person or place",
            setting="template=overlap",
            gloss_language="en",
            provider="test",
            lines=[
                Line(1, "teacher", "So la risposta. || Conosco Luca.", "I know the answer. || I know Luca.", "", 2.4, "target"),
            ],
        )
        pack = local_metadata(lesson, "Learn Italian A1 in 20 days", 48)
        self.assertIn("sapere", pack["youtube_title"].casefold())
        self.assertLessEqual(len(pack["youtube_title"]), 70)
        self.assertEqual(len(pack["youtube_hashtags"]), 3)
        self.assertFalse(pack["made_for_kids"])
        self.assertEqual(pack["category"], "Education")
        self.assertIn("A1", pack["audience"])
        self.assertIn("Short", pack["audience"])
        self.assertIn("Learn Italian A1 in 20 days", pack["playlist"])
        drifted = adopt_reply(pack, {"youtube_title": "You won't believe this trick"}, lesson.topic)
        self.assertIn("sapere", drifted["youtube_title"].casefold())
        kept = adopt_reply(pack, {"youtube_title": "Sapere vs conoscere for A1"}, lesson.topic)
        self.assertEqual(kept["youtube_title"], "Sapere vs conoscere for A1")
        words = local_metadata(
            Lesson(
                topic="Allora, infatti, invece",
                learner_language="en",
                target_language="it",
                level="A1",
                style="whiteboard",
                mode="words",
                aspect_ratio="9:16",
                grammar_focus="connectors",
                setting="desk",
                gloss_language="en",
                provider="test",
                lines=[Line(1, "teacher", "Allora", "so", "", 2.4, "target")],
            ),
            "",
            40,
        )
        self.assertIn("Allora, infatti, invece", words["youtube_title"])
        self.assertNotIn(" vs ", words["youtube_title"])

    def test_video_format_is_a_wide_frame(self) -> None:
        from PIL import ImageDraw

        from language_tutor.publish.metadata import local_metadata
        from language_tutor.render.dialogue_board import dialogue_frames
        from language_tutor.render.stage import widen_page

        lesson = Lesson(
            topic="ordering a coffee",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="dialogue",
            aspect_ratio="16:9",
            grammar_focus="A café order",
            setting="A café counter",
            gloss_language="en",
            provider="test",
            characters=[Character("learner", "Alex", "learner", "A guest", "learner_mid")],
            lines=[Line(1, "learner", "Un caffè, per favore.", "A coffee, please.", "Order", 3.0, "target")],
        )
        with TemporaryDirectory() as folder:
            frames = dialogue_frames(lesson, plan_shots(lesson), Path(folder), "Learn Italian A1 in 20 days", wide=True, with_photo=False)
            with Image.open(frames[0]["path"]) as image:
                self.assertEqual(image.size, (1920, 1080))
                self.assertNotEqual(image.getpixel((280, 360)), image.getpixel((1500, 620)))
            short_dir = Path(folder) / "short"
            short_dir.mkdir()
            short = dialogue_frames(lesson, plan_shots(lesson), short_dir, "Learn Italian A1 in 20 days", with_photo=False)
            with Image.open(short[0]["path"]) as short_image:
                self.assertEqual(short_image.size, (1080, 1920))
        page = Image.new("RGB", (1080, 1920), (246, 240, 228))
        ImageDraw.Draw(page).rectangle((40, 1100, 1040, 1880), fill=(30, 70, 180))
        wide = widen_page(page)
        self.assertEqual(wide.size, (1920, 1080))
        self.assertLess(wide.getpixel((1400, 540))[0], wide.getpixel((300, 540))[0])
        pack = local_metadata(lesson, "Learn Italian A1 in 20 days", 70)
        self.assertIn("16:9", pack["audience"])
        self.assertNotIn("Short", pack["audience"])
        from language_tutor.dialogue.program import video_bounds

        self.assertIsNone(video_bounds(_request(mode="dialogue", length=6)))
        self.assertEqual(video_bounds(_request(mode="dialogue", length=6, format="video")), (8, 40))
        self.assertEqual(video_bounds(_request(mode="dialogue", length=12, format="video")), (8, 12))
        self.assertEqual(video_bounds(_request(mode="dialogue", length=20, format="video")), (8, 20))
        self.assertIsNone(video_bounds(_request(mode="quiz", quiz="listening", length=2, format="video")))
        prompt = build_prompt(_request(mode="dialogue", length=6, format="video"))
        self.assertIn("from 8 to 40", prompt.user)
        self.assertIn("Do not add a weaker line", prompt.user)
        from language_tutor.dialogue.program import line_cap

        self.assertEqual(line_cap(_request(mode="dialogue", length=6, format="video")), 40)
        full = build_prompt(_request(mode="dialogue", length=20, format="video"))
        self.assertIn("Number of lines: 20 at most.", full.user)
        self.assertIn("Use at least 8.", full.user)
        self.assertIn("Aim close to 20", full.user)
        self.assertEqual(line_cap(_request(mode="quiz", quiz="vocabulary", length=8, format="video")), 8)
        asked = build_prompt(_request(mode="quiz", quiz="vocabulary", length=8, format="video", topic="ordering coffee"))
        self.assertIn("Number of lines: 8 at most.", asked.user)
        self.assertIn("Aim close to 8", asked.user)
        self.assertIn("Do not stop halfway", asked.user)
        self.assertNotIn("Do not stop early", asked.user)
        from language_tutor.render.dialogue_board import _dialogue_pages

        many = [
            Line(number, "learner" if number % 2 else "local", f"Frase numero {number}, per favore.", f"Line number {number}, please.", "", 3.0, "target")
            for number in range(1, 13)
        ]
        probe = ImageDraw.Draw(Image.new("RGB", (1920, 1080), (255, 255, 255)))
        pages = _dialogue_pages(probe, many, 32, 70)
        self.assertGreater(len(pages), 1)
        self.assertEqual(pages[0][0], 0)
        self.assertEqual(pages[-1][1], len(many))
        talk = Lesson(
            topic="ordering a coffee",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="dialogue",
            aspect_ratio="16:9",
            grammar_focus="A learner can order a coffee and ask for the bill.",
            setting="A café counter",
            gloss_language="en",
            provider="test",
            characters=[
                Character("learner", "Alex", "learner", "A guest", "learner_mid"),
                Character("local", "Giulia", "local", "The server", "local_warm"),
            ],
            lines=many,
        )
        with TemporaryDirectory() as folder:
            later = dialogue_frames(talk, plan_shots(talk), Path(folder), "Learn Italian A1 in 20 days", wide=True, with_photo=False)
            with Image.open(later[-1]["path"]) as image:
                self.assertEqual(image.size, (1920, 1080))
        from language_tutor.dialogue.program import _accepted_one, video_short

        words = _request(mode="words", length=15, format="video", topic="ordering coffee, train station")
        self.assertIn("Number of lines: 15 at most.", build_prompt(words).user)
        self.assertIn("Aim close to 15", build_prompt(words).user)
        self.assertIn("Use at least 8.", build_prompt(words).user)
        planned = _accepted_one(
            words,
            {"parts": [{"topic": "ordering coffee, train station", "mode": "words", "line_count": 4}]},
        )
        self.assertEqual(planned[0]["line_count"], None)
        self.assertEqual(video_short(words, 4), "A video needs at least 8 lines. The reply has 4.")
        self.assertEqual(video_short(words, 13), "")

    def test_voice_writes_one_clip_for_each_spoken_line(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            request_dir = root / "01_input"
            request_dir.mkdir()
            (request_dir / "request.json").write_text(
                json.dumps(
                    {
                        "topic": "ordering coffee at a cafe",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "dialogue",
                        "line_count": 6,
                        "provider": "offline",
                        "stop_after": "voice",
                    }
                ),
                encoding="utf-8",
            )

            def choose(language: str, role: str) -> tuple[str, str]:
                return f"{role}-{language}", "+0Hz"

            def speak(text: str, voice: str, path: Path, pitch: str) -> None:
                path.write_bytes(b"clip:" + text.encode("utf-8"))

            result = create_voice(root, speak=speak, choose_voice=choose)
            clips = result["voice"]["clips"]
            self.assertGreaterEqual(len(clips), 4)
            self.assertTrue(all(clip["language"] == "it" for clip in clips))
            self.assertTrue(Path(clips[0]["path"]).read_bytes().startswith(b"clip:"))
            self.assertTrue({clip["speaker"] for clip in clips} >= {"learner", "local"})

    def test_video_holds_a_spoken_picture_for_the_line(self) -> None:
        self.assertEqual(picture_length(2.5, None), 2.5)
        self.assertEqual(picture_length(4.5, 1.0), 1.6)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            picture = root / "shot.png"
            picture.write_bytes(b"png")
            clip = root / "line.mp3"
            clip.write_bytes(b"x" * 120)
            frames = [
                {"shot_id": 1, "beat": 1, "duration_sec": 2.5, "voice": "", "path": str(picture)},
                {"shot_id": 2, "beat": 1, "duration_sec": 4.5, "voice": "Buonasera", "path": str(picture)},
            ]
            voice = {
                "clips": [
                    {
                        "shot_id": 2,
                        "beat": 1,
                        "speaker": "local",
                        "text": "Buonasera",
                        "path": str(clip),
                    }
                ]
            }

            def encode(image, audio, seconds, destination, width, height) -> None:
                destination.write_bytes(f"{seconds}:{audio}".encode("utf-8"))

            def join(paths, destination) -> None:
                destination.write_bytes(b"video")

            manifest = render_video(
                frames,
                voice,
                root / "07_video",
                "Shopping for a jacket",
                encode_segment=encode,
                join_segments=join,
                probe=lambda path: 1.0,
            )
            self.assertEqual(manifest["shots"][0]["seconds"], 2.5)
            self.assertEqual(manifest["shots"][0]["voice"], "")
            self.assertEqual(manifest["shots"][1]["seconds"], 1.6)
            self.assertEqual(manifest["shots"][1]["voice"], "Buonasera")
            self.assertEqual(manifest["seconds"], 4.1)
            self.assertTrue((root / "07_video" / "lesson.mp4").read_bytes().startswith(b"video"))
            self.assertIn("Buonasera", (root / "07_video" / "video.txt").read_text(encoding="utf-8"))

            paced_calls: list[dict] = []

            def paced(images, durations, cues, destination, width, height) -> None:
                paced_calls.append(
                    {
                        "images": [Path(image).name for image in images],
                        "durations": [round(item, 3) for item in durations],
                        "cues": [round(start, 3) for _audio, start in cues],
                    }
                )
                destination.write_bytes(b"paced")

            written = [
                {"shot_id": 1, "beat": 2, "writing": True, "duration_sec": 0.1, "voice": "", "path": str(picture)},
                {"shot_id": 1, "beat": 2, "writing": True, "duration_sec": 0.1, "voice": "", "path": str(picture)},
                {"shot_id": 1, "beat": 2, "duration_sec": 2.0, "voice": "Ciao", "path": str(picture)},
            ]
            spoken_voice = {
                "clips": [
                    {"shot_id": 1, "beat": 2, "speaker": "local", "text": "Ciao", "path": str(clip)}
                ]
            }
            followed = render_video(
                written,
                spoken_voice,
                root / "07_video" / "write",
                "Shopping for a jacket",
                encode_paced=paced,
                join_segments=join,
                probe=lambda path: 1.0,
            )
            self.assertEqual(paced_calls[0]["cues"], [0.2])
            self.assertEqual(paced_calls[0]["durations"][:2], [0.1, 0.1])
            self.assertAlmostEqual(paced_calls[0]["durations"][2], 1.45, places=2)
            self.assertEqual(followed["shots"][0]["voice"], "")
            self.assertEqual(followed["shots"][0]["seconds"], 0.2)
            self.assertEqual(followed["shots"][1]["voice"], "Ciao")

            nxt = root / "next.png"
            nxt.write_bytes(b"png")
            second = root / "line2.mp3"
            second.write_bytes(b"y" * 120)
            two_words = [
                {"shot_id": 1, "beat": 2, "writing": True, "duration_sec": 0.1, "voice": "", "path": str(picture)},
                {"shot_id": 1, "beat": 2, "duration_sec": 1.0, "voice": "Buonasera", "path": str(picture)},
                {"shot_id": 1, "beat": 3, "writing": True, "duration_sec": 0.2, "voice": "", "path": str(nxt)},
                {"shot_id": 1, "beat": 3, "duration_sec": 1.0, "voice": "Posso", "path": str(picture)},
            ]
            two_voice = {
                "clips": [
                    {"shot_id": 1, "beat": 2, "speaker": "local", "text": "Buonasera", "path": str(clip)},
                    {"shot_id": 1, "beat": 3, "speaker": "local", "text": "Posso", "path": str(second)},
                ]
            }
            render_video(
                two_words,
                two_voice,
                root / "07_video" / "two",
                "Shopping for a jacket",
                encode_paced=paced,
                join_segments=join,
                probe=lambda path: 1.0,
            )
            moving = paced_calls[1]
            self.assertEqual(moving["cues"], [0.1, 1.1])
            self.assertIn("next.png", moving["images"])
            self.assertAlmostEqual(moving["durations"][moving["images"].index("next.png")], 0.92, places=2)

    def test_a_spoken_sentence_keeps_each_word_in_place(self) -> None:
        from language_tutor.voice.speak import _fit_words

        fitted = _fit_words(
            ["Buonasera!", "Posso", "aiutarla?"],
            [
                {"text": "Buonasera", "start": 0.2, "end": 0.8},
                {"text": "Posso", "start": 0.9, "end": 1.2},
                {"text": "aiutarla", "start": 1.3, "end": 1.9},
            ],
        )
        self.assertEqual([item["text"] for item in fitted], ["Buonasera!", "Posso", "aiutarla?"])
        self.assertEqual(fitted[1]["start"], 0.9)

    def test_verb_alias_loads_as_conjugation(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "avere",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "verb",
                        "line_count": 8,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            request = load_request(path)
        self.assertEqual(request.mode, "conjugation")
        self.assertEqual(request.length, 6)

    def test_two_conjugation_verbs_are_separate_lessons(self) -> None:
        from language_tutor.dialogue.program import resolve_sections
        from language_tutor.pipeline import _bridge_between
        from language_tutor.render.frames import _conjugation_frames
        from PIL import Image

        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "lavorare,parlare",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "conjugation",
                        "format": "video",
                        "line_count": 8,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            request = load_request(path)
            self.assertEqual(request.topic, "lavorare")
            self.assertEqual(request.topics, ("lavorare", "parlare"))
            sections, _notes = resolve_sections(request)
            self.assertEqual(
                [(item.topic, item.mode, item.length) for item in sections],
                [("lavorare", "conjugation", 6), ("parlare", "conjugation", 6)],
            )
            self.assertFalse(
                _bridge_between(
                    {"mode": "conjugation", "topic": "lavorare"},
                    {"mode": "conjugation", "topic": "parlare"},
                )
            )
            lesson = Lesson(
                topic="lavorare",
                learner_language="en",
                target_language="it",
                level="A1",
                style="whiteboard",
                mode="conjugation",
                aspect_ratio="16:9",
                grammar_focus="to work",
                setting="A morning",
                gloss_language="en",
                provider="test",
                lines=[
                    Line(1, "teacher", "io lavoro", "I work", "", 2.4),
                    Line(2, "teacher", "tu lavori", "you work", "", 2.4),
                ],
            )
            frames = _conjugation_frames(lesson, Path(folder), "Learn Italian A1 in 20 days", wide=True)
            with Image.open(frames[0]["path"]) as image:
                self.assertEqual(image.size, (1920, 1080))

    def test_two_lives_verbs_are_separate_lessons(self) -> None:
        from language_tutor.dialogue.program import resolve_sections
        from language_tutor.pipeline import _bridge_between
        from language_tutor.render.lives_board import lives_frames

        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "lavorare,parlare",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A2",
                        "mode": "lives",
                        "format": "video",
                        "line_count": 8,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            request = load_request(path)
            self.assertEqual(request.topic, "lavorare")
            self.assertEqual(request.topics, ("lavorare", "parlare"))
            self.assertEqual(request.length, 8)
            sections, _notes = resolve_sections(request)
            self.assertEqual(
                [(item.topic, item.mode, item.length) for item in sections],
                [("lavorare", "lives", 8), ("parlare", "lives", 8)],
            )
            self.assertIn("The word is exactly lavorare", build_prompt(sections[0]).user)
            self.assertIn("The word is exactly parlare", build_prompt(sections[1]).user)
            self.assertFalse(
                _bridge_between(
                    {"mode": "lives", "topic": "lavorare", "check": ""},
                    {"mode": "lives", "topic": "parlare", "check": ""},
                )
            )
            one = Path(folder) / "one.json"
            one.write_text(
                json.dumps(
                    {
                        "topic": "fare",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A2",
                        "mode": "lives",
                        "format": "video",
                        "line_count": 8,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            single = load_request(one)
            self.assertEqual(single.topic, "fare")
            self.assertEqual(single.topics, ())
            lesson = Lesson(
                topic="lavorare",
                learner_language="en",
                target_language="it",
                level="A2",
                style="whiteboard",
                mode="lives",
                aspect_ratio="16:9",
                grammar_focus="lavorare || to work",
                setting="everyday expressions",
                gloss_language="en",
                provider="test",
                characters=[Character("teacher", "Teacher", "teacher", "A teacher.", "female")],
                vocabulary=[],
                lines=[
                    Line(1, "teacher", "Lavorare in ufficio", "To work at the office", "At work", 4.2, "target"),
                    Line(2, "teacher", "Lavorare da casa", "To work from home", "At home", 4.2, "target"),
                ],
            )
            frames = lives_frames(lesson, Path(folder) / "wide", "Learn Italian A1 in 20 days", wide=True)
            with Image.open(frames[0]["path"]) as image:
                self.assertEqual(image.size, (1920, 1080))
            with Image.open(frames[-1]["path"]) as image:
                self.assertEqual(image.size, (1920, 1080))
                paper = image.getpixel((940, 640))
                self.assertGreater(paper[0], 240)
                self.assertNotEqual(image.getpixel((1400, 640)), paper)
            portrait = lives_frames(lesson, Path(folder) / "tall", "Learn Italian A1 in 20 days")
            with Image.open(portrait[-1]["path"]) as image:
                self.assertEqual(image.size, (1080, 1920))

    def test_a_topic_list_is_one_video_and_one_topic_stays_one(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": ["ordering a coffee", "train station"],
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": ["dialogue", "quiz"],
                        "quiz": "listening",
                        "compare": "pf",
                        "line_count": 8,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            request = load_request(path)
        self.assertEqual(request.topic, "ordering a coffee")
        self.assertEqual(request.topics, ("ordering a coffee", "train station"))
        self.assertEqual(request.modes, ("dialogue", "quiz"))
        self.assertEqual(request.quiz, "listening")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "ordering a coffee",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "dialogue",
                        "line_count": 6,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            single = load_request(path)
        self.assertEqual(single.topics, ())
        self.assertEqual(single.topic, "ordering a coffee")

    def test_words_and_mistakes_combine_several_topics(self) -> None:
        from language_tutor.dialogue.program import resolve_sections

        for mode in ("mistakes", "words"):
            with TemporaryDirectory() as folder:
                path = Path(folder) / "request.json"
                path.write_text(
                    json.dumps(
                        {
                            "topic": ["ordering coffee", "train station"],
                            "learner_language": "en",
                            "target_language": "it",
                            "level": "A2",
                            "mode": mode,
                            "format": "video",
                            "line_count": 8,
                            "provider": "offline",
                        }
                    ),
                    encoding="utf-8",
                )
                request = load_request(path)
            self.assertEqual(request.topics, ())
            self.assertEqual(request.topic, "ordering coffee, train station")
            sections, _notes = resolve_sections(request)
            self.assertEqual(len(sections), 1)
            self.assertEqual(sections[0].mode, mode)
            prompt = build_prompt(sections[0])
            self.assertIn("one combined subject", prompt.user)
            self.assertNotIn("Spread the lines across them", prompt.user)
            self.assertIn("Do not finish one subject and then start the next", prompt.user)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "pane, latte",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "words",
                        "line_count": 6,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            words = load_request(path)
        self.assertEqual(words.topics, ())
        word_prompt = build_prompt(words)
        self.assertIn("exact phrases", word_prompt.user)
        self.assertNotIn("one combined subject", word_prompt.user)

    def test_dialogue_and_compare_keep_each_topic_separate(self) -> None:
        from language_tutor.dialogue.program import resolve_sections

        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "ordering coffee, train station",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A2",
                        "mode": "dialogue",
                        "format": "video",
                        "line_count": 8,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            request = load_request(path)
        self.assertEqual(request.topic, "ordering coffee")
        self.assertEqual(request.topics, ("ordering coffee", "train station"))
        sections, _notes = resolve_sections(request)
        self.assertEqual([(item.topic, item.mode) for item in sections], [("ordering coffee", "dialogue"), ("train station", "dialogue")])
        first = build_prompt(sections[0])
        second = build_prompt(sections[1])
        self.assertIn("Topic: ordering coffee", first.user)
        self.assertIn("Topic: train station", second.user)
        self.assertIn("belongs only to this topic", first.user)
        self.assertNotIn("train station", first.user)
        self.assertNotIn("Spread the lines across them", first.user)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "venire vs andare, sapere vs conoscere",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A2",
                        "mode": "compare",
                        "compare": "situation",
                        "format": "video",
                        "line_count": 8,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            compared = load_request(path)
        self.assertEqual(compared.topics, ("venire vs andare", "sapere vs conoscere"))
        parts, _notes = resolve_sections(compared)
        self.assertEqual([item.topic for item in parts], ["venire vs andare", "sapere vs conoscere"])
        pair = build_prompt(parts[0])
        self.assertIn("Topic: venire vs andare", pair.user)
        self.assertNotIn("sapere", pair.user)
        self.assertIn("only this pair", pair.user)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "venire vs andare",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A2",
                        "mode": "compare",
                        "compare": "pf",
                        "line_count": 8,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            one = load_request(path)
        self.assertEqual(one.topic, "venire vs andare")
        self.assertEqual(one.topics, ())

    def test_one_video_can_join_modes_and_topics(self) -> None:
        from dataclasses import replace

        from language_tutor.dialogue.program import shift_pair, video_sections

        plain = _request()
        self.assertIs(video_sections(plain)[0], plain)
        self.assertNotIn("parts", plain.to_dict())
        self.assertNotIn("topics", plain.to_dict())
        joined = _request(
            topic="ordering a coffee",
            mode="dialogue",
            topics=("ordering a coffee", "train station"),
            parts=(
                {"mode": "dialogue", "quiz": "", "topic": "", "line_count": None},
                {"mode": "quiz", "quiz": "listening", "topic": "", "line_count": None},
                {"mode": "quiz", "quiz": "grammar", "topic": "", "line_count": None},
            ),
        )
        sections = video_sections(joined)
        self.assertEqual(
            [(item.topic, item.mode, item.quiz, item.length) for item in sections],
            [
                ("ordering a coffee", "dialogue", "", 6),
                ("ordering a coffee", "quiz", "listening", 6),
                ("ordering a coffee", "quiz", "grammar", 6),
                ("train station", "dialogue", "", 6),
                ("train station", "quiz", "listening", 6),
                ("train station", "quiz", "grammar", 6),
            ],
        )
        quiz = replace(sections[1], material="Vorrei un caffè, per favore. || I would like a coffee, please.")
        prompt = build_prompt(quiz)
        self.assertIn("Use only these lines", prompt.user)
        self.assertIn("unchanged", prompt.user)
        from language_tutor.dialogue.program import _accepted_plan as accept_order
        from language_tutor.dialogue.program import scene_material

        self.assertIn("Same place", scene_material({"lines": [{"target": "Un caffè", "learner": "A coffee"}], "setting": "A café counter", "focus": ""}))
        from language_tutor.render.bridge import bridge_frames

        video = _request(topic="ordering a coffee", mode="dialogue", format="video", modes=("dialogue", "quiz"), quizzes=("listening",), quiz="listening")
        self.assertIsNone(
            accept_order(
                video,
                {"parts": [
                    {"topic": "ordering a coffee", "mode": "quiz", "quiz": "listening", "line_count": 2},
                    {"topic": "ordering a coffee", "mode": "dialogue", "line_count": 8},
                ]},
            )
        )
        kept = accept_order(
            video,
            {"parts": [
                {"topic": "ordering a coffee", "mode": "dialogue", "line_count": 8},
                {"topic": "ordering a coffee", "mode": "quiz", "quiz": "listening", "line_count": 2},
            ]},
        )
        self.assertEqual([item["mode"] for item in kept], ["dialogue", "quiz"])
        with TemporaryDirectory() as folder:
            cards = bridge_frames(Path(folder), "ordering a coffee", "quiz", "listening", True, "Learn Italian A1 in 20 days", previous_mode="dialogue")
            self.assertEqual([card["voice"] for card in cards], [""])
            self.assertEqual(cards[-1]["duration_sec"], 0.7)
            with Image.open(cards[-1]["path"]) as bridge:
                self.assertEqual(bridge.size, (1920, 1080))
            from language_tutor.render.bridge import contents_frames

            opening = contents_frames(
                Path(folder) / "open",
                "ordering coffee",
                [("ordering coffee", "Dialogue"), ("ordering coffee", "Mistakes"), ("ordering coffee", "Quiz")],
                True,
                "Learn Italian A1 in 20 days",
                "en",
            )
            self.assertEqual(opening[-1]["voice"], "")
            self.assertEqual(opening[-1]["duration_sec"], 1.0)
            self.assertEqual(picture_length(1.0, None, flash=True), 1.0)
            self.assertEqual(picture_length(0.04, None, flash=True), 0.04)
            with Image.open(opening[-1]["path"]) as page:
                self.assertEqual(page.size, (1920, 1080))
        self.assertIn("Vorrei un caffè, per favore.", prompt.user)
        self.assertIn("Number of lines: 2", prompt.user)
        self.assertIn("listening", prompt.user.lower())
        first = [{"shot_id": 1, "beat": 1}]
        second = [{"shot_id": 1, "beat": 1}]
        class Shot:
            def __init__(self):
                self.shot_id = 1
        shots = [Shot(), Shot()]
        offset = shift_pair(first, shots[:1], 0, 1)
        shift_pair(second, shots[1:], offset, 2)
        self.assertEqual(first[0]["shot_id"], 1)
        self.assertEqual(second[0]["shot_id"], 2)
        self.assertNotEqual(first[0]["shot_id"], second[0]["shot_id"])
        with TemporaryDirectory() as folder:
            root = Path(folder)
            request_dir = root / "01_input"
            request_dir.mkdir()
            (request_dir / "request.json").write_text(
                json.dumps(
                    {
                        "topic": "ordering a coffee",
                        "topics": ["ordering a coffee", "train station"],
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "dialogue",
                        "line_count": 6,
                        "provider": "offline",
                        "stop_after": "conversation",
                    }
                ),
                encoding="utf-8",
            )
            loaded = load_request(request_dir / "request.json")
            self.assertEqual(loaded.topics, ("ordering a coffee", "train station"))
            self.assertEqual(loaded.parts, ())
            result = create_conversation(root)
        sections = result["conversation"]["sections"]
        self.assertEqual(result["conversation"]["mode"], "program")
        self.assertEqual([item["topic"] for item in sections], ["ordering a coffee", "train station"])
        self.assertEqual([item["mode"] for item in sections], ["dialogue", "dialogue"])

    def test_several_modes_are_a_full_video_planned_from_the_file(self) -> None:
        from language_tutor.dialogue.program import _accepted_plan, resolve_sections

        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "ordering a coffee",
                        "topics": ["ordering a coffee", "train station"],
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": ["dialogue", "quiz"],
                        "quiz": ["listening", "grammar"],
                        "line_count": 6,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            request = load_request(path)
        self.assertEqual(request.mode, "dialogue")
        self.assertEqual(request.modes, ("dialogue", "quiz"))
        self.assertEqual(request.quizzes, ("listening", "grammar"))
        self.assertNotIn("modes", _request().to_dict())
        sections, notes = resolve_sections(request)
        self.assertEqual(
            [(item.topic, item.mode, item.quiz) for item in sections],
            [
                ("ordering a coffee", "dialogue", ""),
                ("ordering a coffee", "quiz", "listening"),
                ("ordering a coffee", "quiz", "grammar"),
                ("train station", "dialogue", ""),
                ("train station", "quiz", "listening"),
                ("train station", "quiz", "grammar"),
            ],
        )
        self.assertTrue(notes)
        ordered = _accepted_plan(
            request,
            {
                "parts": [
                    {"topic": "train station", "mode": "dialogue", "line_count": 6},
                    {"topic": "train station", "mode": "quiz", "quiz": "grammar", "line_count": 2},
                    {"topic": "train station", "mode": "quiz", "quiz": "listening", "line_count": 2},
                    {"topic": "ordering a coffee", "mode": "dialogue", "line_count": 6},
                    {"topic": "ordering a coffee", "mode": "quiz", "quiz": "listening", "line_count": 2},
                    {"topic": "ordering a coffee", "mode": "quiz", "quiz": "grammar", "line_count": 2},
                ]
            },
        )
        self.assertEqual(ordered[0]["topic"], "train station")
        self.assertIsNone(
            _accepted_plan(
                request,
                {"parts": [{"topic": "ordering a coffee", "mode": "lives", "line_count": 6}]},
            )
        )
        from language_tutor.request_file import _mode_list

        self.assertEqual(_mode_list("one word, different lives"), ("lives",))
        self.assertEqual(_mode_list("dialogue, quiz"), ("dialogue", "quiz"))

    def test_one_mode_becomes_a_video_when_format_says_video(self) -> None:
        from language_tutor.dialogue.program import _accepted_one, resolve_sections

        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "ordering a coffee",
                        "topics": ["ordering a coffee", "train station"],
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "format": "video",
                        "mode": "dialogue",
                        "line_count": 6,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            request = load_request(path)
        self.assertEqual(request.format, "video")
        self.assertEqual(request.modes, ())
        self.assertNotIn("format", _request().to_dict())
        sections, notes = resolve_sections(request)
        self.assertEqual(
            [(item.topic, item.mode, item.length) for item in sections],
            [
                ("ordering a coffee", "dialogue", 6),
                ("train station", "dialogue", 6),
            ],
        )
        self.assertTrue(notes)
        shaped = _accepted_one(
            request,
            {"parts": [{"topic": "train station", "mode": "dialogue", "line_count": 14}, {"topic": "ordering a coffee", "mode": "dialogue", "line_count": 10}]},
        )
        self.assertEqual([item["line_count"] for item in shaped], [14, 10])
        self.assertIsNone(_accepted_one(request, {"parts": [{"topic": "ordering a coffee", "mode": "quiz", "quiz": "listening", "line_count": 8}]}))
        short = resolve_sections(_request(topic="ordering a coffee", mode="dialogue"))
        self.assertEqual(short[0][0].mode, "dialogue")
        self.assertEqual(short[0][0].length, 6)

    def test_past_mode_walks_from_the_verb_to_the_sentence(self) -> None:
        from language_tutor.dialogue.past_lesson import build_past_lesson
        from language_tutor.dialogue.prompts import chosen_mode
        from language_tutor.render.past_board import past_frames

        self.assertEqual(chosen_mode("passato", "dialogue"), "past")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "passato prossimo",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "present_to_past",
                        "line_count": 8,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            request = load_request(path)
        self.assertEqual(request.mode, "past")
        self.assertEqual(request.length, 6)
        prompt = build_prompt(request)
        self.assertIn("Number of lines: 6. One example for are", prompt.user)
        self.assertIn("[example]", prompt.user)
        self.assertIn("Present to past", prompt.user)
        self.assertNotIn("six persons", prompt.user)
        self.assertNotIn("Number of lines: 6. One step", prompt.user)
        self.assertNotIn("Number of lines: 16", prompt.user)

        lesson = build_past_lesson(request)
        self.assertTrue(validate_lesson(lesson, expected_length=6, include_quiz=False).ok)
        board = plan_shots(lesson)
        self.assertEqual(board.style, "whiteboard")
        self.assertTrue(validate_storyboard(lesson, board).ok)
        self.assertEqual(
            [line.learning_point for line in lesson.lines],
            ["title", "replace", "chart", "example", "example", "example"],
        )
        self.assertEqual(lesson.lines[0].learner, "Let's make the past.")
        self.assertTrue(lesson.lines[1].learner.startswith("First, change the ending."))
        self.assertIn("Are becomes ato", lesson.lines[1].learner)
        self.assertEqual(lesson.lines[2].learner, "Choose essere or avere.")
        self.assertTrue(lesson.lines[3].example.startswith("are || ho || mangiare"))
        self.assertEqual(lesson.lines[3].learner, "Mangiare becomes mangiato.")
        self.assertIn("to eat", lesson.lines[3].example)
        self.assertIn("I ate", lesson.lines[3].example)
        self.assertNotIn("I ate", lesson.lines[3].learner)
        self.assertNotIn("Tu hai", lesson.lines[3].example)
        from language_tutor.render.past_board import _bare_participle

        self.assertEqual(_bare_participle("lavorare", "are", "Tu hai lavorato."), "lavorato")
        self.assertEqual(_bare_participle("andare", "are", "Lui è andato."), "andato")
        self.assertEqual(_bare_participle("cadere", "ere", "Voi siete caduti."), "caduto")
        self.assertTrue(lesson.lines[4].example.startswith("ere || ho || ricevere"))
        self.assertEqual(lesson.lines[4].learner, "Ricevere becomes ricevuto.")
        self.assertNotIn("avere", lesson.lines[4].learner.lower().split("choose")[0])
        self.assertTrue(lesson.lines[5].example.startswith("ire || ho || sentire"))
        self.assertEqual(lesson.lines[5].learner, "Sentire becomes sentito.")

        named = build_past_lesson(_request(topic="lavorare vendere pulire", mode="past"))
        self.assertIn("lavorare", named.lines[3].example)
        self.assertEqual(named.lines[3].learner, "Lavorare becomes lavorato.")
        from language_tutor.render.past_board import _board_chart

        named_chart = _board_chart(named)
        self.assertEqual(named_chart[0][2][0], ("lavorare", "lavorato"))
        self.assertIn(("vendere", "venduto"), named_chart[1][2])
        self.assertIn(("pulire", "pulito"), named_chart[2][2])
        self.assertIn("vendere", named.lines[4].example)
        self.assertIn("pulire", named.lines[5].example)
        later = build_past_lesson(_request(topic="passato prossimo", mode="past"), turn=1)
        self.assertIn("comprare", later.lines[3].example)
        self.assertEqual(later.lines[4].learner, "Vendere becomes venduto.")
        self.assertIn("finire", later.lines[5].example)
        self.assertNotEqual(lesson.lines[3].example, later.lines[3].example)

        with TemporaryDirectory() as folder:
            frames = past_frames(lesson, Path(folder), "Learn Italian A1 in 20 days")
        spoken = [(frame["voice"], frame["language"]) for frame in frames if frame["voice"]]
        self.assertEqual(len(spoken), 9)
        self.assertEqual(spoken[0], ("Let's make the past.", "en"))
        self.assertTrue(spoken[1][0].startswith("First, change the ending."))
        self.assertIn("ire becomes ito", spoken[1][0])
        self.assertEqual(spoken[2], ("Choose essere or avere.", "en"))
        self.assertNotIn("uses ho", spoken[2][0].lower())
        self.assertEqual(spoken[3], ("Mangiare becomes mangiato.", "en"))
        self.assertNotIn("you ate", spoken[3][0].lower())
        self.assertNotIn("choose", spoken[3][0].lower())
        self.assertEqual(spoken[4], ("Ho mangiato. Same for every person.", "en"))
        forms = [frame for frame in frames if frame["shot_id"] == 4 and frame.get("beat") == 2]
        self.assertEqual(len(forms), 6)
        self.assertEqual(forms[0]["voice"], "Ho mangiato. Same for every person.")
        self.assertEqual(forms[5]["voice"], "")
        self.assertTrue(forms[0]["blink"])
        title = [frame for frame in frames if frame["shot_id"] == 1]
        self.assertEqual(len(title), 3)
        self.assertEqual(title[0]["voice"], "")
        self.assertEqual(title[2]["voice"], "Let's make the past.")
        self.assertEqual(title[2]["duration_sec"], 1.5)
        self.assertNotIn("quick", title[2])
        blinks = [frame for frame in frames if frame.get("blink") and frame["shot_id"] == 2]
        self.assertEqual(len(blinks), 2)
        self.assertTrue(blinks[0]["voice"].startswith("First, change the ending."))
        self.assertEqual(blinks[1]["voice"], "")
        with TemporaryDirectory() as folder:
            female = past_frames(lesson, Path(folder), "Learn Italian A1 in 20 days", gender="female")
        self.assertEqual(len([frame for frame in female if frame["voice"]]), 9)

    def test_voice_can_be_female(self) -> None:
        from language_tutor.voice.speak import choose_edge_voice

        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "vedere",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "conjugation",
                        "line_count": 6,
                        "provider": "offline",
                        "voice": "woman",
                    }
                ),
                encoding="utf-8",
            )
            request = load_request(path)
        self.assertEqual(request.voice, "female")
        self.assertNotIn("voice", request.to_dict())
        self.assertEqual(choose_edge_voice("it", "teacher", "female")[0], "it-IT-ElsaNeural")
        self.assertEqual(choose_edge_voice("it", "teacher")[0], "it-IT-DiegoNeural")
        from language_tutor.render.guests import shown_guest
        from language_tutor.voice.speak import _guest_voice

        self.assertEqual(shown_guest("girl"), "girl")
        self.assertEqual(shown_guest("boy"), "woman_b")
        self.assertEqual(shown_guest("child_girl"), "woman_c")
        self.assertEqual(shown_guest("child_boy"), "woman_d")
        self.assertEqual(len({shown_guest(name) for name in ("girl", "boy", "child_girl", "child_boy")}), 4)
        voices = [_guest_voice(name, "it") for name in ("girl", "boy", "child_girl", "child_boy")]
        self.assertEqual(len(set(voices)), 4)
        self.assertEqual(_guest_voice("boy", "it")[0], "it-IT-ElsaNeural")
        self.assertEqual(_guest_voice("boy", "en")[0], "en-US-AriaNeural")

    def test_a_busy_voice_line_is_tried_again(self) -> None:
        import edge_tts

        from language_tutor.voice import speak as voice

        class Clip:
            calls = 0

            def __init__(self, text, voice, rate="+0%", pitch="+0Hz", volume="+0%"):
                del text, voice, rate, pitch, volume
                Clip.calls += 1
                self.ready = Clip.calls >= 2

            async def save(self, destination: str) -> None:
                if not self.ready:
                    raise RuntimeError("429")
                Path(destination).write_bytes(b"a" * 120)

        original = edge_tts.Communicate
        original_sleep = voice.time.sleep
        edge_tts.Communicate = Clip
        voice.time.sleep = lambda _seconds: None
        try:
            with TemporaryDirectory() as folder:
                path = Path(folder) / "line.mp3"
                voice.edge_speak("Dammi un cornetto per favore.", "it-IT-ElsaNeural", path)
                self.assertGreaterEqual(path.stat().st_size, 100)
            self.assertEqual(Clip.calls, 2)
        finally:
            edge_tts.Communicate = original
            voice.time.sleep = original_sleep

    def test_file_pipeline_writes_prompt_then_conversation(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            request_dir = root / "01_input"
            request_dir.mkdir()
            (request_dir / "request.json").write_text(
                json.dumps(
                    {
                        "_help": "ignored",
                        "topic": "ordering coffee at a cafe",
                        "learner_language": "english",
                        "target_language": "italian",
                        "level": "A1",
                        "mode": "dialogue",
                        "line_count": 6,
                        "learner_name": "Nora",
                        "local_name": "Giulia",
                        "extra_instructions": "",
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            result = create_conversation(root)
            prompt = json.loads(result["prompt_path"].read_text(encoding="utf-8"))
            text = result["text_path"].read_text(encoding="utf-8")
            self.assertEqual(prompt["stage"], "prompt")
            self.assertIn("Nora", prompt["user"])
            self.assertIn("Nora:", text)
            self.assertIn("Vorrei", text)
            self.assertEqual(result["conversation"]["stage"], "conversation")

    def test_input_file_requires_a_topic(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            path.write_text(
                json.dumps(
                    {
                        "topic": "  ",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "dialogue",
                        "line_count": 6,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(LessonError):
                load_request(path)

    def test_unknown_topic_uses_survival_phrases(self) -> None:
        request = _request(topic="talking about the weather", target_language="de")
        lesson, notes = OfflineLessonProvider().generate(request, build_prompt(request))
        self.assertTrue(lesson.grammar_focus.startswith("Use a few polite"))
        self.assertTrue(any("survival" in note for note in notes))

    def test_length_can_trim_a_scene(self) -> None:
        request = _request(topic="buying clothes at the market", target_language="es", length=4)
        lesson, _notes = OfflineLessonProvider().generate(request, build_prompt(request))
        self.assertEqual(len(lesson.lines), 4)

    def test_unknown_language_is_rejected(self) -> None:
        with self.assertRaises(LessonError):
            canonical_language("sw")

    def test_a_cartoon_request_stays_a_cartoon(self) -> None:
        lesson = _explanation_lesson()
        lesson.style = "2d_cartoon"
        board = plan_shots(lesson)
        self.assertEqual(board.style, "2d_cartoon")
        self.assertTrue(all(not shot.beats for shot in board.shots))
        self.assertNotIn("Split page", board.shots[1].description)

    def test_recap_is_never_a_shot_and_quiz_is_optional(self) -> None:
        lesson = _explanation_lesson()
        plain = plan_shots(lesson)
        kinds = {shot.kind for shot in plain.shots}
        self.assertNotIn("recap", kinds)
        self.assertNotIn("quiz", kinds)
        self.assertTrue(validate_storyboard(lesson, plain).ok)
        with_quiz = plan_shots(lesson, include_quiz=True)
        self.assertIn("quiz", {shot.kind for shot in with_quiz.shots})
        self.assertNotIn("recap", {shot.kind for shot in with_quiz.shots})
        self.assertTrue(validate_storyboard(lesson, with_quiz, include_quiz=True).ok)
        empty = _explanation_lesson()
        empty.quiz = []
        empty.mode = "words"
        filled = plan_shots(empty, include_quiz=True)
        self.assertIn("quiz", {shot.kind for shot in filled.shots})
        self.assertTrue(validate_storyboard(empty, filled, include_quiz=True).ok)

    def test_a_cinema_frame_uses_the_saved_characters(self) -> None:
        lesson = _explanation_lesson()
        lesson.style = "cinematic"
        lesson.mode = "words"
        board = plan_shots(lesson)
        self.assertEqual(board.style, "cinematic")
        with TemporaryDirectory() as folder:
            manifest = render_frames(lesson, board, Path(folder))
            picture = Path(manifest["frames"][1]["path"]).read_bytes()
            self.assertTrue(picture.startswith(b"\x89PNG"))
            self.assertGreater(len(picture), 20_000)

    def test_a_3d_frame_uses_the_saved_characters(self) -> None:
        lesson = _explanation_lesson()
        lesson.style = "3d"
        lesson.mode = "words"
        board = plan_shots(lesson)
        self.assertEqual(board.style, "3d")
        with TemporaryDirectory() as folder:
            manifest = render_frames(lesson, board, Path(folder))
            picture = Path(manifest["frames"][1]["path"]).read_bytes()
            self.assertTrue(picture.startswith(b"\x89PNG"))
            self.assertGreater(len(picture), 20_000)

    def test_cartoon_frames_reuse_the_saved_characters(self) -> None:
        lesson = _explanation_lesson()
        lesson.style = "2d_cartoon"
        lesson.mode = "words"
        board = plan_shots(lesson)
        self.assertEqual(board.style, "2d_cartoon")
        with TemporaryDirectory() as folder:
            manifest = render_frames(lesson, board, Path(folder))
            picture = Path(manifest["frames"][1]["path"]).read_bytes()
            self.assertTrue(picture.startswith(b"\x89PNG"))
            self.assertGreater(len(picture), 20_000)

    def test_a_word_list_is_one_clean_sheet_without_examples(self) -> None:
        lesson = _explanation_lesson()
        lesson.mode = "words"
        lesson.lines[0].example = "Mi dispiace, ho sbagliato."
        board = plan_shots(lesson)
        board.style = "whiteboard"
        with TemporaryDirectory() as folder:
            manifest = render_frames(lesson, board, Path(folder), include_examples=False)
            voices = [frame["voice"] for frame in manifest["frames"] if frame["voice"]]
            guests = [frame["guest"] for frame in manifest["frames"]]
            self.assertEqual(voices, ["Mi dispiace", "Colpa mia!"])
            self.assertEqual(len(guests), 2)
            self.assertNotEqual(guests[0], guests[1])
            self.assertTrue(Path(manifest["frames"][-1]["path"]).read_bytes().startswith(b"\x89PNG"))

    def test_whiteboard_beats_become_separate_pictures(self) -> None:
        lesson = _explanation_lesson()
        board = plan_shots(lesson)
        with TemporaryDirectory() as folder:
            manifest = render_frames(lesson, board, Path(folder))
            teach = [frame for frame in manifest["frames"] if frame["shot_id"] == 1]
            self.assertTrue(all(shot.kind != "establish" for shot in board.shots))
            self.assertEqual(len(teach), 3)
            self.assertEqual([frame["voice"] for frame in teach][0], "When you are truly sorry, say mi dispiace.")
            handed = render_frames(lesson, board, Path(folder) / "hand", show_hand=True)
            plain = Image.open(teach[0]["path"]).convert("RGB")
            marked = Image.open(handed["frames"][0]["path"]).convert("RGB")
            self.assertGreater(_orange_pixels(marked), _orange_pixels(plain) + 50)
            self.assertGreater(_orange_side(marked, right=True), _orange_side(marked, right=False))
            writing = [frame for frame in handed["frames"] if frame.get("writing")]
            self.assertTrue(writing)
            self.assertTrue(all(frame["voice"] == "" for frame in writing))
            shot = [frame for frame in handed["frames"] if frame["shot_id"] == 1]
            voices = [frame["voice"] for frame in shot if frame["voice"]]
            self.assertEqual(voices[1:3], ["Mi", "dispiace"])
            self.assertNotIn("Mi dispiace", voices)
            for word in ("Mi", "dispiace"):
                spoken = next(frame for frame in shot if frame["voice"] == word)
                earlier = shot[shot.index(spoken) - 1]
                self.assertTrue(earlier.get("writing"))
                self.assertEqual(earlier["beat"], spoken["beat"])
            stuck = render_frames(lesson, board, Path(folder) / "stick", show_stick=True)
            pointed = [frame for frame in stuck["frames"] if frame["shot_id"] == 1 and frame["voice"]]
            self.assertEqual([frame["voice"] for frame in pointed][1:3], ["Mi", "dispiace"])
            self.assertFalse(any(frame.get("writing") for frame in stuck["frames"]))
            popped = Image.open(pointed[1]["path"]).convert("RGB")
            self.assertGreater(_blue_pixels(popped), 80)
            self.assertTrue(Path(teach[0]["path"]).read_bytes().startswith(b"\x89PNG"))
            self.assertGreater(teach[1]["at_sec"], teach[0]["at_sec"])

    def test_storyboard_still_covers_each_line_once(self) -> None:
        request = _request()
        lesson, _notes = OfflineLessonProvider().generate(request, build_prompt(request))
        board = plan_shots(lesson)
        self.assertEqual(board.style, "2d_cartoon")
        self.assertTrue(validate_storyboard(lesson, board).ok)
        self.assertTrue(all(shot.kind != "teach" for shot in board.shots if shot.line_indexes))

    def test_an_example_stays_on_the_same_shot(self) -> None:
        lesson = Lesson(
            topic="Instead of scusa",
            learner_language="en",
            target_language="it",
            level="A1",
            style="",
            mode="explanation",
            aspect_ratio="9:16",
            grammar_focus="Choosing an apology",
            setting="A tutor explains at a desk",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A calm tutor", "teacher_warm")],
            vocabulary=[
                VocabItem("mi dispiace", "I'm sorry"),
                VocabItem("colpa mia", "my fault"),
                VocabItem("scusa", "sorry"),
            ],
            lines=[
                Line(
                    1,
                    "teacher",
                    "Mi dispiace",
                    "When you are truly sorry, say mi dispiace.",
                    "sincere",
                    4.0,
                    "learner",
                    "Mi dispiace, ho sbagliato.",
                ),
                Line(2, "teacher", "Colpa mia!", "For a small slip, say colpa mia.", "casual", 3.5, "learner", ""),
            ],
            recap=["Use mi dispiace for real regret.", "Use colpa mia for a small slip."],
            quiz=[QuizItem("How do you say you are truly sorry?", "Mi dispiace")],
        )
        board = plan_shots(lesson)
        teach = [shot for shot in board.shots if shot.kind == "teach"]
        self.assertEqual(board.style, "whiteboard")
        self.assertEqual(len(teach), 2)
        self.assertEqual(teach[0].line_indexes, [1])
        self.assertEqual(teach[0].example, "Mi dispiace, ho sbagliato.")
        self.assertIn("Example: Mi dispiace, ho sbagliato.", teach[0].on_screen_text)
        self.assertIn("same card", teach[0].description)
        self.assertEqual([beat.kind for beat in teach[0].beats], ["meaning", "focus", "example"])
        self.assertEqual(teach[0].beats[0].learner, "When you are truly sorry, say mi dispiace.")
        self.assertEqual(teach[0].beats[1].target, "Mi dispiace")
        self.assertEqual(teach[0].beats[2].target, "Mi dispiace, ho sbagliato.")
        self.assertLess(teach[0].beats[0].at_sec, teach[0].beats[1].at_sec)
        self.assertLess(teach[0].beats[1].at_sec, teach[0].beats[2].at_sec)
        self.assertEqual(teach[1].example, "")
        self.assertTrue(validate_storyboard(lesson, board).ok)

    def test_director_may_change_the_camera_and_keeps_the_example(self) -> None:
        lesson = _explanation_lesson()
        locked = plan_shots(lesson)
        proposed = {"shots": []}
        for shot in locked.to_dict()["shots"]:
            shot["camera"] = "insert on the word"
            shot["description"] = "The teacher points to the large word, pauses, then reveals the example on the same card."
            shot["duration_sec"] = 8
            shot["spoken"] = "this rewrite is ignored"
            proposed["shots"].append(shot)
        directed, reason = accept_direction(locked, proposed)
        self.assertEqual(reason, "")
        assert directed is not None
        example_shot = next(shot for shot in directed.shots if shot.example)
        locked_example = next(shot for shot in locked.shots if shot.example)
        self.assertEqual(example_shot.camera, "insert on the word")
        self.assertEqual(example_shot.example, "Mi dispiace, ho sbagliato.")
        self.assertEqual(example_shot.spoken, locked_example.spoken)
        self.assertEqual(len(directed.shots), len(locked.shots))
        compact = {
            "shots": [
                {"shot_id": shot.shot_id, "camera": "close-up", "description": "The line is spoken once.", "duration_sec": 4}
                for shot in locked.shots
            ]
        }
        kept, compact_reason = accept_direction(locked, compact)
        self.assertEqual(compact_reason, "")
        assert kept is not None
        self.assertEqual(kept.shots[0].example, locked.shots[0].example)
        self.assertEqual(kept.shots[0].line_indexes, locked.shots[0].line_indexes)
        self.assertNotIn("beats", director_brief(lesson, locked))

    def test_director_rejects_a_split_example(self) -> None:
        locked = plan_shots(_explanation_lesson())
        proposed = {"shots": []}
        for shot in locked.to_dict()["shots"]:
            if shot["example"]:
                shot["example"] = ""
            proposed["shots"].append(shot)
        directed, reason = accept_direction(locked, proposed)
        self.assertIsNone(directed)
        self.assertIn("example", reason)

    def test_director_call_keeps_the_rule_plan_when_the_reply_is_bad(self) -> None:
        lesson = _explanation_lesson()
        lesson.provider = "llm:test"
        locked = plan_shots(lesson)
        route = ModelRoute("GEMINI_API_KEY", "AIzaExample", "https://example.test/v1", "gemini-3.8-flash")

        def send(*_args):
            return 200, '{"choices":[{"message":{"content":"{\\"shots\\":[]}"}}]}'

        directed, notes = direct_storyboard(lesson, locked, route=route, send=send)
        self.assertEqual(directed.shots[1].description, locked.shots[1].description)
        self.assertIn("kept the rule plan", notes[0])

    def test_file_pipeline_writes_the_storyboard(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            request_dir = root / "01_input"
            request_dir.mkdir()
            (request_dir / "request.json").write_text(
                json.dumps(
                    {
                        "topic": "ordering coffee at a cafe",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "dialogue",
                        "line_count": 4,
                        "provider": "offline",
                    }
                ),
                encoding="utf-8",
            )
            result = create_storyboard(root)
            text = result["storyboard_text_path"].read_text(encoding="utf-8")
            self.assertEqual(result["storyboard"]["stage"], "storyboard")
            self.assertEqual(result["storyboard"]["style"], "2d_cartoon")
            self.assertIn("1. establish", text)
            self.assertIn("dialogue", text)
            self.assertTrue((root / "04_storyboard" / "storyboard.json").exists())

    def test_named_keys_reach_openrouter_gemini_and_deepseek(self) -> None:
        routes = collect_routes(
            {
                "OPENROUTER_API_KEY": "sk-or-example",
                "GEMINI_API_KEY": "AIzaExample",
                "DEEPSEEK_API_KEY": "sk-deepseek-example",
            }
        )
        targets = {(route.base_url, route.model) for route in routes}
        self.assertIn(("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct"), targets)
        self.assertNotIn("google/gemma-4-31b-it:free", [route.model for route in routes])
        chosen = collect_routes({"OPENROUTER_API_KEY": "sk-or-example", "OPENROUTER_MODEL": "google/gemma-4-31b-it:free"})
        self.assertEqual([route.model for route in chosen], ["google/gemma-4-31b-it:free"])
        self.assertIn(("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.5-flash-lite"), targets)
        self.assertNotIn(("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash-lite"), targets)
        self.assertIn(("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.8-flash"), targets)
        self.assertIn(("https://api.deepseek.com/v1", "deepseek-chat"), targets)

    def test_chat_requests_reserve_only_enough_tokens_for_a_lesson(self) -> None:
        from language_tutor.dialogue.model_router import request_parts

        openrouter = ModelRoute("OPENROUTER_API_KEY", "x", "https://openrouter.ai/api/v1", "google/gemini-2.5-flash")
        _url, payload = request_parts(openrouter, [{"role": "user", "content": "hi"}], 0.2)
        self.assertLessEqual(payload["max_tokens"], 1600)
        nvidia = ModelRoute("NVIDIA_API_KEY", "x", "https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3.5-super-vl-120b-a12b")
        _url, payload = request_parts(nvidia, [{"role": "user", "content": "hi"}], 0.2)
        self.assertEqual(payload["max_tokens"], 2200)
        self.assertFalse(payload["chat_template_kwargs"]["enable_thinking"])

    def test_nvidia_is_tried_before_the_other_saved_keys(self) -> None:
        routes = collect_routes(
            {
                "GEMINI_API_KEY": "AIzaExample",
                "NVIDIA_API_KEY": "nvapi-example",
                "GROQ_API_KEY": "gsk_example",
            }
        )
        names = [route.key_name for route in routes]
        self.assertEqual(names[0], "NVIDIA_API_KEY")
        self.assertLess(names.index("NVIDIA_API_KEY"), names.index("GEMINI_API_KEY"))
        self.assertLess(names.index("GEMINI_API_KEY"), names.index("GROQ_API_KEY"))
        self.assertIn(("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"), {(route.base_url, route.model) for route in routes})
        self.assertNotIn("llama-3.3-70b-versatile", [route.model for route in routes])

    def test_nvidia_key_reaches_the_nvidia_host(self) -> None:
        routes = collect_routes({"NVIDIA_API_KEY": "nvapi-example"})
        targets = [(route.base_url, route.model) for route in routes]
        self.assertEqual(
            targets[:3],
            [
                ("https://integrate.api.nvidia.com/v1", "deepseek-ai/deepseek-v4.1-flash"),
                ("https://integrate.api.nvidia.com/v1", "openai/gpt-oss-20b"),
                ("https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
            ],
        )
        self.assertNotIn(("https://api.openai.com/v1", "gpt-4o-mini"), targets)
        self.assertNotIn("nvidia/riva-translate-4b-instruct-v2", [model for _url, model in targets])

    def test_a_one_line_reply_is_skipped_for_a_full_lesson(self) -> None:
        def pack(lines: list[dict]) -> str:
            lesson = {
                "grammar_focus": "Say the daily actions.",
                "setting": "A teacher at the board.",
                "characters": [
                    {"id": "teacher", "name": "Luca", "role": "teacher", "description": "A calm tutor.", "voice": "teacher_warm"}
                ],
                "vocabulary": [],
                "lines": lines,
                "recap": ["Faccio is what you do.", "Mangio is what you eat."],
                "quiz": [],
            }
            return json.dumps({"choices": [{"message": {"content": json.dumps(lesson)}}]})

        one = {"speaker": "teacher", "say_in": "target", "target": "Io faccio", "learner": "I do", "example": "Faccio colazione. || I have breakfast.", "learning_point": "What you do."}
        four = [
            one,
            {"speaker": "teacher", "say_in": "target", "target": "Io mangio", "learner": "I eat", "example": "Mangio una mela. || I eat an apple.", "learning_point": "What you eat."},
            {"speaker": "teacher", "say_in": "target", "target": "Io corro", "learner": "I run", "example": "Corro al parco. || I run at the park.", "learning_point": "When you run."},
            {"speaker": "teacher", "say_in": "target", "target": "Io dormo", "learner": "I sleep", "example": "Dormo otto ore. || I sleep eight hours.", "learning_point": "When you sleep."},
        ]

        def send(_url, payload, _key, _headers, _timeout, _bearer):
            if payload["model"] == "translator":
                return 200, pack([one])
            return 200, pack(four)

        provider = LlmLessonProvider(
            [
                ModelRoute("NVIDIA_API_KEY", "nvapi-example", "https://integrate.api.nvidia.com/v1", "translator"),
                ModelRoute("GEMINI_API_KEY", "AIzaExample", "https://generativelanguage.googleapis.com/v1beta/openai", "writer"),
            ]
        )
        request = LessonRequest(
            topic="I do, I eat, I run, I sleep",
            mode="words",
            target_language="it",
            learner_language="en",
            length=4,
            include_quiz=False,
        )
        lesson, _notes = provider.generate(request, build_prompt(request), send=send)
        self.assertEqual(len(lesson.lines), 4)
        self.assertGreaterEqual(len(lesson.vocabulary), 3)
        self.assertIn("writer", provider.name)

    def test_a_present_past_reply_without_pairs_still_builds_the_chart(self) -> None:
        lesson = {
            "grammar_focus": "parlare",
            "setting": "A tutor compares the present and the past.",
            "characters": [
                {"id": "tutor", "name": "Luca", "role": "teacher", "description": "A calm tutor.", "voice": "teacher_warm"}
            ],
            "vocabulary": [{"target": "parlare", "learner": "to speak"}],
            "lines": [
                {"speaker": "tutor", "say_in": "target", "target": "Io parlo", "learner": "I speak", "learning_point": "now"},
            ],
            "recap": ["Parlare is now.", "Parlato is before."],
            "quiz": [],
        }
        body = json.dumps({"choices": [{"message": {"content": json.dumps(lesson)}}]})

        def send(_url, _payload, _key, _headers, _timeout, _bearer):
            return 200, body

        provider = LlmLessonProvider(
            [ModelRoute("NVIDIA_API_KEY", "nvapi-example", "https://integrate.api.nvidia.com/v1", "writer")]
        )
        request = LessonRequest(
            topic="parlare vs parlato",
            mode="compare",
            target_language="it",
            learner_language="en",
            length=4,
            include_quiz=False,
        )
        built, _notes = provider.generate(request, build_prompt(request), send=send)
        self.assertEqual(built.lines[0].target, "Io parlo || Io ho parlato")
        self.assertEqual(built.lines[0].learner, "I speak || I spoke")
        self.assertEqual(built.lines[0].speaker, "tutor")
        self.assertEqual(len(built.lines), 7)
        self.assertTrue(built.grammar_focus.startswith("Parlare || Parlato"))
        self.assertEqual(validate_lesson(built, include_quiz=False).errors, [])

    def test_a_named_nvidia_key_reaches_only_its_model(self) -> None:
        routes = collect_routes({"NVIDIA_NEMOTRON_3_5_BOLT_E4B_API_KEY": "nvapi-example"})
        self.assertEqual(
            [(route.base_url, route.model) for route in routes],
            [("https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3.5-bolt-e4b")],
        )
        lightning = collect_routes({"NVIDIA_NEMOTRON_3_5_LIGHTNING_30B_API_KEY": "nvapi-example"})
        self.assertEqual(
            [(route.base_url, route.model) for route in lightning],
            [("https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3.5-lightning-30b-a3b")],
        )
        glm = collect_routes({"NVIDIA_GLM_5_3_FLASH_API_KEY": "nvapi-example"})
        self.assertEqual(
            [(route.base_url, route.model) for route in glm],
            [("https://integrate.api.nvidia.com/v1", "z-ai/glm-5.3-flash")],
        )
        step = collect_routes({"NVIDIA_STEP_5_PREVIEW_API_KEY": "nvapi-example"})
        self.assertEqual(
            [(route.base_url, route.model) for route in step],
            [("https://integrate.api.nvidia.com/v1", "stepfun-ai/step-5-preview")],
        )
        oss = collect_routes({"NVIDIA_GPT_OSS_20B_API_KEY": "nvapi-example"})
        self.assertEqual(
            [(route.base_url, route.model) for route in oss],
            [("https://integrate.api.nvidia.com/v1", "openai/gpt-oss-20b")],
        )

    def test_grok_key_is_tried_on_xai_and_the_grok_proxy(self) -> None:
        routes = collect_routes({"XAI_API_KEY": "grok_example"})
        targets = [(route.base_url, route.model) for route in routes]
        self.assertIn(("https://api.x.ai/v1", "grok-4.7"), targets)
        self.assertIn(("https://cli-chat-proxy.grok.com/v1", "grok-build"), targets)

    def test_repeated_grok_value_is_not_described_as_openai(self) -> None:
        warnings = key_warnings({"XAI_API_KEY": "grok_same", "OPENAI_API_KEY": "grok_same"})
        joined = " ".join(warnings)
        self.assertIn("OPENAI_API_KEY starts with grok_", joined)
        self.assertIn("sk-", joined)
        self.assertIn("repeats", joined)

    def test_a_busy_model_is_tried_again(self) -> None:
        calls = {"n": 0}

        def post(*_args):
            calls["n"] += 1
            if calls["n"] < 3:
                return 503, "This model is currently experiencing high demand."
            return 200, '{"choices":[{"message":{"content":"OK"}}]}'

        status, body = post_json_retry(
            "https://example.test",
            {},
            "secret",
            attempts=3,
            post=post,
            sleeper=lambda _seconds: None,
        )
        self.assertEqual(status, 200)
        self.assertEqual(calls["n"], 3)
        self.assertIn("OK", body)

    def test_openrouter_asks_for_json_and_retries_without_that_format(self) -> None:
        from language_tutor.dialogue.model_router import request_parts

        route = ModelRoute("OPENROUTER_API_KEY", "x", "https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct")
        _url, payload = request_parts(route, [{"role": "user", "content": "hi"}], 0.4)
        self.assertEqual(payload["temperature"], 0.6)
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        seen: list[dict] = []

        def post(_url, body, *_args):
            seen.append(body)
            if "response_format" in body:
                return 500, "upstream error"
            return 200, '{"choices":[{"message":{"content":"{}"}}]}'

        status, body = post_json_retry(
            "https://openrouter.ai/api/v1/chat/completions",
            payload,
            "secret",
            attempts=1,
            post=post,
            sleeper=lambda _seconds: None,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(seen), 2)
        self.assertNotIn("response_format", seen[1])
        self.assertIn("{}", body)

        def reject(_url, body, *_args):
            seen.append(body)
            return 401, "invalid api key"

        seen.clear()
        status, _body = post_json_retry(
            "https://openrouter.ai/api/v1/chat/completions",
            payload,
            "secret",
            attempts=1,
            post=reject,
            sleeper=lambda _seconds: None,
        )
        self.assertEqual(status, 401)
        self.assertEqual(len(seen), 1)

    def test_a_slow_model_does_not_hold_up_a_reply(self) -> None:
        gemini = ModelRoute("GEMINI_API_KEY", "AIzaExample", "https://gemini.test/v1", "gemini-3.8-flash")
        nvidia = ModelRoute("NVIDIA_API_KEY", "nvapi-example", "https://integrate.api.nvidia.com/v1", "openai/gpt-oss-20b")

        def call(route: ModelRoute) -> tuple[int, str]:
            if route.key_name == "GEMINI_API_KEY":
                time.sleep(1.5)
                return 503, "high demand"
            return 200, "ok"

        started = time.perf_counter()
        route, notes = walk_routes([gemini, nvidia], call)
        elapsed = time.perf_counter() - started
        self.assertEqual(route.model, "openai/gpt-oss-20b")
        self.assertTrue(notes[-1].startswith("Using openai/gpt-oss-20b"))
        self.assertLess(elapsed, 1.0)

    def test_the_first_model_process_stops_the_slower_one(self) -> None:
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length) or b"{}")
                if payload.get("model") == "slow-model":
                    time.sleep(5)
                body = b'{"choices":[{"message":{"content":"ok"}}]}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, _format: str, *_args) -> None:
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        base = f"http://127.0.0.1:{port}/v1"
        slow = ModelRoute("NVIDIA_API_KEY", "nvapi-example", base, "slow-model")
        fast = ModelRoute("NVIDIA_API_KEY", "nvapi-example", base, "fast-model")

        def accept(route: ModelRoute, status: int, body: str) -> tuple[bool, str]:
            return status == 200 and route.model == "fast-model", body

        try:
            started = time.perf_counter()
            route, notes = race_posts([slow, fast], [{"role": "user", "content": "hi"}], 0.4, accept, timeout=5, attempts=1)
            elapsed = time.perf_counter() - started
        finally:
            server.shutdown()
        self.assertEqual(route.model, "fast-model")
        self.assertTrue(notes[-1].startswith("Using fast-model"))
        self.assertLess(elapsed, 3.5)

    def test_an_unusable_reply_does_not_cancel_the_other_models(self) -> None:
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length) or b"{}")
                if payload.get("model") == "good-model":
                    time.sleep(0.4)
                    body = b'{"choices":[{"message":{"content":"lesson"}}]}'
                else:
                    body = b'{"choices":[{"message":{"content":"not a lesson"}}]}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, _format: str, *_args) -> None:
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        base = f"http://127.0.0.1:{port}/v1"
        early = ModelRoute("NVIDIA_API_KEY", "nvapi-example", base, "early-model")
        good = ModelRoute("NVIDIA_API_KEY", "nvapi-example", base, "good-model")

        def accept(route: ModelRoute, status: int, body: str) -> tuple[bool, str]:
            return status == 200 and "lesson" in body and route.model == "good-model", body

        try:
            route, notes = race_posts([early, good], [{"role": "user", "content": "hi"}], 0.4, accept, timeout=5, attempts=1)
        finally:
            server.shutdown()
        self.assertEqual(route.model, "good-model")
        self.assertTrue(any("early-model" in note for note in notes))
        self.assertTrue(notes[-1].startswith("Using good-model"))

    def test_a_rejected_key_does_not_block_the_next_provider(self) -> None:
        openai = ModelRoute("OPENAI_API_KEY", "sk-example", "https://api.openai.com/v1", "gpt-4o-mini")
        nvidia = ModelRoute("NVIDIA_API_KEY", "nvapi-example", "https://integrate.api.nvidia.com/v1", "openai/gpt-oss-20b")

        def call(route: ModelRoute) -> tuple[int, str]:
            if route.key_name == "OPENAI_API_KEY":
                return 401, "unauthorized"
            return 200, "ok"

        route, _notes = walk_routes([openai, nvidia], call)
        self.assertEqual(route.key_name, "NVIDIA_API_KEY")

    def test_a_busy_gemini_is_not_described_as_a_bad_key(self) -> None:
        message = route_failure_message(
            ["gemini-3.8-flash at generativelanguage.googleapis.com (GEMINI_API_KEY): 503 high demand"]
        )
        self.assertIn("busy", message)
        self.assertIn("not rejected", message)

    def test_first_working_model_is_selected(self) -> None:
        routes = [
            ModelRoute("XAI_API_KEY", "grok_example", "https://api.x.ai/v1", "grok-4.7"),
            ModelRoute("OPENAI_API_KEY", "sk-example", "https://api.openai.com/v1", "gpt-4o-mini"),
        ]

        def transport(route: ModelRoute) -> tuple[int, str]:
            if route.model == "gpt-4o-mini":
                return 200, '{"choices":[{"message":{"content":"OK"}}]}'
            return 400, "Incorrect API key provided"

        route, notes = find_working_route(routes, transport)
        self.assertEqual(route.model, "gpt-4o-mini")
        self.assertTrue(notes[-1].startswith("Using gpt-4o-mini"))

    def test_auto_without_keys_stays_offline(self) -> None:
        import os

        saved = {name: os.environ.pop(name, None) for name in KEY_NAMES}
        try:
            provider = resolve_provider("auto")
        finally:
            for name, value in saved.items():
                if value is not None:
                    os.environ[name] = value
        self.assertEqual(provider.name, "offline")

    def test_env_file_fills_an_empty_key(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text(
                "# comment\nXAI_API_KEY=\nOPENAI_API_KEY=\"sk-test\"\nexport LLM_MODEL=grok-4.7\n",
                encoding="utf-8",
            )
            values: dict[str, str] = {"LLM_MODEL": "already-set"}
            load_env(path, values)
            self.assertNotIn("XAI_API_KEY", values)
            self.assertEqual(values["OPENAI_API_KEY"], "sk-test")
            self.assertEqual(values["LLM_MODEL"], "already-set")

    def test_cache_roundtrip(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            key = request_key({"topic": "cafe"})
            save_bundle(root, key, {"ok": True})
            self.assertEqual(load_bundle(root, key), {"ok": True})
            self.assertIsNone(load_bundle(root, "missing"))


    def test_mistakes_mode_shows_the_wrong_line_and_says_the_correct_one(self) -> None:
        from language_tutor.dialogue.prompts import chosen_mode
        from language_tutor.dialogue.validate import validate_lesson
        from language_tutor.render.mistake_board import _focus_words, mistake_frames

        self.assertEqual(chosen_mode("errors", "dialogue"), "mistakes")
        prompt = build_prompt(_request(topic="age", mode="mistakes", length=4))
        self.assertIn("wrong Italian || correct Italian", prompt.user)
        self.assertIn("what not to say", prompt.user)
        self.assertIn("Number of lines: 4", prompt.user)
        self.assertIn("Do not restate the English", prompt.user)
        self.assertIn("Put the Italian word in capitals", prompt.user)
        other = build_prompt(_request(topic="age", mode="mistakes", length=4, target_language="de", learner_language="fr"))
        self.assertIn("wrong German || correct German", other.user)
        self.assertIn("the French of the wrong line || the French of the correct line", other.user)
        self.assertIn("Both translations are written", other.user)
        self.assertNotIn("wrong Italian", other.user)
        self.assertIn("not spoken", prompt.user)
        self.assertIn("a beginner really says", prompt.user)
        self.assertIn("mistakes that usually happen", prompt.user)
        self.assertIn("not a generic slip", prompt.user)
        self.assertIn("different kind of mistake", prompt.user)
        self.assertIn("fills the space", prompt.user)
        self.assertNotIn("Do not invent an incorrect sentence", prompt.user)
        lesson = Lesson(
            topic="age",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="mistakes",
            aspect_ratio="9:16",
            grammar_focus="age",
            setting="common beginner mistakes",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Giulia", "teacher", "A teacher.", "female")],
            vocabulary=[
                VocabItem("ho", "I have"),
                VocabItem("anni", "years"),
                VocabItem("sono", "I am"),
            ],
            lines=[
                Line(
                    1,
                    "teacher",
                    "Io sono 25 anni. || Ho 25 anni.",
                    "I am 25 years old.",
                    "Age uses avere.",
                    2.4,
                    "target",
                ),
            ],
            recap=["Age uses avere.", "Do not use essere for age."],
        )
        self.assertTrue(validate_lesson(lesson, min_lines=1, include_quiz=False).ok)
        broken = Lesson(
            topic="age",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="mistakes",
            aspect_ratio="9:16",
            grammar_focus="age",
            setting="common beginner mistakes",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Giulia", "teacher", "A teacher.", "female")],
            vocabulary=lesson.vocabulary,
            lines=[Line(1, "teacher", "Ho 25 anni.", "I am 25 years old.", "", 2.4, "target")],
            recap=lesson.recap,
        )
        self.assertFalse(validate_lesson(broken, min_lines=1, include_quiz=False).ok)
        self.assertEqual(_focus_words("Io sono 25 anni.", "Io ho 25 anni."), {"ho"})
        with TemporaryDirectory() as folder:
            frames = mistake_frames(lesson, Path(folder), "Learn Italian A1 in 20 days")
        spoken = [frame for frame in frames if frame["voice"]]
        self.assertEqual([frame["voice"] for frame in spoken], ["Io sono 25 anni.", "Ho 25 anni."])
        self.assertEqual(spoken[0]["delivery"], "wrong")
        self.assertEqual(spoken[1]["delivery"], "correct")
        self.assertEqual(spoken[1]["teaches"], "Ho")
        self.assertEqual(spoken[0]["beat"], frames[1]["beat"])
        self.assertNotEqual(spoken[0]["beat"], spoken[1]["beat"])
        self.assertEqual(frames[-1]["beat"], spoken[1]["beat"])
        with TemporaryDirectory() as folder:
            portrait = mistake_frames(lesson, Path(folder), "Learn Italian A1 in 20 days")
            wide = mistake_frames(lesson, Path(folder) / "wide", "Learn Italian A1 in 20 days", wide=True)
            with Image.open(portrait[0]["path"]) as image:
                self.assertEqual(image.size, (1080, 1920))
            with Image.open(wide[-1]["path"]) as image:
                self.assertEqual(image.size, (1920, 1080))
                self.assertGreater(image.getpixel((200, 520))[0], 200)
                self.assertNotEqual(image.getpixel((1400, 620)), image.getpixel((1000, 620)))
        from language_tutor.voice.teacher import mistake_line

        said = mistake_line("Ho 25 anni.", "correct", "Ho", "+0Hz")
        self.assertEqual(len(said), 1)
        self.assertEqual(said[0].text, "Ho 25 anni.")
        self.assertEqual(said[0].rate, "+0%")
        self.assertEqual(mistake_line("Io sono 25 anni.", "wrong", "", "+0Hz")[0].rate, "+0%")
        self.assertNotIn("age uses", spoken[1]["voice"].lower())
        self.assertEqual(spoken[0]["language"], "it")
        self.assertEqual(spoken[1]["language"], "it")

    def test_mistake_lessons_ask_for_genuine_errors(self) -> None:
        from language_tutor.dialogue.mistake_lesson import uses_mistake_library
        from language_tutor.dialogue.validate import mistake_change, validate_lesson

        self.assertFalse(uses_mistake_library(_request(topic="age", mode="mistakes")))
        self.assertFalse(uses_mistake_library(_request(topic="ordering food", mode="mistakes", length=8, level="B1")))
        self.assertEqual(
            mistake_change("Io sono 25 anni.", "Ho 25 anni."),
            mistake_change("Io sono 18 anni.", "Ho 18 anni."),
        )
        repeated = Lesson(
            topic="age",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="mistakes",
            aspect_ratio="9:16",
            grammar_focus="age",
            setting="common beginner mistakes",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Giulia", "teacher", "A teacher.", "female")],
            vocabulary=[
                VocabItem("ho", "I have"),
                VocabItem("anni", "years"),
                VocabItem("sono", "I am"),
            ],
            lines=[
                Line(1, "teacher", "Io sono 25 anni. || Ho 25 anni.", "I am 25.", "Age uses avere.", 2.4, "target"),
                Line(2, "teacher", "Io sono 18 anni. || Ho 18 anni.", "I am 18.", "Age uses avere.", 2.4, "target"),
            ],
            recap=["Age uses avere.", "Say ho, not sono."],
        )
        self.assertFalse(validate_lesson(repeated, min_lines=1, include_quiz=False).ok)
        trivial = Lesson(
            topic="age",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="mistakes",
            aspect_ratio="9:16",
            grammar_focus="age",
            setting="common beginner mistakes",
            gloss_language="en",
            provider="test",
            characters=repeated.characters,
            vocabulary=repeated.vocabulary,
            lines=[Line(1, "teacher", "Ho 25 anni. || Ho 26 anni.", "I am 26.", "The number changed.", 2.4, "target")],
            recap=repeated.recap,
        )
        self.assertFalse(validate_lesson(trivial, min_lines=1, include_quiz=False).ok)

    def test_one_word_lives_keeps_each_expression_in_its_own_picture(self) -> None:
        from language_tutor.dialogue.prompts import chosen_mode
        from language_tutor.dialogue.validate import quiz_required, validate_lesson
        from language_tutor.dialogue.lives_word import lock_expression, lock_focus
        from language_tutor.render.lives_board import lives_frames, scene_for_expression

        self.assertEqual(chosen_mode("different lives", "dialogue"), "lives")
        self.assertEqual(chosen_mode("one word", "dialogue"), "lives")
        prompt = build_prompt(_request(topic="fare", mode="lives", length=6))
        self.assertIn("plain meaning in English", prompt.user)
        self.assertIn("one word, different lives", prompt.user)
        self.assertIn("Number of lines: 6", prompt.user)
        self.assertIn("not spoken", prompt.user)
        self.assertIn("unless the topic is that word", prompt.user)
        self.assertIn("Leave the quiz list empty", prompt.user)
        self.assertIn("Do not switch to one of those if the topic names another word", prompt.user)
        self.assertIn("The word is exactly fare", prompt.user)
        self.assertIn("Do not conjugate it", prompt.user)
        other = build_prompt(_request(topic="nehmen", mode="lives", target_language="de", learner_language="fr"))
        self.assertIn("in German", other.user)
        self.assertIn("the natural French of the whole expression", other.user)
        self.assertFalse(quiz_required("lives", True))
        self.assertEqual(scene_for_expression("Fare colazione. To have breakfast."), "cafe-friends")
        self.assertEqual(scene_for_expression("Fare una passeggiata. To take a walk."), "walk")
        self.assertEqual(scene_for_expression("Fare una foto. To take a photo."), "photo")
        self.assertEqual(scene_for_expression("passare il tempo to spend time"), "home")
        self.assertEqual(scene_for_expression("passare l'esame to pass the exam"), "study")
        self.assertEqual(scene_for_expression("passare il sale to pass the salt"), "table")
        self.assertEqual(scene_for_expression("passare il turno to skip one's turn"), "game")
        self.assertNotEqual(
            scene_for_expression("Fare colazione"),
            scene_for_expression("Fare una foto"),
        )
        lesson = Lesson(
            topic="fare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="lives",
            aspect_ratio="9:16",
            grammar_focus="fare || to do or to make",
            setting="everyday expressions",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A teacher.", "female")],
            vocabulary=[
                VocabItem("colazione", "breakfast"),
                VocabItem("passeggiata", "a walk"),
                VocabItem("foto", "a photo"),
            ],
            lines=[
                Line(
                    1,
                    "teacher",
                    "Fare colazione",
                    "To have breakfast",
                    "A meal",
                    4.2,
                    "target",
                    "Faccio colazione alle otto. || I have breakfast at eight.",
                ),
                Line(
                    2,
                    "teacher",
                    "Fare una passeggiata",
                    "To take a walk",
                    "A walk",
                    4.2,
                    "target",
                    "Facciamo una passeggiata? || Shall we take a walk?",
                ),
            ],
            recap=["Learn the whole expression.", "Do not translate only fare."],
        )
        self.assertTrue(validate_lesson(lesson, min_lines=1, include_quiz=False).ok)
        repeated = Lesson(
            topic="fare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="lives",
            aspect_ratio="9:16",
            grammar_focus="fare || to do or to make",
            setting="everyday expressions",
            gloss_language="en",
            provider="test",
            characters=lesson.characters,
            vocabulary=lesson.vocabulary,
            lines=[
                lesson.lines[0],
                Line(2, "teacher", "Fare colazione", "To have breakfast", "A meal", 4.2, "target", lesson.lines[0].example),
            ],
            recap=lesson.recap,
        )
        self.assertFalse(validate_lesson(repeated, min_lines=1, include_quiz=False).ok)
        with TemporaryDirectory() as folder:
            frames = lives_frames(lesson, Path(folder), "Learn Italian A1 in 20 days")
        spoken = [frame for frame in frames if frame["voice"]]
        self.assertEqual([frame["voice"] for frame in spoken], ["Fare.", "Fare colazione.", "Fare una passeggiata."])
        self.assertNotIn("breakfast", spoken[1]["voice"].lower())
        self.assertNotIn("faccio", spoken[1]["voice"].lower())
        self.assertEqual(spoken[0]["beat"], frames[1]["beat"])
        self.assertEqual(spoken[1]["place"], "cafe-friends")
        self.assertEqual(spoken[2]["place"], "walk")
        self.assertEqual(spoken[1]["language"], "it")
        self.assertEqual(lock_expression("Do un favore.", "Dare"), "Dare un favore.")
        self.assertEqual(lock_expression("Mi dai una mano?", "Dare"), "Dare una mano?")
        self.assertEqual(lock_expression("Dare un'occhiata", "Dare"), "Dare un'occhiata")
        self.assertEqual(lock_focus("to give || dare", "Dare"), "Dare || to give")
        drifted = Lesson(
            topic="Dare",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="lives",
            aspect_ratio="9:16",
            grammar_focus="Give || to give",
            setting="everyday expressions",
            gloss_language="en",
            provider="test",
            characters=lesson.characters,
            vocabulary=lesson.vocabulary,
            lines=[
                Line(1, "teacher", "Do un favore", "To do a favor", "A favor", 4.2, "target"),
            ],
            recap=lesson.recap,
        )
        with TemporaryDirectory() as folder:
            drifted_frames = lives_frames(drifted, Path(folder), "Learn Italian A1 in 20 days")
        drifted_voice = [frame["voice"] for frame in drifted_frames if frame["voice"]]
        self.assertEqual(drifted_voice, ["Dare.", "Dare un favore."])

    def test_quiz_categories_keep_their_own_job(self) -> None:
        from language_tutor.dialogue.quiz_cards import quiz_gaps, read_card
        from language_tutor.render.quiz_board import _listening_english, quiz_frames
        from language_tutor.request_file import _quiz_kind

        self.assertEqual(_quiz_kind("", "words"), "")
        with self.assertRaises(LessonError):
            _quiz_kind("", "quiz")
        with self.assertRaises(LessonError):
            _quiz_kind("youtube", "words")
        self.assertEqual(_quiz_kind("listen", "quiz"), "listening")

        listening = build_prompt(
            _request(topic="meals", mode="quiz", quiz="listening", target_language="de", learner_language="fr", length=4)
        )
        self.assertIn("Play the audio while the question", listening.user)
        self.assertIn("Do not add a glossary", listening.user)
        self.assertIn("whole spoken sentence", listening.user)
        self.assertIn("real test", listening.user)
        self.assertIn("short choice", listening.user)
        self.assertIn("adds nothing", listening.user)
        self.assertIn("meaning, action, person, place, time, feeling, object", listening.user)
        self.assertIn("German", listening.user)
        self.assertIn("French", listening.user)
        self.assertIn("Number of lines: 4", listening.user)
        self.assertNotIn("Magari", listening.user)
        self.assertNotIn("Ho fatto colazione", listening.user)

        scopes = {
            "vocabulary": "word_meaning",
            "completion": "written as ___",
            "natural": "word-for-word",
            "grammar": "Do not import a rule from another language",
            "situation": "polite and natural",
        }
        for kind, phrase in scopes.items():
            prompt = build_prompt(_request(topic="café", mode="quiz", quiz=kind))
            self.assertIn(phrase, prompt.user)
            self.assertIn(f"quiz={kind}", prompt.user)
            self.assertIn("Leave the quiz list empty", prompt.user)

        listed = build_prompt(_request(topic="[breakfast, lunch]", mode="quiz", quiz="vocabulary"))
        self.assertIn("Do not add a question", listed.user)
        self.assertIn("breakfast", listed.user)

        lesson = Lesson(
            topic="meals",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="quiz",
            aspect_ratio="9:16",
            grammar_focus="Listening",
            setting="quiz=listening",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[
                VocabItem("colazione", "breakfast"),
                VocabItem("pranzo", "lunch"),
                VocabItem("cena", "dinner"),
            ],
            lines=[
                Line(
                    1,
                    "teacher",
                    "Ho fatto colazione.",
                    "What is the speaker talking about?",
                    "A || I had breakfast. || Ho fatto colazione.",
                    3.2,
                    "target",
                    "A. Breakfast || B. Dinner || C. Lunch || D. A snack",
                )
            ],
            recap=["Breakfast has its own verb.", "Listen before you read."],
        )
        self.assertEqual(quiz_gaps(lesson), [])
        leaked = Line(
            1,
            "teacher",
            "Il tavolo è vicino alla finestra.",
            "Where is the table? ## vicino = near",
            "B || The table is near the window. || Il tavolo è vicino alla finestra.",
            3.2,
            "target",
            "A. Outside || B. Near the window || C. In the kitchen || D. On the street",
        )
        self.assertEqual(read_card(leaked, "listening", "en", "it").question, "Where is the table?")
        lesson.lines = [leaked]
        self.assertTrue(any("word gloss" in item for item in quiz_gaps(lesson)))
        explained = Line(
            1,
            "teacher",
            "Vorrei il conto, per favore.",
            "What does the speaker want?",
            "B || The speaker asks for the bill. || Vorrei il conto, per favore.",
            3.2,
            "target",
            "A. The menu || B. The bill || C. The water || D. The wine",
        )
        lesson.lines = [explained]
        self.assertTrue(any("exact translation" in item for item in quiz_gaps(lesson)))
        placeholder = Line(
            1,
            "teacher",
            "Il cameriere porta il menu al tavolo.",
            "What is the meaning?",
            "A || the correct translation of the spoken Italian sentence || Il cameriere porta il menu al tavolo.",
            3.2,
            "target",
            "A. The waiter brings the menu to the table. || B. The cook cleans the floor. || C. The customer pays. || D. The manager opens the door.",
        )
        self.assertEqual(_listening_english(read_card(placeholder, "listening", "en", "it")), "The waiter brings the menu to the table.")
        lesson.lines = [placeholder]
        self.assertTrue(any("exact translation" in item for item in quiz_gaps(lesson)))
        short_answer = Line(
            1,
            "teacher",
            "La signora cerca il suo bagaglio.",
            "Who is the subject?",
            "A || The lady. || La signora cerca il suo bagaglio.",
            3.2,
            "target",
            "A. The lady. || B. The man. || C. The child. || D. The driver.",
        )
        whole = Line(
            1,
            "teacher",
            "La signora cerca il suo bagaglio.",
            "Who is the subject?",
            "A || The lady is looking for her luggage. || La signora cerca il suo bagaglio.",
            3.2,
            "target",
            "A. The lady. || B. The man. || C. The child. || D. The driver.",
        )
        self.assertEqual(_listening_english(read_card(short_answer, "listening", "en", "it")), "")
        self.assertEqual(
            _listening_english(read_card(whole, "listening", "en", "it")),
            "The lady is looking for her luggage.",
        )
        lesson.lines = [short_answer]
        self.assertTrue(any("whole sentence" in item for item in quiz_gaps(lesson)))
        lesson.lines = [whole]
        self.assertEqual(quiz_gaps(lesson), [])
        from language_tutor.dialogue.providers import _extract_json
        from language_tutor.dialogue.quiz_cards import repair_listening

        def _heard(number: int, italian: str, question: str, point: str, choices: str) -> Line:
            return Line(number, "teacher", italian, question, point, 3.2, "target", choices)

        choices = "A. Coffee || B. Tea || C. Water || D. Juice"
        commented = Lesson(
            **{
                **lesson.__dict__,
                "lines": [
                    _heard(1, "Vorrei un caffè.", "What does the person want?", "A || I would like a coffee. || Vorrei un caffè.", choices),
                    _heard(2, "Vorrei il conto, per favore.", "What does the speaker want?", "B || The speaker asks for the bill. || Vorrei il conto, per favore.", "A. The menu || B. The bill || C. The water || D. The wine"),
                    _heard(3, "Il tavolo è vicino alla finestra.", "Where is the table?", "B || The table is near the window. || Il tavolo è vicino alla finestra.", "A. Outside || B. Near the window || C. In the kitchen || D. On the street"),
                    _heard(4, "La signora cerca il suo bagaglio.", "Who is this about?", "A || The lady is looking for her luggage. || La signora cerca il suo bagaglio.", "A. The lady. || B. The man. || C. The child. || D. The driver."),
                ],
            }
        )
        repaired = repair_listening(commented)
        self.assertEqual(quiz_gaps(repaired), [])
        self.assertIn("I would like the bill", repaired.lines[1].learning_point)
        cut_off = (
            '{"grammar_focus":"Listening","setting":"quiz=listening","characters":'
            '[{"id":"teacher","name":"Teacher","role":"teacher","description":"A tutor.","voice":"warm"}],'
            '"lines":['
            '{"speaker":"teacher","target":"Vorrei un caffè.","learner":"What does the person want?",'
            '"learning_point":"A || I would like a coffee. || Vorrei un caffè.",'
            '"example":"A. Coffee || B. Tea || C. Water || D. Juice"},'
            '{"speaker":"teacher","target":"Un cappuccino, per favore.","learner":"What was said?",'
            '"learning_point":"A || A cappuccino, please. || Un cappuccino, per favore.",'
            '"example":"A. A cappuccino || B. Tea || C. Water || D. Juice"'
        )
        salvaged = _extract_json(cut_off)
        self.assertEqual(salvaged["lines"][0]["target"], "Vorrei un caffè.")
        self.assertEqual(len(salvaged["lines"]), 2)
        lesson.lines = [
            Line(
                1,
                "teacher",
                "Ho fatto colazione.",
                "What is the speaker talking about?",
                "A || I had breakfast. || Ho fatto colazione.",
                3.2,
                "target",
                "A. Breakfast || B. Dinner || C. Lunch || D. A snack",
            )
        ]
        spoiled = Lesson(**{**lesson.__dict__, "lines": [
            Line(1, "teacher", "Ho fatto colazione.", "What is the speaker talking about?", "A || Too short.", 3.2, "target", "A. Ho fatto colazione. || B. Dinner || C. Lunch || D. A snack")
        ]})
        self.assertTrue(quiz_gaps(spoiled))
        with TemporaryDirectory() as folder:
            frames = quiz_frames(lesson, Path(folder), "Learn Italian A1 in 20 days")
            spoken = [frame for frame in frames if frame["voice"]]
            timers = [frame for frame in frames if frame.get("timer")]
            self.assertEqual(spoken[0]["delivery"], "ask")
            self.assertEqual(spoken[0]["voice"], "Ho fatto colazione.")
            self.assertEqual(spoken[1]["voice"], "Ho fatto colazione.")
            self.assertEqual(spoken[0]["language"], "it")
            self.assertEqual(spoken[0]["mark"], "bars")
            self.assertFalse(spoken[0]["revealed"])
            self.assertFalse(spoken[1]["revealed"])
            self.assertTrue(spoken[0]["guest"])
            self.assertNotEqual(spoken[0]["beat"], spoken[1]["beat"])
            self.assertTrue(spoken[2]["revealed"])
            self.assertEqual(spoken[2]["voice"], "Ho fatto colazione.")
            self.assertEqual([frame["duration_sec"] for frame in timers], [0.25] * 8)
            self.assertEqual(sum(frame["duration_sec"] for frame in timers), 2.0)
            self.assertEqual(timers[0]["beat"], timers[-1]["beat"])
            self.assertFalse(timers[0]["gesture"])
            self.assertFalse(timers[0]["revealed"])
            with Image.open(frames[0]["path"]) as image:
                self.assertEqual(image.size, (1080, 1920))
            wide_frames = quiz_frames(lesson, Path(folder) / "wide", "Learn Italian A1 in 20 days", wide=True)
            with Image.open(wide_frames[0]["path"]) as image:
                self.assertEqual(image.size, (1920, 1080))
            with Image.open(wide_frames[-1]["path"]) as image:
                self.assertEqual(image.size, (1920, 1080))

        completion = Lesson(
            topic="leaving",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="quiz",
            aspect_ratio="9:16",
            grammar_focus="Finish the line",
            setting="quiz=completion",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[
                VocabItem("colazione", "breakfast"),
                VocabItem("pranzo", "lunch"),
                VocabItem("cena", "dinner"),
            ],
            lines=[
                Line(
                    1,
                    "teacher",
                    "Non vedo l'ora ___ partire.",
                    "Choose the missing word.",
                    "A || This verb takes di before an infinitive. || Non vedo l'ora di partire.",
                    3.2,
                    "target",
                    "A. di || B. a || C. da || D. per",
                )
            ],
            recap=["Breakfast has its own verb.", "Listen before you read."],
        )
        card_frames = []
        with TemporaryDirectory() as folder:
            card_frames = quiz_frames(completion, Path(folder))
        spoken = [frame for frame in card_frames if frame["voice"]]
        self.assertEqual(spoken[0]["language"], "en")
        self.assertEqual(spoken[0]["voice"], "Choose the missing word.")
        self.assertNotIn("partire", spoken[0]["voice"])
        self.assertEqual(spoken[0]["mark"], "slot")
        self.assertTrue(spoken[0]["guest"])
        self.assertEqual(spoken[1]["language"], "it")
        self.assertEqual(spoken[1]["voice"], "Non vedo l'ora di partire.")

    def test_any_quiz_kind_still_plays_when_a_wording_check_fails(self) -> None:
        from language_tutor.dialogue.quiz_cards import quiz_can_play, quiz_gaps, repair_quiz

        def card(kind: str, target: str, learner: str, point: str, example: str) -> Lesson:
            return Lesson(
                topic="ordering coffee",
                learner_language="en",
                target_language="it",
                level="A1",
                style="whiteboard",
                mode="quiz",
                aspect_ratio="9:16",
                grammar_focus="",
                setting=f"quiz={kind}",
                gloss_language="en",
                provider="test",
                characters=[Character("teacher", "Teacher", "teacher", "A calm tutor.", "teacher_warm")],
                vocabulary=[],
                lines=[Line(1, "teacher", target, learner, point, 3.2, "target", example)],
                recap=[],
            )

        samples = {
            "listening": (
                "Vorrei il conto, per favore.",
                "What does the speaker want?",
                "B || The speaker asks for the bill. || Vorrei il conto, per favore.",
                "A. The menu || B. The bill || C. The water || D. The wine",
            ),
            "vocabulary": (
                "caffè",
                "What does caffè mean?",
                "A || coffee || caffè",
                "A. coffee || B. tea || C. water || D. juice",
            ),
            "completion": (
                "Non vedo l'ora ___ partire.",
                "Choose the missing word.",
                "A || This verb takes di before an infinitive. || Non vedo l'ora di partire.",
                "A. di || B. a || C. da || D. per",
            ),
            "grammar": (
                "Io ___ italiano.",
                "Which form fits?",
                "A || Io parlo italiano. || Io parlo italiano.",
                "A. parlo || B. parla || C. parli || D. parlano",
            ),
            "natural": (
                "Vorrei un caffè.",
                "Which line is natural?",
                "A || I would like a coffee. || Vorrei un caffè.",
                "A. Vorrei un caffè. || B. Caffè io vorrei subito. || C. Io caffè. || D. Un vorrei caffè.",
            ),
            "situation": (
                "At the bar || Vorrei un caffè.",
                "At the bar || What do you say?",
                "A || I would like a coffee. || Vorrei un caffè.",
                "A. Vorrei un caffè. || B. Dov'è la stazione? || C. Quanto costa? || D. Mi scusi.",
            ),
        }
        for kind, fields in samples.items():
            sample = repair_quiz(card(kind, *fields))
            gaps = quiz_gaps(sample)
            if gaps:
                self.assertTrue(quiz_can_play(sample, gaps), kind)
            self.assertFalse(quiz_can_play(sample, ["Lesson needs one grammar focus."]), kind)
            self.assertTrue(sample.grammar_focus.strip(), kind)
            self.assertGreaterEqual(len(sample.recap), 2, kind)
            self.assertGreaterEqual(len(sample.vocabulary), 3, kind)
        missing = card(
            "vocabulary",
            "caffè",
            "What does this mean?",
            "A || coffee || caffè",
            "A. coffee || B. tea || C. water || D. juice",
        )
        in_context = card(
            "vocabulary",
            "meaning_in_context || latte || Vorrei un latte.",
            "What does the sentence mean?",
            "B || a milky coffee || Vorrei un latte.",
            "A. tea || B. a milky coffee || C. water || D. juice",
        )
        from dataclasses import replace as replace_line

        fixed = repair_quiz(
            Lesson(
                **{
                    **missing.__dict__,
                    "lines": missing.lines + [replace_line(in_context.lines[0], index=2)],
                }
            )
        )
        self.assertEqual(quiz_gaps(fixed), [])

    def test_every_mode_keeps_a_lesson_that_can_be_shown(self) -> None:
        from language_tutor.dialogue.keep import lesson_can_show, repair_for_show

        def bare(mode: str, focus: str, target: str, learner: str) -> Lesson:
            return Lesson(
                topic="ordering coffee",
                learner_language="en",
                target_language="it",
                level="A1",
                style="whiteboard",
                mode=mode,
                aspect_ratio="9:16",
                grammar_focus=focus,
                setting="",
                gloss_language="en",
                provider="test",
                characters=[],
                vocabulary=[],
                lines=[Line(1, "teacher", target, learner, "", 3.2, "target")],
                recap=[],
            )

        for mode, focus, target, learner in (
            ("dialogue", "", "Vorrei un caffè.", "I would like a coffee."),
            ("words", "", "caffè", "coffee"),
            ("compare", "past", "oggi || ieri", "today || yesterday"),
            ("mistakes", "", "Io ho fame. || Ho fame.", "I have hunger. || I am hungry."),
            ("conjugation", "", "io parlo", "I speak"),
            ("past", "", "ho mangiato", "I ate"),
            ("lives", "fare", "Fare colazione", "To have breakfast"),
            ("quiz", "", "caffè", "What does this mean?"),
        ):
            repaired = repair_for_show(bare(mode, focus, target, learner))
            self.assertTrue(lesson_can_show(repaired), mode)
            self.assertTrue(repaired.grammar_focus.strip(), mode)
            self.assertGreaterEqual(len(repaired.recap), 2, mode)
            self.assertGreaterEqual(len(repaired.vocabulary), 3, mode)
            self.assertTrue(repaired.setting.strip(), mode)
            if mode == "compare":
                self.assertIn("||", repaired.grammar_focus)
            if mode in {"dialogue", "qa"}:
                roles = {character.role for character in repaired.characters}
                self.assertIn("learner", roles)
                self.assertIn("local", roles)
            else:
                self.assertIn("teacher", {character.role for character in repaired.characters})

    def test_vocabulary_quiz_follows_the_topic_and_the_card(self) -> None:
        from language_tutor.dialogue.quiz_cards import quiz_gaps, read_card, vocabulary_plan

        self.assertEqual(vocabulary_plan("Food", "A1").kind, "theme")
        self.assertEqual(vocabulary_plan("Italian A1 words", "B2").kind, "mixed")
        self.assertEqual(vocabulary_plan("Italian A1 words", "B2").level, "A1")
        self.assertEqual(vocabulary_plan("Difficult Italian words", "A2").kind, "challenging")
        self.assertEqual(vocabulary_plan("", "A1").kind, "random")
        exact = vocabulary_plan("Magari, comunque, infatti", "A2")
        self.assertEqual(exact.kind, "exact")
        self.assertEqual(exact.words, ("Magari", "comunque", "infatti"))

        theme = build_prompt(_request(topic="Food", mode="quiz", quiz="vocabulary", level="A2"))
        self.assertIn("one theme: Food", theme.user)
        self.assertIn("Respect the level A2", theme.user)
        self.assertIn("four choices are short meanings", theme.user)
        self.assertIn("hard end of this level", theme.user)
        self.assertIn("other items in that theme", theme.user)
        self.assertIn("natural", theme.user)
        self.assertIn("word_meaning", theme.user)
        self.assertIn("meaning_in_context", theme.user)
        self.assertIn("quiz=vocabulary;style=mix", theme.user)
        self.assertNotIn("affollato", theme.user)

        locked = build_prompt(_request(topic="Food", mode="quiz", quiz="vocabulary", quiz_style="word_meaning"))
        self.assertIn("Every line is word_meaning", locked.user)
        self.assertNotIn("then alternate", locked.user)

        named = build_prompt(_request(topic="Magari, comunque, infatti", mode="quiz", quiz="vocabulary", length=6))
        self.assertIn("Do not add a word", named.user)
        self.assertIn("Number of lines: 3", named.user)
        self.assertIn("infatti", named.user)

        seen = _request(topic="Travel", mode="quiz", quiz="vocabulary", seen_words="biglietto, stazione")
        self.assertIn("Do not use them again: biglietto, stazione", build_prompt(seen).user)

        line = Line(
            1,
            "teacher",
            "word_meaning || affollato",
            "What does affollato mean?",
            "A || Affollato describes a place with many people. || affollato ## Il treno è affollato. = The train is crowded.",
            3.2,
            "target",
            "A. Crowded || B. Quiet || C. Empty || D. Expensive",
        )
        card = read_card(line, "vocabulary", "en", "it")
        self.assertEqual(card.question_type, "word_meaning")
        self.assertEqual(card.ask_voice, "affollato")
        self.assertEqual(card.answer_voice, "Il treno è affollato.")
        self.assertEqual(card.example_learner, "The train is crowded.")
        self.assertEqual(card.context, "")

        context = Line(
            1,
            "teacher",
            "meaning_in_context || affollato || Il treno è affollato.",
            "What does affollato mean here?",
            "A || Affollato describes a place with many people. || affollato ## Il treno è affollato. = The train is crowded.",
            3.2,
            "target",
            "A. Crowded || B. Quiet || C. Empty || D. Expensive",
        )
        context_card = read_card(context, "vocabulary", "en", "it")
        self.assertEqual(context_card.ask_voice, "Il treno è affollato.")
        self.assertEqual(context_card.context, "Il treno è affollato.")
        self.assertEqual(context_card.example_learner, "The train is crowded.")

        from language_tutor.render.quiz_board import quiz_frames
        spoken_lesson = Lesson(
            topic="Food",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="quiz",
            aspect_ratio="9:16",
            grammar_focus="Word meanings",
            setting="quiz=vocabulary;style=word_meaning",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[VocabItem("affollato", "crowded"), VocabItem("treno", "train"), VocabItem("gente", "people")],
            lines=[line],
            recap=["One meaning.", "One context."],
        )
        with TemporaryDirectory() as folder:
            frames = quiz_frames(spoken_lesson, Path(folder), "Learn Italian A1 in 20 days")
            spoken = [(frame["voice"], frame["language"]) for frame in frames if frame["voice"]]
        self.assertEqual(spoken, [("affollato", "it"), ("Crowded", "en")])
        timers = [frame for frame in frames if frame.get("timer")]
        ask = next(frame for frame in frames if frame["voice"] == "affollato")
        answer = next(frame for frame in frames if frame["voice"] == "Crowded")
        self.assertEqual([frame["duration_sec"] for frame in timers], [0.25] * 8)
        self.assertEqual(timers[0]["beat"], timers[-1]["beat"])
        self.assertLess(ask["beat"], timers[0]["beat"])
        self.assertLess(timers[0]["beat"], answer["beat"])
        self.assertEqual(ask["hold_after"], 0.0)
        self.assertFalse(timers[0]["revealed"])
        self.assertFalse(timers[0]["gesture"])

        lesson = Lesson(
            topic="Magari, comunque",
            learner_language="en",
            target_language="it",
            level="A2",
            style="whiteboard",
            mode="quiz",
            aspect_ratio="9:16",
            grammar_focus="Two words",
            setting="quiz=vocabulary;style=mix",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[VocabItem("magari", "I hope"), VocabItem("comunque", "anyway"), VocabItem("ora", "now")],
            lines=[
                Line(
                    1,
                    "teacher",
                    "word_meaning || magari",
                    "What does magari mean?",
                    "A || Magari says you hope for it. || magari ## Magari vieni. = I hope you come.",
                    3.2,
                    "target",
                    "A. I hope || B. Never || C. Already || D. Slowly",
                ),
                Line(
                    2,
                    "teacher",
                    "meaning_in_context || comunque || Vengo comunque.",
                    "What does comunque mean here?",
                    "B || Comunque keeps the plan and adds a contrast. || comunque ## Vengo comunque. = I am coming anyway.",
                    3.2,
                    "target",
                    "A. Maybe || B. Anyway || C. Already || D. Never",
                ),
            ],
            recap=["One meaning.", "One context."],
        )
        self.assertEqual(quiz_gaps(lesson), [])
        lesson.lines[1] = Line(
            2,
            "teacher",
            "word_meaning || extra",
            "What does extra mean?",
            "A || Extra is more than you need. || extra",
            3.2,
            "target",
            "A. More || B. Less || C. Late || D. Early",
        )
        self.assertTrue(any("not one of the topic words" in item for item in quiz_gaps(lesson)))

    def test_sentence_completion_follows_the_skill_and_the_blank(self) -> None:
        from language_tutor.dialogue.quiz_cards import completion_plan, quiz_gaps, read_card

        self.assertEqual(completion_plan("Food", "A1").kind, "theme")
        self.assertEqual(completion_plan("Prepositions", "A1").pattern, "prepositions")
        self.assertEqual(completion_plan("Italian A2", "A1").kind, "balanced")
        self.assertEqual(completion_plan("Italian A2", "A1").level, "A2")
        self.assertEqual(completion_plan("", "A1").kind, "auto")
        self.assertEqual(completion_plan("common mistakes", "A2").kind, "mistakes")
        self.assertEqual(completion_plan("Passato prossimo", "A2").skill, "passato prossimo")
        self.assertEqual(completion_plan("Daily Italian", "A1").kind, "daily")
        listed = completion_plan("Non ce la faccio, magari", "A2")
        self.assertEqual(listed.kind, "exact")
        self.assertEqual(listed.items, ("Non ce la faccio", "magari"))

        food = build_prompt(_request(topic="Food", mode="quiz", quiz="completion"))
        for name in ("vocabulary_in_context", "conjugation", "prepositions", "expressions", "logic"):
            self.assertIn(name, food.user)
        self.assertIn("only one", food.user)
        self.assertIn("one theme: Food", food.user)
        self.assertIn("written as ___", food.user)
        self.assertIn("pattern || one sentence with ___", food.user)
        self.assertIn("## the finished sentence = its natural English translation", food.user)
        self.assertIn("Aim close to 6 lines", food.user)
        self.assertNotIn("Non vedo", food.user)

        prep = build_prompt(_request(topic="Prepositions", mode="quiz", quiz="completion"))
        self.assertIn("Every line is prepositions", prep.user)
        level = build_prompt(_request(topic="Italian A2", mode="quiz", quiz="completion", level="A1"))
        self.assertIn("Respect the level A2", level.user)
        self.assertIn("No topic", build_prompt(_request(topic="", mode="quiz", quiz="completion")).user)
        exact = build_prompt(_request(topic="Non ce la faccio, magari", mode="quiz", quiz="completion", length=6))
        self.assertIn("Do not add a question", exact.user)
        self.assertIn("Number of lines: 2", exact.user)
        self.assertIn("passato prossimo", build_prompt(_request(topic="Passato prossimo", mode="quiz", quiz="completion")).user)

        bare = Line(
            1,
            "teacher",
            "Non vedo l'ora ___ partire.",
            "Choose the missing word.",
            "A || This verb takes di before an infinitive. || Non vedo l'ora di partire.",
            3.2,
            "target",
            "A. di || B. a || C. da || D. per",
        )
        bare_card = read_card(bare, "completion", "en", "it")
        self.assertEqual(bare_card.piece, "Non vedo l'ora ___ partire.")
        self.assertEqual(bare_card.question_type, "")
        self.assertEqual(bare_card.answer_voice, "Non vedo l'ora di partire.")
        self.assertEqual(bare_card.ask_voice, "Choose the missing word.")
        self.assertEqual(bare_card.ask_language, "en")

        good = Line(
            1,
            "teacher",
            "prepositions || Domani vado ___ supermercato vicino.",
            "Choose the missing word.",
            "A || This place takes al. || Domani vado al supermercato vicino. ## Domani vado al supermercato vicino. = Tomorrow I am going to the nearby supermarket.",
            3.2,
            "target",
            "A. al || B. nel || C. dal || D. sul",
        )
        card = read_card(good, "completion", "en", "it")
        self.assertEqual(card.question_type, "prepositions")
        self.assertEqual(card.example_learner, "Tomorrow I am going to the nearby supermarket.")
        self.assertEqual(card.ask_voice, "Choose the missing word.")
        self.assertEqual(card.ask_language, "en")
        asked = read_card(
            Line(
                1,
                "teacher",
                "conjugation || Noi ___ il pane.",
                "Change the verb to the noi form. || Which form is correct?",
                "A || The noi form ends in -iamo. || Noi mangiamo il pane. ## Noi mangiamo il pane. = We eat bread.",
                3.2,
                "target",
                "A. mangiamo || B. mangio || C. mangia || D. mangiate",
            ),
            "completion",
            "en",
            "it",
        )
        self.assertEqual(asked.ask_voice, "Which form is correct?")
        self.assertNotIn("noi form", asked.ask_voice)
        self.assertEqual(asked.context, "Change the verb to the noi form.")
        self.assertEqual(card.answer_voice, "Domani vado al supermercato vicino.")

        lesson = Lesson(
            topic="Food",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="quiz",
            aspect_ratio="9:16",
            grammar_focus="Finish the line",
            setting="quiz=completion",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[VocabItem("vado", "I go"), VocabItem("supermercato", "supermarket"), VocabItem("domani", "tomorrow")],
            lines=[good],
            recap=["One blank.", "One answer."],
        )
        self.assertEqual(quiz_gaps(lesson), [])
        lesson.lines = [
            Line(
                1,
                "teacher",
                "prepositions || Domani vado ___ supermercato vicino.",
                "Choose the missing word.",
                "A || This place takes al. || Domani vado al supermercato vicino. || Tomorrow I am going to the nearby supermarket.",
                3.2,
                "target",
                "A. al || B. nel || C. dal || D. sul",
            )
        ]
        self.assertEqual(quiz_gaps(lesson), [])
        lesson.lines = [
            Line(
                1,
                "teacher",
                "prepositions || Domani vado al supermercato vicino.",
                "Choose the missing word.",
                "A || This place takes al. || Domani vado al supermercato vicino.",
                3.2,
                "target",
                "A. al || B. nel || C. dal || D. sul",
            )
        ]
        gaps = quiz_gaps(lesson)
        self.assertTrue(any("blank" in item for item in gaps))
        self.assertTrue(any("translation" in item for item in gaps))
        lesson.topic = "Food"
        lesson.lines = [
            Line(
                1,
                "teacher",
                "prepositions || Domani vado ___ supermercato vicino.",
                "Which form is correct?",
                "A || This place takes al. || Domani vado al supermercato vicino. ## Domani vado al supermercato vicino. = Tomorrow I am going to the nearby supermarket.",
                3.2,
                "target",
                "A. al || B. al. || C. dal || D. sul",
            )
        ]
        self.assertTrue(any("repeats a choice" in item for item in quiz_gaps(lesson)))

        lesson.topic = "Non ce la faccio, magari"
        lesson.lines = [good]
        self.assertTrue(any("magari" in item for item in quiz_gaps(lesson)))

        from language_tutor.render.quiz_board import quiz_frames
        with TemporaryDirectory() as folder:
            frames = quiz_frames(lesson, Path(folder), "Learn Italian A1 in 20 days")
        timers = [frame for frame in frames if frame.get("timer")]
        ask = next(frame for frame in frames if frame["voice"])
        self.assertEqual([frame["duration_sec"] for frame in timers], [0.25] * 8)
        self.assertEqual(timers[0]["beat"], timers[-1]["beat"])
        self.assertLess(ask["beat"], timers[0]["beat"])
        self.assertEqual(ask["hold_after"], 0.0)
        self.assertFalse(timers[0]["revealed"])
        self.assertFalse(timers[0]["gesture"])
        self.assertTrue(any(frame.get("guest") for frame in frames))

    def test_natural_quiz_asks_what_people_say(self) -> None:
        from language_tutor.dialogue.quiz_cards import natural_plan, quiz_gaps, read_card

        self.assertEqual(natural_plan("greetings", "A1").kind, "theme")
        self.assertEqual(natural_plan("daily Italian", "A1").kind, "daily")
        self.assertEqual(natural_plan("common mistakes", "A2").kind, "mistakes")
        self.assertEqual(natural_plan("formal vs informal", "A2").kind, "register")
        self.assertEqual(natural_plan("Italian A1", "B1").kind, "balanced")
        self.assertEqual(natural_plan("Italian A1", "B1").level, "A1")
        self.assertEqual(natural_plan("English expressions", "A2").pattern, "english_to_natural")
        self.assertEqual(natural_plan("", "A2").kind, "auto")
        self.assertEqual(natural_plan("How are you?", "A1").kind, "exact")

        prompt = build_prompt(_request(topic="greetings", mode="quiz", quiz="natural"))
        for name in ("choose_natural_sentence", "identify_unnatural", "natural_reply", "english_to_natural", "improve_sentence"):
            self.assertIn(name, prompt.user)
        self.assertIn("word-for-word", prompt.user)
        self.assertIn("only one", prompt.user)
        self.assertIn("one theme: greetings", prompt.user)
        self.assertNotIn("Quanti anni", prompt.user)
        self.assertNotIn("Buongiorno", prompt.user)
        self.assertIn("Every line is english_to_natural", build_prompt(_request(topic="English expressions", mode="quiz", quiz="natural")).user)
        self.assertIn("No topic", build_prompt(_request(topic="", mode="quiz", quiz="natural")).user)

        line = Line(
            1,
            "teacher",
            "choose_natural_sentence || Buongiorno!",
            "You meet a friend in the morning. || Which greeting sounds natural?",
            "A || People say this through the morning. || Buongiorno! ## Buongiorno! = Good morning! ## Common greeting used through the morning. ## Buongiorno, come stai? = Good morning, how are you?",
            3.2,
            "target",
            "A. Buongiorno! || B. Buona mattina! || C. Buona giornata! || D. Giorno buono!",
        )
        card = read_card(line, "natural", "en", "it")
        self.assertEqual(card.question_type, "choose_natural_sentence")
        self.assertEqual(card.context, "You meet a friend in the morning.")
        self.assertEqual(card.ask_language, "en")
        self.assertEqual(card.ask_voice, "Which greeting sounds natural?")
        self.assertNotIn("You meet a friend", card.ask_voice)
        self.assertEqual(card.answer_voice, "Buongiorno!")
        self.assertEqual(card.example_learner, "Good morning!")
        self.assertEqual(card.usage_note, "Common greeting used through the morning.")
        repeated = Line(
            1,
            "teacher",
            "choose_natural_sentence || Vorrei provare questa giacca.",
            "You want to try on a jacket. || Which line is natural?",
            "A || 'Vorrei' is polite for requests || Vorrei provare questa giacca. "
            "## Anche Vorrei provare questa giacca. = Again, 'Vorrei' is polite for requests. "
            "## Vorrei pagare, per favore. = I would like to pay, please. "
            "## I would like to try on this jacket. "
            "## Use 'Vorrei' instead of 'Voglio' in shops.",
            3.2,
            "target",
            "A. Vorrei provare questa giacca. || B. Io voglio provare questa giacca. || C. Mi piace provare questa giacca. || D. Desidero provare questa giacca.",
        )
        self.assertEqual(read_card(repeated, "natural", "en", "it").example_learner, "I would like to try on this jacket.")
        self.assertEqual(card.extra_learner, "Good morning, how are you?")

        lesson = Lesson(
            topic="greetings",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="quiz",
            aspect_ratio="9:16",
            grammar_focus="Natural greetings",
            setting="quiz=natural",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[VocabItem("buongiorno", "good morning"), VocabItem("mattina", "morning"), VocabItem("amico", "friend")],
            lines=[line],
            recap=["One natural line.", "One awkward line."],
        )
        self.assertEqual(quiz_gaps(lesson), [])
        lesson.lines = [
            Line(
                1,
                "teacher",
                "choose_natural_sentence || Buongiorno!",
                "Which greeting sounds natural?",
                "A || People say this through the morning. || Buongiorno!",
                3.2,
                "target",
                "A. Ciao! || B. Buona mattina! || C. Buona giornata! || D. Giorno buono!",
            )
        ]
        gaps = quiz_gaps(lesson)
        self.assertTrue(any("natural sentence" in item for item in gaps))
        self.assertTrue(any("usage note" in item for item in gaps))

        from language_tutor.render.quiz_board import quiz_frames
        lesson.lines = [line]
        with TemporaryDirectory() as folder:
            frames = quiz_frames(lesson, Path(folder), "Learn Italian A1 in 20 days")
            wide = quiz_frames(lesson, Path(folder) / "wide", "Learn Italian A1 in 20 days", wide=True)
        spoken = [frame for frame in frames if frame["voice"]]
        timers = [frame for frame in frames if frame.get("timer")]
        self.assertEqual(spoken[0]["language"], "en")
        self.assertEqual(spoken[0]["voice"], "Which greeting sounds natural?")
        self.assertNotIn("You meet a friend", spoken[0]["voice"])
        self.assertNotIn("Buongiorno", spoken[0]["voice"])
        wide_spoken = [frame for frame in wide if frame["voice"]]
        self.assertEqual(wide_spoken[0]["voice"], spoken[0]["voice"])
        self.assertEqual(wide_spoken[1]["voice"], "Buongiorno!")
        self.assertEqual(spoken[1]["language"], "it")
        self.assertEqual(spoken[1]["voice"], "Buongiorno!")
        self.assertEqual([frame["duration_sec"] for frame in timers], [0.25] * 8)
        self.assertEqual(spoken[0]["hold_after"], 0.0)
        self.assertTrue(spoken[0]["guest"])
        self.assertFalse(timers[0]["gesture"])

    def test_grammar_quiz_tests_one_rule(self) -> None:
        from language_tutor.dialogue.quiz_cards import grammar_plan, quiz_gaps, read_card
        from language_tutor.render.quiz_board import quiz_frames

        self.assertEqual(grammar_plan("present tense", "A2").kind, "focus")
        self.assertIn("present", grammar_plan("present tense", "A2").focus)
        self.assertEqual(grammar_plan("articles", "A1").kind, "focus")
        self.assertEqual(grammar_plan("Italian A1", "B1").kind, "balanced")
        self.assertEqual(grammar_plan("Italian A1", "B1").level, "A1")
        self.assertEqual(grammar_plan("", "A1").kind, "auto")
        self.assertEqual(grammar_plan("essere vs avere", "A2").kind, "focus")
        self.assertEqual(grammar_plan("essere vs avere", "A2").items, ())
        self.assertEqual(grammar_plan("Use essere with andare.", "A2").kind, "exact")
        self.assertEqual(grammar_plan("common mistakes", "A2").kind, "mistakes")
        self.assertEqual(grammar_plan("choose the correct form", "A1").pattern, "choose_correct_form")

        prompt = build_prompt(_request(topic="articles", mode="quiz", quiz="grammar"))
        for name in ("choose_correct_form", "apply_rule", "transform_sentence", "grammar_in_context"):
            self.assertIn(name, prompt.user)
        self.assertNotIn("identify_error", prompt.user)
        self.assertNotIn("one more", prompt.user)
        self.assertIn("Do not import a rule from another language", prompt.user)
        self.assertIn("only one", prompt.user)
        self.assertIn("articles", prompt.user)
        self.assertNotIn("si sveglia", prompt.user)
        self.assertNotIn("problema", prompt.user)
        self.assertNotIn("andata", prompt.user)
        self.assertIn("No topic", build_prompt(_request(topic="", mode="quiz", quiz="grammar")).user)
        self.assertIn("Every line is choose_correct_form", build_prompt(_request(topic="choose the correct form", mode="quiz", quiz="grammar")).user)

        line = Line(
            1,
            "teacher",
            "choose_correct_form || Ogni mattina Marco ___ alle sette.",
            "A reflexive verb agrees with its subject. || Choose the form that fits Marco.",
            "B || Marco takes the singular reflexive form. || Ogni mattina Marco si sveglia alle sette. ## Ogni mattina Marco si sveglia alle sette. = Every morning Marco wakes up at seven. ## Luca si sveglia presto. = Luca wakes up early.",
            3.2,
            "target",
            "A. svegliarsi || B. si sveglia || C. si svegliano || D. sveglio",
        )
        card = read_card(line, "grammar", "en", "it")
        self.assertEqual(card.question_type, "choose_correct_form")
        self.assertEqual(card.ask_language, "en")
        self.assertEqual(card.ask_voice, "Choose the form that fits Marco.")
        self.assertNotIn("reflexive", card.ask_voice)
        self.assertNotIn("si sveglia", card.ask_voice)
        self.assertEqual(card.answer_voice, "Ogni mattina Marco si sveglia alle sette.")
        self.assertEqual(card.example_learner, "Every morning Marco wakes up at seven.")
        self.assertEqual(card.extra_learner, "")

        ruled = Line(
            1,
            "teacher",
            "apply_rule || Il problema è difficile.",
            "This noun is masculine. || Which sentence follows the article rule?",
            "B || This noun takes the masculine article. || Il problema è difficile. ## Il problema è difficile. = The problem is difficult. ## Il programma è utile. = The program is useful.",
            3.2,
            "target",
            "A. La problema è difficile. || B. Il problema è difficile. || C. Lo problema è difficile. || D. Una problema è difficile.",
        )
        ruled_card = read_card(ruled, "grammar", "en", "it")
        self.assertEqual(ruled_card.ask_language, "en")
        self.assertEqual(ruled_card.ask_voice, "Which sentence follows the article rule?")
        self.assertNotIn("masculine", ruled_card.ask_voice)
        self.assertNotIn("Il problema", ruled_card.ask_voice)
        self.assertEqual(ruled_card.answer_voice, "Il problema è difficile.")
        described = Line(
            1,
            "teacher",
            "choose_correct_form || Questa ___ nera è molto elegante.",
            "Use feminine singular adjective agreement for giacca || Which form is correct?",
            "A || Use feminine singular noun giacca with the matching feminine article and adjective || Questa giacca nera è molto elegante. = This black jacket is very elegant.",
            3.2,
            "learner",
            "A. giacca || B. giacche || C. giacconi || D. giacchettina",
        )
        heard = read_card(described, "grammar", "en", "it")
        self.assertEqual(heard.answer_voice, "Questa giacca nera è molto elegante.")
        self.assertNotIn("This black jacket", heard.answer_voice)
        self.assertNotIn("feminine", heard.answer_voice)

        lesson = Lesson(
            topic="present tense",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="quiz",
            aspect_ratio="9:16",
            grammar_focus="Present forms",
            setting="quiz=grammar",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[VocabItem("sveglia", "wakes"), VocabItem("mattina", "morning"), VocabItem("presto", "early")],
            lines=[line],
            recap=["One rule.", "One form."],
        )
        self.assertEqual(quiz_gaps(lesson), [])
        lesson.lines = [ruled]
        self.assertEqual(quiz_gaps(lesson), [])
        lesson.lines = [
            Line(
                1,
                "teacher",
                "choose_correct_form || Ogni mattina Marco si sveglia alle sette.",
                "A reflexive verb agrees with its subject. || Choose the form that fits Marco.",
                "B || Marco takes the singular reflexive form. || Ogni mattina Marco si sveglia alle sette.",
                3.2,
                "target",
                "A. svegliarsi || B. si sveglia || C. si svegliano || D. sveglio",
            )
        ]
        gaps = quiz_gaps(lesson)
        self.assertTrue(any("exactly one blank" in item for item in gaps))
        self.assertTrue(any("translation" in item for item in gaps))
        lesson.topic = "Use essere with andare."
        lesson.lines = [line]
        gaps = quiz_gaps(lesson)
        self.assertTrue(any("Missing the topic item" in item for item in gaps))

        lesson.topic = "present tense"
        lesson.lines = [line]
        with TemporaryDirectory() as folder:
            frames = quiz_frames(lesson, Path(folder), "Learn Italian A1 in 20 days")
        spoken = [frame for frame in frames if frame["voice"]]
        timers = [frame for frame in frames if frame.get("timer")]
        self.assertEqual(spoken[0]["language"], "en")
        self.assertEqual(spoken[0]["voice"], "Choose the form that fits Marco.")
        self.assertNotIn("reflexive", spoken[0]["voice"])
        self.assertNotIn("si sveglia", spoken[0]["voice"])
        self.assertNotIn("Every morning", spoken[0]["voice"])
        self.assertEqual(spoken[1]["language"], "it")
        self.assertEqual(spoken[1]["voice"], "Ogni mattina Marco si sveglia alle sette.")
        self.assertNotIn("Every morning", spoken[1]["voice"])
        self.assertEqual([frame["duration_sec"] for frame in timers], [0.25] * 8)
        self.assertEqual(spoken[0]["hold_after"], 0.0)
        self.assertTrue(spoken[0]["guest"])
        self.assertFalse(timers[0]["gesture"])
        self.assertFalse(timers[0]["revealed"])

    def test_situation_quiz_asks_what_to_say_or_what_was_heard(self) -> None:
        from language_tutor.dialogue.quiz_cards import quiz_gaps, read_card, situation_plan
        from language_tutor.render.quiz_board import quiz_frames

        self.assertEqual(situation_plan("", "A1").kind, "auto")
        self.assertEqual(situation_plan("", "A1").submode, "auto")
        self.assertEqual(situation_plan("At restaurant", "A1").kind, "focus")
        self.assertIn("restaurant", situation_plan("At restaurant", "A1").focus.casefold())
        self.assertEqual(situation_plan("Ordering coffee", "A1").submode, "speaking")
        self.assertEqual(situation_plan("Formal Italian", "A2").pattern, "register")
        self.assertEqual(situation_plan("Listening A1", "B1").submode, "speaking")
        self.assertNotEqual(situation_plan("Listening A1", "B1").kind, "listening")
        self.assertEqual(situation_plan("common mistakes", "A2").kind, "mistakes")
        self.assertEqual(situation_plan("Train conversation", "A1").submode, "speaking")

        prompt = build_prompt(_request(topic="restaurant", mode="quiz", quiz="situation"))
        for name in ("what_to_say", "appropriate_response", "complete_conversation", "register", "communication_problem"):
            self.assertIn(name, prompt.user)
        self.assertNotIn("main_idea", prompt.user)
        self.assertNotIn("specific_information", prompt.user)
        self.assertIn("polite and natural", prompt.user)
        self.assertIn("at most 12 words", prompt.user)
        self.assertIn("different correct answer", prompt.user)
        self.assertIn("restaurant", prompt.user)
        self.assertNotIn("Vorrei", prompt.user)
        self.assertNotIn("cappuccino", prompt.user)
        self.assertNotIn("pane", prompt.user)
        self.assertIn("No topic", build_prompt(_request(topic="", mode="quiz", quiz="situation")).user)
        self.assertNotIn("Every line is listening", build_prompt(_request(topic="Listening A1", mode="quiz", quiz="situation")).user)

        line = Line(
            1,
            "teacher",
            "what_to_say || Vorrei un caffe, per favore.",
            "You are in a cafe and want a coffee. || What should you say?",
            "B || This is the polite way to order. || Vorrei un caffe, per favore. ## Vorrei un caffe, per favore. = I would like a coffee, please. ## People use this when ordering. ## Vorrei un te, per favore. = I would like a tea, please.",
            3.2,
            "target",
            "A. Voglio un caffe. || B. Vorrei un caffe, per favore. || C. Sono un caffe. || D. Ho un caffe.",
        )
        card = read_card(line, "situation", "en", "it")
        self.assertEqual(card.question_type, "what_to_say")
        self.assertEqual(card.ask_language, "en")
        self.assertEqual(card.ask_voice, "You are in a cafe and want a coffee.")
        self.assertNotIn("What should you say?", card.ask_voice)
        self.assertEqual(card.question, "What should you say?")
        self.assertNotIn("Vorrei", card.ask_voice)
        self.assertEqual(card.answer_voice, "Vorrei un caffe, per favore.")
        self.assertEqual(card.example_learner, "I would like a coffee, please.")
        self.assertIn("ordering", card.usage_note)
        self.assertEqual(card.extra_learner, "I would like a tea, please.")

        lesson = Lesson(
            topic="restaurant",
            learner_language="en",
            target_language="it",
            level="A1",
            style="whiteboard",
            mode="quiz",
            aspect_ratio="9:16",
            grammar_focus="At a cafe",
            setting="quiz=situation",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A calm tutor.", "teacher_warm")],
            vocabulary=[VocabItem("caffe", "coffee"), VocabItem("ordine", "order"), VocabItem("prego", "please")],
            lines=[line],
            recap=["Order politely.", "Listen for the detail."],
        )
        self.assertEqual(quiz_gaps(lesson), [])
        short = Line(
            1,
            "teacher",
            "what_to_say || Vorrei un caffe, per favore.",
            "You are in a cafe and want a coffee. || What should you say?",
            "B || This is the polite way to order. || Vorrei un caffe, per favore. ## I would like a coffee, please.",
            3.2,
            "target",
            "A. Voglio. || B. Vorrei un caffe, per favore. || C. Sono. || D. Ho.",
        )
        lesson.lines = [short]
        self.assertEqual(quiz_gaps(lesson), [])
        self.assertEqual(read_card(short, "situation", "en", "it").example_learner, "I would like a coffee, please.")
        same = Line(
            2,
            "teacher",
            "appropriate_response || Vorrei un caffe, per favore.",
            "The waiter asks what you want. || What should you say?",
            "A || This orders politely. || Vorrei un caffe, per favore. ## Vorrei un caffe, per favore. = I would like a coffee, please.",
            3.2,
            "target",
            "A. Vorrei un caffe, per favore. || B. Dammi un caffe. || C. Voglio un caffe. || D. Prendi un caffe.",
        )
        lesson.lines = [line, same]
        self.assertTrue(any("repeats an earlier answer" in item for item in quiz_gaps(lesson)))
        greeting = Line(
            2,
            "teacher",
            "register || Buongiorno, vorrei un caffe, per favore.",
            "You greet the waiter. || Which line fits?",
            "A || This is polite. || Buongiorno, vorrei un caffe, per favore. ## Buongiorno, vorrei un caffe, per favore. = Good morning, I would like a coffee, please.",
            3.2,
            "target",
            "A. Buongiorno, vorrei un caffe, per favore. || B. Dammi un caffe. || C. Voglio un caffe. || D. Ciao, caffe.",
        )
        lesson.lines = [line, greeting]
        self.assertTrue(any("repeats an earlier answer" in item for item in quiz_gaps(lesson)))
        wordy = Line(
            1,
            "teacher",
            "what_to_say || Vorrei un caffe, per favore.",
            "You are at a cafe counter. You want to order a coffee. || What should you say?",
            line.learning_point,
            3.2,
            "target",
            line.example,
        )
        lesson.lines = [wordy]
        self.assertTrue(any("short scene" in item for item in quiz_gaps(lesson)))
        heard = Line(
            1,
            "teacher",
            "specific_information || Marco: Ciao Anna. Dove vai? Anna: Vado al mercato. Devo comprare del pane.",
            "Two friends meet outside. || What does Anna need to buy?",
            "B || Anna says she needs bread. || Devo comprare del pane. ## Devo comprare del pane. = She needs to buy bread.",
            3.2,
            "target",
            "A. Milk || B. Bread || C. Coffee || D. Fruit",
        )
        lesson.lines = [heard]
        self.assertTrue(any("speaking pattern" in item for item in quiz_gaps(lesson)))

        lesson.topic = "restaurant"
        lesson.lines = [line]
        with TemporaryDirectory() as folder:
            frames = quiz_frames(lesson, Path(folder), "Learn Italian A1 in 20 days")
        spoken = [frame for frame in frames if frame["voice"]]
        timers = [frame for frame in frames if frame.get("timer")]
        self.assertEqual(spoken[0]["language"], "en")
        self.assertEqual(spoken[0]["voice"], "You are in a cafe and want a coffee.")
        self.assertNotIn("What should you say?", spoken[0]["voice"])
        self.assertNotIn("Vorrei", spoken[0]["voice"])
        self.assertEqual(spoken[1]["language"], "it")
        self.assertEqual(spoken[1]["voice"], "Vorrei un caffe, per favore.")
        self.assertEqual([frame["duration_sec"] for frame in timers], [0.25] * 8)
        self.assertEqual(sum(frame["duration_sec"] for frame in timers), 2.0)
        self.assertTrue(spoken[0]["guest"])


if __name__ == "__main__":
    unittest.main()
