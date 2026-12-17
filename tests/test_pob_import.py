"""Smoke tests that drive the real PoB2 engine headlessly (needs LuaJIT)."""
import json
import shutil
from pathlib import Path

import pytest

from poe2advisor import build as buildmod
from poe2advisor.pob import Pob, find_luajit, PobError

FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_titan.json"


def _has_pob() -> bool:
    try:
        find_luajit()
    except PobError:
        return False
    return (Path(__file__).parents[1] / "vendor/pob2/src/HeadlessWrapper.lua").exists()


pytestmark = [pytest.mark.pob, pytest.mark.skipif(not _has_pob(), reason="LuaJIT/vendor/pob2 missing")]


@pytest.fixture(scope="module")
def pob():
    with Pob() as p:
        yield p


def test_character_json_import(pob):
    b = buildmod.from_character_json(pob, FIXTURE.read_text())
    assert (b.class_name, b.ascendancy, b.level) == ("Warrior", "Titan", 70)
    assert b.main_skill == "Leap Slam"
    assert "Momentum" in b.xml and "Felled Greatclub" in b.xml
    assert b.stats["Life"] > 0


def test_pob_code_roundtrip(pob):
    first = buildmod.from_character_json(pob, FIXTURE.read_text())
    again = buildmod.from_pob_code(pob, first.code, "rt")
    assert again.ascendancy == "Titan"
    assert again.main_skill == first.main_skill
    for stat in ("Life", "Mana", "CombinedDPS", "TotalEHP"):
        assert again.stats[stat] == pytest.approx(first.stats[stat])


def test_save_writes_xml_and_meta(pob, tmp_path):
    b = buildmod.from_character_json(pob, FIXTURE.read_text())
    meta_path = b.save(tmp_path)
    meta = json.loads(meta_path.read_text())
    assert meta["ascendancy"] == "Titan" and meta["code"]
    assert meta_path.with_suffix(".xml").read_text().startswith("<?xml")
