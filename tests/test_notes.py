"""v1.5.1 folder notes in the program (My notes > This folder).

The file logic is notes_store's (tests/test_notes_store.py); these tests
check the wiring: the scope switch, the template, the run record after a
Run, the debounced save, loading a processed folder, the Export dialog's
"Include notes file", and that a folder without processed CSVs (a raw
data folder) never receives a notes file. Temporary folders only.
"""
import os
import subprocess
import sys

import pytest

import app
import notes_store
from conftest import gui, make_result, offscreen, open_dialog, shared_app

USES_APP = True
pytestmark = gui

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)


@pytest.fixture(scope="module")
def a():
    return shared_app()


@pytest.fixture(autouse=True)
def _restore(a):
    yield
    a._notes_cancel_job()
    a._notes_wait()
    a._set_notes_dir(None)
    a.notes_scope.set("general")
    a.settings.pop("notes_scope", None)
    a.ref_kind.set("My notes")


def _out(tmp_path, name="run_absorbance", csvs=1):
    d = tmp_path / name
    d.mkdir()
    for i in range(csvs):
        (d / ("D_S_%dp0_absorbance.csv" % (i + 1))).write_text(
            "Wavelength_nm\n1\n")
    return d


def _recs(n=2):
    return [make_result("N %d.00 GPa" % (i + 1), float(i + 1))
            for i in range(n)]


def _run(a, dest, skipped=(), in_dir="C:/raw/folder"):
    a.in_var.set(in_dir)
    a._finish_run([dict(r) for r in _recs()], list(skipped), str(dest),
                  wrote_reduction=True)


def _folder_view(a):
    a.ref_kind.set("My notes")
    a.notes_scope.set("folder")
    a._on_notes_scope()


# --------------------------------------------------------------- scope ---
def test_scope_row_only_with_my_notes(a):
    a.ref_kind.set("My notes")
    assert a._notes_scope_row.winfo_manager() == "pack"
    views = [v for v in a._ref_views().keys()]
    a.ref_kind.set(views[0])
    assert not a._notes_scope_row.winfo_manager()
    a.ref_kind.set("My notes")
    assert [b.cget("text") for b in a._notes_scope_btns.values()] == \
        ["General", "This folder"]


def test_folder_scope_without_a_run_shows_the_hint(a):
    _folder_view(a)
    assert a.ref.get("1.0", "end-1c") == app.NOTES_NO_FOLDER
    assert str(a.ref.cget("state")) == "disabled"
    assert a.settings["notes_scope"] == "folder"
    # General keeps the settings scratchpad
    a.notes_scope.set("general")
    a._on_notes_scope()
    assert str(a.ref.cget("state")) == "normal"


# ----------------------------------------------------------- run record ---
def test_run_writes_template_and_record(a, tmp_path):
    out = _out(tmp_path)
    _run(a, out, skipped=[{"raw": "x.001", "reason": "bad"}])
    text = notes_store.read(str(out))
    assert text is not None
    for f in notes_store.TEMPLATE_FIELDS:
        assert f + ":" in text
    assert "SPARTA version: %s" % app.APP_VERSION in text
    assert "Source folder: C:/raw/folder" in text
    assert "Traces loaded: 2" in text
    assert "Files skipped: 1" in text
    assert notes_store.is_empty(text)          # nothing of the user's yet


def test_user_text_survives_reruns(a, tmp_path):
    out = _out(tmp_path)
    mine = "Sample: Fe-bearing opx\r\nmy own line\r\n\r\n"
    notes_store.write(str(out), mine)
    _run(a, out)
    _run(a, out)
    text = notes_store.read(str(out))
    assert text.startswith(mine)                # byte for byte, CRLF kept
    assert text.count(notes_store.BEGIN_MARK) == 1
    assert "\r\n" in text.split(notes_store.BEGIN_MARK)[1]


def test_no_notes_without_processed_csvs(a, tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "D_S_1p0.001").write_text("1 2\n")
    assert a._set_notes_dir(str(raw)) is None   # a folder of raw files
    a._finish_run([dict(r) for r in _recs()], [], str(raw))
    assert a._notes_dir_get() is None
    assert not (raw / notes_store.FILENAME).exists()
    assert a._notes_append("x") is False
    assert not (raw / notes_store.FILENAME).exists()


def test_cancelled_and_viewer_runs_write_nothing(a, tmp_path):
    out = _out(tmp_path)
    a._finish_run([dict(r) for r in _recs()], [], str(out),
                  wrote_reduction=True, cancelled=True)
    assert not (out / notes_store.FILENAME).exists()
    a._finish_run([dict(r) for r in _recs()], [], str(out))   # a load
    assert not (out / notes_store.FILENAME).exists()


# ------------------------------------------------------------- editing ---
def test_edit_is_saved_debounced_and_on_flush(a, tmp_path):
    out = _out(tmp_path)
    _run(a, out)
    _folder_view(a)
    assert a._notes_shown == "folder"
    shown = a.ref.get("1.0", "end-1c")
    assert shown.startswith("Sample:")
    a.ref.insert("1.0", "hello ")
    a.ref.event_generate("<<Modified>>")
    a.root.update()
    assert a._notes_job is not None             # a save is queued
    a._notes_flush(sync=False)                  # what the timer runs
    a._notes_wait()
    assert notes_store.read(str(out)).startswith("hello Sample:")
    # FocusOut / view change: saved at once
    a.ref.insert("end", "\nlast")
    a._save_user_notes()
    assert notes_store.read(str(out)).endswith("last")


def test_untouched_template_is_not_written_on_load(a, tmp_path):
    out = _out(tmp_path)
    a._finish_run([dict(r) for r in _recs()], [], str(out))   # load only
    _folder_view(a)
    assert a.ref.get("1.0", "end-1c").startswith("Sample:")
    a._save_user_notes()
    assert not (out / notes_store.FILENAME).exists()


def test_load_reads_existing_notes(a, tmp_path):
    out = _out(tmp_path)
    notes_store.write(str(out), "Sample: from disk\n")
    _folder_view(a)
    a._finish_run([dict(r) for r in _recs()], [], str(out))
    assert a.ref.get("1.0", "end-1c") == "Sample: from disk\n"


def test_failed_write_goes_to_the_status_line(a, tmp_path):
    out = _out(tmp_path)
    _run(a, out)
    _folder_view(a)
    for n in os.listdir(str(out)):                    # no longer a run folder
        if n.endswith("_absorbance.csv"):
            os.remove(str(out / n))
    a.ref.insert("1.0", "x")
    a._save_user_notes()
    assert a._status_full.startswith("Folder notes not saved")


def test_sessions_keep_their_folder(a, tmp_path):
    out = _out(tmp_path)
    _run(a, out)
    i0 = a.active
    a._new_session()
    try:
        assert a._notes_dir_get() is None
        a._switch_session(i0)
        assert a._notes_dir_get() == os.path.abspath(str(out))
    finally:
        while len(a.sessions) > 1:
            a._close_session(len(a.sessions) - 1)


# -------------------------------------------------------------- export ---
def _export(a, dest, on):
    with offscreen(a):
        win = open_dialog(a._open_export_dialog)
        try:
            default = a.exp_notes.get()
            a.exp_notes.set(on)
            a._export_dest.set(str(dest))
            res = a._export_dialog_write()
        finally:
            win.destroy()
    return default, res


def test_export_copies_notes_when_they_hold_text(a, tmp_path):
    out = _out(tmp_path)
    _run(a, out)
    dest = tmp_path / "exp"
    default, res = _export(a, dest, False)
    assert default is False                      # untouched template
    assert not (dest / notes_store.FILENAME).exists()
    notes = notes_store.append_line(notes_store.read(str(out)), "real note")
    notes_store.write(str(out), notes)
    a._set_notes_dir(str(out))
    default, res = _export(a, dest, True)
    assert default is True
    assert res["notes"]
    assert notes_store.read(str(dest)) == notes


def test_export_keeps_a_different_notes_file(a, tmp_path):
    out = _out(tmp_path)
    notes_store.write(str(out), "Sample: A\n")
    a._finish_run([dict(r) for r in _recs()], [], str(out))
    dest = tmp_path / "exp"
    dest.mkdir()
    notes_store.write(str(dest), "Sample: B\n")
    _d, res = _export(a, dest, True)
    assert res["notes"] is None
    assert notes_store.read(str(dest)) == "Sample: B\n"


# ----------------------------------------------------------------- cli ---
def test_cli_export_notes_flag(tmp_path):
    src = _out(tmp_path, "proc", csvs=0)
    demo = os.path.join(TOOL, "demo_data")
    env = dict(os.environ)
    r = subprocess.run([sys.executable, os.path.join(TOOL, "cli.py"),
                        "reduce", demo, "--out", str(src)],
                       env=env, capture_output=True, text=True, cwd=TOOL,
                       timeout=300)
    assert r.returncode == 0, r.stderr
    notes_store.write(str(src), "Sample: cli\n")
    for flag, want in (("--no-notes", False), ("--notes", True)):
        dest = tmp_path / ("e" + flag)
        r = subprocess.run([sys.executable, os.path.join(TOOL, "cli.py"),
                            "export", str(src), "--out", str(dest), flag],
                           env=env, capture_output=True, text=True,
                           cwd=TOOL, timeout=300)
        assert r.returncode == 0, r.stderr
        assert (dest / notes_store.FILENAME).exists() is want
        assert ("+ notes" in r.stdout) is want
