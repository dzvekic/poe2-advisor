import json
from pathlib import Path

import pytest

from poe2advisor import build as buildmod, calc
from poe2advisor.pob import Pob, PobError, find_luajit

FIXTURE = (Path(__file__).parent / "fixtures" / "synthetic_titan.json").read_text()
QUEST_SPIRIT = "questAct 1FreythornKing In The Mists"


# ---------------------------------------------------------------- pure

def test_parse_changes_dsl():
    ops = calc.parse_changes(
        "swap Stampede: Momentum -> Magnified Area I; add Leap Slam: Brutality 2; "
        "remove Leap Slam: Momentum; level Leap Slam: Leap Slam 12; alloc Heavy Buffer; "
        "dealloc 12345; main Boneshatter; off Stampede: Momentum; config enemyIsBoss = None"
    )
    assert [o["op"] for o in ops] == [
        "swap_support", "add_support", "remove_gem", "set_gem_level", "alloc_node",
        "dealloc_node", "main_skill", "toggle_gem", "set_config"]
    assert ops[0] == {"op": "swap_support", "skill": "Stampede", "from": "Momentum", "to": "Magnified Area I"}
    assert ops[1]["level"] == 2 and ops[3]["level"] == 12
    assert ops[7]["enabled"] is False


def test_parse_changes_json_and_errors():
    assert calc.parse_changes('[{"op":"alloc_node","node":1}]') == [{"op": "alloc_node", "node": 1}]
    with pytest.raises(ValueError, match="can't parse"):
        calc.parse_changes("frobnicate everything")
    assert calc.parse_changes(f"config {QUEST_SPIRIT} = true")[0]["value"] is True


def _raw(**skill):
    base = {"group": 1, "groupLabel": "Slam", "skill": "Slam", "TotalDPS": 100.0,
            "TotalDotDPS": 0.0, "CombinedDPS": 100.0, "AverageDamage": 300.0, "Speed": 0.5}
    base.update(skill)
    return {"className": "Warrior", "ascendClassName": "Titan", "level": 50, "mainGroup": 1,
            "skills": [base], "supports": [], "attributes": {"Str": 52, "Dex": 9, "Int": 4},
            "defence": {"Spirit": 30, "SpiritReserved": 30, "SpiritUnreserved": -10, "FireResist": 80,
                        "FireResistOverCap": 5, "ColdResist": 40, "LightningResist": 75}, "config": {}}


def test_show_average_converted_to_per_second():
    r = calc.shape(_raw(showAverage=True, CombinedDPS=300.0))
    s = r["skills"][0]
    assert s["damage_per_use"] == 300.0
    assert s["combined_dps"] == pytest.approx(100.0)  # per-second DPS comes from TotalDPS


def test_capacity_and_warnings():
    raw = _raw()
    raw["supports"] = [{"color": "Dex", "enabled": True}, {"color": "Dex", "enabled": True},
                       {"color": "Int", "enabled": False}]
    r = calc.shape(raw)
    assert r["support_capacity"]["Dex"] == {"attribute": 9, "used": 2, "max": 1, "free": -1}
    assert r["support_capacity"]["Int"]["used"] == 0  # disabled supports don't count
    text = " ".join(r["warnings"])
    assert "Dex support capacity exceeded" in text
    assert "Spirit over-reserved: needs 40" in text
    assert "Cold resistance 40%" in text and "Fire resistance" not in text
    assert "No quest rewards" in text


# ---------------------------------------------------------------- engine

def _has_pob():
    try:
        find_luajit()
        return True
    except PobError:
        return False


engine = pytest.mark.skipif(not _has_pob(), reason="LuaJIT missing")


@pytest.fixture(scope="module")
def pob():
    with Pob() as p:
        yield p


@pytest.fixture(scope="module")
def xml(pob):
    return buildmod.from_character_json(pob, FIXTURE).xml


@pytest.mark.pob
@engine
def test_calc_report(pob, xml):
    r = calc.calc(pob, xml)
    assert r["character"] == {"class": "Warrior", "ascendancy": "Titan", "level": 70}
    assert r["main_skill"]["skill"] == "Leap Slam"
    assert r["main_skill"]["combined_dps"] > 0
    names = {s["skill"] for s in r["skills"]}
    assert {"Leap Slam", "Mace Strike"} <= names
    # Momentum is a Dex support (PoB colour 2)
    assert r["support_capacity"]["Dex"]["used"] == 1
    assert r["pools"]["life"]["max"] > 0 and "Fire" in r["resistances"]


@pytest.mark.pob
@engine
def test_whatif_gem_level_raises_dps(pob, xml):
    res = calc.whatif(pob, xml, calc.parse_changes("level Leap Slam: Leap Slam 15"))
    d = res["deltas"]["skill.Leap Slam#1.combined_dps"]
    assert d["after"] > d["before"]


@pytest.mark.pob
@engine
def test_whatif_swap_support_changes_area_and_capacity(pob, xml):
    res = calc.whatif(pob, xml, calc.parse_changes("swap Leap Slam: Momentum -> Magnified Area I"))
    assert res["changes"] == ["Leap Slam: Momentum -> Magnified Area I"]
    assert res["deltas"]["skill.Leap Slam#1.aoe_radius"]["after"] > res["deltas"]["skill.Leap Slam#1.aoe_radius"]["before"]
    assert res["deltas"]["support_capacity.Dex.free"]["delta"] == 1


@pytest.mark.pob
@engine
def test_whatif_config_quest_spirit(pob, xml):
    res = calc.whatif(pob, xml, calc.parse_changes(f"config {QUEST_SPIRIT} = true"))
    # synthetic char has no other Spirit (PoB reports 0 as 1), so +30 lands at exactly 30
    assert res["deltas"]["spirit.max"]["after"] == 30


@pytest.mark.pob
@engine
def test_whatif_errors_are_readable(pob, xml):
    with pytest.raises(PobError, match="^Unrecognised gem name 'Zzqxv'"):
        calc.whatif(pob, xml, calc.parse_changes("add Leap Slam: Zzqxv"))
    with pytest.raises(PobError, match="^no passive named"):
        calc.whatif(pob, xml, calc.parse_changes("alloc Not A Node"))
    with pytest.raises(PobError, match="^no skill named"):
        calc.whatif(pob, xml, calc.parse_changes("add Missing Skill: Momentum"))


def test_movement_speed_skill_reports_per_use_only():
    # Stampede gem text: "The speed of this Skill is affected by movement speed instead of Attack speed."
    r = calc.shape(_raw(showAverage=True, CombinedDPS=300.0, AverageDamage=300.0, speedFromMovement=True))
    s = r["skills"][0]
    assert s["damage_per_use"] == 300.0
    assert s["combined_dps"] is None and s["uses_per_sec"] is None
    assert s["speed_from_movement"] is True


def test_no_damage_stat_set_is_skipped():
    raw = _raw(dealsNoDamage=True, statSetCount=3)
    assert calc.shape(raw)["skills"] == []
