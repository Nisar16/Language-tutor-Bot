"""Local page for the language tutorial bot.

    python -m studio

The page stays on this computer. It writes 01_input, runs the same pipeline
as main.py, and uploads the finished file to a channel the user connects.
"""

from __future__ import annotations

import json
import mimetypes
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import language_tutor.progress as progress
from language_tutor.dialogue.providers import LessonError
from language_tutor.pipeline import run
from studio.form import (
    CHANNELS,
    COMPARE_KINDS,
    FORMATS,
    LANGUAGES,
    LEVELS,
    MODES,
    PROVIDERS,
    QUIZ_KINDS,
    QUIZ_STYLES,
    STOPS,
    STYLES,
    VOICES,
    read_form,
    write_form,
)
from studio.youtube_auth import (
    YouTubeError,
    accept_connected_channel,
    begin_connect,
    disconnect,
    finish_connect,
    public_status,
    redirect_uri,
    save_client,
    upload_video,
)

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
HOST = "127.0.0.1"
PORT = 8765

_LOCK = threading.Lock()
_JOB = {
    "status": "idle",
    "logs": [],
    "error": "",
    "upload": None,
}


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), DeskHandler)
    print(f"Language desk: http://{HOST}:{PORT}", flush=True)
    print("Leave this window open while you use the page.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDesk closed.", flush=True)
    finally:
        server.server_close()


class DeskHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path in {"/", "/index.html"}:
                self._file(STATIC / "index.html", "text/html; charset=utf-8")
            elif path.startswith("/static/"):
                self._static(path[len("/static/") :])
            elif path == "/api/state":
                self._json(_state())
            elif path == "/api/job":
                self._json(_public_job())
            elif path == "/oauth/callback":
                self._oauth(parse_qs(parsed.query))
            elif path.startswith("/media/frames/"):
                self._frame(unquote(path[len("/media/frames/") :]))
            elif path == "/media/video":
                self._video()
            else:
                self._error(404, "That page is not part of the language desk.")
        except Exception as exc:
            self._error(500, str(exc) or "The desk hit an unexpected problem.")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            payload = self._body()
            if path == "/api/form":
                self._json({"form": write_form(ROOT, payload)})
            elif path == "/api/generate":
                self._json(_start_job(payload))
            elif path == "/api/youtube/client":
                self._json(save_client(
                    ROOT,
                    client_id=str(payload.get("client_id", "")),
                    client_secret=str(payload.get("client_secret", "")),
                    secret_file=str(payload.get("secret_file", "")),
                ))
            elif path == "/api/youtube/connect":
                self._json(begin_connect(ROOT, str(payload.get("channel_url", "")), PORT))
            elif path == "/api/youtube/accept":
                self._json(accept_connected_channel(ROOT))
            elif path == "/api/youtube/disconnect":
                self._json(disconnect(ROOT))
            elif path == "/api/youtube/upload":
                self._json(_upload_now(str(payload.get("privacy", "unlisted"))))
            else:
                self._error(404, "That action is not part of the language desk.")
        except (LessonError, YouTubeError, RuntimeError, OSError, ValueError) as exc:
            self._error(400, str(exc))
        except Exception as exc:
            self._error(500, str(exc) or "The desk hit an unexpected problem.")

    def log_message(self, fmt: str, *args) -> None:
        return

    def _oauth(self, query: dict) -> None:
        error = (query.get("error") or [""])[0]
        if error:
            page = _oauth_page("Google did not grant upload permission. Return to the desk and try again.")
            self._file_bytes(page, "text/html; charset=utf-8")
            return
        try:
            finish_connect(ROOT, (query.get("code") or [""])[0], (query.get("state") or [""])[0], PORT)
        except YouTubeError as exc:
            self._file_bytes(_oauth_page(str(exc)), "text/html; charset=utf-8")
            return
        self._file_bytes(_oauth_page(""), "text/html; charset=utf-8")

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError as exc:
            raise ValueError("The page sent something the desk could not read.") from exc
        if not isinstance(payload, dict):
            raise ValueError("The page sent something the desk could not read.")
        return payload

    def _static(self, name: str) -> None:
        target = (STATIC / name).resolve()
        if not str(target).startswith(str(STATIC.resolve())) or not target.is_file():
            self._error(404, "That file is missing.")
            return
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix == ".js":
            kind = "text/javascript; charset=utf-8"
        elif target.suffix == ".css":
            kind = "text/css; charset=utf-8"
        self._file(target, kind)

    def _frame(self, name: str) -> None:
        safe = Path(name).name
        if safe != name or Path(safe).suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            self._error(404, "That picture is missing.")
            return
        path = ROOT / "05_frames" / safe
        if not path.is_file():
            self._error(404, "That picture is missing.")
            return
        kind = mimetypes.guess_type(safe)[0] or "image/png"
        self._file(path, kind)

    def _video(self) -> None:
        path = ROOT / "07_video" / "lesson.mp4"
        if not path.is_file():
            self._error(404, "No lesson video is ready yet.")
            return
        self._send_range(path, "video/mp4")

    def _file(self, path: Path, content_type: str) -> None:
        data = path.read_bytes()
        self._file_bytes(data, content_type)

    def _file_bytes(self, data: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_range(self, path: Path, content_type: str) -> None:
        size = path.stat().st_size
        start, end = 0, size - 1
        status = 200
        header = self.headers.get("Range")
        if header and header.startswith("bytes="):
            spec = header.removeprefix("bytes=").split(",")[0]
            left, _, right = spec.partition("-")
            try:
                start = int(left) if left else 0
                end = int(right) if right else size - 1
            except ValueError:
                start, end = 0, size - 1
            end = min(end, size - 1)
            if start > end or start < 0:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with path.open("rb") as handle:
                handle.seek(start)
                remaining = length
                while remaining:
                    chunk = handle.read(min(256 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return

    def _json(self, payload: dict, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _error(self, status: int, message: str) -> None:
        self._json({"error": message}, status)


def _state() -> dict:
    return {
        "form": read_form(ROOT),
        "options": _options(),
        "youtube": public_status(ROOT),
        "preview": _preview(),
        "job": _public_job(),
        "redirect_uri": redirect_uri(PORT),
    }


def _options() -> dict:
    return {
        "languages": [
            {"id": "en", "label": "English"},
            {"id": "it", "label": "Italian"},
            {"id": "es", "label": "Spanish"},
            {"id": "fr", "label": "French"},
            {"id": "de", "label": "German"},
        ],
        "levels": list(LEVELS),
        "formats": [
            {"id": "short", "label": "Short", "hint": "Vertical, one lesson shape"},
            {"id": "video", "label": "Video", "hint": "Wide lesson, one or more shapes"},
        ],
        "modes": [
            {"id": "dialogue", "label": "Dialogue", "hint": "A scene between two people"},
            {"id": "words", "label": "Words", "hint": "A set of words and how to use them"},
            {"id": "compare", "label": "Compare", "hint": "Two forms or two words side by side"},
            {"id": "mistakes", "label": "Mistakes", "hint": "A common error and the fix"},
            {"id": "quiz", "label": "Quiz", "hint": "Questions that check the lesson"},
            {"id": "conjugation", "label": "Conjugation", "hint": "One verb through its forms"},
            {"id": "past", "label": "Past", "hint": "Present next to the past"},
            {"id": "lives", "label": "Lives", "hint": "One word in different lives"},
        ],
        "quiz_kinds": [
            {"id": "vocabulary", "label": "Vocabulary"},
            {"id": "completion", "label": "Sentence completion"},
            {"id": "natural", "label": "Natural speech"},
            {"id": "grammar", "label": "Grammar"},
            {"id": "situation", "label": "Situation"},
            {"id": "listening", "label": "Listening"},
        ],
        "compare_kinds": [
            {"id": "situation", "label": "Two words in a situation"},
            {"id": "pp", "label": "Past versus present"},
            {"id": "pf", "label": "Present to future"},
        ],
        "styles": [
            {"id": "whiteboard", "label": "Whiteboard"},
            {"id": "comic", "label": "Comic"},
            {"id": "2d_cartoon", "label": "2D cartoon"},
            {"id": "3d", "label": "3D"},
            {"id": "cinematic", "label": "Cinematic"},
        ],
        "voices": [{"id": "female", "label": "Female"}, {"id": "male", "label": "Male"}],
        "channels": list(CHANNELS),
        "stops": [
            {"id": "prompt", "label": "Prompt only"},
            {"id": "conversation", "label": "Script"},
            {"id": "storyboard", "label": "Storyboard"},
            {"id": "frames", "label": "Pictures"},
            {"id": "voice", "label": "Voice"},
            {"id": "video", "label": "Video"},
            {"id": "metadata", "label": "Video and upload text"},
        ],
        "providers": [
            {"id": "auto", "label": "Auto"},
            {"id": "llm", "label": "Language model"},
            {"id": "offline", "label": "Offline bank"},
        ],
        "quiz_styles": [
            {"id": "", "label": "Mix"},
            {"id": "word_meaning", "label": "Word and meaning"},
            {"id": "meaning_in_context", "label": "Meaning in context"},
        ],
        "privacy": [
            {"id": "unlisted", "label": "Unlisted"},
            {"id": "private", "label": "Private"},
            {"id": "public", "label": "Public"},
        ],
        "allowed": {
            "languages": list(LANGUAGES),
            "modes": list(MODES),
            "formats": list(FORMATS),
            "quiz_kinds": list(QUIZ_KINDS),
            "compare_kinds": list(COMPARE_KINDS),
            "styles": list(STYLES),
            "voices": list(VOICES),
            "stops": list(STOPS),
            "providers": list(PROVIDERS),
            "quiz_styles": list(QUIZ_STYLES),
        },
    }


def _preview() -> dict:
    conversation = ROOT / "03_conversation" / "conversation.txt"
    text = ""
    if conversation.is_file():
        text = conversation.read_text(encoding="utf-8").strip()
    frames = []
    folder = ROOT / "05_frames"
    if folder.is_dir():
        frames = [
            path.name
            for path in sorted(folder.iterdir())
            if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        ][:12]
    video_path = ROOT / "07_video" / "lesson.mp4"
    video_meta = _read_json(ROOT / "07_video" / "video.json")
    metadata = _read_json(ROOT / "08_metadata" / "metadata.json")
    return {
        "conversation": text[:12000],
        "frames": frames,
        "video": {
            "ready": video_path.is_file(),
            "seconds": video_meta.get("seconds"),
            "topic": video_meta.get("topic", ""),
            "width": video_meta.get("width"),
            "height": video_meta.get("height"),
        },
        "metadata": {
            "title": metadata.get("youtube_title", ""),
            "description": str(metadata.get("youtube_description", ""))[:1200],
            "tags": metadata.get("tags") or [],
        } if metadata else None,
    }


def _start_job(payload: dict) -> dict:
    upload_after = bool(payload.pop("upload_after", False))
    privacy = str(payload.pop("privacy", "unlisted") or "unlisted")
    with _LOCK:
        if _JOB["status"] == "running":
            raise RuntimeError("A lesson is already being made. Wait for it to finish.")
        _JOB["status"] = "running"
        _JOB["logs"] = ["Saving the lesson inputs."]
        _JOB["error"] = ""
        _JOB["upload"] = None
    threading.Thread(target=_work, args=(payload, upload_after, privacy), daemon=True).start()
    return _public_job()


def _work(payload: dict, upload_after: bool, privacy: str) -> None:
    old_report = progress.report
    try:
        write_form(ROOT, payload)
        _log("Inputs saved. Starting the tutorial pipeline.")

        def capture(message: str) -> None:
            _log(str(message))

        progress.report = capture
        run(ROOT)
        upload = None
        if upload_after:
            _log("The video is ready. Uploading it to the connected channel.")
            upload = upload_video(ROOT, ROOT / "07_video" / "lesson.mp4", _upload_pack(), privacy)
            _log(f"Uploaded: {upload['url']}")
        with _LOCK:
            _JOB["status"] = "done"
            _JOB["upload"] = upload
    except Exception as exc:
        _log(str(exc))
        with _LOCK:
            _JOB["status"] = "error"
            _JOB["error"] = str(exc) or "The lesson could not be made."
            if not _JOB["error"].strip():
                _JOB["error"] = traceback.format_exc().splitlines()[-1]
    finally:
        progress.report = old_report


def _upload_now(privacy: str) -> dict:
    with _LOCK:
        if _JOB["status"] == "running":
            raise RuntimeError("Wait until the current lesson finishes before uploading.")
    video = ROOT / "07_video" / "lesson.mp4"
    result = upload_video(ROOT, video, _upload_pack(), privacy)
    with _LOCK:
        _JOB["upload"] = result
    return result


def _upload_pack() -> dict:
    metadata = _read_json(ROOT / "08_metadata" / "metadata.json")
    if metadata.get("youtube_title"):
        return metadata
    video = _read_json(ROOT / "07_video" / "video.json")
    topic = str(video.get("topic") or "Language lesson").strip()
    return {
        "youtube_title": topic[:100],
        "youtube_description": f"A language lesson on {topic}.",
        "tags": ["language learning", topic][:15],
    }


def _log(message: str) -> None:
    text = " ".join(str(message).split())
    if not text:
        return
    with _LOCK:
        _JOB["logs"].append(text)
        _JOB["logs"] = _JOB["logs"][-400:]
    print(text, flush=True)


def _public_job() -> dict:
    with _LOCK:
        return {
            "status": _JOB["status"],
            "logs": list(_JOB["logs"]),
            "error": _JOB["error"],
            "upload": _JOB["upload"],
        }


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return raw if isinstance(raw, dict) else {}


def _oauth_page(error: str) -> bytes:
    if error:
        title = "Channel not connected"
        body = error
    else:
        title = "Channel connected"
        body = "This window can close. The language desk now shows the signed-in channel."
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<style>
body {{ margin:0; min-height:100vh; display:grid; place-items:center; background:#f6f1e7; color:#1c1915; font-family:Georgia, serif; }}
main {{ max-width:28rem; padding:2rem; }}
</style></head>
<body><main><h1>{title}</h1><p>{body}</p><p><a href="/">Back to the language desk</a></p></main>
<script>
if (!{str(bool(error)).lower()} && window.opener) {{ window.close(); }}
</script></body></html>"""
    return html.encode("utf-8")
