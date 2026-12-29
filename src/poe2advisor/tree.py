"""Fast passive tree scoring: static tree data saved per patch, the build as the only input.

What only changes with a patch (node stats, connections, which nodes are identical) is
saved once in kb/data/. What depends on the build (what a node is worth) is recalculated
with PoB's own calculator, once per *distinct* node effect instead of once per node, and
the result is saved so asking again for the same build is instant.
"""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import kb
from .paths import DATA, DRIVER
from .pob import Pob

PROFILES = DATA / "profiles"
CACHE = DATA / "tree_cache"
SHORTLIST = 48  # routes per step that get an exact PoB calc


# ---------------------------------------------------------------- profile

@dataclass
class Profile:
    """Facts about the character that a PoB export doesn't carry, and how to score it."""
    scenarios: list[dict]
    config: dict = field(default_factory=dict)
    quests: dict = field(default_factory=dict)  # quest node id -> option number or null
    exclude: list[int] = field(default_factory=list)
    attribute: str = "Strength"
    defence_weight: float = 1.0

    @classmethod
    def load(cls, path: Path) -> "Profile":
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw.pop("notes", None)
        try:
            p = cls(**raw)
        except TypeError as e:
            raise ValueError(f"{path}: {e}") from None
        if not p.scenarios or sum(s.get("weight", 0) for s in p.scenarios) <= 0:
            raise ValueError(f"{path}: needs at least one scenario with a positive weight")
        for s in p.scenarios:
            if s.get("per", "use") not in ("use", "second"):
                raise ValueError(f"{path}: scenario 'per' must be 'use' or 'second'")
        return p

    def lua_scenarios(self) -> list[dict]:
        """One driver scenario per (scenario, stat set)."""
        out = []
        for s in self.scenarios:
            gems = [{"name": n, "enabled": on} for n, on in s.get("gems", {}).items()]
            for ss in s.get("stat_sets") or [None]:
                out.append({"skill": s["skill"], "statSet": ss, "gems": gems, "config": _ops(s.get("config", {}))})
        return out


def _ops(config: dict) -> list[dict]:
    return [{"var": k, "value": v} for k, v in config.items()]


# ---------------------------------------------------------------- saved tree index

def index_path(cls: str, ascendancy: str | None, attribute: str, root: Path = kb.KB_DATA) -> Path:
    return root / f"tree_index-{kb.slug(cls)}-{kb.slug(ascendancy or 'none')}-{kb.slug(attribute)}.json"


def build_index(pob: Pob, attribute: str) -> dict:
    raw = pob.request("tree_index", attribute=attribute)
    nodes = {}
    for n in raw["nodes"]:
        key = f"{n.pop('modKey', '')}|{n['type']}|{n.get('isAttribute', False)}"
        n["effect"] = hashlib.sha1(key.encode()).hexdigest()[:12]
        nodes[n.pop("id")] = n
    return {"pob_commit": kb.pob_commit(), "tree_version": raw["treeVersion"], "nodes": nodes}


def load_index(pob: Pob, state: dict, attribute: str, root: Path = kb.KB_DATA) -> tuple[dict, bool]:
    """The saved index, rebuilt only when PoB's data (the patch) changed. Returns (index, was_saved)."""
    if state["radiusJewels"]:
        # radius jewels change the nodes around them, so identical nodes stop being identical
        index = build_index(pob, attribute)
        for nid, n in index["nodes"].items():
            n["effect"] = str(nid)
        return index, False
    path = index_path(state["className"], state.get("ascendancy"), attribute, root)
    commit = kb.pob_commit()
    if path.exists() and commit != "unknown":
        index = json.loads(path.read_text(encoding="utf-8"))
        if index["pob_commit"] == commit:
            index["nodes"] = {int(k): v for k, v in index["nodes"].items()}
            return index, True
    index = build_index(pob, attribute)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(index), encoding="utf-8")
    return index, False


# ---------------------------------------------------------------- routes

def routes(nodes: dict[int, dict], allocated: set[int], value: dict[int, float],
           blocked: set[int] = frozenset()) -> dict[int, tuple[int, ...]]:
    """Shortest route from the tree to every reachable node; ties go to the more valuable route."""
    def usable(i: int) -> bool:
        n = nodes[i]
        return n["type"] != "ClassStart" and i not in blocked and all(x in allocated for x in n.get("needs") or ())

    links: dict[int, list[int]] = nodes_links(nodes)
    best: dict[int, tuple[float, tuple[int, ...]]] = {}
    frontier: dict[int, tuple[float, tuple[int, ...]]] = {i: (0.0, ()) for i in allocated if i in nodes}
    while frontier:
        nxt: dict[int, tuple[float, tuple[int, ...]]] = {}
        for i, (v, path) in frontier.items():
            for j in links[i]:
                if j in allocated or j in best or not usable(j):
                    continue
                cand = (v + value.get(j, 0.0), path + (j,))
                if j not in nxt or cand[0] > nxt[j][0]:
                    nxt[j] = cand
        best.update(nxt)
        frontier = nxt
    return {i: p for i, (_, p) in best.items()}


def nodes_links(nodes: dict[int, dict]) -> dict[int, list[int]]:
    return {i: [j for j in n["links"] if j in nodes] for i, n in nodes.items()}


# ---------------------------------------------------------------- scoring

def survivability(d: dict) -> float:
    """Geometric mean of physical and fire max hit, scaled up by block chance."""
    hit = (d.get("PhysicalMaximumHitTaken", 0) * d.get("FireMaximumHitTaken", 0)) ** 0.5
    return hit / (1 - min(d.get("BlockChance", 0), 99) / 100)


class Scorer:
    """Turns raw PoB numbers into % gains over the build as shared."""

    def __init__(self, profile: Profile, base: dict):
        self.p = profile
        self.base_damage = self._damage(base)
        self.base_def = survivability(base["defence"])
        for s, d in zip(profile.scenarios, self.base_damage):
            if d <= 0:
                raise ValueError(f"{s['skill']} does 0 damage in PoB: check the profile's stat_sets")
        self.weight = sum(s.get("weight", 0) for s in profile.scenarios)

    def _damage(self, row: dict) -> list[float]:
        out, i = [], 0
        for s in self.p.scenarios:
            total = 0.0
            for _ in s.get("stat_sets") or [None]:
                dps, speed = row["damage"][i]
                total += dps if s.get("per", "use") == "second" or not speed else dps / speed
                i += 1
            out.append(total)
        return out

    def score(self, row: dict) -> dict:
        skills = [100 * (d / b - 1) for d, b in zip(self._damage(row), self.base_damage)]
        damage = sum(s.get("weight", 0) * g for s, g in zip(self.p.scenarios, skills)) / self.weight
        defence = 100 * (survivability(row["defence"]) / self.base_def - 1)
        return {"score": damage + self.p.defence_weight * defence, "damage": damage, "defence": defence,
                "skills": skills}


class Engine:
    """A few PoB processes with the same build loaded, evaluating node sets in parallel."""

    def __init__(self, xml: str, profile: Profile, workers: int = 4):
        self.profile = profile
        self.pool = ThreadPoolExecutor(workers)
        self.pobs: list[Pob] = []
        starts = [self.pool.submit(self._start, xml) for _ in range(workers)]
        try:
            for s in starts:
                s.result()
        except BaseException:
            self.close()
            raise

    def _start(self, xml: str) -> None:
        pob = Pob()
        self.pobs.append(pob)
        pob.load_xml(xml)
        pob.request("tree_setup", config=_ops(self.profile.config),
                    quests=[{"node": int(k), "option": v} for k, v in self.profile.quests.items()])

    def evaluate(self, sets: list[tuple[int, ...]], pob: Pob | None = None) -> list[dict]:
        if pob is not None:
            return self._evaluate(pob, sets)
        n = min(len(self.pobs), len(sets)) or 1
        parts = list(self.pool.map(lambda k: self._evaluate(self.pobs[k], sets[k::n]), range(n)))
        out: list[dict] = [{}] * len(sets)
        for k, part in enumerate(parts):
            out[k::n] = part
        return out

    def _evaluate(self, pob: Pob, sets: list[tuple[int, ...]]) -> list[dict]:
        if not sets:
            return []
        res = pob.request("tree_eval", scenarios=self.profile.lua_scenarios(), attribute=self.profile.attribute,
                          sets=[list(s) for s in sets])
        return [{"damage": [sc[i] for sc in res["damage"]], "defence": res["defence"][i]} for i in range(len(sets))]

    def close(self) -> None:
        for p in self.pobs:
            p.close()
        self.pool.shutdown()

    def __enter__(self) -> "Engine":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


# ---------------------------------------------------------------- planning

def plan(engine: Engine, pob: Pob | None, scorer: Scorer, nodes: dict, allocated: set[int], value: dict[int, float],
         blocked: set[int], points: int, first: tuple[int, ...] = ()) -> dict:
    """Best route per point, repeated until the points run out. Every pick is an exact PoB calc
    of everything taken so far, so diminishing returns and synergies are included."""
    taken: tuple[int, ...] = ()
    current = {"score": 0.0, "damage": 0.0, "defence": 0.0, "skills": [0.0] * len(scorer.p.scenarios)}
    picks = []

    def take(route: tuple[int, ...], result: dict) -> None:
        nonlocal taken, current
        picks.append({"target": route[-1], "nodes": list(route), "points": len(route),
                      "score": result["score"] - current["score"], "damage": result["damage"] - current["damage"],
                      "defence": result["defence"] - current["defence"]})
        taken, current = taken + route, result

    if first:
        take(first, scorer.score(engine.evaluate([first], pob)[0]))
    while (left := points - len(taken)) > 0:
        options = [r for r in routes(nodes, allocated | set(taken), value, blocked).values() if len(r) <= left]
        guess = {r: sum(value.get(i, 0.0) for i in r) for r in options}
        short = sorted((r for r in options if guess[r] > 0), key=lambda r: -guess[r] / len(r))[:SHORTLIST]
        if not short:
            break
        results = [scorer.score(x) for x in engine.evaluate([taken + r for r in short], pob)]
        k = max(range(len(short)), key=lambda i: (results[i]["score"] - current["score"]) / len(short[i]))
        if results[k]["score"] <= current["score"]:
            break
        take(short[k], results[k])
    return {"picks": picks, "points": len(taken), "nodes": list(taken), "total": current}


def cache_key(xml: str, profile: Profile, points: int, compare: int, attribution: str) -> str:
    code = Path(__file__).read_bytes() + DRIVER.read_bytes()
    h = hashlib.sha256(code)
    h.update(json.dumps([xml, profile.__dict__, points, compare, attribution], sort_keys=True).encode())
    return h.hexdigest()[:20]


def rank(xml: str, profile: Profile, points: int = 24, compare: int = 6, workers: int = 4,
         use_cache: bool = True, cache_dir: Path = CACHE) -> dict:
    commit = kb.pob_commit()
    cached = cache_dir / f"{cache_key(xml, profile, points, compare, commit)}.json"
    # without a known PoB version a saved result could be from an older patch
    use_cache = use_cache and commit != "unknown"
    if use_cache and cached.exists():
        return {**json.loads(cached.read_text(encoding="utf-8")), "from_cache": True}

    with Engine(xml, profile, workers) as engine:
        state = engine.pobs[0].request("tree_state")
        index, was_saved = load_index(engine.pobs[0], state, profile.attribute)
        nodes, allocated = index["nodes"], set(state["allocated"])
        blocked = set(profile.exclude) | set(state["weaponSet"])

        base = engine.evaluate([()])[0]
        scorer = Scorer(profile, base)
        reach = routes(nodes, allocated, {}, blocked)
        groups: dict[str, list[int]] = {}
        for i in reach:
            groups.setdefault(nodes[i]["effect"], []).append(i)
        singles = engine.evaluate([(g[0],) for g in groups.values()])
        gain = {i: scorer.score(r) for g, r in zip(groups.values(), singles) for i in g}
        value = {i: g["score"] for i, g in gain.items()}

        reach = routes(nodes, allocated, value, blocked)
        main = plan(engine, None, scorer, nodes, allocated, value, blocked, points)
        # A greedy plan can miss a far cluster, so start some plans with the best distant routes instead.
        far = sorted((r for i, r in reach.items() if 8 <= len(r) <= points
                      and nodes[i]["type"] in ("Notable", "Keystone") and not set(r) <= set(main["nodes"])),
                     key=lambda r: -sum(value[i] for i in r))[:4 * compare]
        far_score = [scorer.score(x) for x in engine.evaluate(far)]
        order = sorted(range(len(far)), key=lambda k: -far_score[k]["score"])[:compare]

        def alternative(slot: int) -> list[dict]:
            return [plan(engine, engine.pobs[slot], scorer, nodes, allocated, value, blocked, points, far[k])
                    for k in order[slot::workers]]
        alternatives = [p for ps in engine.pool.map(alternative, range(workers)) for p in ps]
        plans = sorted([main, *alternatives], key=lambda p: -p["total"]["score"])

        # Check: allocate the winner for real in PoB and compare with the shortcut's numbers.
        check = engine.pobs[0]
        check.request("tree_alloc", nodes=plans[0]["nodes"], attribute=profile.attribute)
        real = scorer.score(engine.evaluate([()], check)[0])

    def describe(i: int) -> dict:
        n = nodes[i]
        return {"id": i, "name": n["name"], "type": n["type"], "stats": n["stats"],
                "unmodelled": n.get("unmodelled", False)}
    for p in plans:
        for pick in p["picks"]:
            pick["nodes"] = [describe(i) for i in pick["nodes"]]
    top = sorted((i for i in reach if nodes[i]["type"] in ("Notable", "Keystone")), key=lambda i: -value[i])
    result = {
        "pob_commit": commit, "tree_version": index["tree_version"], "tree_data_was_saved": was_saved,
        "class": state["className"], "ascendancy": state["ascendancy"], "level": state["level"],
        "nodes_covered": len(reach), "distinct_effects": len(groups),
        "excluded": [describe(i) for i in profile.exclude if i in nodes],
        "weapon_set_nodes_ignored": len(state["weaponSet"]),
        "scenarios": profile.scenarios, "config": profile.config, "defence_weight": profile.defence_weight,
        "base": base, "plan": plans[0], "alternatives": plans[1:],
        "notables": [{**describe(i), "points": len(reach[i]), **gain[i]} for i in top[:25]],
        "check": {"shortcut": plans[0]["total"]["score"], "allocated": real["score"]},
        "from_cache": False,
    }
    if use_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(result), encoding="utf-8")
    return result


# ---------------------------------------------------------------- output

def render(r: dict) -> str:
    p = r["plan"]
    lines = [f"{r['ascendancy'] or r['class']} lvl {r['level']}: best {p['points']} points "
             f"{p['total']['score']:+.1f} (damage {p['total']['damage']:+.1f}%, survivability {p['total']['defence']:+.1f}%)"]
    for n, k in enumerate(p["picks"], 1):
        target = k["nodes"][-1]
        lines.append(f"{n:>2}. {target['name']} [{target['id']}] ({k['points']} pt): damage {k['damage']:+.1f}, "
                     f"survivability {k['defence']:+.1f}")
        for node in k["nodes"]:
            flag = "  (! PoB can't read all of this)" if node["unmodelled"] else ""
            lines.append(f"      {node['name']} [{node['id']}]: {'; '.join(node['stats'])}{flag}")
    lines.append("Per skill: " + ", ".join(
        f"{s.get('name', s['skill'])} {g:+.1f}%" for s, g in zip(r["scenarios"], p["total"]["skills"])))
    if r["alternatives"]:
        lines.append("Other plans tried (same points):")
        for a in r["alternatives"]:
            lines.append(f"  via {a['picks'][0]['nodes'][-1]['name']} ({a['picks'][0]['points']} pt first): "
                         f"{a['total']['score']:+.1f} (damage {a['total']['damage']:+.1f}%, "
                         f"survivability {a['total']['defence']:+.1f}%)")
    lines.append(f"Covered all {r['nodes_covered']} reachable nodes, no distance limit "
                 f"({r['distinct_effects']} distinct effects).")
    if r["excluded"]:
        lines.append("Excluded by the profile: " + ", ".join(f"{n['name']} [{n['id']}]" for n in r["excluded"]))
    if r["weapon_set_nodes_ignored"]:
        lines.append(f"! {r['weapon_set_nodes_ignored']} weapon-set passives: routes through them are not considered.")
    c = r["check"]
    lines.append(f"Check: allocating the plan for real in PoB gives {c['allocated']:+.2f}, the shortcut said {c['shortcut']:+.2f}.")
    lines.append(f"PoB {r['pob_commit'][:8]}, tree {r['tree_version']}; config {r['config']}"
                 + ("; saved result, nothing recalculated" if r["from_cache"] else ""))
    return "\n".join(lines)
