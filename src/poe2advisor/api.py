"""Client for GGG's documented API (api.pathofexile.com), realm poe2.

Rate limiting follows https://www.pathofexile.com/developer/docs#ratelimits:
  X-Rate-Limit-Policy, X-Rate-Limit-Rules (e.g. "client,account"),
  X-Rate-Limit-<Rule>:       max_hits:period_s:penalty_s[,...]
  X-Rate-Limit-<Rule>-State: hits:period_s:active_restriction_s[,...]
  Retry-After on 429.
Public clients share one pool and repeated 4xx earn restrictions, so we stay one
request under each limit, never retry 4xx except one refresh on 401, and retry a
429 at most once after Retry-After.
"""
from __future__ import annotations

import time
import urllib.parse
from dataclasses import dataclass
from typing import Callable

import httpx

from . import auth

API_BASE = "https://api.pathofexile.com"
REALM = "poe2"


class ApiError(RuntimeError):
    pass


@dataclass
class Window:
    max_hits: int
    period: int
    penalty: int


@dataclass
class WindowState:
    hits: int
    period: int
    restricted: int


def _parse_triples(value: str) -> list[tuple[int, int, int]]:
    out = []
    for part in value.split(","):
        bits = part.strip().split(":")
        if len(bits) == 3 and all(b.strip().lstrip("-").isdigit() for b in bits):
            out.append(tuple(int(b) for b in bits))  # type: ignore[arg-type]
    return out


def wait_needed(headers: httpx.Headers) -> float:
    """Seconds to wait before the next request under the same policy."""
    if "retry-after" in headers:
        try:
            return float(headers["retry-after"])
        except ValueError:
            pass
    wait = 0.0
    rules = [r.strip() for r in headers.get("x-rate-limit-rules", "").split(",") if r.strip()]
    for rule in rules:
        limits = [Window(*t) for t in _parse_triples(headers.get(f"x-rate-limit-{rule}", ""))]
        states = [WindowState(*t) for t in _parse_triples(headers.get(f"x-rate-limit-{rule}-state", ""))]
        for lim, st in zip(limits, states):
            if st.restricted > 0:
                wait = max(wait, float(st.restricted))
            elif st.hits >= lim.max_hits - 1:
                # one hit of headroom: wait out the window rather than risk a 429
                wait = max(wait, float(lim.period))
    return wait


class PoeApi:
    def __init__(
        self,
        http: httpx.Client | None = None,
        store: auth.TokenStore | None = None,
        cid: str | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_wait: float = 120,
    ):
        self.cid = cid or auth.client_id()
        self.http = http or httpx.Client(timeout=30)
        self.http.headers["User-Agent"] = auth.user_agent(self.cid)
        self.store = store or auth.TokenStore()
        self.sleep = sleep
        self.max_wait = max_wait
        self._next_ok: dict[str, float] = {}

    def _token(self, force_refresh: bool = False) -> str:
        tokens = self.store.load()
        if not tokens:
            raise ApiError("not signed in; run `poe2 auth`")
        if force_refresh or tokens.expired():
            tokens = auth.refresh(self.http, self.cid, tokens)
            self.store.save(tokens)
        return tokens.access_token

    def _throttle(self, policy: str) -> None:
        delay = self._next_ok.get(policy, 0) - time.monotonic()
        if delay > 0:
            if delay > self.max_wait:
                raise ApiError(f"rate limited for {delay:.0f}s on {policy}; try later")
            self.sleep(delay)

    def get(self, path: str, policy: str) -> dict:
        refreshed = retried_429 = False
        while True:
            self._throttle(policy)
            resp = self.http.get(
                API_BASE + path,
                headers={"Authorization": f"Bearer {self._token(force_refresh=refreshed)}"},
            )
            wait = wait_needed(resp.headers)
            real_policy = resp.headers.get("x-rate-limit-policy", policy)
            if wait:
                self._next_ok[real_policy] = self._next_ok[policy] = time.monotonic() + wait
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 401 and not refreshed:
                refreshed = True
                continue
            if resp.status_code == 429 and not retried_429:
                retried_429 = True
                continue
            if resp.status_code == 403:
                raise ApiError("403: token lacks a scope (need account:characters); run `poe2 auth`")
            if resp.status_code == 404:
                raise ApiError(f"404: not found ({path})")
            raise ApiError(f"HTTP {resp.status_code} for {path}: {resp.text[:200]}")

    def profile(self) -> dict:
        return self.get("/profile", "profile")

    def characters(self) -> list[dict]:
        return self.get(f"/character/{REALM}", "character-list").get("characters", [])

    def character(self, name: str) -> dict:
        data = self.get(f"/character/{REALM}/{urllib.parse.quote(name)}", "character")
        if not data.get("character"):
            raise ApiError(f"character {name!r} not found on realm {REALM}")
        return data
