"""What changed between two build snapshots: gear, skills/supports, passives, stats."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .build import Build


def _items(xml: str) -> dict[str, list[str]]:
    """Slot name -> item text lines (rarity/name/base/mods) for the active item set."""
    root = ET.fromstring(xml)
    items_el = root.find("Items")
    if items_el is None:
        return {}
    by_id = {it.get("id"): [ln.strip() for ln in (it.text or "").strip().splitlines() if ln.strip()]
             for it in items_el.findall("Item")}
    active = items_el.get("activeItemSet", "1")
    out: dict[str, list[str]] = {}
    for item_set in items_el.findall("ItemSet"):
        if item_set.get("id") != active:
            continue
        for slot in item_set.findall("Slot"):
            iid = slot.get("itemId", "0")
            if iid != "0" and iid in by_id:
                out[slot.get("name", "?")] = by_id[iid]
    return out


def _item_label(lines: list[str]) -> str:
    # PoB item text: "Rarity: X", name, [base], then "Key: value" metadata and mods.
    # Name/base lines come before the first metadata line.
    head = []
    for ln in lines[1:] if lines and lines[0].startswith("Rarity:") else lines:
        if ":" in ln:
            break
        head.append(ln)
    return " / ".join(head[:2]) if head else "?"


def _skills(xml: str) -> dict[str, list[str]]:
    """Active gem name -> ["Support (lvl)", ...] for the active skill set."""
    root = ET.fromstring(xml)
    skills_el = root.find("Skills")
    if skills_el is None:
        return {}
    active = skills_el.get("activeSkillSet", "1")
    out: dict[str, list[str]] = {}
    for sset in skills_el.findall("SkillSet"):
        if sset.get("id") != active:
            continue
        for skill in sset.findall("Skill"):
            if skill.get("source"):  # item-granted default attacks etc.
                continue
            gems = skill.findall("Gem")
            if not gems:
                continue
            actives = [g for g in gems if "Support" not in (g.get("skillId") or "")]
            supports = [g for g in gems if "Support" in (g.get("skillId") or "")]
            head = actives[0] if actives else gems[0]
            key = f"{head.get('nameSpec')} ({head.get('level')})"
            out[key] = sorted(f"{g.get('nameSpec')} ({g.get('level')})" for g in supports)
    return out


@dataclass
class BuildDiff:
    old_at: str
    new_at: str
    level: tuple[int | None, int | None]
    gear: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    nodes_added: list[str] = field(default_factory=list)
    nodes_removed: list[str] = field(default_factory=list)
    stats: dict[str, tuple[float, float]] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not (self.gear or self.skills or self.nodes_added or self.nodes_removed
                    or self.stats or self.level[0] != self.level[1])

    def render(self) -> str:
        lines = [f"{self.old_at} -> {self.new_at}"]
        if self.level[0] != self.level[1]:
            lines.append(f"Level: {self.level[0]} -> {self.level[1]}")
        for title, rows in (("Gear", self.gear), ("Skills", self.skills)):
            if rows:
                lines.append(f"{title}:")
                lines += [f"  {r}" for r in rows]
        if self.nodes_added or self.nodes_removed:
            lines.append("Passives:")
            lines += [f"  + {n}" for n in self.nodes_added]
            lines += [f"  - {n}" for n in self.nodes_removed]
        if self.stats:
            lines.append("Stats:")
            for k, (a, b) in self.stats.items():
                pct = f" ({(b - a) / abs(a) * 100:+.1f}%)" if a else ""
                lines.append(f"  {k}: {a:,.1f} -> {b:,.1f}{pct}")
        if self.empty:
            lines.append("No changes.")
        return "\n".join(lines)


def _node_label(nid: str, info: dict) -> str:
    name = info.get("name") or nid
    kind = info.get("type")
    return f"{name} [{kind}]" if kind in ("Notable", "Keystone") else name


def diff(old: Build, new: Build, rel_tol: float = 1e-6) -> BuildDiff:
    d = BuildDiff(old.captured_at, new.captured_at, (old.level, new.level))

    oi, ni = _items(old.xml), _items(new.xml)
    for slot in sorted(set(oi) | set(ni)):
        a, b = oi.get(slot), ni.get(slot)
        if a == b:
            continue
        if a is None:
            d.gear.append(f"{slot}: + {_item_label(b)}")
        elif b is None:
            d.gear.append(f"{slot}: - {_item_label(a)}")
        elif _item_label(a) != _item_label(b):
            d.gear.append(f"{slot}: {_item_label(a)} -> {_item_label(b)}")
        else:
            gone = [m for m in a if m not in b]
            came = [m for m in b if m not in a]
            d.gear.append(f"{slot}: {_item_label(b)} mods changed: -{gone} +{came}")

    os_, ns = _skills(old.xml), _skills(new.xml)
    for skill in sorted(set(os_) | set(ns)):
        a, b = os_.get(skill), ns.get(skill)
        if a == b:
            continue
        if a is None:
            d.skills.append(f"+ {skill}: {', '.join(b) or 'no supports'}")
        elif b is None:
            d.skills.append(f"- {skill}")
        else:
            gone = [s for s in a if s not in b]
            came = [s for s in b if s not in a]
            d.skills.append(f"{skill}: supports -{gone} +{came}")

    d.nodes_added = sorted(_node_label(i, new.nodes[i]) for i in set(new.nodes) - set(old.nodes))
    d.nodes_removed = sorted(_node_label(i, old.nodes[i]) for i in set(old.nodes) - set(new.nodes))

    for k in sorted(set(old.stats) | set(new.stats)):
        a, b = old.stats.get(k, 0.0), new.stats.get(k, 0.0)
        if abs(b - a) > rel_tol * max(1.0, abs(a)):
            d.stats[k] = (a, b)
    return d
