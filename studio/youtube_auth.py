"""Connect a YouTube channel the person owns, then upload the finished lesson.

The channel link says which channel they mean. Google sign-in is what actually
grants upload permission. A link alone cannot post a video.
"""

from __future__ import annotations

import json
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from hashlib import sha256
from base64 import urlsafe_b64encode
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlparse

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true"
UPLOAD_START = "https://www.googleapis.com/upload/youtube/v3/videos"
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
EDUCATION_CATEGORY = "27"
PRIVACY = {"public", "unlisted", "private"}


class YouTubeError(RuntimeError):
    pass


def secrets_dir(root: Path) -> Path:
    folder = root / "studio" / "secrets"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def client_path(root: Path) -> Path:
    return secrets_dir(root) / "client.json"


def token_path(root: Path) -> Path:
    return secrets_dir(root) / "token.json"


def redirect_uri(port: int) -> str:
    return f"http://127.0.0.1:{port}/oauth/callback"


def public_status(root: Path) -> dict:
    client = _read_json(client_path(root))
    token = _read_json(token_path(root))
    channel = token.get("channel") if isinstance(token.get("channel"), dict) else {}
    client_id = str(client.get("client_id", "")).strip()
    return {
        "client_ready": bool(client_id and str(client.get("client_secret", "")).strip()),
        "client_id": client_id,
        "connected": bool(token.get("refresh_token") and channel.get("id")),
        "channel": {
            "id": str(channel.get("id", "")),
            "title": str(channel.get("title", "")),
            "custom_url": str(channel.get("custom_url", "")),
            "thumbnail": str(channel.get("thumbnail", "")),
            "url": str(channel.get("url", "")),
        },
        "wanted_url": str(token.get("wanted_url", "")),
        "matches": bool(token.get("matches")),
        "accepted": bool(token.get("accepted")),
    }


def save_client(root: Path, client_id: str = "", client_secret: str = "", secret_file: str = "") -> dict:
    """Keep the OAuth client on this computer. The secret is never sent back to the page."""
    if secret_file.strip():
        loaded_id, loaded_secret = _client_from_file(Path(secret_file.strip()))
        client_id = client_id.strip() or loaded_id
        client_secret = client_secret.strip() or loaded_secret
    client_id = client_id.strip()
    client_secret = client_secret.strip()
    if not client_id or not client_secret:
        raise YouTubeError("Add the Google client id and client secret, or the path to client_secret.json.")
    client_path(root).write_text(
        json.dumps({"client_id": client_id, "client_secret": client_secret}, indent=2),
        encoding="utf-8",
    )
    return public_status(root)


def ensure_client(root: Path) -> dict:
    """Use a Google key already saved on this computer. The page never asks for it."""
    status = public_status(root)
    if status["client_ready"]:
        return status
    for candidate in _client_candidates(root):
        if candidate.is_file():
            return save_client(root, secret_file=str(candidate))
    raise YouTubeError(
        "Paste the channel link, then sign in with the Google account that owns it. "
        "The bot looked for its Google key and did not find client_secret.json. "
        "Put that file in the Language_bot folder and connect again."
    )


def begin_connect(root: Path, channel_url: str, port: int) -> dict:
    ensure_client(root)
    client = _require_client(root)
    target = parse_channel_target(channel_url)
    verifier = secrets.token_urlsafe(64)
    state = secrets.token_urlsafe(24)
    challenge = urlsafe_b64encode(sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
    pending = {
        "state": state,
        "verifier": verifier,
        "wanted_url": target.raw,
        "created": time.time(),
    }
    (secrets_dir(root) / "pending.json").write_text(json.dumps(pending), encoding="utf-8")
    query = urllib.parse.urlencode(
        {
            "client_id": client["client_id"],
            "redirect_uri": redirect_uri(port),
            "response_type": "code",
            "scope": SCOPES,
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return {"auth_url": f"{AUTH_URL}?{query}", "redirect_uri": redirect_uri(port)}


def finish_connect(root: Path, code: str, state: str, port: int) -> dict:
    pending_path = secrets_dir(root) / "pending.json"
    pending = _read_json(pending_path)
    if not pending or pending.get("state") != state or not code:
        raise YouTubeError("This sign-in link is no longer valid. Connect the channel again.")
    if time.time() - float(pending.get("created") or 0) > 600:
        raise YouTubeError("The sign-in window expired. Connect the channel again.")
    client = _require_client(root)
    tokens = _post_form(
        TOKEN_URL,
        {
            "code": code,
            "client_id": client["client_id"],
            "client_secret": client["client_secret"],
            "redirect_uri": redirect_uri(port),
            "grant_type": "authorization_code",
            "code_verifier": pending["verifier"],
        },
    )
    refresh = str(tokens.get("refresh_token", "")).strip()
    access = str(tokens.get("access_token", "")).strip()
    if not access:
        raise YouTubeError("Google did not return permission to upload.")
    if not refresh:
        previous = _read_json(token_path(root))
        refresh = str(previous.get("refresh_token", "")).strip()
    if not refresh:
        raise YouTubeError("Google did not return a refresh token. Remove this app's access in the Google account and connect again.")
    channel = _mine(access)
    target = parse_channel_target(str(pending.get("wanted_url", "")))
    matches = channel_matches(target, channel)
    token_path(root).write_text(
        json.dumps(
            {
                "refresh_token": refresh,
                "access_token": access,
                "expires_at": time.time() + int(tokens.get("expires_in") or 3600) - 60,
                "wanted_url": target.raw,
                "matches": matches,
                "accepted": matches,
                "channel": channel,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    pending_path.unlink(missing_ok=True)
    return public_status(root)


def accept_connected_channel(root: Path) -> dict:
    token = _read_json(token_path(root))
    if not token.get("channel"):
        raise YouTubeError("Connect a channel before accepting it.")
    token["accepted"] = True
    token_path(root).write_text(json.dumps(token, indent=2), encoding="utf-8")
    return public_status(root)


def disconnect(root: Path) -> dict:
    path = token_path(root)
    if path.exists():
        path.unlink()
    pending = secrets_dir(root) / "pending.json"
    if pending.exists():
        pending.unlink()
    return public_status(root)


def upload_video(root: Path, video: Path, pack: dict, privacy: str = "unlisted") -> dict:
    """Upload one finished lesson to the connected channel."""
    if privacy not in PRIVACY:
        raise YouTubeError("Privacy must be public, unlisted, or private.")
    status = public_status(root)
    if not status["connected"]:
        raise YouTubeError("Connect the YouTube channel before uploading.")
    if not status["accepted"]:
        title = status["channel"]["title"] or "the signed-in channel"
        raise YouTubeError(
            f"The Google account owns {title}, which does not match the channel link. "
            "Accept that channel on the desk, or sign in with the account that owns the link."
        )
    if not video.exists():
        raise YouTubeError(f"The video file is missing: {video}")
    access = _access_token(root)
    title = _clip(str(pack.get("youtube_title") or video.stem), 100)
    description = _clip(str(pack.get("youtube_description") or ""), 4500)
    tags = [str(tag).strip() for tag in pack.get("tags") or [] if str(tag).strip()][:15]
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": EDUCATION_CATEGORY,
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    notify = "true" if privacy == "public" else "false"
    start = _request(
        "POST",
        f"{UPLOAD_START}?uploadType=resumable&part=snippet,status&notifySubscribers={notify}",
        access,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": "video/mp4",
            "X-Upload-Content-Length": str(video.stat().st_size),
        },
    )
    location = start["headers"].get("Location") or start["headers"].get("location")
    if not location:
        raise YouTubeError("YouTube did not open an upload. Check that the YouTube Data API is enabled.")
    uploaded = _put_file(location, video, access)
    video_id = str(uploaded.get("id", "")).strip()
    if not video_id:
        raise YouTubeError("YouTube accepted the file but did not return a video id.")
    return {
        "id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "title": title,
        "privacy": privacy,
    }


def parse_channel_target(value: str):
    text = " ".join(str(value or "").split())
    if not text:
        raise YouTubeError("Paste the YouTube channel link.")
    return _ChannelTarget.from_text(text)


def channel_matches(target, channel: dict) -> bool:
    channel_id = str(channel.get("id", ""))
    custom = str(channel.get("custom_url", "")).lstrip("@").casefold()
    title = " ".join(str(channel.get("title", "")).casefold().split())
    if target.channel_id:
        return target.channel_id == channel_id
    handle = target.handle.lstrip("@").casefold()
    if handle and handle in {custom, title.replace(" ", "")}:
        return True
    name = target.name.casefold()
    if name and name in {title, custom}:
        return True
    return False


class _ChannelTarget:
    def __init__(self, raw: str, channel_id: str = "", handle: str = "", name: str = ""):
        self.raw = raw
        self.channel_id = channel_id
        self.handle = handle
        self.name = name

    @classmethod
    def from_text(cls, text: str):
        raw = text
        if text.startswith("@"):
            return cls(raw, handle=text[1:])
        if re.fullmatch(r"UC[\w-]{20,}", text):
            return cls(raw, channel_id=text)
        if "://" not in text and "youtube" not in text.lower():
            return cls(raw, name=text)
        url = text if "://" in text else "https://" + text
        parsed = urlparse(url)
        host = parsed.netloc.lower().removeprefix("www.")
        if host not in {"youtube.com", "m.youtube.com", "youtu.be"}:
            raise YouTubeError("That link is not a YouTube channel.")
        parts = [part for part in parsed.path.split("/") if part]
        if not parts:
            raise YouTubeError("Paste the channel link, not the YouTube home page.")
        if parts[0].startswith("@"):
            return cls(raw, handle=urllib.parse.unquote(parts[0][1:]))
        if parts[0] == "channel" and len(parts) > 1:
            return cls(raw, channel_id=parts[1])
        if parts[0] in {"c", "user"} and len(parts) > 1:
            return cls(raw, name=urllib.parse.unquote(parts[1]).replace("+", " "))
        raise YouTubeError("Use a channel link such as https://www.youtube.com/@yourchannel")


def _mine(access: str) -> dict:
    payload = _request("GET", CHANNELS_URL, access)
    items = payload["json"].get("items") if isinstance(payload["json"], dict) else None
    if not items:
        raise YouTubeError("This Google account has no YouTube channel.")
    item = items[0]
    snippet = item.get("snippet") or {}
    thumbs = snippet.get("thumbnails") or {}
    thumb = (thumbs.get("default") or thumbs.get("medium") or {}).get("url", "")
    custom = str(snippet.get("customUrl", ""))
    return {
        "id": str(item.get("id", "")),
        "title": str(snippet.get("title", "")),
        "custom_url": custom,
        "thumbnail": str(thumb),
        "url": f"https://www.youtube.com/{custom}" if custom else f"https://www.youtube.com/channel/{item.get('id', '')}",
    }


def _access_token(root: Path) -> str:
    token = _read_json(token_path(root))
    access = str(token.get("access_token", "")).strip()
    if access and float(token.get("expires_at") or 0) > time.time():
        return access
    refresh = str(token.get("refresh_token", "")).strip()
    if not refresh:
        raise YouTubeError("Connect the YouTube channel again.")
    client = _require_client(root)
    fresh = _post_form(
        TOKEN_URL,
        {
            "client_id": client["client_id"],
            "client_secret": client["client_secret"],
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        },
    )
    access = str(fresh.get("access_token", "")).strip()
    if not access:
        raise YouTubeError("Google refused to refresh the channel connection. Connect it again.")
    token["access_token"] = access
    token["expires_at"] = time.time() + int(fresh.get("expires_in") or 3600) - 60
    token_path(root).write_text(json.dumps(token, indent=2), encoding="utf-8")
    return access


def _client_candidates(root: Path) -> list[Path]:
    home = Path.home()
    downloads = home / "Downloads"
    found = [
        root / "client_secret.json",
        downloads / "client_secret.json",
        downloads / "client_secret.json.json",
        home / "OneDrive" / "Desktop" / "shorts_bot" / "client_secret.json",
        home / "OneDrive" / "Desktop" / "shorts_bot - Copy" / "client_secret.json",
    ]
    if downloads.is_dir():
        found.extend(path for path in sorted(downloads.glob("client_secret*.json")) if path not in found)
    return found


def _require_client(root: Path) -> dict:
    client = _read_json(client_path(root))
    if not client.get("client_id") or not client.get("client_secret"):
        raise YouTubeError("Save the Google OAuth client before connecting the channel.")
    return client


def _client_from_file(path: Path) -> tuple[str, str]:
    if not path.exists():
        raise YouTubeError(f"Could not find the client file: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise YouTubeError("That client file is not valid JSON.") from exc
    block = raw.get("installed") or raw.get("web") or raw
    client_id = str(block.get("client_id", "")).strip()
    client_secret = str(block.get("client_secret", "")).strip()
    if not client_id or not client_secret:
        raise YouTubeError("That file has no client_id and client_secret.")
    return client_id, client_secret


def _post_form(url: str, fields: dict) -> dict:
    data = urllib.parse.urlencode(fields).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST")
    request.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise YouTubeError(_google_message(exc)) from exc
    except urllib.error.URLError as exc:
        raise YouTubeError(f"Could not reach Google: {exc.reason}") from exc


def _request(method: str, url: str, access: str, data: bytes | None = None, headers: dict | None = None) -> dict:
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Authorization", f"Bearer {access}")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
            payload = json.loads(raw.decode("utf-8")) if raw else {}
            return {"json": payload, "headers": dict(response.headers.items())}
    except urllib.error.HTTPError as exc:
        detail = _google_message(exc)
        if exc.code in {401, 403} and "quota" not in detail.lower():
            raise YouTubeError(detail) from exc
        raise YouTubeError(detail) from exc
    except urllib.error.URLError as exc:
        raise YouTubeError(f"Could not reach YouTube: {exc.reason}") from exc


def _put_file(url: str, video: Path, access: str) -> dict:
    parsed = urlparse(url)
    path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    size = video.stat().st_size
    connection = HTTPSConnection(parsed.netloc, timeout=600)
    try:
        connection.putrequest("PUT", path)
        connection.putheader("Authorization", f"Bearer {access}")
        connection.putheader("Content-Type", "video/mp4")
        connection.putheader("Content-Length", str(size))
        connection.endheaders()
        with video.open("rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                connection.send(chunk)
        response = connection.getresponse()
        raw = response.read()
    finally:
        connection.close()
    if response.status >= 400:
        raise YouTubeError(_message_from_body(raw, response.status))
    try:
        return json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise YouTubeError("YouTube returned an unreadable upload result.") from exc


def _google_message(exc: urllib.error.HTTPError) -> str:
    return _message_from_body(exc.read(), exc.code)


def _message_from_body(raw: bytes, status: int) -> str:
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return f"YouTube returned {status}."
    error = payload.get("error", payload)
    if isinstance(error, dict):
        message = str(error.get("message") or error.get("error_description") or "").strip()
        if message:
            return message
    return f"YouTube returned {status}."


def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return raw if isinstance(raw, dict) else {}


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"
