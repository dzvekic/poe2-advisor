"""sync with a mocked GGG API + diff between snapshots, using the real PoB engine."""
import copy
import json
import time
from pathlib import Path

import httpx
import pytest

from poe2advisor import api, auth, build as buildmod, diff as diffmod, sync as syncmod
from poe2advisor.pob import Pob, PobError, find_luajit

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "synthetic_titan.json").read_text())


def _has_pob():
    try:
        find_luajit()
        return True
    except PobError:
        return False


pytestmark = [pytest.mark.pob, pytest.mark.skipif(not _has_pob(), reason="LuaJIT missing")]


@pytest.fixture(scope="module")
def pob():
    with Pob() as p:
        yield p


def _later_version():
    """Same character after some play: +2 levels, extra support, new weapon."""
    data = copy.deepcopy(FIXTURE)
    ch = data["character"]
    ch["level"] = 72
    ch["skills"][0]["socketedItems"].append({
        "support": True, "typeLine": "Magnified Area I",
        "properties": [{"name": "Level", "values": [["1", 0]]}]})
    ch["equipment"][0].update({"typeLine": "Oak Greathammer", "baseType": "Oak Greathammer"})
    return data


class MemStore(auth.TokenStore):
    def __init__(self):
        self.tokens = auth.Tokens("AT", "RT", time.time() + 3600)

    def load(self):
        return self.tokens

    def save(self, t):
        self.tokens = t


def test_sync_saves_raw_and_builds(pob, tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_CLIENT_ID", "myapp")
    monkeypatch.setenv("POE2_CONTACT", "me@example.com")
    monkeypatch.setattr(syncmod, "CHARACTERS", tmp_path)
    monkeypatch.setattr(syncmod.save_raw, "__defaults__", (tmp_path,))

    def handler(req):
        if req.url.path == "/character/poe2":
            return httpx.Response(200, json={"characters": [
                {"name": "SyntheticTitan", "class": "Titan", "level": 70, "current": True}]})
        if req.url.path == "/character/poe2/SyntheticTitan":
            return httpx.Response(200, json=FIXTURE)
        return httpx.Response(404)

    a = api.PoeApi(http=httpx.Client(transport=httpx.MockTransport(handler)), store=MemStore())
    b, raw_path = syncmod.sync(a, pob)  # no name: picks the current character
    assert b.source == "oauth" and b.ascendancy == "Titan"
    assert json.loads(raw_path.read_text())["character"]["name"] == "SyntheticTitan"

    with pytest.raises(api.ApiError, match="not on this account"):
        syncmod.sync(a, pob, "SomeoneElse")


def test_diff_reports_gear_supports_level_and_stats(pob):
    old = buildmod.from_character_json(pob, json.dumps(FIXTURE))
    new = buildmod.from_character_json(pob, json.dumps(_later_version()))
    d = diffmod.diff(old, new)
    text = d.render()
    assert d.level == (70, 72)
    assert any("Felled Greatclub" in g and "Oak Greathammer" in g for g in d.gear), text
    assert any("Magnified Area I" in s for s in d.skills), text
    assert "Life" in d.stats  # +2 levels -> more life
    assert d.stats["Life"][1] > d.stats["Life"][0]


def test_diff_identical_is_empty(pob):
    a = buildmod.from_character_json(pob, json.dumps(FIXTURE))
    b = buildmod.from_character_json(pob, json.dumps(FIXTURE))
    d = diffmod.diff(a, b)
    assert d.empty and "No changes." in d.render()


def test_save_and_load_snapshot(pob, tmp_path):
    b = buildmod.from_character_json(pob, json.dumps(FIXTURE))
    loaded = buildmod.load(b.save(tmp_path))
    assert loaded.nodes == b.nodes and loaded.xml == b.xml
    assert buildmod.snapshots("SyntheticTitan", tmp_path)
