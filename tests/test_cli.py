from poe2advisor.cli import _read_if_file


def test_long_code_is_not_treated_as_path():
    code = "eN" + "x" * 5000
    assert _read_if_file(code) == code


def test_reads_file(tmp_path):
    f = tmp_path / "code.txt"
    f.write_text("abc")
    assert _read_if_file(str(f)) == "abc"
