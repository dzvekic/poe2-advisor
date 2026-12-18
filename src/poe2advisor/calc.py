"""poe2 calc / whatif on top of the headless PoB driver.

Everything numeric here comes from PoB's own calculation except the support
capacity check, which PoB does not model (calcLib.getGemStatRequirement returns
0 for supports); that rule is applied here and labelled with its source.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from . import build as buildmod, pobcode
from .paths import BUILDS
from .pob import Pob

# Source: mobalytics.gg/poe-2/guides/attributes (updated 2026-09-22):
# "For every 5 of each attribute, a character is able to equip a single
#  corresponding Support Gem in their Skill sockets."
SUPPORT_CAPACITY_SOURCE = "mobalytics.gg/poe-2/guides/attributes (2026-09-22); not modelled by PoB, verify in game"
ATTR_PER_SUPPORT = 5
RES_CAP_DEFAULT = 75


def resolve_build_xml(ref: str) -> tuple[str, str]:
    """ref: snapshot name (latest), path to .xml/.json snapshot, path to a code file, or a code."""
    p = None
    try:
        p = Path(ref)
        if not p.exists():
            p = None
    except OSError:
        p = None
    if p is not None:
        if p.suffix == ".xml":
            return p.read_text(encoding="utf-8"), p.stem
        if p.suffix == ".json":
            return p.with_suffix(".xml").read_text(encoding="utf-8"), p.parent.name
        return pobcode.decode(p.read_text(encoding="utf-8")), p.stem
    snaps = buildmod.snapshots(ref, BUILDS)
    if snaps:
        return snaps[-1].with_suffix(".xml").read_text(encoding="utf-8"), ref
    if re.fullmatch(r"[A-Za-z0-9_\-=\s]{40,}", ref):
        return pobcode.decode(ref), "code"
    raise ValueError(f"no snapshot, file or PoB code matches {ref!r}")


def _skill_label(s: dict) -> str:
    base = s["skill"] if s["skill"] == s["groupLabel"] else f"{s['groupLabel']} > {s['skill']}"
    st = s.get("statSet")
    if st and st != s["skill"]:
        base = f"{base} [{st}]"
    return base


def shape(raw: dict) -> dict:
    """Turn the driver's calc_full into the poe2 calc report."""
    d, a = raw["defence"], raw["attributes"]
    skills = []
    for s in raw["skills"]:
        if s.get("dealsNoDamage") and s.get("statSetCount", 1) > 1:
            continue  # a stat set the gem data marks base_deal_no_damage (e.g. Rolling Slam's container set)
        hit_dps = s.get("TotalDPS", 0.0)
        combined = s.get("CombinedDPS", 0.0)
        per_use = None
        if s.get("showAverage"):
            # PoB builds CombinedDPS from damage per use for these skills
            # (CalcOffence: baseDPS = AverageDamage when showAverage); convert to per second.
            per_use = combined
            combined = combined - s.get("AverageDamage", 0.0) + hit_dps
        speed_from_movement = bool(s.get("speedFromMovement"))
        if speed_from_movement:
            # Gem text: "The speed of this Skill is affected by movement speed instead of Attack speed."
            # PoB still times it with attack speed, so a per-second figure would be wrong: report per use only.
            per_use = per_use if per_use is not None else s.get("AverageDamage", 0.0)
            hit_dps = None
            combined = None
        skills.append({
            "skill": _skill_label(s),
            "group": s["group"],
            "hit_dps": hit_dps,
            "ailment_dps": s.get("TotalDotDPS", 0.0),
            "combined_dps": combined,
            "damage_per_use": per_use,
            "average_hit": s.get("AverageHit", s.get("AverageDamage", 0.0)),
            "uses_per_sec": None if speed_from_movement else s.get("Speed", 0.0),
            "speed_from_movement": speed_from_movement,
            "deals_no_damage": bool(s.get("dealsNoDamage")),
            "stat_set": s.get("statSet"),
            "aoe_radius": s.get("AreaOfEffectRadius"),
            "aoe_radius_secondary": s.get("AreaOfEffectRadiusSecondary"),
            "area_mod": s.get("AreaOfEffectMod"),
            "hit_chance": s.get("HitChance"),
            "crit_chance": s.get("CritChance"),
            "weapon_sets": [i + 1 for i, on in enumerate(s.get("weaponSets", [])) if on],
            "source": s.get("source"),
        })
    main = next((s for s in skills if s["group"] == raw["mainGroup"]), None)

    used = Counter(x["color"] for x in raw["supports"] if x["enabled"] and x["color"] in ("Str", "Dex", "Int"))
    capacity = {}
    for attr in ("Str", "Dex", "Int"):
        have = a.get(attr, 0)
        mx = int(have // ATTR_PER_SUPPORT)
        capacity[attr] = {"attribute": have, "used": used.get(attr, 0), "max": mx,
                          "free": mx - used.get(attr, 0)}

    resists = {}
    for el in ("Fire", "Cold", "Lightning", "Chaos"):
        resists[el] = {"value": d.get(f"{el}Resist"), "total": d.get(f"{el}ResistTotal"),
                       "overcap": d.get(f"{el}ResistOverCap", 0)}

    report = {
        "character": {"class": raw["className"], "ascendancy": raw["ascendClassName"], "level": raw["level"]},
        "main_skill": main,
        "skills": sorted(skills, key=lambda s: -(s["combined_dps"] if s["combined_dps"] is not None else (s["damage_per_use"] or 0))),
        "pools": {
            "life": {"max": d.get("Life"), "reserved": d.get("LifeReserved", 0), "free": d.get("LifeUnreserved")},
            "energy_shield": d.get("EnergyShield", 0),
            "mana": {"max": d.get("Mana"), "reserved": d.get("ManaReserved", 0), "free": d.get("ManaUnreserved")},
            "spirit": {"max": d.get("Spirit"), "reserved": d.get("SpiritReserved", 0), "free": d.get("SpiritUnreserved")},
        },
        "resistances": resists,
        "defences": {k: d.get(k) for k in ("Armour", "Evasion", "DeflectionRating", "BlockChance", "SpellBlockChance")},
        "ehp": {"total": d.get("TotalEHP"), **{f"max_hit_{el.lower()}": d.get(f"{el}MaximumHitTaken")
                                               for el in ("Physical", "Fire", "Cold", "Lightning", "Chaos")}},
        "recovery_per_sec": {"life_regen": d.get("LifeRegenRecovery", 0), "life_leech": d.get("LifeLeechGainRate", 0),
                             "mana_regen": d.get("ManaRegenRecovery", 0), "es_regen": d.get("EnergyShieldRegenRecovery", 0)},
        "attributes": a,
        "support_capacity": {"rule": f"1 support per {ATTR_PER_SUPPORT} of its attribute",
                             "source": SUPPORT_CAPACITY_SOURCE, **capacity},
        "supports": raw["supports"],
        "config": _config_summary(raw.get("config") or {}),
    }
    report["warnings"] = _warnings(report)
    return report


def _config_summary(cfg: dict) -> dict:
    quests_done = sorted(k[5:] for k, v in cfg.items() if k.startswith("quest") and v not in (False, "None", None))
    return {
        "enemy": cfg.get("enemyIsBoss"),
        "resistance_penalty": cfg.get("resistancePenalty"),
        "quest_rewards_applied": quests_done,
    }


def _warnings(r: dict) -> list[str]:
    w = []
    sp = r["pools"]["spirit"]
    if sp["free"] is not None and sp["free"] < 0:
        w.append(f"Spirit over-reserved: needs {sp['max'] - sp['free']:.0f}, have {sp['max']:.0f} ({sp['free']:.0f}). "
                 "In game something would fail to reserve; check quest Spirit rewards in config.")
    for el, v in r["resistances"].items():
        if el != "Chaos" and v["value"] is not None and v["value"] < RES_CAP_DEFAULT:
            w.append(f"{el} resistance {v['value']:.0f}% (cap {RES_CAP_DEFAULT}%).")
    for attr in ("Str", "Dex", "Int"):
        c = r["support_capacity"][attr]
        if c["free"] < 0:
            w.append(f"{attr} support capacity exceeded: {c['used']} used, max {c['max']} "
                     f"({c['attribute']:.0f} {attr}). Rule not modelled by PoB; verify in game.")
    pen = r["config"]["resistance_penalty"]
    if pen is not None and pen <= -60 and (r["character"]["level"] or 100) < 65:
        w.append(f"PoB config uses the endgame resistance penalty ({pen}%). If you're still in the campaign, "
                 "set your act with `config resistancePenalty = -20` (Act 3) etc.; resists here are understated.")
    if not r["config"]["quest_rewards_applied"]:
        w.append("No quest rewards set in PoB config (e.g. +30 Spirit from King in the Mists). "
                 "If you've done them, Spirit/resists here are understated.")
    return w


def calc(pob: Pob, xml: str, name: str = "build") -> dict:
    pob.load_xml(xml, name)
    return shape(pob.request("calc_full"))


# ---------------------------------------------------------------- whatif

_SPEC_PATTERNS = [
    (r"swap\s+(?P<skill>.+?):\s*(?P<from>.+?)\s*->\s*(?P<to>.+?)(?:\s+(?P<level>\d+))?", "swap_support"),
    (r"add\s+(?P<skill>.+?):\s*(?P<gem>.+?)(?:\s+(?P<level>\d+))?", "add_support"),
    (r"remove\s+(?P<skill>.+?):\s*(?P<gem>.+)", "remove_gem"),
    (r"(?:off|disable)\s+(?P<skill>.+?):\s*(?P<gem>.+)", "toggle_off"),
    (r"level\s+(?P<skill>.+?):\s*(?P<gem>.+?)\s+(?P<level>\d+)", "set_gem_level"),
    (r"alloc\s+(?P<node>.+)", "alloc_node"),
    (r"dealloc\s+(?P<node>.+)", "dealloc_node"),
    (r"item\s+(?P<slot>.+?)\s*=\s*@(?P<file>.+)", "set_item"),
    (r"main\s+(?P<skill>.+)", "main_skill"),
    (r"config\s+(?P<var>.+?)\s*=\s*(?P<value>.+)", "set_config"),
]


def _config_value(v: str):
    v = v.strip()
    if v.lower() in ("true", "on", "yes"):
        return True
    if v.lower() in ("false", "off", "no"):
        return False
    try:
        return float(v) if "." in v else int(v)
    except ValueError:
        return v


def parse_changes(spec: str) -> list[dict]:
    """Change spec: JSON list of ops, or ';'-separated lines like
    'swap Stampede: Momentum -> Magnified Area I', 'add Stampede: Brutality',
    'remove Stampede: Momentum', 'level Stampede: Stampede 12',
    'alloc Heavy Buffer', 'dealloc 12345', 'item Weapon 1 = @mace.txt', 'main Boneshatter'."""
    spec = spec.strip()
    if spec.startswith("["):
        return json.loads(spec)
    out = []
    for part in re.split(r"[;\n]", spec):
        part = part.strip()
        if not part:
            continue
        for pat, op in _SPEC_PATTERNS:
            m = re.fullmatch(pat, part, flags=re.I)
            if m:
                g = {k: v for k, v in m.groupdict().items() if v is not None}
                if "level" in g:
                    g["level"] = int(g["level"])
                if op == "toggle_off":
                    out.append({"op": "toggle_gem", "enabled": False, **g})
                elif op == "set_config":
                    out.append({"op": op, "var": g["var"], "value": _config_value(g["value"])})
                elif op == "set_item":
                    out.append({"op": op, "slot": g["slot"], "text": Path(g["file"].strip()).read_text(encoding="utf-8")})
                else:
                    out.append({"op": op, **g})
                break
        else:
            raise ValueError(f"can't parse change: {part!r}")
    return out


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _flat(report: dict) -> dict[str, float]:
    """Flatten the comparable numbers of a calc report."""
    f: dict[str, float] = {}
    for s in report["skills"]:
        for k in ("hit_dps", "ailment_dps", "combined_dps", "damage_per_use", "aoe_radius", "aoe_radius_secondary",
                  "area_mod", "uses_per_sec"):
            if _num(s.get(k)):
                f[f"skill.{s['skill']}#{s['group']}.{k}"] = s[k]
    for pool, v in report["pools"].items():
        if isinstance(v, dict):
            for k, x in v.items():
                if _num(x):
                    f[f"{pool}.{k}"] = x
        elif _num(v):
            f[pool] = v
    for el, v in report["resistances"].items():
        f[f"resist.{el}"] = v["value"] or 0
        f[f"resist.{el}.overcap"] = v["overcap"] or 0
    for sect in ("defences", "ehp", "recovery_per_sec", "attributes"):
        for k, x in report[sect].items():
            if _num(x):
                f[f"{sect}.{k}"] = x
    for attr in ("Str", "Dex", "Int"):
        f[f"support_capacity.{attr}.free"] = report["support_capacity"][attr]["free"]
    if report["main_skill"] and _num(report["main_skill"]["combined_dps"]):
        f["main.combined_dps"] = report["main_skill"]["combined_dps"]
    return f


def whatif(pob: Pob, xml: str, changes: list[dict], name: str = "build") -> dict:
    before = calc(pob, xml, name)
    pob.load_xml(xml, name)
    applied = pob.request("apply", changes=changes)["applied"]
    after = shape(pob.request("calc_full"))
    fb, fa = _flat(before), _flat(after)
    deltas = {}
    for k in sorted(set(fb) | set(fa)):
        a, b = fb.get(k), fa.get(k)
        if a is None or b is None or abs(b - a) > 1e-6 * max(1.0, abs(a)):
            deltas[k] = {"before": a, "after": b,
                         "delta": None if a is None or b is None else b - a,
                         "pct": None if not a or b is None else (b - a) / abs(a) * 100}
    new_warn = [w for w in after["warnings"] if w not in before["warnings"]]
    fixed = [w for w in before["warnings"] if w not in after["warnings"]]
    return {"changes": applied, "deltas": deltas, "new_warnings": new_warn,
            "resolved_warnings": fixed, "after": after}
