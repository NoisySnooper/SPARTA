"""The settings file is .sparta_settings.json; a folder that only
has the old .quicklook_settings.json is brought forward by COPYING it.

Every file here lives in pytest's tmp_path. The two live files beside the
program are only stat()ed, before and after, to prove nothing touched them.
No Tk.
"""
import json
import os

import pytest

import app

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = [os.path.join(HERE, ".sparta_settings.json"),
        os.path.join(HERE, ".quicklook_settings.json")]
OLD = ".quicklook_settings.json"
NEW = ".sparta_settings.json"


def _stat(p):
    try:
        st = os.stat(p)
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


@pytest.fixture(scope="module", autouse=True)
def _live_files_untouched():
    before = [_stat(p) for p in LIVE]
    yield
    assert [_stat(p) for p in LIVE] == before, "a live settings file changed"


def _write(p, data):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f)


def _bytes(p):
    with open(p, "rb") as f:
        return f.read()


def test_settings_file_names_new_and_legacy():
    assert os.path.basename(app.SETTINGS_PATH) != OLD
    assert app.LEGACY_SETTINGS_NAME == OLD
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert 'SETTINGS_PATH = os.path.join(TOOL_DIR, ".sparta_settings.json")' \
        in src


def test_old_only_is_copied_and_left_alone(tmp_path):
    old, new = str(tmp_path / OLD), str(tmp_path / NEW)
    _write(old, {"theme": "light", "in_dir": "C:/data"})
    raw = _bytes(old)
    st = os.stat(old)
    path, note = app.settings_file_migrate(new, old)
    assert path == new
    assert note and "copied" in note and OLD in note and NEW in note
    assert _bytes(new) == raw                      # byte-for-byte copy
    assert _bytes(old) == raw                      # old file unchanged
    assert os.stat(old).st_mtime_ns == st.st_mtime_ns
    assert sorted(os.listdir(str(tmp_path))) == sorted([OLD, NEW])


def test_new_present_wins_and_old_is_not_read(tmp_path):
    old, new = str(tmp_path / OLD), str(tmp_path / NEW)
    _write(old, {"theme": "light"})
    _write(new, {"theme": "black"})
    raw_old, raw_new = _bytes(old), _bytes(new)
    assert app.settings_file_migrate(new, old) == (new, None)
    assert _bytes(new) == raw_new and _bytes(old) == raw_old


def test_neither_present_is_a_first_launch(tmp_path):
    old, new = str(tmp_path / OLD), str(tmp_path / NEW)
    assert app.settings_file_migrate(new, old) == (new, None)
    assert os.listdir(str(tmp_path)) == []


def test_same_path_does_nothing(tmp_path):
    p = str(tmp_path / OLD)
    _write(p, {"x": 1})
    assert app.settings_file_migrate(p, p) == (p, None)
    assert os.listdir(str(tmp_path)) == [OLD]


def test_failed_copy_reads_old_file_and_leaves_no_half_file(tmp_path,
                                                            monkeypatch):
    old, new = str(tmp_path / OLD), str(tmp_path / NEW)
    _write(old, {"theme": "light"})
    raw = _bytes(old)
    import shutil

    def boom(src, dst, *a, **k):
        with open(dst, "w") as f:          # a half-written temp file
            f.write("{")
        raise OSError("disk full")
    monkeypatch.setattr(shutil, "copyfile", boom)
    path, note = app.settings_file_migrate(new, old)
    assert path == old
    assert "could not copy" in note and "disk full" in note
    assert _bytes(old) == raw
    assert sorted(os.listdir(str(tmp_path))) == [OLD]   # no temp, no new


class _Host(object):
    """Just enough of an App for _load_settings / _log_fault."""
    _log_fault = app.App._log_fault

    def __init__(self, log):
        self._error_log_path = log


def _load(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "SETTINGS_PATH", str(tmp_path / NEW))
    h = _Host(str(tmp_path / "errors.log"))
    return h, app.App._load_settings(h)


def test_load_settings_migrates_beside_settings_path(tmp_path, monkeypatch):
    _write(str(tmp_path / OLD), {"theme": "light", "ui_font_size": 9})
    h, s = _load(tmp_path, monkeypatch)
    assert s == {"theme": "light", "ui_font_size": 9}
    assert os.path.isfile(str(tmp_path / NEW))
    assert "copied" in h._settings_note
    assert not os.path.exists(str(tmp_path / "errors.log"))


def test_load_settings_failed_copy_reads_old(tmp_path, monkeypatch):
    _write(str(tmp_path / OLD), {"theme": "light"})
    monkeypatch.setattr(app, "settings_file_migrate",
                        lambda new, old: (old, "Settings: could not copy x"))
    h, s = _load(tmp_path, monkeypatch)
    assert s == {"theme": "light"}
    assert "could not copy" in h._settings_note
    log = open(str(tmp_path / "errors.log"), encoding="utf-8").read()
    assert "handled at settings copy" in log


def test_load_settings_first_launch_is_quiet(tmp_path, monkeypatch):
    h, s = _load(tmp_path, monkeypatch)
    assert s == {} and h._settings_note is None
    assert os.listdir(str(tmp_path)) == []


def test_corrupt_settings_are_logged_once(tmp_path, monkeypatch):
    with open(str(tmp_path / NEW), "w") as f:
        f.write("{not json")
    h, s = _load(tmp_path, monkeypatch)
    assert s == {}
    app.App._load_settings(h)
    log = open(str(tmp_path / "errors.log"), encoding="utf-8").read()
    assert log.count("handled at settings load") == 1
    assert "Traceback" not in log
