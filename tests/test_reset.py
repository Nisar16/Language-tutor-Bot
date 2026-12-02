import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from language_tutor.pipeline import run
from language_tutor.request_file import load_request
from language_tutor.reset_bot import forget_memory, fresh_start


class ResetTests(unittest.TestCase):
    def test_reset_clears_memory_and_stays_on(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            request = root / "01_input"
            request.mkdir()
            source = request / "source.txt"
            source.write_text("# keep this paste\n", encoding="utf-8")
            request_file = request / "request.json"
            request_file.write_text(
                json.dumps(
                    {
                        "topic": "ordering coffee at a cafe",
                        "learner_language": "en",
                        "target_language": "it",
                        "level": "A1",
                        "mode": "dialogue",
                        "line_count": 6,
                        "provider": "offline",
                        "stop_after": "conversation",
                        "reset": True,
                    }
                ),
                encoding="utf-8",
            )
            (root / "history" / "words").mkdir(parents=True)
            (root / "history" / "words" / "old.json").write_text("{}", encoding="utf-8")
            (root / ".cache" / "lessons").mkdir(parents=True)
            (root / ".cache" / "lessons" / "saved.json").write_text("{}", encoding="utf-8")
            (root / ".cache" / "past-trio.txt").write_text("4", encoding="utf-8")
            (root / "07_video").mkdir()
            (root / "07_video" / "lesson.mp4").write_bytes(b"video")
            (root / "09_review").mkdir()
            (root / "09_review" / "latest.md").write_text("old", encoding="utf-8")

            run(root)

            self.assertFalse((root / "history").exists())
            self.assertFalse((root / ".cache").exists())
            self.assertFalse((root / "07_video").exists())
            self.assertFalse((root / "09_review").exists())
            self.assertTrue((root / "03_conversation" / "conversation.json").exists())
            self.assertEqual(source.read_text(encoding="utf-8"), "# keep this paste\n")
            loaded = load_request(request_file)
            self.assertEqual(loaded.topic, "ordering coffee at a cafe")
            self.assertTrue(loaded.reset)
            fresh_start(root)
            self.assertFalse((root / "03_conversation").exists())
            self.assertTrue(loaded.reset)

    def test_reset_drops_the_small_notes_and_keeps_the_video(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            frames = root / "05_frames"
            frames.mkdir()
            (frames / "frame.png").write_bytes(b"png")
            (frames / "last_place.txt").write_text("Rome", encoding="utf-8")
            review = root / "09_review"
            review.mkdir()
            (review / "latest.md").write_text("old lesson", encoding="utf-8")
            (review / "latest.json").write_text("{}", encoding="utf-8")
            cache = root / ".cache"
            cache.mkdir()
            (cache / "past-trio.txt").write_text("3", encoding="utf-8")
            (root / "history" / "words").mkdir(parents=True)
            (root / "history" / "words" / "catalog.json").write_text("{}", encoding="utf-8")
            (root / "tmp_voice_check.mp3").write_bytes(b"mp3")
            (root / "07_video").mkdir()
            (root / "07_video" / "lesson.mp4").write_bytes(b"video")

            forget_memory(root)

            self.assertTrue((root / "07_video" / "lesson.mp4").exists())
            self.assertTrue((frames / "frame.png").exists())
            self.assertFalse((frames / "last_place.txt").exists())
            self.assertFalse(review.exists())
            self.assertFalse(cache.exists())
            self.assertFalse((root / "history").exists())
            self.assertFalse((root / "tmp_voice_check.mp3").exists())


if __name__ == "__main__":
    unittest.main()
