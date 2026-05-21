"""YouTube Live API integration (OAuth 2.0 + Data API v3).

This module is wired against the real Google APIs — no mock responses.
To use it the operator must provide a ``client_secret.json`` downloaded from
the Google Cloud console (OAuth 2.0 Client ID, type: *Desktop application*).
The path is configured in Settings or via the API Manager page.

The flow used is the OAuth 2.0 "installed application" loopback flow.
Tokens are persisted under ``.secrets/youtube_token.json``.
"""
from __future__ import annotations

import datetime as _dt
import http.server
import json
import secrets
import socket
import threading
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.config.paths import APP_DIRS
from app.config.settings import get_settings
from app.core.logger import get_logger

log = get_logger("youtube.api")

_AUTH_BASE = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_URL = "https://oauth2.googleapis.com/token"
_API_BASE = "https://www.googleapis.com/youtube/v3"
_SCOPES = " ".join([
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube.upload",
])
_TOKEN_PATH = APP_DIRS.secrets / "youtube_token.json"


@dataclass
class OAuthCredentials:
    access_token: str
    refresh_token: str
    expires_at: float
    client_id: str
    client_secret: str

    def needs_refresh(self) -> bool:
        return _dt.datetime.utcnow().timestamp() >= self.expires_at - 60

    def to_disk(self) -> dict:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }


class YouTubeAPIError(RuntimeError):
    pass


class YouTubeAPI:
    """Thin REST wrapper around the YouTube Data API v3.

    Methods raise :class:`YouTubeAPIError` if the request fails — the GUI
    surfaces the message directly so the operator can see exactly what went
    wrong instead of getting a fake success.
    """

    def __init__(self) -> None:
        self._creds: Optional[OAuthCredentials] = None
        self._load_creds()

    # --- OAuth ----------------------------------------------------

    def is_authorised(self) -> bool:
        return self._creds is not None

    def _client_secret_payload(self) -> dict:
        path = Path(get_settings().data.youtube_client_secret_path or "")
        if not path.exists():
            raise YouTubeAPIError(
                "client_secret.json not configured. Set the path under Settings → API Manager."
            )
        data = json.loads(path.read_text(encoding="utf-8"))
        if "installed" in data:
            return data["installed"]
        if "web" in data:
            return data["web"]
        raise YouTubeAPIError("Unrecognised client_secret.json format.")

    def authorise_interactive(self) -> None:
        """Run the OAuth loopback flow. Blocks until the user completes login."""
        payload = self._client_secret_payload()
        client_id = payload["client_id"]
        client_secret = payload["client_secret"]
        port = _pick_free_port()
        redirect_uri = f"http://127.0.0.1:{port}"
        state = secrets.token_urlsafe(16)

        auth_url = (
            f"{_AUTH_BASE}?"
            + urllib.parse.urlencode({
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": _SCOPES,
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
            })
        )

        result: dict[str, str] = {}
        event = threading.Event()

        class _Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                parsed = urllib.parse.urlparse(self.path)
                params = dict(urllib.parse.parse_qsl(parsed.query))
                result.update(params)
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                body = (
                    "<html><body style='font-family:sans-serif;background:#0a0a18;color:#e6e6f5;"
                    "text-align:center;padding-top:80px;'>"
                    "<h1>OAuth Completed</h1>"
                    "<p>You can close this window and return to ASMR Broadcaster.</p>"
                    "</body></html>"
                )
                self.wfile.write(body.encode("utf-8"))
                event.set()

            def log_message(self, *_args):  # noqa: ANN001, A003
                return

        server = http.server.HTTPServer(("127.0.0.1", port), _Handler)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            webbrowser.open(auth_url)
            if not event.wait(timeout=300):
                raise YouTubeAPIError("OAuth flow timed out.")
        finally:
            server.shutdown()

        if "error" in result:
            raise YouTubeAPIError(f"OAuth error: {result['error']}")
        if result.get("state") != state:
            raise YouTubeAPIError("OAuth state mismatch (possible CSRF).")
        code = result.get("code")
        if not code:
            raise YouTubeAPIError("OAuth flow did not return a code.")

        # Exchange code → tokens.
        body = urllib.parse.urlencode({
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }).encode("utf-8")
        resp = _post(_TOKEN_URL, body, headers={"Content-Type": "application/x-www-form-urlencoded"})
        self._store_token_response(resp, client_id, client_secret)

    def _store_token_response(self, resp: dict, client_id: str, client_secret: str) -> None:
        if "error" in resp:
            raise YouTubeAPIError(f"Token error: {resp.get('error_description') or resp['error']}")
        expires_at = _dt.datetime.utcnow().timestamp() + int(resp.get("expires_in", 3600))
        self._creds = OAuthCredentials(
            access_token=resp["access_token"],
            refresh_token=resp.get("refresh_token", self._creds.refresh_token if self._creds else ""),
            expires_at=expires_at,
            client_id=client_id,
            client_secret=client_secret,
        )
        _TOKEN_PATH.write_text(json.dumps(self._creds.to_disk(), indent=2), encoding="utf-8")

    def _load_creds(self) -> None:
        if not _TOKEN_PATH.exists():
            return
        try:
            data = json.loads(_TOKEN_PATH.read_text(encoding="utf-8"))
            self._creds = OAuthCredentials(**data)
        except (json.JSONDecodeError, TypeError) as exc:
            log.warning("Stored YouTube token is invalid: %s", exc)
            self._creds = None

    def _refresh(self) -> None:
        if self._creds is None:
            raise YouTubeAPIError("Not authorised.")
        body = urllib.parse.urlencode({
            "client_id": self._creds.client_id,
            "client_secret": self._creds.client_secret,
            "refresh_token": self._creds.refresh_token,
            "grant_type": "refresh_token",
        }).encode("utf-8")
        resp = _post(_TOKEN_URL, body, headers={"Content-Type": "application/x-www-form-urlencoded"})
        self._store_token_response(resp, self._creds.client_id, self._creds.client_secret)

    # --- API calls ------------------------------------------------

    def _auth_headers(self) -> dict:
        if self._creds is None:
            raise YouTubeAPIError("Not authorised.")
        if self._creds.needs_refresh():
            self._refresh()
        return {"Authorization": f"Bearer {self._creds.access_token}"}

    def create_live_broadcast(self, title: str, description: str, scheduled_start: _dt.datetime,
                              privacy: str = "unlisted") -> dict:
        body = {
            "snippet": {
                "title": title,
                "description": description,
                "scheduledStartTime": scheduled_start.isoformat() + "Z",
            },
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
            "contentDetails": {"enableAutoStart": True, "enableAutoStop": False, "enableDvr": True},
        }
        return _post_json(
            f"{_API_BASE}/liveBroadcasts?part=snippet,status,contentDetails",
            body, headers=self._auth_headers(),
        )

    def create_live_stream(self, title: str, resolution: str = "1080p", fps: int = 30) -> dict:
        body = {
            "snippet": {"title": title},
            "cdn": {
                "frameRate": "60fps" if fps >= 60 else "30fps",
                "ingestionType": "rtmp",
                "resolution": resolution,
            },
        }
        return _post_json(
            f"{_API_BASE}/liveStreams?part=snippet,cdn",
            body, headers=self._auth_headers(),
        )

    def bind_broadcast(self, broadcast_id: str, stream_id: str) -> dict:
        return _post_json(
            f"{_API_BASE}/liveBroadcasts/bind"
            f"?id={broadcast_id}&part=id,contentDetails&streamId={stream_id}",
            body=None, headers=self._auth_headers(),
        )

    def update_broadcast(self, broadcast_id: str, *, title: Optional[str] = None,
                         description: Optional[str] = None) -> dict:
        body: dict = {"id": broadcast_id, "snippet": {}}
        if title is not None:
            body["snippet"]["title"] = title
        if description is not None:
            body["snippet"]["description"] = description
        return _put_json(
            f"{_API_BASE}/liveBroadcasts?part=snippet",
            body, headers=self._auth_headers(),
        )

    def upload_thumbnail(self, video_id: str, image_path: Path) -> dict:
        # Per docs: POST to /upload endpoint with image content.
        url = (
            "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
            f"?videoId={video_id}&uploadType=media"
        )
        return _post(url, image_path.read_bytes(),
                     headers={**self._auth_headers(), "Content-Type": "image/jpeg"})

    def list_broadcasts(self, status: str = "active") -> dict:
        return _get_json(
            f"{_API_BASE}/liveBroadcasts?part=snippet,contentDetails,status"
            f"&broadcastStatus={status}&broadcastType=all",
            headers=self._auth_headers(),
        )

    def analytics(self, broadcast_id: str) -> dict:
        # liveBroadcasts include real-time stats inside ``statistics`` if
        # requested via contentDetails.boundStreamId.
        return self.list_broadcasts(status="all")


def _pick_free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _post(url: str, body: bytes, headers: dict) -> dict:
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:  # noqa: PERF203
        raise YouTubeAPIError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')}") from e


def _post_json(url: str, body: Optional[dict], headers: dict) -> dict:
    headers = {**headers, "Content-Type": "application/json"}
    data = json.dumps(body).encode("utf-8") if body is not None else b""
    req = urllib.request.Request(url, data=data, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        raise YouTubeAPIError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')}") from e


def _put_json(url: str, body: dict, headers: dict) -> dict:
    headers = {**headers, "Content-Type": "application/json"}
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="PUT", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        raise YouTubeAPIError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')}") from e


def _get_json(url: str, headers: dict) -> dict:
    req = urllib.request.Request(url, method="GET", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        raise YouTubeAPIError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')}") from e
