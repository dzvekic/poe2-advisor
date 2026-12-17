"""GGG OAuth 2.1 for a *public* client: Authorization Code + PKCE (S256).

Per https://www.pathofexile.com/developer/docs/authorization:
- public clients use a loopback redirect; we register 127.0.0.1:49152-49154/callback
- auth codes expire after 30 s, so the code is exchanged immediately
- public tokens: access 10 h, refresh 7 days; refresh tokens rotate and the
  replacement keeps the original expiry, so a fresh login is needed weekly.
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import secrets
import stat
import time
import urllib.parse
import webbrowser
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

from . import __version__
from .paths import DATA

AUTHORIZE_URL = "https://www.pathofexile.com/oauth/authorize"
TOKEN_URL = "https://www.pathofexile.com/oauth/token"
SCOPES = ("account:profile", "account:characters")
REDIRECT_PORTS = (49152, 49153, 49154)
REDIRECT_PATH = "/callback"
KEYRING_SERVICE = "poe2-advisor"
TOKEN_FILE = DATA / ".tokens.json"
FORBIDDEN_CLIENT_IDS = {"pob"}


class AuthError(RuntimeError):
    pass


def client_id() -> str:
    cid = os.environ.get("POE2_CLIENT_ID", "").strip()
    if not cid:
        raise AuthError(
            "POE2_CLIENT_ID is not set. GGG must register your own public client first "
            "(see docs/GGG_APP_REGISTRATION.md). Until then use `poe2 import <PoB code>`."
        )
    if cid.lower() in FORBIDDEN_CLIENT_IDS:
        raise AuthError("Refusing to use another application's client_id.")
    return cid


def user_agent(cid: str) -> str:
    contact = os.environ.get("POE2_CONTACT", "").strip()
    if not contact:
        raise AuthError("POE2_CONTACT is not set (GGG requires a contact in the User-Agent).")
    return f"OAuth {cid}/{__version__} (contact: {contact})"


# ---------------------------------------------------------------- PKCE

def make_verifier() -> str:
    # 64 random bytes -> 86 url-safe chars; RFC 7636 wants >= 32 bytes of entropy.
    return secrets.token_urlsafe(64)


def challenge_for(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def authorize_url(cid: str, redirect_uri: str, state: str, challenge: str) -> str:
    q = {
        "client_id": cid,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": state,
        "redirect_uri": redirect_uri,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTHORIZE_URL}?{urllib.parse.urlencode(q, quote_via=urllib.parse.quote)}"


# ---------------------------------------------------------------- tokens

@dataclass
class Tokens:
    access_token: str
    refresh_token: str
    expires_at: float  # epoch seconds for the access token
    scope: str = ""
    username: str = ""

    @classmethod
    def from_response(cls, data: dict, now: float | None = None) -> "Tokens":
        now = time.time() if now is None else now
        return cls(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", ""),
            expires_at=now + float(data.get("expires_in", 0)),
            scope=data.get("scope", ""),
            username=data.get("username", ""),
        )

    def expired(self, now: float | None = None, margin: float = 60) -> bool:
        return (time.time() if now is None else now) >= self.expires_at - margin


class TokenStore:
    """OS keychain via `keyring`; falls back to data/.tokens.json with 0600."""

    def __init__(self, path: Path = TOKEN_FILE, use_keyring: bool = True):
        self.path = path
        self._kr = None
        if use_keyring:
            try:
                import keyring
                from keyring.backends.fail import Keyring as FailKeyring
                if not isinstance(keyring.get_keyring(), FailKeyring):
                    self._kr = keyring
            except Exception:
                self._kr = None

    def load(self) -> Tokens | None:
        raw = None
        if self._kr:
            raw = self._kr.get_password(KEYRING_SERVICE, "tokens")
        elif self.path.exists():
            raw = self.path.read_text(encoding="utf-8")
        return Tokens(**json.loads(raw)) if raw else None

    def save(self, tokens: Tokens) -> None:
        raw = json.dumps(asdict(tokens))
        if self._kr:
            self._kr.set_password(KEYRING_SERVICE, "tokens", raw)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(raw)
        os.chmod(self.path, stat.S_IRUSR | stat.S_IWUSR)

    def clear(self) -> None:
        if self._kr:
            try:
                self._kr.delete_password(KEYRING_SERVICE, "tokens")
            except Exception:
                pass
        self.path.unlink(missing_ok=True)


def exchange_code(http: httpx.Client, cid: str, code: str, redirect_uri: str, verifier: str) -> Tokens:
    resp = http.post(TOKEN_URL, data={
        "client_id": cid,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "scope": " ".join(SCOPES),
        "code_verifier": verifier,
    })
    if resp.status_code != 200:
        raise AuthError(f"token exchange failed: HTTP {resp.status_code} {resp.text[:200]}")
    return Tokens.from_response(resp.json())


def refresh(http: httpx.Client, cid: str, tokens: Tokens) -> Tokens:
    if not tokens.refresh_token:
        raise AuthError("no refresh token; run `poe2 auth`")
    resp = http.post(TOKEN_URL, data={
        "client_id": cid,
        "grant_type": "refresh_token",
        "refresh_token": tokens.refresh_token,
    })
    if resp.status_code != 200:
        raise AuthError(
            f"refresh failed (HTTP {resp.status_code}); public refresh tokens last 7 days, run `poe2 auth`"
        )
    return Tokens.from_response(resp.json())


# ---------------------------------------------------------------- loopback login

class _CallbackHandler(http.server.BaseHTTPRequestHandler):
    result: dict = {}

    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != REDIRECT_PATH:
            self.send_response(404)
            self.end_headers()
            return
        params = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
        type(self).result.update(params)
        ok = "code" in params
        self.send_response(200 if ok else 400)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(
            b"poe2-advisor: signed in, you can close this tab." if ok
            else b"poe2-advisor: sign-in failed, see the terminal."
        )

    def log_message(self, *args):  # silence
        pass


def _bind_loopback() -> tuple[http.server.HTTPServer, int]:
    for port in REDIRECT_PORTS:
        try:
            return http.server.HTTPServer(("127.0.0.1", port), _CallbackHandler), port
        except OSError:
            continue
    raise AuthError(f"ports {REDIRECT_PORTS} are all busy")


def login(http: httpx.Client, cid: str, open_browser=webbrowser.open, timeout: float = 300) -> Tokens:
    server, port = _bind_loopback()
    redirect_uri = f"http://127.0.0.1:{port}{REDIRECT_PATH}"
    verifier = make_verifier()
    state = secrets.token_urlsafe(24)
    _CallbackHandler.result = {}
    url = authorize_url(cid, redirect_uri, state, challenge_for(verifier))

    server.timeout = 1
    deadline = time.time() + timeout
    print(f"Opening GGG consent page. If no browser opens, visit:\n{url}")
    open_browser(url)
    try:
        while not _CallbackHandler.result and time.time() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    res = _CallbackHandler.result
    if not res:
        raise AuthError("timed out waiting for the GGG redirect")
    if res.get("error"):
        raise AuthError(f"GGG returned {res['error']}: {res.get('error_description', '')}")
    if not secrets.compare_digest(res.get("state", ""), state):
        raise AuthError("OAuth state mismatch; aborting")
    return exchange_code(http, cid, res["code"], redirect_uri, verifier)
