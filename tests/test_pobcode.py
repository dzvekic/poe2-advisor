import pytest

from poe2advisor import pobcode


def test_roundtrip():
    xml = '<?xml version="1.0"?><PathOfBuilding2><Build level="90"/></PathOfBuilding2>'
    assert pobcode.decode(pobcode.encode(xml)) == xml


def test_decode_accepts_missing_padding_and_whitespace():
    code = pobcode.encode("<PathOfBuilding2/>").rstrip("=")
    assert pobcode.decode(f"  {code}\n") == "<PathOfBuilding2/>"


def test_decode_rejects_links():
    with pytest.raises(ValueError, match="link"):
        pobcode.decode("https://pobb.in/abc")
