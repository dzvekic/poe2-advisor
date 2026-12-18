from pathlib import Path

import pytest

from poe2advisor import build as buildmod, supports
from poe2advisor.pob import Pob, PobError, find_luajit

FIXTURE = (Path(__file__).parent / "fixtures" / "synthetic_titan.json").read_text()


def test_pick_candidates_tiers_family_lineage():
    allowed = [
        {"name": "Brutality I", "family": "Brutality", "tier": 1, "color": "Str", "socketed": False},
        {"name": "Brutality II", "family": "Brutality", "tier": 2, "color": "Str", "socketed": False},
        {"name": "Heft", "family": "Heft", "tier": 5, "color": "Str", "socketed": False},
        {"name": "Fist Of Kalguur", "family": "Fist of War", "tier": 0, "color": "None", "socketed": False},
        {"name": "Momentum", "family": "Momentum", "tier": 2, "color": "Dex", "socketed": True},
        {"name": "Momentum II", "family": "Momentum", "tier": 3, "color": "Dex", "socketed": False},
    ]
    c = supports.pick_candidates(allowed, {"Momentum": "Momentum"}, max_tier=3, lineage=False)
    names = {x["name"]: x for x in c}
    assert set(names) == {"Brutality I", "Brutality II", "Momentum II"}
    assert names["Momentum II"]["replace"] == "Momentum" and "replace" not in names["Brutality I"]
    assert "Fist Of Kalguur" in {x["name"] for x in supports.pick_candidates(allowed, {}, 5, True)}


def test_metrics_converts_per_use():
    m = supports.metrics({"TotalDPS": 100.0, "CombinedDPS": 400.0, "AverageDamage": 300.0, "showAverage": True,
                          "AreaOfEffectRadius": 14})
    assert m["dps"] == 200.0 and m["aoe"] == 14


def test_best_per_family_keeps_first():
    rows = [{"name": "Brutality II", "family": "Brutality"}, {"name": "Heft", "family": "Heft"},
            {"name": "Brutality I", "family": "Brutality"}]
    assert [r["name"] for r in supports.best_per_family(rows)] == ["Brutality II", "Heft"]


def _has_pob():
    try:
        find_luajit()
        return True
    except PobError:
        return False


@pytest.mark.pob
@pytest.mark.skipif(not _has_pob(), reason="LuaJIT missing")
def test_best_support_on_synthetic_titan():
    with Pob() as pob:
        xml = buildmod.from_character_json(pob, FIXTURE).xml
        r = supports.best_support(pob, xml, "synthetic", "Leap Slam", max_tier=2)
    assert r["skill"] == "Leap Slam" and r["base"]["dps"] > 0
    assert [e["name"] for e in r["current"]] == ["Momentum"]
    assert r["current"][0]["value"]["dps"]["delta"] == 0  # Moved2m condition off by default
    names = {c["name"] for c in r["candidates"]}
    assert "Brutality I" in names and "Momentum" not in names
    assert all((c["tier"] or 0) <= 2 for c in r["candidates"])
    # PoB-legal only: spell-only supports never offered for an attack
    assert not names & {"Arcane Surge", "Rapid Casting I", "Considered Casting"}
    top = r["candidates"][0]
    assert top["delta"]["dps"]["delta"] >= r["candidates"][-1]["delta"]["dps"]["delta"]
    assert "Leap Slam" in supports.render(r)
