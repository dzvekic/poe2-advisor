import json
from pathlib import Path

import pytest

from poe2advisor import build as buildmod, tree
from poe2advisor.pob import Pob, PobError, find_luajit

FIXTURE = (Path(__file__).parent / "fixtures" / "synthetic_titan.json").read_text()


def _node(*links, type="Normal", **kw):
    return {"name": "n", "type": type, "stats": [], "links": list(links), "effect": "e", **kw}


# 1 is allocated; 4 is reachable through 2 or 3; 5 needs 9; 6 is another class start
GRAPH = {1: _node(2, 3, 5, 6), 2: _node(1, 4), 3: _node(1, 4), 4: _node(2, 3), 5: _node(1, needs=[9]),
         6: _node(1, 7, type="ClassStart"), 7: _node(6)}


def test_routes_take_the_better_of_equal_paths_and_respect_rules():
    r = tree.routes(GRAPH, {1}, {2: 1.0, 3: 5.0})
    assert r[4] == (3, 4)
    assert 5 not in r and 6 not in r and 7 not in r
    assert tree.routes(GRAPH, {1}, {2: 1.0, 3: 5.0}, blocked={3})[4] == (2, 4)


def _profile(**kw):
    return tree.Profile(scenarios=[{"skill": "Leap Slam", "weight": 3}, {"skill": "Mace Strike", "weight": 1,
                                                                         "per": "second"}], **kw)


def test_scorer_ignores_attack_speed_for_per_use_skills():
    d = {"PhysicalMaximumHitTaken": 100, "FireMaximumHitTaken": 100, "BlockChance": 0}
    s = tree.Scorer(_profile(), {"damage": [[100, 1], [100, 1]], "defence": d})
    r = s.score({"damage": [[200, 2], [200, 2]], "defence": {**d, "BlockChance": 50}})
    assert r["skills"] == [0, 100]
    assert r["damage"] == 25 and r["defence"] == 100 and r["score"] == 125


def test_scorer_rejects_a_skill_that_does_nothing():
    with pytest.raises(ValueError, match="0 damage"):
        tree.Scorer(_profile(), {"damage": [[0, 1], [1, 1]], "defence": {}})


def test_example_profile_loads_and_bad_ones_explain(tmp_path):
    p = tree.Profile.load(Path(__file__).parents[1] / "docs" / "tree-profile.example.json")
    assert [s["statSet"] for s in p.lua_scenarios()] == [2, 2, 3, None]
    bad = tmp_path / "bad.json"
    bad.write_text('{"scenarios": [], "config": {}}')
    with pytest.raises(ValueError, match="at least one scenario"):
        tree.Profile.load(bad)


def _has_pob():
    try:
        find_luajit()
        return True
    except PobError:
        return False


@pytest.mark.pob
@pytest.mark.skipif(not _has_pob(), reason="no LuaJIT")
def test_rank_matches_real_allocation_and_is_reused(tmp_path, monkeypatch):
    monkeypatch.setattr(tree.kb, "KB_DATA", tmp_path)
    monkeypatch.setattr(tree.load_index, "__defaults__", (tmp_path,))
    profile = tree.Profile(scenarios=[{"skill": "Leap Slam", "weight": 1}], quests={"14354": None, "7855": 2})
    with Pob() as pob:
        xml = buildmod.from_character_json(pob, FIXTURE).xml
        pob.load_xml(xml)
        state = pob.request("tree_state")
        index, saved = tree.load_index(pob, state, "Strength", tmp_path)
        again, saved_again = tree.load_index(pob, state, "Strength", tmp_path)
        assert (saved, saved_again) == (False, True) and again == index
        # our routes are as short as PoB's own, over the whole tree
        ours = {i: len(p) for i, p in tree.routes(index["nodes"], set(state["allocated"]), {}).items()}
        pobs = {int(k): v for k, v in pob.request("tree_distances").items() if int(k) in index["nodes"] and v}
        assert ours == pobs
    r = tree.rank(xml, profile, points=6, compare=0, workers=2, cache_dir=tmp_path / "cache")
    assert r["plan"]["points"] == 6 and r["plan"]["total"]["damage"] > 0
    assert r["check"]["allocated"] == pytest.approx(r["check"]["shortcut"], abs=0.01)
    assert r["tree_data_was_saved"] and not r["from_cache"]
    monkeypatch.setattr(tree, "Engine", None)  # a second ask must not start PoB
    assert tree.rank(xml, profile, points=6, compare=0, workers=2, cache_dir=tmp_path / "cache")["from_cache"]
    json.dumps(r)
