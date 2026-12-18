"""KB export spot-checks against PoB's own Lua source (needs LuaJIT)."""
import re
from pathlib import Path

import pytest

from poe2advisor import kb
from poe2advisor.paths import POB_SRC
from poe2advisor.pob import PobError, find_luajit


def _has_pob():
    try:
        find_luajit()
        return True
    except PobError:
        return False


pytestmark = [pytest.mark.pob, pytest.mark.skipif(not _has_pob(), reason="LuaJIT missing")]

SPOT = ["Stampede", "Momentum", "Herald of Ash", "Fist of War II", "Magnified Area I",
        "Ice Nova", "Leap Slam", "Embitter", "Boneshatter", "Perfect Strike"]


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("kb") / "data"
    kb.export(out)
    return out


@pytest.fixture(scope="module")
def gems(data_dir):
    return {g["name"]: g for g in kb.load("gems.json", data_dir)}


def _gems_lua_entry(name: str) -> dict:
    """Independent regex read of Data/Gems.lua for one gem."""
    text = (POB_SRC / "Data" / "Gems.lua").read_text(encoding="utf-8")
    m = re.search(r'\[\"([^\"]+)\"\] = \{\s*name = "' + re.escape(name) + r'",(.*?)\n\t\},', text, re.S)
    assert m, name
    body = m.group(2)
    get = lambda k: int(re.search(rf"\b{k} = (\d+)", body).group(1))
    return {"id": m.group(1), "reqStr": get("reqStr"), "reqDex": get("reqDex"), "reqInt": get("reqInt"),
            "tier": get("Tier"), "naturalMaxLevel": get("naturalMaxLevel"),
            "tagString": re.search(r'tagString = "([^"]*)"', body).group(1)}


@pytest.mark.parametrize("name", SPOT)
def test_gem_matches_gems_lua(gems, name):
    g, src = gems[name], _gems_lua_entry(name)
    for k in ("id", "reqStr", "reqDex", "reqInt", "tier", "naturalMaxLevel", "tagString"):
        assert g.get(k) == src[k], (name, k)


def test_known_numbers(gems):
    st = gems["Stampede"]["grantedEffect"]
    assert st["levels"]["1"] == {"baseMultiplier": 0.4, "cost": {"Mana": 9}, "levelRequirement": 0}
    assert st["levels"]["20"]["levelRequirement"] == 90 and st["color"] == "Str"
    mo = gems["Momentum"]
    assert mo["gemFamily"] == "Momentum" and mo["grantedEffect"]["color"] == "Dex"
    assert mo["grantedEffect"]["levels"]["1"]["manaMultiplier"] == 20
    assert set(mo["grantedEffect"]["excludeSkillTypes"]) == {"UsedByProxy", "Triggered", "Persistent"}
    assert gems["Herald of Ash"]["grantedEffect"]["levels"]["1"]["spiritReservationFlat"] == 30
    fow = gems["Fist of War II"]["grantedEffect"]
    assert fow["requireSkillTypes"] == ["Slam"] and fow["levels"]["1"]["manaMultiplier"] == 50
    text = gems["Magnified Area I"]["grantedEffect"]["statSets"][0]["levels"]["1"]["text"]
    assert "Supported Skills have 35% increased Area of Effect" in text
    assert gems["Embitter"]["grantedEffect"]["requireSkillTypes"] == ["Damage/Hit"]


def test_tree_and_items(data_dir):
    tree = kb.load("tree.json", data_dir)
    names = {n["name"]: n for n in tree["nodes"] if n.get("name")}
    ae = names["Ancestral Empowerment"]
    assert ae["ascendancy"] == "Titan" and ae["isNotable"]
    assert any("Ancestrally Boosted" in s for s in ae["stats"])
    assert sum(n["isKeystone"] for n in tree["nodes"]) >= 30
    uniques = {u["name"]: u for u in kb.load("uniques.json", data_dir)}
    assert len(uniques) > 300 and uniques["Ab Aeterno"]["base"] == "Grand Cuisses"
    bases = {b["name"] for b in kb.load("bases.json", data_dir)}
    assert {"Felled Greatclub", "Oak Greathammer"} <= bases
    assert len(kb.load("mods.json", data_dir)) > 5000


def test_cards_and_search(data_dir, tmp_path):
    counts = kb.write_cards(data_dir, tmp_path / "cards")
    assert counts["gems"] > 1000 and counts["passives"] > 1000
    card = (tmp_path / "cards" / "gems" / "fist-of-war-ii.md").read_text()
    assert "Family:** Fist of War" in card and "once every 4 seconds" in card
    hits = kb.search("ancestral empowerment", root=data_dir)
    assert hits[0].name == "Ancestral Empowerment [Titan]"
    assert kb.search("herald", ("gem",), root=data_dir)[0].kind == "gem"
    assert kb.find_gem("stampede", data_dir)["name"] == "Stampede"
    with pytest.raises(KeyError, match="ambiguous"):
        kb.find_gem("Fist of War", data_dir)


def test_changelog_detects_changes(data_dir, tmp_path):
    import json, shutil
    old = tmp_path / "old"
    shutil.copytree(data_dir, old)
    gems = json.loads((old / "gems.json").read_text())
    for g in gems:
        if g["name"] == "Stampede":
            g["grantedEffect"]["levels"]["1"]["baseMultiplier"] = 0.3
    gems = [g for g in gems if g["name"] != "Momentum"]
    (old / "gems.json").write_text(json.dumps(gems))
    cl = kb.changelog(old, data_dir, "aaa", "bbb")
    assert "Stampede" in cl.gems_changed and "Momentum" in cl.gems_added
    assert "Stampede" in cl.render()
