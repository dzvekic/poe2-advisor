"""Offline knowledge base built from Path of Building's PoE2 data.

`build()` runs lua/export_kb.lua inside headless PoB, writes kb/data/*.json,
renders markdown cards to kb/cards/, and returns a changelog against the
previous export. Generated files are gitignored: rebuild with `poe2 update-data`.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .paths import POB_DIR, POB_SRC, ROOT
from .pob import find_luajit

KB = ROOT / "kb"
KB_DATA = KB / "data"
CARDS = KB / "cards"
EXPORTER = ROOT / "lua" / "export_kb.lua"
FILES = ("gems.json", "uniques.json", "bases.json", "mods.json", "tree.json")


# ---------------------------------------------------------------- export

def pob_commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(POB_DIR), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def export(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, KB_OUT=str(out_dir),
               LUA_PATH="../runtime/lua/?.lua;../runtime/lua/?/init.lua;./?.lua;;")
    env.pop("CI", None)
    proc = subprocess.run([find_luajit(), str(EXPORTER)], cwd=POB_SRC, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=900)
    if "@@DONE" not in proc.stdout:
        raise RuntimeError("KB export failed:\n" + (proc.stdout + proc.stderr)[-2000:])


def load(name: str, root: Path = KB_DATA):
    path = root / name
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: run `poe2 update-data` first")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- cards

def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "unnamed"


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:g}"
    if isinstance(v, dict):
        return ", ".join(f"{k} {_fmt(x)}" for k, x in v.items())
    return str(v)


def _level_rows(ge: dict) -> list[str]:
    levels = ge.get("levels") or {}
    cols = [("levelRequirement", "Req lvl"), ("cost", "Cost"), ("manaMultiplier", "Cost mult %"),
            ("spiritReservationFlat", "Spirit"), ("reservationMultiplier", "Reservation mult"),
            ("baseMultiplier", "Dmg mult"), ("damageEffectiveness", "Effectiveness"),
            ("critChance", "Crit %"), ("cooldown", "Cooldown s"), ("storedUses", "Uses")]
    present = [(k, label) for k, label in cols if any(k in l for l in levels.values())]
    if not present:
        return []
    rows = ["| Level | " + " | ".join(l for _, l in present) + " |",
            "|---|" + "---|" * len(present)]
    for lvl in sorted(levels, key=int):
        l = levels[lvl]
        rows.append(f"| {lvl} | " + " | ".join(_fmt(l.get(k)) for k, _ in present) + " |")
    return rows


def gem_card(g: dict) -> str:
    ge = g.get("grantedEffect") or {}
    attr = {"Str": g.get("reqStr"), "Dex": g.get("reqDex"), "Int": g.get("reqInt")}
    lines = [f"# {g['name']}", "",
             f"- **Type:** {g.get('gemType', '?')}{' (support)' if ge.get('support') and g.get('gemType') != 'Support' else ''}",
             f"- **Tier:** {g.get('tier', '?')}",
             f"- **Tags:** {g.get('tagString') or ', '.join(g.get('tags', []))}",
             f"- **Colour:** {ge.get('color', '?')} (attribute weighting " + ", ".join(
                 f"{k} {v}" for k, v in attr.items() if v) + ")"]
    if g.get("gemFamily"):
        lines.append(f"- **Family:** {g['gemFamily']} (one support per family on a skill)")
    if g.get("weaponRequirements"):
        lines.append(f"- **Weapons:** {g['weaponRequirements']}")
    if ge.get("skillTypes"):
        lines.append(f"- **Skill types:** {', '.join(ge['skillTypes'])}")
    if ge.get("support"):
        lines.append(f"- **Supports skills with:** {' '.join(ge.get('requireSkillTypes') or []) or 'any'}")
        if ge.get("excludeSkillTypes"):
            lines.append(f"- **Cannot support:** {' '.join(ge['excludeSkillTypes'])}")
        if ge.get("addSkillTypes"):
            lines.append(f"- **Adds types:** {', '.join(ge['addSkillTypes'])}")
    if ge.get("castTime"):
        lines.append(f"- **Base use time:** {ge['castTime']} s")
    lines.append(f"- **Max natural level:** {g.get('naturalMaxLevel', '?')}")
    lines += ["", f"Source: PoB `Data/Gems.lua` `{g['id']}`, skill `{ge.get('id', '?')}`.", ""]
    if ge.get("description"):
        lines += [ge["description"], ""]
    rows = _level_rows(ge)
    if rows:
        lines += ["## Levels", ""] + rows + [""]
    maxl = str(g.get("naturalMaxLevel") or 1)
    for ss in ge.get("statSets") or []:
        title = ss.get("label") or g["name"]
        lines.append(f"## {title}")
        lv = ss.get("levels") or {}
        for lvl in dict.fromkeys(["1", maxl]):
            text = (lv.get(lvl) or {}).get("text") or []
            if text:
                lines.append(f"**Level {lvl}:**")
                lines += [f"- {t.replace(chr(10), ' ')}" for t in text]
        lines.append("")
    return "\n".join(lines)


def node_card(n: dict) -> str:
    kind = "Keystone" if n.get("isKeystone") else "Notable" if n.get("isNotable") else n.get("type") or "Node"
    lines = [f"# {n['name']}", "", f"- **Kind:** {kind}", f"- **Node id:** {n['id']}"]
    if n.get("ascendancy"):
        lines.append(f"- **Ascendancy:** {n['ascendancy']}")
    lines += ["", "## Stats"] + [f"- {s}" for s in n.get("stats") or []]
    for o in n.get("options") or []:
        lines += ["", f"### Option: {o['name']}"] + [f"- {s}" for s in o.get("stats") or []]
    if n.get("reminder"):
        lines += ["", "## Reminder"] + [f"- {r}" for r in n["reminder"]]
    lines += ["", f"Source: PoB `TreeData/{_TREE_VERSION[0]}/tree.lua`."]
    return "\n".join(lines)


_TREE_VERSION = ["?"]


def unique_card(u: dict) -> str:
    lines = [f"# {u['name']}", "", f"- **Base:** {u.get('base')}", f"- **Type:** {u.get('type')}"]
    if u.get("levelReq"):
        lines.append(f"- **Level:** {u['levelReq']}")
    if u.get("implicits"):
        lines += ["", "## Implicits"] + [f"- {m}" for m in u["implicits"]]
    lines += ["", "## Mods"] + [f"- {m}" for m in u.get("mods") or []]
    lines += ["", "Source: PoB `Data/Uniques`."]
    return "\n".join(lines)


def write_cards(root: Path = KB_DATA, cards: Path = CARDS) -> dict[str, int]:
    if cards.exists():
        shutil.rmtree(cards)
    counts = {}
    gems = load("gems.json", root)
    tree = load("tree.json", root)
    _TREE_VERSION[0] = tree.get("version", "?")
    uniques = load("uniques.json", root)

    def emit(sub: str, name: str, text: str, seen: dict) -> None:
        d = cards / sub
        d.mkdir(parents=True, exist_ok=True)
        s = slug(name)
        seen[s] = seen.get(s, 0) + 1
        if seen[s] > 1:
            s = f"{s}-{seen[s]}"
        (d / f"{s}.md").write_text(text, encoding="utf-8")

    seen: dict = {}
    for g in gems:
        if g.get("grantedEffect"):
            emit("gems", g["name"], gem_card(g), seen)
    counts["gems"] = sum(seen.values())
    seen = {}
    for n in tree["nodes"]:
        if (n.get("isNotable") or n.get("isKeystone")) and n.get("name"):
            emit("passives", n["name"], node_card(n), seen)
    counts["passives"] = sum(seen.values())
    seen = {}
    for u in uniques:
        emit("uniques", u["name"], unique_card(u), seen)
    counts["uniques"] = sum(seen.values())
    return counts


# ---------------------------------------------------------------- changelog

def _gem_signature(g: dict) -> dict:
    ge = g.get("grantedEffect") or {}
    sig = {"levels": ge.get("levels"), "tier": g.get("tier"), "tags": g.get("tags"),
           "require": ge.get("requireSkillTypes"), "exclude": ge.get("excludeSkillTypes")}
    for i, ss in enumerate(ge.get("statSets") or []):
        sig[f"set{i}"] = {lvl: v.get("stats") for lvl, v in (ss.get("levels") or {}).items()}
    return sig


@dataclass
class Changelog:
    old_commit: str | None
    new_commit: str
    gems_added: list[str] = field(default_factory=list)
    gems_removed: list[str] = field(default_factory=list)
    gems_changed: list[str] = field(default_factory=list)
    nodes_added: list[str] = field(default_factory=list)
    nodes_removed: list[str] = field(default_factory=list)
    nodes_changed: list[str] = field(default_factory=list)
    uniques_changed: list[str] = field(default_factory=list)

    def render(self) -> str:
        out = [f"PoB data {self.old_commit or '(none)'} -> {self.new_commit}"]
        for title, items in (("Gems added", self.gems_added), ("Gems removed", self.gems_removed),
                             ("Gems with changed numbers", self.gems_changed),
                             ("Notables/keystones added", self.nodes_added),
                             ("Notables/keystones removed", self.nodes_removed),
                             ("Notables/keystones changed", self.nodes_changed),
                             ("Uniques added/changed", self.uniques_changed)):
            if items:
                out.append(f"{title} ({len(items)}): " + ", ".join(items[:60]) + (" ..." if len(items) > 60 else ""))
        if len(out) == 1:
            out.append("No gem, notable or unique changes.")
        return "\n".join(out)


def changelog(old: Path | None, new: Path, old_commit: str | None, new_commit: str) -> Changelog:
    cl = Changelog(old_commit, new_commit)
    if not old or not (old / "gems.json").exists():
        return cl
    og = {g["name"]: _gem_signature(g) for g in load("gems.json", old)}
    ng = {g["name"]: _gem_signature(g) for g in load("gems.json", new)}
    cl.gems_added = sorted(set(ng) - set(og))
    cl.gems_removed = sorted(set(og) - set(ng))
    cl.gems_changed = sorted(n for n in set(og) & set(ng) if og[n] != ng[n])

    def nodes(root):
        return {(n["name"], n["id"]): n.get("stats") for n in load("tree.json", root)["nodes"]
                if n.get("isNotable") or n.get("isKeystone")}
    on, nn = nodes(old), nodes(new)
    cl.nodes_added = sorted({k[0] for k in set(nn) - set(on)})
    cl.nodes_removed = sorted({k[0] for k in set(on) - set(nn)})
    cl.nodes_changed = sorted({k[0] for k in set(on) & set(nn) if on[k] != nn[k]})
    ou = {u["name"]: u.get("mods") for u in load("uniques.json", old)}
    nu = {u["name"]: u.get("mods") for u in load("uniques.json", new)}
    cl.uniques_changed = sorted(n for n in nu if ou.get(n) != nu[n])
    return cl


def build(kb_dir: Path = KB) -> tuple[Changelog, dict[str, int]]:
    data_dir = kb_dir / "data"
    meta_path = kb_dir / "data" / "VERSION.json"
    old_commit = json.loads(meta_path.read_text())["pob_commit"] if meta_path.exists() else None
    with tempfile.TemporaryDirectory() as tmp:
        new_dir = Path(tmp) / "data"
        export(new_dir)
        commit = pob_commit()
        cl = changelog(data_dir if data_dir.exists() else None, new_dir, old_commit, commit)
        tree_version = load("tree.json", new_dir).get("version")
        (new_dir / "VERSION.json").write_text(json.dumps({
            "pob_commit": commit, "tree_version": tree_version,
            "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}, indent=2))
        if data_dir.exists():
            shutil.rmtree(data_dir)
        data_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(new_dir, data_dir)
    counts = write_cards(data_dir, kb_dir / "cards")
    if cl.old_commit and cl.old_commit != cl.new_commit:
        (kb_dir / "changelog").mkdir(exist_ok=True)
        (kb_dir / "changelog" / f"{datetime.now(timezone.utc):%Y-%m-%d}-{commit[:8]}.md").write_text(
            cl.render() + "\n", encoding="utf-8")
    return cl, counts


# ---------------------------------------------------------------- search

@dataclass
class Hit:
    kind: str
    name: str
    score: float
    snippet: str
    card: str | None = None


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower())


def _gem_text(g: dict) -> str:
    ge = g.get("grantedEffect") or {}
    parts = [g["name"], g.get("tagString") or "", ge.get("description") or "", " ".join(ge.get("skillTypes") or [])]
    for ss in ge.get("statSets") or []:
        parts += (ss.get("levels") or {}).get("1", {}).get("text") or []
    return " ".join(parts)


def search(query: str, kinds: tuple[str, ...] = ("gem", "passive", "unique", "base"), limit: int = 20,
           root: Path = KB_DATA) -> list[Hit]:
    q = _norm(query).strip()
    tokens = [t for t in re.split(r"\s+", q) if t]
    hits: list[Hit] = []

    def score(name: str, text: str) -> float:
        n, t = _norm(name), _norm(text)
        if not all(tok in n or tok in t for tok in tokens):
            return 0
        s = sum(3 if tok in n else 1 for tok in tokens)
        if n == q:
            s += 20
        elif n.startswith(q):
            s += 8
        elif q in n:
            s += 4
        return s

    if "gem" in kinds:
        for g in load("gems.json", root):
            text = _gem_text(g)
            s = score(g["name"], text)
            if s:
                hits.append(Hit("gem", g["name"], s, g.get("tagString") or "", f"kb/cards/gems/{slug(g['name'])}.md"))
    if "passive" in kinds:
        for n in load("tree.json", root)["nodes"]:
            if not n.get("name") or not (n.get("isNotable") or n.get("isKeystone")):
                continue
            text = " ".join(n.get("stats") or [])
            s = score(n["name"], text)
            if s:
                kind = "keystone" if n.get("isKeystone") else "notable"
                asc = f" [{n['ascendancy']}]" if n.get("ascendancy") else ""
                hits.append(Hit(kind, n["name"] + asc, s, "; ".join(n.get("stats") or [])[:160],
                                f"kb/cards/passives/{slug(n['name'])}.md"))
    if "unique" in kinds:
        for u in load("uniques.json", root):
            text = " ".join([u.get("base") or "", u.get("type") or ""] + (u.get("mods") or []))
            s = score(u["name"], text)
            if s:
                hits.append(Hit("unique", u["name"], s, u.get("base") or "", f"kb/cards/uniques/{slug(u['name'])}.md"))
    if "base" in kinds:
        for b in load("bases.json", root):
            if b.get("hidden"):
                continue
            s = score(b["name"], " ".join([b.get("type") or "", b.get("implicit") or ""]))
            if s:
                hits.append(Hit("base", b["name"], s, f"{b.get('type')} {b.get('implicit') or ''}".strip()))
    hits.sort(key=lambda h: (-h.score, h.name))
    return hits[:limit]


def find_gem(name: str, root: Path = KB_DATA) -> dict:
    gems = load("gems.json", root)
    want = _norm(name).strip()
    exact = [g for g in gems if _norm(g["name"]) == want]
    if exact:
        return exact[0]
    partial = [g for g in gems if want in _norm(g["name"])]
    if len(partial) == 1:
        return partial[0]
    if not partial:
        raise KeyError(f"no gem matching {name!r}")
    raise KeyError(f"{name!r} is ambiguous: " + ", ".join(sorted(g["name"] for g in partial)[:15]))
