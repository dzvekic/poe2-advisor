"""Normalized build: every source (OAuth sync, character JSON, PoB code,
screenshot) ends up as the same object, saved under data/builds/<name>/."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import pobcode
from .paths import BUILDS
from .pob import Pob

# The headline stats we keep in every snapshot; full PoB output stays in the XML.
SUMMARY_STATS = [
    "CombinedDPS", "TotalDPS", "TotalDotDPS", "Life", "EnergyShield", "Mana",
    "Spirit", "SpiritUnreserved", "Str", "Dex", "Int",
    "FireResist", "ColdResist", "LightningResist", "ChaosResist",
    "FireResistOverCap", "ColdResistOverCap", "LightningResistOverCap", "ChaosResistOverCap",
    "Armour", "Evasion", "BlockChance", "TotalEHP",
]


@dataclass
class Build:
    name: str
    source: str  # "oauth" | "character_json" | "pob_code" | "screenshot"
    captured_at: str
    class_name: str | None
    ascendancy: str | None
    level: int | None
    main_skill: str | None
    stats: dict[str, float] = field(default_factory=dict)
    nodes: dict[str, dict] = field(default_factory=dict)  # node id -> {name, type, ascendancy}
    verified: bool = True  # False for screenshot-derived builds
    xml: str = field(default="", repr=False)

    @property
    def code(self) -> str:
        return pobcode.encode(self.xml)

    def save(self, root: Path = BUILDS) -> Path:
        stamp = self.captured_at.replace(":", "").replace("-", "")
        d = root / _safe(self.name)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{stamp}.xml").write_text(self.xml, encoding="utf-8")
        meta = asdict(self)
        meta.pop("xml")
        meta["code"] = self.code
        path = d / f"{stamp}.json"
        path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return path


def load(meta_path: Path) -> Build:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.pop("code", None)
    meta["xml"] = meta_path.with_suffix(".xml").read_text(encoding="utf-8")
    return Build(**meta)


def snapshots(name: str, root: Path = BUILDS) -> list[Path]:
    """Snapshot metadata files for a build, oldest first."""
    return sorted((root / _safe(name)).glob("*.json"))


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name) or "build"


def _from_summary(pob: Pob, summary: dict, name: str, source: str) -> Build:
    out = summary.get("output", {})
    asc = summary.get("ascendClassName")
    return Build(
        name=name,
        source=source,
        captured_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        class_name=summary.get("className"),
        ascendancy=None if asc in (None, "None") else asc,
        level=summary.get("level"),
        main_skill=summary.get("mainSkill"),
        stats={k: out[k] for k in SUMMARY_STATS if k in out},
        nodes=summary.get("nodes") or {},
        xml=pob.save_xml(),
    )


def from_pob_code(pob: Pob, code: str, name: str = "imported") -> Build:
    summary = pob.load_xml(pobcode.decode(code), name)
    return _from_summary(pob, summary, name, "pob_code")


def from_character_json(pob: Pob, text: str, source: str = "character_json") -> Build:
    data = json.loads(text)
    char = data.get("character", data)
    summary = pob.load_character_json(json.dumps(char))
    return _from_summary(pob, summary, char.get("name", "character"), source)
