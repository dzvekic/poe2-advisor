import time

import httpx
import pytest

from poe2advisor import api, auth


def H(**kw):
    return httpx.Headers({k.replace("_", "-"): v for k, v in kw.items()})


def test_wait_needed_parses_rules():
    h = H(x_rate_limit_rules="client,account",
          x_rate_limit_client="10:10:60,30:300:600", x_rate_limit_client_state="2:10:0,5:300:0",
          x_rate_limit_account="5:60:120", x_rate_limit_account_state="4:60:0")
    assert api.wait_needed(h) == 60  # account at max-1 -> wait out its 60s window


def test_wait_needed_active_restriction_and_retry_after():
    assert api.wait_needed(H(x_rate_limit_rules="ip", x_rate_limit_ip="5:10:60",
                             x_rate_limit_ip_state="5:10:42")) == 42
    assert api.wait_needed(H(retry_after="7")) == 7


def test_wait_needed_no_headers():
    assert api.wait_needed(H()) == 0


class MemStore(auth.TokenStore):
    def __init__(self, tokens):
        self.tokens = tokens

    def load(self):
        return self.tokens

    def save(self, tokens):
        self.tokens = tokens


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("POE2_CLIENT_ID", "myapp")
    monkeypatch.setenv("POE2_CONTACT", "me@example.com")


def make_api(handler, tokens=None, sleeps=None):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    store = MemStore(tokens or auth.Tokens("AT", "RT", time.time() + 3600))
    return api.PoeApi(http=http, store=store, sleep=(sleeps.append if sleeps is not None else lambda s: None))


def test_characters_uses_poe2_realm_bearer_and_user_agent(env):
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={"characters": [{"name": "BigggDdmg", "class": "Titan"}]})

    chars = make_api(handler).characters()
    assert chars[0]["name"] == "BigggDdmg"
    assert seen[0].url.path == "/character/poe2"
    assert seen[0].headers["authorization"] == "Bearer AT"
    assert seen[0].headers["user-agent"].startswith("OAuth myapp/")


def test_401_refreshes_once_then_succeeds(env):
    calls = []

    def handler(req):
        if req.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "NEW", "refresh_token": "RT2", "expires_in": 36000})
        calls.append(req.headers["authorization"])
        if len(calls) == 1:
            return httpx.Response(401)
        return httpx.Response(200, json={"character": {"name": "X"}})

    a = make_api(handler)
    assert a.character("X")["character"]["name"] == "X"
    assert calls == ["Bearer AT", "Bearer NEW"]
    assert a.store.tokens.refresh_token == "RT2"


def test_429_waits_retry_after_then_retries_once(env):
    n = {"c": 0}
    sleeps = []

    def handler(req):
        n["c"] += 1
        if n["c"] == 1:
            return httpx.Response(429, headers={"Retry-After": "3", "X-Rate-Limit-Policy": "character"})
        return httpx.Response(200, json={"characters": []})

    assert make_api(handler, sleeps=sleeps).characters() == []
    assert len(sleeps) == 1 and 2.5 < sleeps[0] <= 3


def test_repeated_429_gives_up(env):
    a = make_api(lambda req: httpx.Response(429, headers={"Retry-After": "1"}))
    with pytest.raises(api.ApiError, match="429"):
        a.characters()


def test_403_explains_scope(env):
    with pytest.raises(api.ApiError, match="scope"):
        make_api(lambda req: httpx.Response(403)).characters()


def test_expired_token_refreshed_before_request(env):
    seen = []

    def handler(req):
        if req.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "FRESH", "refresh_token": "RT2", "expires_in": 36000})
        seen.append(req.headers["authorization"])
        return httpx.Response(200, json={"characters": []})

    make_api(handler, tokens=auth.Tokens("STALE", "RT", 0)).characters()
    assert seen == ["Bearer FRESH"]
