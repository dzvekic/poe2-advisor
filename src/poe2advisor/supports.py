"""Rank support gems for one skill with PoB's own engine.

Candidates are the supports PoB itself allows on the skill
(calcLib.canGrantedEffectSupportActiveSkill). Each is scored in PoB by adding it to
the skill's group, and each socketed support is scored by taking it out, so the two
can be compared: a candidate is worth a socket if it beats the weakest current support.
"""
from __future__ import annotations

from .calc import calc
from .pob import Pob

GOALS = {
    "dps": ("dps", "combined DPS per second (hit + ailments)"),
    "boss": ("dps", "combined DPS per second (hit + ailments)"),
    "clear": ("clear", "area covered x DPS (radius^2 x DPS; a heuristic, not a PoB stat)"),
    "aoe": ("aoe", "area of effect radius, DPS as tie-break"),
}


def metrics(s: dict) -> dict:
    hit = s.get("TotalDPS", 0.0)
    combined = s.get("CombinedDPS", 0.0)
    if s.get("showAverage"):  # same per-use -> per-second conversion as `poe2 calc`
        combined = combined - s.get("AverageDamage", 0.0) + hit
    if s.get("speedFromMovement"):  # gem text: speed set by movement speed, not attack speed
        combined = s.get("AverageDamage", 0.0) + s.get("TotalDotDPS", 0.0)
        hit = s.get("AverageDamage", 0.0)
    return {"dps": combined, "hit_dps": hit, "aoe": s.get("AreaOfEffectRadius") or 0.0,
            "uses_per_sec": s.get("Speed", 0.0), "mana_cost": s.get("ManaCost", 0.0),
            "spirit_free": s.get("SpiritUnreserved"), "life": s.get("Life")}


def _delta(base: dict, after: dict) -> dict:
    out = {}
    for k, b in base.items():
        a = after.get(k)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            out[k] = {"after": a, "delta": a - b, "pct": (a - b) / abs(b) * 100 if b else None}
    return out


def pick_candidates(allowed: list[dict], socketed_families: dict[str, str], max_tier: int,
                    lineage: bool) -> list[dict]:
    """Every allowed tier up to max_tier (tiers of one family can differ in kind, not just size).
    A gem whose family is already socketed can only replace that gem (same family supersedes)."""
    out = []
    for g in sorted(allowed, key=lambda g: g["name"]):
        tier = g.get("tier") or 0
        if g["socketed"] or (tier == 0 and not lineage) or tier > max_tier:
            continue
        c = dict(g)
        fam = g.get("family") or g["name"]
        if fam in socketed_families:
            c["replace"] = socketed_families[fam]
        out.append(c)
    return out


def best_per_family(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in rows:  # rows are already ranked
        fam = r.get("family") or r["name"]
        if fam not in seen:
            seen.add(fam)
            out.append(r)
    return out


def best_support(pob: Pob, xml: str, name: str, skill: str, goal: str = "dps", max_tier: int = 5,
                 lineage: bool = False) -> dict:
    if goal not in GOALS:
        raise ValueError(f"goal must be one of {', '.join(GOALS)}")
    key, goal_text = GOALS[goal]
    report = calc(pob, xml, name)  # loads the build
    info = pob.request("supports_for", skill=skill)
    gi = info["group"]
    current = [s for s in report["supports"] if s["group"] == gi and s["enabled"]]
    allowed_by_name = {g["name"]: g for g in info["supports"]}
    fam_of = {s["name"]: (s.get("family") or s["name"]) for s in current}
    cands = pick_candidates(info["supports"], {v: k for k, v in fam_of.items()}, max_tier, lineage)

    reqs = [{"name": c["name"], "replace": c.get("replace")} for c in cands]
    reqs += [{"name": None, "replace": s["name"]} for s in current]  # value of each current support
    res = pob.request("rank_supports", skill=skill, skillName=info["skill"], candidates=reqs)
    base = metrics(res["base"])

    def score(m: dict) -> tuple:
        if key == "aoe":
            return (m["aoe"], m["dps"])
        if key == "clear":
            return (m["aoe"] ** 2 * m["dps"], m["dps"])
        return (m["dps"], m["aoe"])

    cap = report["support_capacity"]
    rows, errors, existing = [], [], []
    for req, r in zip(reqs, res["results"]):
        if not r["ok"]:
            errors.append({"name": req["name"] or req["replace"], "error": r["error"]})
            continue
        m = metrics(r["stats"])
        if req["name"] is None:  # removal of a current support -> its value is base minus this
            existing.append({"name": req["replace"], "metrics": m, "value": _delta(m, base)})
            continue
        c = next(c for c in cands if c["name"] == req["name"])
        color = c["color"]
        fits = color not in cap or cap[color]["free"] > 0 or (
            req.get("replace") and allowed_by_name.get(req["name"], {}).get("color") == color)
        rows.append({"name": c["name"], "tier": c.get("tier"), "color": color, "family": c.get("family"),
                     "replace": req.get("replace"), "fits_capacity": bool(fits),
                     "metrics": m, "delta": _delta(base, m), "_score": score(m)})
    rows.sort(key=lambda r: r["_score"], reverse=True)
    for r in rows:
        del r["_score"]
    existing.sort(key=lambda e: score(e["metrics"]), reverse=True)  # weakest first: removing it hurts least
    return {
        "skill": info["skill"], "group": info["groupLabel"], "goal": goal, "ranked_by": goal_text,
        "base": base, "current": existing, "candidates": rows, "errors": errors,
        "support_capacity": {a: cap[a] for a in ("Str", "Dex", "Int")},
        "config": report["config"], "warnings": report["warnings"],
        "notes": [
            "Each candidate is scored by adding it to the skill as an extra support; "
            "'current' shows what each socketed support adds (scored by removing it).",
            "A candidate is worth a socket if it adds more than the weakest current support.",
            "Conditional supports (e.g. Momentum) score 0 unless their PoB condition is enabled in config.",
            "Tier availability while levelling is not modelled: check which uncut support tiers you can cut.",
        ],
    }


def render(r: dict, top: int = 10, show_all: bool = False) -> str:
    b = r["base"]
    lines = [f"{r['skill']} ({r['group']}) - goal {r['goal']}: ranked by {r['ranked_by']}",
             f"now: {b['dps']:,.0f} DPS, AoE radius {b['aoe']:g}, {b['uses_per_sec']:.2f} uses/s, "
             f"mana {b['mana_cost']:g}"]
    cap = r["support_capacity"]
    lines.append("support capacity free: " + ", ".join(f"{a} {cap[a]['free']}/{cap[a]['max']}" for a in cap))
    lines.append("current supports, weakest first (value = what removing it costs):")
    for e in r["current"]:
        v = e["value"]
        lines.append(f"  {e['name']:<28} DPS {v['dps']['delta']:+,.0f} ({_pct(v['dps']['pct'])})"
                     f"  AoE {v['aoe']['delta']:+g}")
    lines.append("candidates:")
    shown = 0
    for c in (r["candidates"] if show_all else best_per_family(r["candidates"])):
        if not show_all and not c["fits_capacity"]:
            continue
        d = c["delta"]
        if not show_all and d["dps"]["delta"] <= 0 and d["aoe"]["delta"] <= 0:
            continue
        tag = f" (replaces {c['replace']})" if c["replace"] else ""
        cap_tag = "" if c["fits_capacity"] else f" [no free {c['color']} capacity]"
        lines.append(f"  {c['name']:<28} T{c['tier']} {c['color']:<4} DPS {d['dps']['delta']:+,.0f} "
                     f"({_pct(d['dps']['pct'])})  AoE {d['aoe']['delta']:+g}  mana {d['mana_cost']['delta']:+g}"
                     f"{tag}{cap_tag}")
        shown += 1
        if shown >= top:
            break
    if not shown:
        lines.append("  (none with a gain)")
    if r["errors"]:
        lines.append(f"skipped {len(r['errors'])} PoB couldn't apply: " + ", ".join(e["name"] for e in r["errors"][:8]))
    lines.append(f"config: {r['config']}")
    lines += [f"warning: {w}" for w in r["warnings"]]
    return "\n".join(lines)


def _pct(p) -> str:
    return "n/a" if p is None else f"{p:+.1f}%"
