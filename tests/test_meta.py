"""Meta cache and guide notes: no network, temp data dir."""
import json
import time

import pytest
from typer.testing import CliRunner

from poe2advisor import meta
from poe2advisor.cli import app

LEAGUE = "Conquerors of Wraeclast"
EXTRACT = {"title": "Titan Stampede", "sample_size": 396,
           "sections": {"main_skills": [{"name": "Stampede", "pct": 100}],
                        "all_skills": [{"name": "Fist of War III", "pct": 90}, {"name": "Aftershock II", "pct": 93}]}}


@pytest.fixture(autouse=True)
def tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(meta, "META", tmp_path / "meta")
    monkeypatch.setattr(meta, "GUIDES", tmp_path / "guides")
    return tmp_path


def test_url_and_slug():
    assert meta.league_slug(LEAGUE) == "conquerorsofwraeclast"
    assert meta.url_for(LEAGUE, "Titan", "Stampede") == \
        "https://poe.ninja/poe2/builds/conquerorsofwraeclast?class=Titan&skills=Stampede"
    assert meta.url_for(LEAGUE) == "https://poe.ninja/poe2/builds/conquerorsofwraeclast"
    assert meta.url_for(LEAGUE, skill="Herald of Ash").endswith("?skills=Herald%20of%20Ash")


def test_save_load_ttl(tmp_data):
    p = meta.save(LEAGUE, "Titan", "Stampede", EXTRACT)
    assert p.parent.name == "conquerorsofwraeclast" and p.name == "titan-stampede.json"
    d = meta.load(LEAGUE, "Titan", "Stampede")
    assert d["fresh"] and d["sample_size"] == 396 and d["age_hours"] < 0.01
    raw = json.loads(p.read_text())
    raw["fetched_epoch"] = time.time() - 25 * 3600
    p.write_text(json.dumps(raw))
    assert not meta.load(LEAGUE, "Titan", "Stampede")["fresh"]
    assert meta.load(LEAGUE, "Titan", "Sunder") is None


def test_save_rejects_empty():
    with pytest.raises(ValueError):
        meta.save(LEAGUE, "Titan", None, {"sections": {}})


def test_render():
    meta.save(LEAGUE, "Titan", "Stampede", EXTRACT)
    out = meta.render(meta.load(LEAGUE, "Titan", "Stampede"))
    assert "Titan / Stampede" in out and "396 characters" in out and "Fist Of War III" not in out
    assert "All Skills: Fist of War III 90%, Aftershock II 93%" in out


def _guide(title, patch, **kw):
    return {"title": title, "url": "https://example.com/" + title, "source": "maxroll", "patch": patch,
            "updated": "2026-12-10", "summary": "s", **kw}


def test_guides_discard_stale():
    meta.save_guides("Titan Stampede", "0.4.0", [_guide("new", "0.4.0"), _guide("old", "0.3.1")])
    d = meta.load_guides("titan stampede")
    assert [g["title"] for g in d["guides"]] == ["new"] and d["discarded_stale"] == ["old"]
    with pytest.raises(ValueError):
        meta.save_guides("x", "0.4.0", [{"title": "no url", "patch": "0.4.0"}])


def test_cli_meta_exit_codes():
    r = CliRunner()
    res = r.invoke(app, ["meta", "--league", LEAGUE, "--ascendancy", "Titan", "--skill", "Stampede"])
    assert res.exit_code == 2 and "poe.ninja/poe2/builds/conquerorsofwraeclast?class=Titan" in res.output
    res = r.invoke(app, ["meta", "save", "--league", LEAGUE, "--ascendancy", "Titan", "--skill", "Stampede"],
                   input=json.dumps(json.dumps(EXTRACT)))  # extractor returns a JSON string
    assert res.exit_code == 0, res.output
    res = r.invoke(app, ["meta", "--league", LEAGUE, "--ascendancy", "Titan", "--skill", "Stampede"])
    assert res.exit_code == 0 and "Aftershock II 93%" in res.output
    assert r.invoke(app, ["meta", "save", "--league", LEAGUE], input="{}").exit_code == 1


def test_cli_guides():
    r = CliRunner()
    assert r.invoke(app, ["guides", "Titan Stampede"]).exit_code == 2
    res = r.invoke(app, ["guides", "Titan Stampede", "--save", "--patch", "0.4.0"],
                   input=json.dumps([_guide("new", "0.4.0", setup="Stampede + Fist of War"), _guide("old", "0.3")]))
    assert res.exit_code == 0, res.output
    res = r.invoke(app, ["guides", "Titan Stampede"])
    assert res.exit_code == 0 and "setup: Stampede + Fist of War" in res.output and "discarded (other patch): old" in res.output
