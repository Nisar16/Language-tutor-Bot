import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from language_tutor.dialogue.prompts import build_prompt
from language_tutor.pipeline import _maybe_review_words, _require_words_video
from language_tutor.review.words import classify_topic, review_words, words_video_block
from language_tutor.schema import Character, Lesson, LessonRequest, Line


def _words(
    topic: str,
    pairs: list[tuple[str, str]],
    points: list[str] | None = None,
    examples: list[str] | None | str = "auto",
    focus: str | None = None,
) -> Lesson:
    lines = []
    for index, (target, learner) in enumerate(pairs, start=1):
        point = "" if points is None else points[index - 1]
        if examples == "auto":
            example = f"Sì, {target}."
        elif examples is None:
            example = ""
        else:
            example = examples[index - 1]
        lines.append(Line(index, "teacher", target, learner, point, 2.0, "target", example))
    return Lesson(
        topic=topic,
        learner_language="en",
        target_language="it",
        level="A1",
        style="whiteboard",
        mode="words",
        aspect_ratio="9:16",
        grammar_focus=focus or "Phrases for this moment",
        setting="A tutor shows a word list",
        gloss_language="en",
        provider="test",
        characters=[Character("teacher", "Teacher", "teacher", "A calm tutor", "teacher_warm")],
        lines=lines,
    )


CAFE = [
    ("un caffè", "a coffee"),
    ("un cornetto", "a croissant"),
    ("per favore", "please"),
    ("grazie", "thank you"),
    ("il conto", "the bill"),
    ("va bene", "all right"),
]

CAFE_REASONS = [
    "You say this when you name the drink. If you only point, the waiter may bring the wrong cup.",
    "You add this when you also want food. Without the food word, you leave with only the drink.",
    "You put this after the request. Without it, the order can sound too sharp.",
    "You say this when the cup arrives. If you stay quiet, the waiter may think the order is wrong.",
    "You say this when you want to pay. If you walk away instead, the café may think you left.",
    "You say this when the waiter repeats the order. If you disagree by mistake, the order changes.",
]

RETURN_REASONS = [
    "You say this when the drink is cold. If you drink it instead, you pay for the wrong cup.",
    "You say this when the order is not right. Without it, the waiter may walk away.",
    "You say this when you want a new cup. If you only point, you may get the same wrong drink.",
    "You say this when the waiter fixes the order. If you stay quiet, the mistake stays.",
    "You say this when you ask for the change. Without it, the request can sound too sharp.",
    "You say this when you stop the waiter. If you shout instead, the café hears a complaint.",
]


class WordsReviewTests(unittest.TestCase):
    def test_a_new_cafe_list_is_distinct(self) -> None:
        with TemporaryDirectory() as folder:
            review = review_words(Path(folder), _words("ordering at a café", CAFE, CAFE_REASONS))
        self.assertEqual(review["label"], "Distinct")
        self.assertTrue(review["video_allowed"])
        self.assertEqual(words_video_block(review), "")
        self.assertFalse(review["glossary"])
        self.assertIn("own job", review["recommendation"])
        self.assertIn("not counted as repetition", review["format_note"])
        self.assertIn("not a YouTube decision", review["swap_rule"])

    def test_the_same_phrases_in_a_new_order_are_the_same_list(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            review_words(root, _words("ordering at a café", CAFE, CAFE_REASONS))
            paired = list(reversed(list(zip(CAFE, CAFE_REASONS))))
            review = review_words(
                root,
                _words(
                    "At the Cafe",
                    [(target.upper(), gloss) for (target, gloss), _reason in paired],
                    [reason for (_pair, reason) in paired],
                ),
            )
        self.assertEqual(review["label"], "Same list")
        self.assertFalse(review["video_allowed"])
        self.assertIn("ordering at a café", review["recommendation"])
        self.assertIn("ignoring order and capitals", review["recommendation"])
        self.assertEqual(review["closest"]["shared"], 6)

    def test_new_words_with_the_same_reasons_are_the_same_experience(self) -> None:
        fresh = [
            ("un tè", "a tea"),
            ("un panino", "a sandwich"),
            ("subito", "right away"),
            ("basta", "that's all"),
            ("il conto", "the bill"),
            ("grazie", "thank you"),
        ]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            review_words(root, _words("ordering at a café", CAFE, CAFE_REASONS))
            review = review_words(root, _words("ordering tea at the cafe", fresh, CAFE_REASONS))
        self.assertEqual(review["label"], "Same experience")
        self.assertFalse(review["video_allowed"])
        self.assertIn("ordering at a café", review["recommendation"])
        self.assertIn("same step", review["recommendation"])

    def test_a_new_job_may_reuse_a_phrase(self) -> None:
        returned = [
            ("è freddo", "it is cold"),
            ("non va bene", "it is not right"),
            ("un altro", "another one"),
            ("grazie", "thank you"),
            ("per favore", "please"),
            ("scusi", "excuse me"),
        ]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            review_words(root, _words("ordering at a café", CAFE, CAFE_REASONS))
            review = review_words(root, _words("sending a drink back", returned, RETURN_REASONS))
        self.assertEqual(review["label"], "New job")
        self.assertTrue(review["video_allowed"])
        self.assertIn("grazie", review["recommendation"].casefold())
        self.assertIn("different use", review["recommendation"])

    def test_a_place_without_a_job_is_not_drawn(self) -> None:
        with TemporaryDirectory() as folder:
            review = review_words(Path(folder), _words("at the café", CAFE, CAFE_REASONS))
        self.assertEqual(review["label"], "Needs a job")
        self.assertFalse(review["video_allowed"])
        self.assertIn("does not name a job", review["recommendation"])

    def test_paying_is_a_different_job_from_ordering(self) -> None:
        paying = [
            ("il conto", "the bill"),
            ("quant'è", "how much is it"),
            ("la carta", "the card"),
            ("in contanti", "in cash"),
            ("lo scontrino", "the receipt"),
            ("tengo il resto", "keep the change"),
        ]
        reasons = [
            "You say this when you are ready to pay. If you stand up instead, the café may think you left.",
            "You say this when you ask the total. Without it, you may hand over the wrong money.",
            "You say this when you want to pay by card. If you say cash by mistake, the waiter brings change.",
            "You say this when you pay with notes. If you forget the word, the card reader may stay closed.",
            "You say this when you want the receipt. Without it, you leave with no record of the bill.",
            "You say this when you leave a tip. If you stay quiet, the waiter may return the change.",
        ]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            review_words(root, _words("ordering at a café", CAFE, CAFE_REASONS))
            review = review_words(root, _words("paying the bill at a café", paying, reasons))
        self.assertIn(review["label"], {"Distinct", "New job"})
        self.assertTrue(review["video_allowed"])

    def test_daily_used_words_need_a_moment(self) -> None:
        brief = classify_topic("daily used words")
        self.assertEqual(brief["kind"], "generic")
        with TemporaryDirectory() as folder:
            review = review_words(Path(folder), _words("daily used words", CAFE, CAFE_REASONS))
        self.assertEqual(review["label"], "Needs a moment")
        self.assertIn("does not name a moment", review["recommendation"])
        self.assertIn("name the job", review["recommendation"])

    def test_an_explicit_list_is_not_a_bare_glossary_title(self) -> None:
        brief = classify_topic("grazie, prego, scusa")
        self.assertEqual(brief["kind"], "list")
        self.assertIn("grazie", brief["objective"])

    def test_empty_reasons_are_a_thin_lesson(self) -> None:
        with TemporaryDirectory() as folder:
            review = review_words(Path(folder), _words("asking the way", CAFE))
        self.assertEqual(review["label"], "Thin lesson")
        self.assertTrue(review["glossary"])
        self.assertFalse(review["video_allowed"])
        self.assertIn("mistake", review["recommendation"])

    def test_one_repeated_reason_marks_a_glossary(self) -> None:
        with TemporaryDirectory() as folder:
            review = review_words(
                Path(folder),
                _words("asking the way", CAFE, ["useful word"] * len(CAFE)),
            )
        self.assertTrue(review["glossary"])
        self.assertEqual(review["label"], "Thin lesson")

    def test_deep_reasons_are_kept(self) -> None:
        with TemporaryDirectory() as folder:
            review = review_words(Path(folder), _words("asking the way", CAFE, CAFE_REASONS))
        self.assertFalse(review["glossary"])
        self.assertEqual(review["label"], "Distinct")

    def test_another_form_of_the_word_counts_as_the_example(self) -> None:
        reason = "Use mancare for missing someone, with the person after mi. Do not say perdere a person."
        with TemporaryDirectory() as folder:
            review = review_words(
                Path(folder),
                _words(
                    "love, miss",
                    [("manca", "miss"), ("amore", "love")],
                    [reason, "Use amore for love, not for liking something. Do not use piacere here."],
                    ["Mi manchi. || I miss you.", "Questo è amore. || This is love."],
                    focus="A beginner can say these exact phrases: love, miss.",
                ),
            )
        self.assertNotEqual(review["label"], "Thin lesson")
        self.assertTrue(review["video_allowed"])
        self.assertNotIn("Look at: manca", review["recommendation"])

    def test_a_deep_lesson_without_an_example_is_not_drawn(self) -> None:
        with TemporaryDirectory() as folder:
            review = review_words(Path(folder), _words("asking the way", CAFE, CAFE_REASONS, examples=None))
        self.assertEqual(review["label"], "Thin lesson")
        self.assertFalse(review["video_allowed"])
        self.assertIn("Italian sentence", review["recommendation"])

    def test_reviewing_the_saved_lesson_again_does_not_call_it_a_copy(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            lesson = _words("ordering at a café", CAFE, CAFE_REASONS)
            review_words(root, lesson)
            review = review_words(root, lesson)
            saved = list((root / "history" / "words").glob("*.json"))
        self.assertEqual(review["label"], "Distinct")
        self.assertEqual(len(saved), 1)

    def test_a_rejected_lesson_is_not_remembered(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            review_words(root, _words("daily used words", CAFE, CAFE_REASONS))
            saved = list((root / "history" / "words").glob("*.json"))
        self.assertEqual(saved, [])

    def test_the_report_names_the_shared_phrases(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            review_words(root, _words("ordering at a café", CAFE, CAFE_REASONS))
            paired = list(reversed(list(zip(CAFE, CAFE_REASONS))))
            review_words(
                root,
                _words(
                    "At the Cafe",
                    [(target.upper(), gloss) for (target, gloss), _reason in paired],
                    [reason for (_pair, reason) in paired],
                ),
            )
            text = (root / "09_review" / "latest.md").read_text(encoding="utf-8")
            payload = json.loads((root / "09_review" / "latest.json").read_text(encoding="utf-8"))
        self.assertIn("Label: Same list", text)
        self.assertIn("un caffè", text)
        self.assertEqual(payload["label"], "Same list")
        self.assertIn("editing aid", text)

    def test_a_pipeline_words_lesson_is_reviewed_and_other_modes_are_not(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            lesson = _words("ordering at a café", CAFE, CAFE_REASONS)
            reviewed = _maybe_review_words(root, lesson.to_dict())
            skipped = _maybe_review_words(root, {**lesson.to_dict(), "mode": "compare"})
        self.assertEqual(reviewed["review"]["label"], "Distinct")
        self.assertEqual(skipped, {})

    def test_a_repeated_or_generic_list_does_not_become_a_video(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            first = review_words(root, _words("ordering at a café", CAFE, CAFE_REASONS))
            _require_words_video(root, _words("ordering at a café", CAFE, CAFE_REASONS), first)
            repeated = review_words(root, _words("morning at the cafe", CAFE, CAFE_REASONS))
            generic = review_words(root, _words("daily used words", CAFE, CAFE_REASONS))
            thin = review_words(root, _words("asking the way", CAFE))
        self.assertFalse(repeated["video_allowed"])
        _require_words_video(root, _words("morning at the cafe", CAFE, CAFE_REASONS), repeated)
        self.assertIn("not made", words_video_block(generic))
        self.assertIn("not made", words_video_block(thin))

    def test_the_reason_and_the_use_are_drawn_under_the_list(self) -> None:
        from PIL import Image

        from language_tutor.render.frames import render_frames
        from language_tutor.storyboard.shot_planner import plan_shots

        taught = _words("ordering at a café", CAFE[:2], CAFE_REASONS[:2])
        plain = _words("ordering at a café", CAFE[:2], ["", ""], examples=None)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            taught_frames = render_frames(taught, plan_shots(taught), root / "taught", include_examples=True)
            plain_frames = render_frames(plain, plan_shots(plain), root / "plain", include_examples=True)
            taught_dark = _dark_band(Image.open(taught_frames["frames"][0]["path"]))
            plain_dark = _dark_band(Image.open(plain_frames["frames"][0]["path"]))
        self.assertGreater(taught_dark, plain_dark + 30)
        self.assertEqual(taught_frames["frames"][0]["voice"], "un caffè")

    def test_a_long_english_line_stays_inside_the_example_card(self) -> None:
        from PIL import Image

        from language_tutor.dialogue.word_uses import WordUse
        from language_tutor.render.frames import _paint_branch_card

        image = Image.new("RGB", (1080, 1920), (10, 120, 200))
        short = WordUse("Wish", "Magari!", "I wish!")
        long = WordUse(
            "Preference",
            "Preferisco il tè piuttosto che il caffè.",
            "I prefer tea rather than coffee when I am sitting in the kitchen.",
        )
        left, top, width, room = 56, 1000, 473, 420
        short_h = _paint_branch_card(image.copy(), short, "Magari", left, top, width, room, "now", "wish")
        used = _paint_branch_card(image, long, "piuttosto", left, top, width, room, "now", "rather")
        self.assertGreater(used, short_h)
        outside = image.crop((left, top + used + 70, left + width, top + used + 140))
        self.assertTrue(all(pixel == (10, 120, 200) for pixel in outside.getdata()))
        right = image.crop((left + width + 40, top + 20, left + width + 80, top + used - 20))
        self.assertTrue(all(pixel == (10, 120, 200) for pixel in right.getdata()))
        inside = image.crop((left + 30, top + used // 2, left + width - 30, top + used - 16))
        self.assertTrue(any(sum(pixel) < 280 for pixel in inside.getdata()))
        self.assertEqual(_ink_outside(image, left, top, width, used), 0)

    def test_an_italian_only_example_still_shows_the_english_line(self) -> None:
        from language_tutor.dialogue.plain_english import pair_example

        self.assertEqual(pair_example("Appena arrivo.", "Appena", "just / as soon as")[1], "As soon as I arrive.")
        self.assertEqual(pair_example("Vado appena posso.", "Appena", "just / as soon as")[1], "I go as soon as I can.")
        self.assertEqual(pair_example("Troppo caldo.", "Troppo", "too much")[1], "Too hot.")
        self.assertEqual(pair_example("Meno zucchero.", "Meno", "less")[1], "Less sugar.")
        self.assertEqual(pair_example("Tanto caffè.", "Tanto", "so much / so many")[1], "So much coffee.")
        self.assertEqual(pair_example("Troppo rumore.", "Troppo", "too much / too many")[1], "Too much noise.")
        self.assertEqual(pair_example("Sì, un caffè. || Yes, a coffee.", "caffè", "a coffee")[1], "Yes, a coffee.")

    def test_each_channel_uses_its_own_logo(self) -> None:
        from PIL import Image

        from language_tutor.render.frames import _paste_channel_logo, use_channel
        from language_tutor.request_file import channel_name
        from language_tutor.dialogue.providers import LessonError

        self.assertEqual(channel_name("Bella Ciao"), "bella")
        self.assertEqual(channel_name("animix italia"), "animix")
        self.assertEqual(channel_name("amore stdio"), "amore")
        with self.assertRaises(LessonError):
            channel_name("youtube")
        marks = []
        for name in ("bella", "animix", "amore"):
            image = Image.new("RGB", (400, 320), (246, 240, 228))
            use_channel(name)
            _paste_channel_logo(image)
            marks.append(image.getpixel((120, 140)))
        self.assertEqual(len(set(marks)), 3)
        use_channel("bella")

    def test_an_expression_a_family_and_a_bare_title_are_different(self) -> None:
        self.assertEqual(classify_topic("davvero")["kind"], "expression")
        self.assertEqual(classify_topic("daily words like instead etc")["kind"], "collection")
        self.assertIn("instead", classify_topic("daily words like instead etc")["objective"])
        self.assertEqual(classify_topic("Expressions for agreement")["kind"], "collection")
        self.assertEqual(classify_topic("daily actions")["kind"], "situation")

    def test_miss_sentences_are_a_list_and_one_verb_is_rejected(self) -> None:
        topic = "four sentences like i miss you, i miss the family, i miss the bus ,i miss the  opprtunity"
        brief = classify_topic(topic)
        self.assertEqual(brief["kind"], "list")
        self.assertEqual(len(brief["items"]), 4)
        self.assertIn("i miss the bus", brief["items"][2])
        prompt = build_prompt(
            LessonRequest(topic=topic, mode="words", target_language="it", learner_language="en", level="A1")
        )
        text = prompt.system + prompt.user
        self.assertIn("different event", text)
        self.assertIn("whole sentence", text)
        self.assertIn("only a shape", text)
        same = [
            ("Mi manchi.", "I miss you"),
            ("Mi manca la famiglia.", "I miss the family"),
            ("Mi manca l'autobus.", "I miss the bus"),
            ("Mi manca l'occasione.", "I miss the opportunity"),
        ]
        points = [
            "Missing someone. A person is absent and you feel their lack, instead of the wrong order.",
            "Missing family. You are away from your relatives, instead of naming only the house.",
            "Missing transport. The bus leaves before you arrive, instead of waiting at the stop.",
            "Missing a chance. You lose a good possibility, instead of taking it.",
        ]
        with TemporaryDirectory() as folder:
            blocked = review_words(Path(folder), _words(topic, same, points, focus="A beginner can say these four sentences."))
        self.assertEqual(blocked["label"], "Wrong sense")
        self.assertTrue(words_video_block(blocked))
        split = [
            ("Mi manchi.", "I miss you"),
            ("Mi manca la famiglia.", "I miss the family"),
            ("Perdo l'autobus.", "I miss the bus"),
            ("Perdo l'occasione.", "I miss the opportunity"),
        ]
        with TemporaryDirectory() as folder:
            allowed = review_words(Path(folder), _words(topic, split, points, focus="A beginner can say these four sentences."))
        self.assertEqual(allowed["label"], "Distinct")
        self.assertFalse(words_video_block(allowed))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            history = root / "history" / "words"
            history.mkdir(parents=True)
            (history / "old.json").write_text(
                json.dumps(
                    {
                        "id": "old",
                        "status": "passed",
                        "phrases": [{"target": target, "learner": learner} for target, learner in same],
                        "learning_points": points,
                    }
                ),
                encoding="utf-8",
            )
            repaired = review_words(root, _words(topic, split, points, focus="A beginner can say these four sentences."))
        self.assertEqual(repaired["label"], "Distinct")

    def test_one_expression_can_be_taught_and_a_different_list_cannot(self) -> None:
        uses = [
            ("davvero?", "really?"),
            ("davvero!", "really!"),
            ("Non davvero.", "not really"),
            ("Ma davvero?", "oh really?"),
        ]
        reasons = [
            "You say this when you doubt a story. Without it, the surprise stays in your head.",
            "You say this when the news is bigger than you expected. If you stay quiet, the moment passes.",
            "You say this when you disagree gently. If you only say no, the answer can sound too sharp.",
            "You say this when you ask them to confirm. Without the question, they may think you agree.",
        ]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            taught = review_words(root, _words("davvero", uses, reasons, focus="A beginner can react with davvero."))
            mixed = review_words(root, _words("davvero", CAFE[:4], CAFE_REASONS[:4], focus="A beginner can react with davvero."))
        self.assertEqual(taught["label"], "Distinct")
        self.assertTrue(taught["video_allowed"])
        self.assertEqual(mixed["label"], "Off topic")
        self.assertFalse(mixed["video_allowed"])

    def test_a_linking_list_with_plain_reasons_can_be_drawn(self) -> None:
        pairs = [
            ("Comunque", "anyway"),
            ("Magari", "maybe / I wish"),
            ("Piuttosto", "rather"),
            ("Quindi", "so / therefore"),
            ("Ormai", "already / by now"),
            ("Intanto", "meanwhile"),
        ]
        reasons = [
            "Teaches the word anyway to change the topic without sounding abrupt.",
            "Shows how to express hope or possibility with one word.",
            "Gives a polite way to choose one thing over another.",
            "Links a reason to a result in simple A1 sentences.",
            "Expresses that a situation is already fixed or too late to change.",
            "Shows two short actions happening at the same time.",
        ]
        examples = [
            "Comunque, vado a casa.",
            "Magari domani vado al mare.",
            "Preferisco il tè piuttosto che il caffè.",
            "Sono stanco, quindi riposo.",
            "Ormai è tardi.",
            "Aspetto, intanto leggo.",
        ]
        lesson = _words(
            "[Comunque,Magari,Piuttosto,Quindi,Ormai,Intanto]",
            pairs,
            reasons,
            examples,
            focus="A beginner can join two ideas with these linking words.",
        )
        with TemporaryDirectory() as folder:
            review = review_words(Path(folder), lesson)
        self.assertEqual(review["label"], "Distinct")
        self.assertTrue(review["video_allowed"])
        self.assertNotIn("[", review["objective"])

    def test_a_placeholder_objective_is_not_drawn(self) -> None:
        with TemporaryDirectory() as folder:
            review = review_words(Path(folder), _words("ordering at a café", CAFE, CAFE_REASONS, focus="one sentence"))
        self.assertEqual(review["label"], "Thin lesson")
        self.assertFalse(review["video_allowed"])
        self.assertIn("one sentence", review["recommendation"])

    def test_the_sheet_says_the_reason_and_the_example(self) -> None:
        from language_tutor.review.words import inspect_words_delivery

        taught = _words("ordering at a café", CAFE[:2], CAFE_REASONS[:2])
        from language_tutor.render.frames import render_frames
        from language_tutor.storyboard.shot_planner import plan_shots

        with TemporaryDirectory() as folder:
            manifest = render_frames(taught, plan_shots(taught), Path(folder), include_examples=True)
            problems = inspect_words_delivery(taught, manifest["frames"])
        self.assertEqual(problems, [])
        voices = [frame["voice"] for frame in manifest["frames"] if frame["voice"]]
        self.assertEqual(voices, ["un caffè", "Sì, un caffè.", "un cornetto", "Sì, un cornetto."])
        self.assertEqual(manifest["frames"][0]["guest"], "")
        self.assertIn(manifest["frames"][1]["guest"], {"girl", "boy", "child_girl", "child_boy"})
        self.assertFalse(manifest["frames"][1].get("gesture"))
        self.assertTrue(manifest["frames"][0]["place"])
        self.assertNotIn(CAFE_REASONS[0], voices)
        self.assertTrue(manifest["frames"][0]["shows_reason"])
        self.assertIn("un caffè", manifest["frames"][0]["shows_example"])

    def test_words_can_keep_only_the_table(self) -> None:
        from language_tutor.review.words import inspect_words_delivery
        from language_tutor.render.frames import render_frames
        from language_tutor.storyboard.shot_planner import plan_shots

        taught = _words("ordering at a café", CAFE[:2], CAFE_REASONS[:2])
        with TemporaryDirectory() as folder:
            manifest = render_frames(taught, plan_shots(taught), Path(folder), include_examples=False)
            problems = inspect_words_delivery(taught, manifest["frames"], show_examples=False)
            voices = [frame["voice"] for frame in manifest["frames"] if frame["voice"]]
            self.assertEqual(problems, [])
            self.assertEqual(voices, ["un caffè", "un cornetto"])
            guests = [frame["guest"] for frame in manifest["frames"]]
            self.assertEqual(len(guests), 2)
            self.assertTrue(all(guest in {"girl", "boy", "child_girl", "child_boy"} for guest in guests))
            self.assertNotEqual(guests[0], guests[1])
            self.assertTrue(all(frame["shows_reason"] == "" for frame in manifest["frames"]))
            self.assertTrue(all(frame["shows_example"] == "" for frame in manifest["frames"]))
            self.assertTrue(all(frame["shows_meaning"] for frame in manifest["frames"]))
            from PIL import Image

            sheet = Image.open(manifest["frames"][0]["path"])
            mid = _panel_middle(sheet)
            self.assertGreater(mid, 1920 * 0.42)
            self.assertLess(mid, 1920 * 0.62)

    def test_a_wide_word_sheet_is_a_valid_video_frame(self) -> None:
        from language_tutor.review.words import inspect_words_delivery
        from language_tutor.render.frames import render_frames
        from language_tutor.storyboard.shot_planner import plan_shots
        from PIL import Image

        taught = _words("ordering at a café", CAFE[:2], CAFE_REASONS[:2])
        with TemporaryDirectory() as folder:
            manifest = render_frames(
                taught,
                plan_shots(taught),
                Path(folder),
                include_examples=False,
                wide=True,
            )
            problems = inspect_words_delivery(taught, manifest["frames"], show_examples=False)
            with Image.open(manifest["frames"][0]["path"]) as image:
                self.assertEqual(image.size, (1920, 1080))
                pixels = image.load()

                def card(pixel) -> bool:
                    red, green, blue = pixel[:3]
                    return red > 252 and green > 249 and 242 <= blue <= 248

                band = next(y for y in range(280, 980, 4) if card(pixels[180, y]))
                last = max(x for x in range(40, 1900, 4) if card(pixels[x, band]))
                self.assertGreater(last, 700)
                self.assertLess(last, 1100)
                picture = pixels[1400, band]
                self.assertFalse(card(picture))
        self.assertEqual(problems, [])

    def test_a_long_list_continues_on_the_next_slide(self) -> None:
        from language_tutor.render.frames import _page_span, _wide_page_breaks

        rows = [(f"word {number}", f"parola {number}") for number in range(1, 15)]
        pages = _wide_page_breaks(rows)
        self.assertGreater(len(pages), 1)
        covered = [index for start, end in pages for index in range(start, end)]
        self.assertEqual(covered, list(range(14)))
        self.assertEqual(_page_span(pages, 0)[2], 1)
        start, _end, page = _page_span(pages, 13)
        self.assertGreater(page, 1)
        self.assertEqual(rows[start][0], "word 11")
        self.assertEqual(len(_wide_page_breaks(rows[:4])), 1)

    def test_a_label_can_stay_when_the_example_is_off(self) -> None:
        from language_tutor.render.frames import render_frames
        from language_tutor.storyboard.shot_planner import plan_shots

        taught = _words("ordering at a café", CAFE[:2], CAFE_REASONS[:2])
        with TemporaryDirectory() as folder:
            manifest = render_frames(
                taught,
                plan_shots(taught),
                Path(folder),
                include_examples=False,
                include_labels=True,
            )
        voices = [frame["voice"] for frame in manifest["frames"] if frame["voice"]]
        self.assertEqual(voices, ["un caffè", "un cornetto"])
        guests = [frame["guest"] for frame in manifest["frames"]]
        self.assertTrue(all(guest in {"girl", "boy", "child_girl", "child_boy"} for guest in guests))
        self.assertNotEqual(guests[0], guests[1])
        self.assertTrue(all(frame["shows_example"] == "" for frame in manifest["frames"]))
        self.assertTrue(all(frame["shows_reason"] for frame in manifest["frames"]))
        self.assertNotIn("waiter", manifest["frames"][0]["shows_reason"].casefold())

    def test_a_long_sentence_does_not_cover_the_next_row(self) -> None:
        from PIL import Image

        from language_tutor.render.frames import render_frames
        from language_tutor.storyboard.shot_planner import plan_shots

        lesson = _words(
            "drinks",
            [
                ("Sto bevendo un caffè al bar adesso", "I am drinking a coffee at the bar now"),
                ("Ho bevuto un caffè ieri mattina presto", "I drank a coffee early yesterday morning"),
            ],
            ["", ""],
            examples=None,
        )
        with TemporaryDirectory() as folder:
            manifest = render_frames(lesson, plan_shots(lesson), Path(folder), include_examples=False)
            with Image.open(manifest["frames"][-1]["path"]) as sheet:
                bands = _gold_bands(sheet)
        self.assertGreaterEqual(len(bands), 2)
        for earlier, later in zip(bands, bands[1:]):
            self.assertGreaterEqual(later[0] - earlier[1], 8)

    def test_the_words_prompt_asks_for_a_job_a_use_and_a_mistake(self) -> None:
        from language_tutor.dialogue.word_uses import two_uses

        prompt = build_prompt(
            LessonRequest(topic="ordering at a café", mode="words", target_language="it", learner_language="en")
        )
        self.assertIn("mistake it prevents", prompt.user)
        self.assertIn("new use", prompt.user)
        self.assertIn("Ask for the bill", prompt.user)
        from language_tutor.render.places import PLACES, pick_place

        self.assertIn("second slide", prompt.user)
        with TemporaryDirectory() as place_folder:
            root = Path(place_folder)
            first = pick_place(root)
            second = pick_place(root)
        self.assertIn(first, PLACES)
        self.assertIn(second, PLACES)
        self.assertNotEqual(first, second)
        from language_tutor.render.frames import _gloss_keys

        self.assertIn("maybe", _gloss_keys("maybe", "Wish"))
        self.assertIn("wish", _gloss_keys("maybe", "Wish"))
        self.assertIn("so", _gloss_keys("so / therefore"))
        self.assertIn("No past, no future", prompt.user)
        harder = build_prompt(
            LessonRequest(topic="linking words", mode="words", target_language="it", learner_language="en", level="A2")
        )
        self.assertIn("A2 example:", harder.user)
        self.assertIn("best A2 phrases", harder.user)
        self.assertIsNone(two_uses("Magari", level="A2"))
        self.assertIsNone(two_uses("Magari", "Magari vengo domani. || Maybe I'll come tomorrow.", level="B1"))
        marked = two_uses(
            "Magari",
            "Possibility || Magari vengo domani. || Maybe I'll come tomorrow. ## Wish || Magari! || I wish!",
            level="C1",
        )
        self.assertIsNotNone(marked)
        assert marked is not None
        self.assertEqual(marked[0].italian, "Magari vengo domani.")
        self.assertEqual(marked[1].label, "Wish")

    def test_a_german_request_is_not_treated_as_italian(self) -> None:
        from language_tutor.dialogue.language_fit import wrong_language
        from language_tutor.voice.speak import _guest_voice

        prompt = build_prompt(
            LessonRequest(topic="daily words", mode="words", target_language="de", learner_language="en")
        )
        self.assertIn("German", prompt.user)
        self.assertIn("best beginner phrases", prompt.user)
        self.assertTrue(wrong_language("de", ["Io faccio.", "Io corro.", "Io mangio.", "Io dormo."]))
        self.assertFalse(wrong_language("de", ["Ich mache.", "Ich laufe.", "Ich esse.", "Ich schlafe."]))
        self.assertFalse(wrong_language("it", ["Io faccio.", "Io corro."]))
        self.assertFalse(_guest_voice("girl", "de")[0].startswith("it-IT"))
        self.assertEqual(_guest_voice("boy", "de")[0], "de-DE-KatjaNeural")

    def test_each_kind_of_word_asks_for_the_same_exact_pieces(self) -> None:
        listed = build_prompt(
            LessonRequest(topic="I do, I eat, I run", mode="words", target_language="it", learner_language="en")
        )
        family = build_prompt(
            LessonRequest(topic="words like coffee", mode="words", target_language="it", learner_language="en")
        )
        expression = build_prompt(
            LessonRequest(topic="magari", mode="words", target_language="it", learner_language="en")
        )
        for prompt in (listed, family, expression):
            self.assertIn("two to four words", prompt.user)
            self.assertIn("instead of", prompt.user)
            self.assertIn("mistake it prevents", prompt.user)
        self.assertIn("person plus the form", listed.user)
        self.assertIn("Daily tasks, not What you do", listed.user)
        self.assertIn("Do not write beginner", listed.user)
        self.assertIn("act as a student of Italian at A1", listed.user)
        self.assertIn("senior Italian teacher", listed.user)
        self.assertIn("As an analyst", listed.user)
        self.assertIn("As a psychologist", listed.user)
        self.assertIn("assess the lesson as a whole", listed.user)
        self.assertIn("whether the lines are relatable", listed.user)
        self.assertIn("best catch for that one line", listed.user)
        self.assertIn("first confusion", listed.user)
        self.assertIn("about four to eight words", listed.user)
        self.assertIn("The exact label is the hidden difference", listed.user)
        self.assertIn("not visible in the learner-language meaning", listed.user)
        self.assertIn("The audience sees only the first sentence", listed.user)
        self.assertNotIn("I miss the bus", listed.user)
        from language_tutor.render.frames import _where_you_use

        self.assertEqual(_where_you_use("Daily tasks. People use this form, instead of fare.", "Io faccio"), "DAILY TASKS")
        self.assertEqual(
            _where_you_use("Use manca for a person. Do not use the other verb, instead of the event verb.", "Mi manchi."),
            "Use manca for a person",
        )
        self.assertEqual(
            _where_you_use("Daily actions\nA beginner says this for meals instead of mangiare.", "mangio"),
            "DAILY ACTIONS",
        )
        self.assertIn("neighbour word", family.user)
        self.assertIn("Ordering for coffee", family.user)
        self.assertIn("Possibility", expression.user)

    def test_only_a_word_with_two_uses_opens_another_slide(self) -> None:
        from language_tutor.dialogue.word_uses import two_uses
        from language_tutor.render.motion import pick_motion
        from language_tutor.render.things import thing_kind
        from language_tutor.render.frames import render_frames
        from language_tutor.review.words import inspect_words_delivery
        from language_tutor.storyboard.shot_planner import plan_shots

        self.assertIsNone(two_uses("quindi"))
        self.assertIsNone(two_uses("Magari"))
        written = two_uses("ciao", "Greeting || Ciao. || Hello. ## Leaving || Ciao ciao. || Bye.")
        self.assertIsNotNone(written)
        assert written is not None
        self.assertEqual(written[1].italian, "Ciao ciao.")
        self.assertEqual(thing_kind("Vorrei un caffè."), "cup")
        self.assertEqual(thing_kind("Vado al cinema."), "ticket")
        self.assertEqual(thing_kind("Leggo un libro."), "book")
        self.assertEqual(thing_kind("quindi"), "")
        self.assertEqual(pick_motion("Magari"), pick_motion("Magari"))
        self.assertIn(pick_motion("Magari"), {"rise", "drop", "arrive", "fade", "open"})
        from language_tutor.voice.speak import _teacher_beats
        from language_tutor.voice.teacher import plan

        held = _teacher_beats("Magari", "Magari")
        wish = _teacher_beats("Magari!", "Magari")
        line = _teacher_beats("Magari vengo domani.", "Magari")
        asked = _teacher_beats("Sei ancora qui?", "ancora")
        self.assertEqual(held[0].rate, "-12%")
        self.assertEqual(held[0].pitch, "+4Hz")
        self.assertEqual(held[0].volume, "+8%")
        self.assertEqual(held[0].pause_after, 0)
        self.assertEqual(wish[0].rate, "-12%")
        self.assertEqual(wish[0].pitch, "+6Hz")
        self.assertEqual(len(line), 1)
        self.assertEqual(line[0].text, "Magari vengo domani.")
        self.assertEqual(line[0].rate, "-12%")
        self.assertEqual([beat.rate for beat in asked], ["+0%", "-12%", "+0%"])
        self.assertTrue(all(beat.pitch == "+6Hz" for beat in asked))
        self.assertEqual(asked[1].text, "ancora")
        tea = _teacher_beats("Preferisco il tè.", "piuttosto")
        self.assertEqual(tea[0].text, "Preferisco")
        self.assertEqual(tea[0].rate, "-12%")
        self.assertEqual(tea[1].text, "il tè.")
        self.assertEqual(tea[1].rate, "+0%")
        self.assertEqual(_teacher_beats("Ciao.", "ciao")[0].rate, "+0%")
        self.assertEqual(plan("Magari.", "Magari", "-2Hz")[0].pitch, "+2Hz")
        self.assertEqual(plan("Sono qui ora.", "adesso")[0].text, "Sono qui ora.")
        lesson = _words(
            "magari",
            [("Magari", "maybe"), ("un caffè", "a coffee")],
            [
                "Say Magari to express a wish or a possibility, preventing a mix-up of the two.",
                "Say un caffè when you name the drink, preventing the wrong cup.",
            ],
            [
                "Possibility || Magari vengo domani. || Maybe I'll come tomorrow. ## Wish || Magari! || I wish! / That would be great!",
                "Vorrei un caffè. || I would like a coffee.",
            ],
            focus="A beginner can use magari in two ways and order a coffee.",
        )
        with TemporaryDirectory() as folder:
            manifest = render_frames(lesson, plan_shots(lesson), Path(folder), include_examples=True)
            problems = inspect_words_delivery(lesson, manifest["frames"])
            voices = [frame["voice"] for frame in manifest["frames"] if frame["voice"]]
            slides = [frame for frame in manifest["frames"] if frame.get("slide")]
        self.assertEqual(problems, [])
        self.assertEqual(voices, ["Magari", "Magari vengo domani.", "Magari!", "un caffè", "Vorrei un caffè."])
        self.assertGreaterEqual(len(slides), 8)
        self.assertLessEqual(len({frame["beat"] for frame in slides}), 2)
        self.assertTrue(all(frame["voice"] == "" for frame in slides))
        self.assertFalse(any(frame.get("slide") and frame.get("teaches") == "un caffè" for frame in manifest["frames"]))

    def test_two_meanings_open_a_second_slide_in_any_language(self) -> None:
        from language_tutor.render.frames import render_frames
        from language_tutor.storyboard.shot_planner import plan_shots

        lesson = Lesson(
            topic="doch",
            learner_language="en",
            target_language="de",
            level="A1",
            style="whiteboard",
            mode="words",
            aspect_ratio="9:16",
            grammar_focus="A beginner can hear both uses of doch.",
            setting="A tutor shows a word list",
            gloss_language="en",
            provider="test",
            characters=[Character("teacher", "Teacher", "teacher", "A calm tutor", "teacher_warm")],
            lines=[
                Line(
                    1,
                    "teacher",
                    "doch",
                    "but / yes",
                    "Contrast. People use this word, instead of aber.",
                    2.0,
                    "target",
                    "Contrast || Ich schon, du doch nicht. || I do, but you don't. ## Yes || Doch! || Yes, I do!",
                ),
                Line(
                    2,
                    "teacher",
                    "danke",
                    "thank you",
                    "Thanks. People use this word, instead of bitte.",
                    2.0,
                    "target",
                    "Danke schön. || Thank you very much.",
                ),
            ],
        )
        with TemporaryDirectory() as folder:
            manifest = render_frames(lesson, plan_shots(lesson), Path(folder), include_examples=True)
        spoken = [(frame["voice"], frame["language"]) for frame in manifest["frames"] if frame["voice"]]
        self.assertEqual(
            spoken,
            [
                ("doch", "de"),
                ("Ich schon, du doch nicht.", "de"),
                ("Doch!", "de"),
                ("danke", "de"),
                ("Danke schön.", "de"),
            ],
        )


def _ink_outside(image, left: int, top: int, width: int, height: int) -> int:
    """Drawing pixels well past the card. The border and the soft shadow are not counted."""
    count = 0
    pixels = image.load()
    right = left + width
    bottom = top + height
    for y in range(max(0, top - 36), min(image.height, bottom + 36)):
        for x in range(max(0, left - 36), min(image.width, right + 36)):
            near = left - 10 < x < right + 10 and top - 10 < y < bottom + 10
            if near:
                continue
            red, green, blue = pixels[x, y]
            if red > 220 and green > 210 and blue > 190:
                count += 1
            elif red > 155 and red > green + 40 and red > blue + 40:
                count += 1
    return count


def _gold_bands(image) -> list[tuple[int, int]]:
    """Vertical bands of the gold highlight, top to bottom."""
    pixels = image.load()
    rows = []
    for y in range(image.height):
        gold = 0
        for x in range(0, image.width, 4):
            red, green, blue = pixels[x, y][:3]
            if red > 240 and 180 < green < 230 and 120 < blue < 180:
                gold += 1
        if gold >= 8:
            rows.append(y)
    if not rows:
        return []
    bands = [[rows[0], rows[0]]]
    for y in rows[1:]:
        if y - bands[-1][1] <= 2:
            bands[-1][1] = y
        else:
            bands.append([y, y])
    return [(start, end) for start, end in bands]


def _panel_middle(image) -> float:
    """The vertical center of the cream word table."""
    pixels = image.load()
    found = []
    for y in range(image.height):
        cream = 0
        for x in range(80, 1000, 20):
            red, green, blue = pixels[x, y][:3]
            if red > 245 and green > 240 and blue > 225:
                cream += 1
        if cream >= 20:
            found.append(y)
    if not found:
        return 0
    return (found[0] + found[-1]) / 2


def _dark_band(image) -> int:
    """Brown example ink on the card. Brown pixels in the place photograph are not counted."""
    crop = image.crop((60, 640, 1020, 1500))
    pixels = crop.load()
    width, height = crop.size
    count = 0
    for y in range(height):
        for x in range(width):
            red, green, blue = pixels[x, y][:3]
            ink = (abs(red - 42) < 16 and abs(green - 34) < 16 and abs(blue - 28) < 16) or (
                abs(red - 146) < 16 and abs(green - 42) < 16 and abs(blue - 28) < 16
            )
            if not ink:
                continue
            near = pixels[max(0, x - 14), y]
            if near[0] > 220 and near[1] > 210 and near[2] > 190:
                count += 1
    return count


if __name__ == "__main__":
    unittest.main()
