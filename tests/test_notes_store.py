"""notes_store: the folder notes file, without Tk.

The promises under test: user text outside the run record survives any
number of record rewrites byte for byte; a failed write leaves the old file
exactly as it was; the file round-trips whatever line endings it has.
"""
import datetime
import os
import random
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import notes_store as ns                                # noqa: E402

WHEN = datetime.datetime(2026, 12, 5, 14, 3, 9)


def _block(i=0, src="C:/data/run"):
    return ns.provenance_block("v1.5.1", src, WHEN, 19 + i, i)


# ------------------------------------------------------------- template ---
def test_template_fields_in_order():
    t = ns.template(datetime.date(2026, 12, 5))
    lines = t.split("\n")
    want = ["Sample:", "DAC:", "Culet:", "Gasket:", "Pressure medium:",
            "Pressure scale:", "Beamline:", "Date: 2026-12-05", "Operator:",
            "", "Notes:", ""]
    assert lines == want


def test_template_today_default_and_string():
    assert ("Date: " + datetime.date.today().isoformat()) in ns.template()
    assert "Date: 5 Dec" in ns.template("5 Dec")


def test_filename_constant():
    assert ns.FILENAME == "SPARTA_notes.txt"


# ------------------------------------------------------------- is_empty ---
def test_is_empty_cases():
    assert ns.is_empty(None)
    assert ns.is_empty("")
    assert ns.is_empty("  \n\r\n")
    t = ns.template("2026-01-01")
    assert ns.is_empty(t)
    assert ns.is_empty(ns.set_provenance(t, _block()))
    assert ns.is_empty(t.replace("\n", "\r\n"))
    assert not ns.is_empty(t.replace("Sample:", "Sample: olivine"))
    assert not ns.is_empty(ns.append_line(t, "loaded at 3 GPa"))
    assert not ns.is_empty("just a note")


# --------------------------------------------------------- provenance ---
def test_block_has_markers_and_fields():
    b = _block(2, "D:/x")
    lines = b.split("\n")
    assert lines[0] == ns.BEGIN_MARK and lines[-2] == ns.END_MARK
    assert lines[-1] == ""
    assert "SPARTA version: v1.5.1" in b
    assert "Source folder: D:/x" in b
    assert "Run time: 2026-12-05 14:03:09" in b
    assert "Traces loaded: 21" in b
    assert "Files skipped: 2" in b


def test_set_provenance_adds_at_end_then_replaces():
    t = ns.template("2026-12-05")
    one = ns.set_provenance(t, _block(1))
    assert one.startswith(t)
    assert one.endswith(_block(1))
    two = ns.set_provenance(one, _block(2))
    assert two == t + "\n" + _block(2)
    assert "Traces loaded: 20" not in two
    assert two.count(ns.BEGIN_MARK) == 1


def test_set_provenance_empty_text():
    assert ns.set_provenance("", _block()) == _block()
    assert ns.set_provenance(None, _block()) == _block()


def test_set_provenance_no_trailing_newline():
    out = ns.set_provenance("abc", _block())
    assert out == "abc\n\n" + _block()


def test_set_provenance_crlf_text_gets_crlf_block():
    t = "Sample: x\r\nNotes:\r\n"
    out = ns.set_provenance(t, _block())
    assert out.startswith(t)
    assert "\n" not in out.replace("\r\n", "")
    again = ns.set_provenance(out, _block(3))
    assert again.startswith(t) and "Traces loaded: 22" in again


def test_text_after_record_is_kept():
    t = "top\n" + _block(1) + "user wrote below\n"
    out = ns.set_provenance(t, _block(5))
    assert out == "top\n" + _block(5) + "user wrote below\n"


def test_orphan_begin_marker_is_user_text():
    t = "a\n" + ns.BEGIN_MARK + "\nhand text\n"
    out = ns.set_provenance(t, _block())
    assert out.startswith(t)
    assert out.endswith(_block())
    again = ns.set_provenance(out, _block(4))
    assert again.startswith(t)
    assert "hand text" in again


def test_strip_provenance():
    t = "x\n" + _block() + "y\n"
    assert ns.strip_provenance(t) == "x\ny\n"
    assert ns.strip_provenance("plain") == "plain"


def _random_user_text(rng):
    pieces = ["Sample: olivine", "", "  indented", "\u00e5ngstr\u00f6m \u03bb",
              "Notes:", "P = 12.3 +/- 0.1 GPa", "\t", "----- not a marker",
              ns.BEGIN_MARK + " but more", "end"]
    nl = rng.choice(["\n", "\r\n"])
    n = rng.randint(0, 12)
    s = nl.join(rng.choice(pieces) for _ in range(n))
    if rng.random() < 0.5:
        s += nl
    return s


def test_property_user_text_survives_rewrites():
    rng = random.Random(1234)
    for trial in range(300):
        before = _random_user_text(rng)
        after = _random_user_text(rng)
        text = ns.set_provenance(before, _block(0))
        # the user adds text below the record too, on some trials
        if rng.random() < 0.5:
            text = text + after
        else:
            after = ""
        snap = ns.strip_provenance(text)
        for k in range(rng.randint(1, 6)):
            text = ns.set_provenance(text, _block(k, "src%d" % k))
            assert ns.strip_provenance(text) == snap
            assert text.count(ns.END_MARK) == 1
        assert text.startswith(before)
        assert text.endswith(after)


# ------------------------------------------------------------ append_line --
def test_append_line_goes_above_record():
    t = ns.set_provenance(ns.template("2026-12-05"), _block())
    out = ns.append_line(t, "first")
    out = ns.append_line(out, "second")
    head = ns.template("2026-12-05")
    assert out == head + "first\nsecond\n" + "\n" + _block()


def test_append_line_without_record_and_empty():
    assert ns.append_line("", "x") == "x\n"
    assert ns.append_line(None, "x") == "x\n"
    assert ns.append_line("a", "x") == "a\nx\n"
    assert ns.append_line("a\r\n", "x") == "a\r\nx\r\n"


def test_append_line_flattens_newlines():
    out = ns.append_line("", "a\nb\r\nc")
    assert out == "a b c\n"


def test_append_line_keeps_text_below_record():
    t = "n\n\n" + _block() + "tail\n"
    out = ns.append_line(t, "x")
    assert out == "n\nx\n\n" + _block() + "tail\n"


def test_dated():
    assert ns.dated("hello", WHEN) == "2026-12-05 14:03  hello"


# -------------------------------------------------------------- the disk ---
def test_read_missing_is_none(tmp_path):
    assert ns.read(str(tmp_path)) is None


def test_write_read_round_trip_bytes(tmp_path):
    raw = (b"\xef\xbb\xbfSample: x\r\nmixed\nlone \xff byte\r\n"
           b"\xce\xbb end")
    p = tmp_path / ns.FILENAME
    p.write_bytes(raw)
    text = ns.read(str(tmp_path))
    out = ns.write(str(tmp_path), text)
    assert out == str(p)
    assert p.read_bytes() == raw
    # a record rewrite keeps every user byte
    ns.write(str(tmp_path), ns.set_provenance(text, _block()))
    data = p.read_bytes()
    assert data.startswith(raw)
    assert ns.strip_provenance(ns.read(str(tmp_path))).startswith(text)


def test_write_is_utf8(tmp_path):
    ns.write(str(tmp_path), "\u03bb = 694 nm\n")
    assert (tmp_path / ns.FILENAME).read_bytes() == \
        "\u03bb = 694 nm\n".encode("utf-8")


def _no_temp_left(folder):
    return [n for n in os.listdir(folder) if n != ns.FILENAME] == []


def test_failed_replace_keeps_old_file(tmp_path, monkeypatch):
    ns.write(str(tmp_path), "old notes\n")

    def boom(a, b):
        raise OSError("disk said no")

    monkeypatch.setattr(ns.os, "replace", boom)
    with pytest.raises(OSError):
        ns.write(str(tmp_path), "new notes\n")
    monkeypatch.undo()
    assert ns.read(str(tmp_path)) == "old notes\n"
    assert _no_temp_left(str(tmp_path))


def test_failed_encode_keeps_old_file(tmp_path):
    ns.write(str(tmp_path), "old notes\n")
    with pytest.raises(OSError):
        ns.write(str(tmp_path), "bad \ud800 surrogate")
    assert ns.read(str(tmp_path)) == "old notes\n"
    assert _no_temp_left(str(tmp_path))


def test_failed_write_mid_stream_keeps_old_file(tmp_path, monkeypatch):
    ns.write(str(tmp_path), "old notes\n")
    real = ns.os.fdopen

    class Broken(object):
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.f.close()

        def write(self, data):
            self.f.write(data[:3])
            raise OSError("no space left")

    monkeypatch.setattr(ns.os, "fdopen", lambda fd, mode: Broken(real(fd, mode)))
    with pytest.raises(OSError):
        ns.write(str(tmp_path), "new notes that are longer\n")
    monkeypatch.undo()
    assert ns.read(str(tmp_path)) == "old notes\n"
    assert _no_temp_left(str(tmp_path))


def test_write_missing_folder_raises(tmp_path):
    with pytest.raises(OSError):
        ns.write(str(tmp_path / "nope"), "x")


def test_module_has_no_tk_or_app():
    src = open(ns.__file__, encoding="utf-8").read()
    assert "tkinter" not in src
    assert "import app" not in src
