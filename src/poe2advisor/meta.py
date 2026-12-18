"""Meta cache (poe.ninja builds) and current-patch guide notes.

poe.ninja's builds API is not for third-party use, so nothing here fetches it.
Claude reads the public builds page in a browser when Jack asks (human pace),
extracts the sidebar with tools/poe_ninja_extract.js and stores it with
`poe2 meta save`. Entries are reused for 24 hours.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from .paths import DATA

META = DATA / "meta"
GUIDES = DATA / "guides"
TTL = 24 * 3600
NINJA = "https://poe.ninja/poe2/builds"


def league_slug(league: str) -> str:
    return re.sub(r"[^a-z0-9]", "", league.lower())


def url_for(league: str, cls: str | None = None, skill: str | None = None) -> str:
    params = []
    if cls:
        params.append(f"class={quote(cls)}")
    if skill:
        params.append(f"skills={quote(skill)}")
    return f"{NINJA}/{league_slug(league)}" + ("?" + "&".join(params) if params else "")


def cache_path(league: str, cls: str | None, skill: str | None) -> Path:
    key = "-".join(x for x in (cls or "all", skill or "all")).lower().replace(" ", "_")
    return META / league_slug(league) / f"{key}.json"


def load(league: str, cls: str | None = None, skill: str | None = None, ttl: float = TTL) -> dict | None:
    p = cache_path(league, cls, skill)
    if not p.exists():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    data["age_hours"] = (time.time() - data["fetched_epoch"]) / 3600
    data["fresh"] = data["age_hours"] * 3600 < ttl
    return data


def save(league: str, cls: str | None, skill: str | None, extracted: dict) -> Path:
    if not isinstance(extracted.get("sections"), dict) or not extracted["sections"]:
        raise ValueError("extracted data has no sections; re-run tools/poe_ninja_extract.js on the builds page")
    p = cache_path(league, cls, skill)
    p.parent.mkdir(parents=True, exist_ok=True)
    now = time.time()
    p.write_text(json.dumps({
        "league": league, "class": cls, "skill": skill, "url": url_for(league, cls, skill),
        "fetched_at": datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fetched_epoch": now, "source": "poe.ninja builds page, read in a browser",
        "sample_size": extracted.get("sample_size"), "sections": extracted["sections"],
    }, indent=2), encoding="utf-8")
    return p


def render(data: dict, top: int = 10) -> str:
    lines = [f"{data.get('class') or 'All classes'}"
             + (f" / {data['skill']}" if data.get("skill") else "")
             + f" - {data['league']} - {data.get('sample_size') or '?'} characters (poe.ninja, {data['fetched_at']},"
             f" {data['age_hours']:.1f} h old)"]
    for name, rows in data["sections"].items():
        if rows:
            lines.append(f"{name.replace('_', ' ').title()}: " + ", ".join(f"{r['name']} {r['pct']:g}%" for r in rows[:top]))
    return "\n".join(lines)


# ---------------------------------------------------------------- guides

def guide_path(archetype: str) -> Path:
    return GUIDES / (re.sub(r"[^a-z0-9]+", "-", archetype.lower()).strip("-") + ".json")


def save_guides(archetype: str, patch: str, entries: list[dict]) -> Path:
    """entries: [{title, url, source, patch, updated, summary, setup}]"""
    for e in entries:
        for k in ("title", "url", "patch", "updated", "summary"):
            if not e.get(k):
                raise ValueError(f"guide entry missing {k!r}: {e.get('title') or e}")
    kept = [e for e in entries if str(e["patch"]) == str(patch)]
    p = guide_path(archetype)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"archetype": archetype, "patch": patch,
                             "saved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                             "saved_epoch": time.time(), "guides": kept,
                             "discarded_stale": [e["title"] for e in entries if e not in kept]}, indent=2),
                 encoding="utf-8")
    return p


def load_guides(archetype: str) -> dict | None:
    p = guide_path(archetype)
    if not p.exists():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    data["age_days"] = (time.time() - data["saved_epoch"]) / 86400
    return data
