"""Fetch a character from GGG's API, keep the raw JSON, and turn it into a build snapshot."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from . import build as buildmod
from .api import ApiError, PoeApi
from .paths import CHARACTERS
from .pob import Pob


def default_character() -> str | None:
    return os.environ.get("POE2_CHARACTER") or None


def save_raw(name: str, data: dict, root: Path = CHARACTERS) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    d = root / buildmod._safe(name)
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{stamp}.json"
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


def sync(api: PoeApi, pob: Pob, name: str | None = None) -> tuple[buildmod.Build, Path]:
    chars = api.characters()
    name = name or default_character()
    if not name:
        current = [c for c in chars if c.get("current")]
        if not current:
            raise ApiError("no character given and none marked current; pass a name")
        name = current[0]["name"]
    match = [c for c in chars if c.get("name", "").lower() == name.lower()]
    if not match:
        names = ", ".join(c.get("name", "?") for c in chars)
        raise ApiError(f"{name!r} is not on this account (poe2). Characters: {names}")
    raw = api.character(match[0]["name"])
    raw_path = save_raw(match[0]["name"], raw)
    b = buildmod.from_character_json(pob, json.dumps(raw), source="oauth")
    return b, raw_path
