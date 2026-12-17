import base64
import hashlib
import json
import os
import stat
import threading
import urllib.parse
import urllib.request

import httpx
import pytest

from poe2advisor import auth


def test_pkce_challenge_is_s256_of_verifier():
    v = auth.make_verifier()
    assert len(v) >= 43  # >= 32 bytes of entropy
    expected = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    assert auth.challenge_for(v) == expected


def test_authorize_url_has_pkce_and_scopes():
    url = auth.authorize_url("myapp", "http://127.0.0.1:49152/callback", "st", "ch")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert q["client_id"] == ["myapp"]
    assert q["code_challenge_method"] == ["S256"]
    assert q["scope"] == ["account:profile account:characters"]
    assert q["redirect_uri"] == ["http://127.0.0.1:49152/callback"]


def test_refuses_pob_client_id(monkeypatch):
    monkeypatch.setenv("POE2_CLIENT_ID", "pob")
    with pytest.raises(auth.AuthError, match="another application"):
        auth.client_id()


def test_missing_client_id_points_to_fallback(monkeypatch):
    monkeypatch.delenv("POE2_CLIENT_ID", raising=False)
    with pytest.raises(auth.AuthError, match="poe2 import"):
        auth.client_id()


def test_user_agent_format(monkeypatch):
    monkeypatch.setenv("POE2_CONTACT", "me@example.com")
    assert auth.user_agent("myapp").startswith("OAuth myapp/")
    assert auth.user_agent("myapp").endswith("(contact: me@example.com)")


def test_file_token_store_is_0600(tmp_path):
    store = auth.TokenStore(tmp_path / ".tokens.json", use_keyring=False)
    t = auth.Tokens("a", "r", 123.0)
    store.save(t)
    assert stat.S_IMODE(os.stat(tmp_path / ".tokens.json").st_mode) == 0o600
    assert store.load() == t
    store.clear()
    assert store.load() is None


def test_tokens_expiry():
    t = auth.Tokens.from_response({"access_token": "a", "refresh_token": "r", "expires_in": 36000}, now=1000)
    assert not t.expired(now=1000)
    assert t.expired(now=1000 + 36000)


def _token_server(captured):
    def handler(request: httpx.Request) -> httpx.Response:
        form = dict(urllib.parse.parse_qsl(request.content.decode()))
        captured.append(form)
        return httpx.Response(200, json={
            "access_token": "AT", "refresh_token": "RT", "expires_in": 36000,
            "scope": "account:profile account:characters", "username": "Tester#0001",
        })
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_login_full_loopback_flow():
    captured = []
    http = _token_server(captured)
    seen = {}

    def fake_browser(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        seen.update(q)
        # Simulate GGG redirecting the browser back to our loopback server.
        cb = f"{q['redirect_uri']}?code=CODE123&state={q['state']}"
        threading.Thread(target=lambda: urllib.request.urlopen(cb).read(), daemon=True).start()

    tokens = auth.login(http, "myapp", open_browser=fake_browser, timeout=10)
    assert tokens.access_token == "AT" and tokens.username == "Tester#0001"
    form = captured[0]
    assert form["grant_type"] == "authorization_code" and form["code"] == "CODE123"
    assert form["client_id"] == "myapp"
    assert auth.challenge_for(form["code_verifier"]) == seen["code_challenge"]
    assert form["redirect_uri"] == seen["redirect_uri"]


def test_login_rejects_state_mismatch():
    http = _token_server([])

    def fake_browser(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        cb = f"{q['redirect_uri']}?code=X&state=WRONG"
        threading.Thread(target=lambda: urllib.request.urlopen(cb).read(), daemon=True).start()

    with pytest.raises(auth.AuthError, match="state mismatch"):
        auth.login(http, "myapp", open_browser=fake_browser, timeout=10)


def test_refresh_rotates_tokens():
    captured = []
    http = _token_server(captured)
    new = auth.refresh(http, "myapp", auth.Tokens("old", "oldRT", 0))
    assert captured[0] == {"client_id": "myapp", "grant_type": "refresh_token", "refresh_token": "oldRT"}
    assert new.refresh_token == "RT"
