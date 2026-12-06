"""The Data panel: folder menu, folder cards, skipped files and drag and drop."""

import os
import pytest
import struct
import sys
from conftest import gui, make_result, realized, ROOT, shared_app
from helpers import _inside

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


def _res(label, pval):
    return make_result(label, pval, n=40, pstr=label.split()[0])


def _load(a, results, dest="d"):
    a._finish_run([dict(r) for r in results], [], dest)

_win = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


# ------------------------------------------------------------------- drop ---
def _fake_hdrop(paths):
    """A genuine DROPFILES block, byte-for-byte what Explorer hands over."""
    import ctypes
    k32 = ctypes.windll.kernel32
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    blob = ("\0".join(paths) + "\0\0").encode("utf-16-le")
    data = struct.pack("<IiiII", 20, 0, 0, 0, 1) + blob   # fWide = 1
    h = k32.GlobalAlloc(0x0002, len(data))
    p = k32.GlobalLock(ctypes.c_void_p(h))
    ctypes.memmove(p, data, len(data))
    k32.GlobalUnlock(ctypes.c_void_p(h))
    return h


def _real_shell32():
    import ctypes
    from ctypes import wintypes
    sh = ctypes.windll.shell32
    sh.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT,
                                  wintypes.LPWSTR, wintypes.UINT]
    sh.DragQueryFileW.restype = wintypes.UINT
    sh.DragFinish.argtypes = [wintypes.HANDLE]
    return sh


# ------------------------------------------------------------------- skips -
def test_a_folders_own_notes_do_not_raise_the_skip_warning(a):
    """A README is paperwork, not a spectrum that failed to read."""
    for name in ("README.txt", "notes.md", "settings.json", "cover.png",
                 "thumbs.db"):
        assert a._skip_looks_like_data(name) is False, name
    for name in ("vis_Y04_Arch29_12p5_bg_C.001", "Y04_x_absorbance.csv",
                 "Arch29 D List.csv", "no_extension_at_all"):
        assert a._skip_looks_like_data(name) is True, name


# ---- item 15: data-drawer combobox identity map ----------------------------
def test_drawer_labels_are_an_identity_map_that_survives_a_unit_change(a):
    """What the drawer SHOWS follows the Variable; what it RESOLVES to is
    always the same frozen engine record."""
    _load(a, [_res("1.00 GPa", 1.0), _res("2.00 GPa", 2.0),
              _res("3.00 GPa", 3.0)])
    a._toggle_drawer(True)
    try:
        ROOT.update_idletasks()
        raw = [r["label"] for r in a.results]
        assert list(a._drawer_combo.cget("values")) == raw
        assert a._drawer_map == dict(zip(raw, raw))

        a.drawer_trace.set("2.00 GPa")
        assert a._drawer_record()["label"] == "2.00 GPa"
        a.xvar_choice.set("Temperature (K)")
        ROOT.update_idletasks()
        assert list(a._drawer_combo.cget("values")) == ["1.00 K", "2.00 K",
                                                        "3.00 K"]
        assert a.drawer_trace.get() == "2.00 K"      # selection followed
        # ...and still points at the same RECORD, whose label never moved
        assert a._drawer_record()["label"] == "2.00 GPa"
        a.drawer_trace.set("3.00 K")
        assert a._drawer_record()["label"] == "3.00 GPa"
        a._refresh_drawer()                          # must not raise
    finally:
        a._toggle_drawer(False)


# ---- item 1: the recent-folder dropdown is wired up ------------------------
def test_folder_menu_wiring(a):
    a.settings["recent_in"] = [r"C:\data\runA", r"C:\data\runB"]
    m = a._folder_menu_items("in")
    try:
        assert m.entrycget(0, "label") == "Open in Explorer"
        assert m.index("end") == 3                   # cmd, sep, 2 recents
        assert m.entrycget(3, "label") == r"C:\data\runB"
        m.invoke(2)                                  # pick the first recent
        assert a.in_var.get() == r"C:\data\runA"
        assert a.settings["recent_in"][0] == r"C:\data\runA"
    finally:
        m.destroy()
        a.in_var.set("")

    long_path = "C:\\data\\" + ("x" * 90)
    a.settings["recent_in"] = [long_path]
    m = a._folder_menu_items("in")
    try:
        assert m.entrycget(2, "label").startswith("...")
        assert len(m.entrycget(2, "label")) == 60
    finally:
        m.destroy()
        a.settings["recent_in"] = []

    # no recents at all: just the Explorer entry, no dangling separator
    a.settings["recent_out"] = []
    m = a._folder_menu_items("out")
    try:
        assert m.index("end") == 0
    finally:
        m.destroy()

    # the affordances that reach the menu
    assert a._recent_in_btn.cget("text") == "\u25be"
    assert a._recent_out_btn.cget("text") == "\u25be"
    assert a._in_entry.bind("<Button-3>")
    assert a._out_entry.bind("<Button-3>")


def test_folder_cards_fold_away_and_remember_it(a):
    for key in ("in_collapsed", "out_collapsed"):
        assert key in a._ccards, key
        assert not a.settings.get(key), "%s must start expanded" % key
    # the recent-folder caret and the Name-format button live INSIDE the
    # collapsible wrap, so they come back with it
    assert _inside(a._ccards["in_collapsed"]["wrap"], a._recent_in_btn)
    assert _inside(a._ccards["in_collapsed"]["wrap"], a.profile_btn)
    assert _inside(a._ccards["out_collapsed"]["wrap"], a._recent_out_btn)
    for key in ("in_collapsed", "out_collapsed"):
        wrap = a._ccards[key]["wrap"]
        try:
            a._card_toggle(key, True)
            ROOT.update_idletasks()
            assert a.settings[key] is True
            assert not wrap.winfo_manager(), "%s did not fold" % key
        finally:
            a._card_toggle(key, False)
            ROOT.update_idletasks()
        assert a.settings[key] is False
        assert wrap.winfo_manager()
    for key in ("in_collapsed", "out_collapsed", "pg_collapsed",
                "guide_collapsed"):
        rec = a._ccards[key]
        assert list(rec["caret"].master.pack_slaves())[0] is rec["caret"], key


@gui
@_win
def test_bogus_hdrop_is_rejected_and_a_real_drop_still_works(
        a, tmp_path, monkeypatch):
    """The window has DragAcceptFiles on, so any process can PostMessage
    WM_DROPFILES with a garbage wparam. DragQueryFileW on an invalid
    handle fail-fasted the whole process with 0xC0000409 - uncatchable by
    the try/except in _drop_wndproc. Without the guard: hdrop=1 and
    hdrop=2 both killed the interpreter (returncode 0xC0000409).  The last
    assertion is the positive control: validation must not break drops."""
    monkeypatch.setattr(a, "_shell32", _real_shell32(), raising=False)
    for hdrop in (0, 1, 2, 0xDEADBEEF, -1, 0x7FFFFFFFFFFF):
        assert a._drop_paths(hdrop) == [], hex(hdrop) if hdrop > 0 else hdrop
    want = [str(tmp_path), os.path.join(str(tmp_path), "a.txt")]
    assert a._drop_paths(_fake_hdrop(want)) == want


# ------------------------------------------------------- recent runs strip -
def _no_box(monkeypatch):
    """Any messagebox fails the test: a recent-run click never asks."""
    import app as A

    def boom(*args, **kw):
        raise AssertionError("a messagebox opened: %r" % (args,))
    for name in ("showinfo", "showerror", "showwarning", "askyesno",
                 "askokcancel", "askyesnocancel"):
        monkeypatch.setattr(A.messagebox, name, boom)


def _pump_until_loaded(a, timeout=20.0):
    import time
    t0 = time.time()
    while getattr(a, "_run_queue", None) is not None:
        assert time.time() - t0 < timeout, "the load never finished"
        a.root.update()
        time.sleep(0.02)


def test_recent_run_click_loads_the_run_without_a_box(a, tmp_path,
                                                      monkeypatch):
    """After a Run the entry names the input folder and remembers the
    output folder; a click on the strip loads that output in viewer mode.
    A legacy entry (input folder only) finds its output by the program's
    naming and keeps it; one with no output anywhere runs the folder
    again; a folder that is gone is dropped with one status note."""
    _no_box(monkeypatch)
    saved = dict((k, list(a.settings.get(k, []) or []))
                 for k in ("recent_runs", "recent_out"))
    out_was, last_was = a.out_var.get(), a.last_out_dir
    inp = tmp_path / "run_in"
    inp.mkdir()
    outroot = tmp_path / "out"
    outroot.mkdir()
    dest = outroot / "run_in_absorbance"
    dest.mkdir()
    try:
        a.settings["recent_runs"] = []
        # ---- a Run finishes: path = input, out = the Run's output folder
        a.in_var.set(str(inp))
        a._finish_run([_res("1 GPa", 1.0), _res("5 GPa", 5.0)], [],
                      str(dest), wrote_reduction=True)
        assert a._holds_absorbance(str(dest)), os.listdir(str(dest))
        e = a.settings["recent_runs"][0]
        assert e["path"] == str(inp) and e["out"] == str(dest), e
        assert (e["n"], e["pmin"], e["pmax"]) == (2, 1.0, 5.0)
        # ---- the blank state shows it; a click on the label loads it
        _load(a, [])
        a._render_recent_bar()
        labs = [w for w in a._recent_bar.winfo_children()
                if str(w.cget("text")).startswith("run_in")]
        assert len(labs) == 1
        calls = []
        orig = a._open_recent_run
        monkeypatch.setattr(a, "_open_recent_run",
                            lambda p: calls.append(p) or orig(p))
        with realized():
            a._render_recent_bar()
            a.root.update_idletasks()
            lab = [w for w in a._recent_bar.winfo_children()
                   if str(w.cget("text")).startswith("run_in")][0]
            assert lab.winfo_ismapped()
            lab.event_generate("<Button-1>")
            _pump_until_loaded(a)
        assert calls == [str(inp)]
        assert len(a.results) == 2
        assert "Viewer mode" in a.log.get("1.0", "end")
        # reopening keeps the one entry, still named by the input folder
        runs = a.settings["recent_runs"]
        assert [r["path"] for r in runs] == [str(inp)], runs
        assert runs[0]["out"] == str(dest)

        # ---- a legacy entry: only the raw input; its output by naming
        _load(a, [])
        a.settings["recent_runs"] = [{"path": str(inp), "n": 2,
                                      "pmin": 1.0, "pmax": 5.0}]
        a.out_var.set(str(outroot))
        a.last_out_dir = None
        assert a._open_recent_run(str(inp)) == "found"
        _pump_until_loaded(a)
        assert len(a.results) == 2
        assert a.settings["recent_runs"][0]["out"] == str(dest)

        # ---- a legacy entry with no output anywhere: Run it again
        _load(a, [])
        other = tmp_path / "other_in"
        other.mkdir()
        a.settings["recent_runs"] = [{"path": str(other), "n": 3,
                                      "pmin": 0.0, "pmax": 9.0}]
        ran = []
        monkeypatch.setattr(a, "_run", lambda: ran.append(a.in_var.get()))
        assert a._open_recent_run(str(other)) == "run"
        assert ran == [str(other)]
        assert "not found" in a._status_full and "again" in a._status_full

        # ---- a folder that is gone: dropped, one note, no box
        gone = str(tmp_path / "gone_in")
        a.settings["recent_runs"] = [{"path": gone, "n": 1, "pmin": 2.0,
                                      "pmax": 2.0},
                                     {"path": str(other), "n": 3,
                                      "pmin": 0.0, "pmax": 9.0}]
        assert a._open_recent_run(gone) == "dropped"
        assert [r["path"] for r in a.settings["recent_runs"]] == [str(other)]
        assert a._status_full == "Recent run not found: %s" % gone
        assert ran == [str(other)]
    finally:
        _load(a, [])
        for k, v in saved.items():
            a.settings[k] = v
        a.out_var.set(out_was)
        a.last_out_dir = last_was
        a._recent_reopen = None


def test_recent_run_finds_an_output_beside_its_input(a, tmp_path,
                                                     monkeypatch):
    """An output written next to its input (June2026/X and
    June2026/X_absorbance) is found with no Output folder set."""
    _no_box(monkeypatch)
    saved = list(a.settings.get("recent_runs", []) or [])
    saved_out = list(a.settings.get("recent_out", []) or [])
    out_was, last_was = a.out_var.get(), a.last_out_dir
    month = tmp_path / "June2026"
    inp = month / "Luke_ArKCl_June2026"
    dest = month / "Luke_ArKCl_June2026_absorbance"
    inp.mkdir(parents=True)
    dest.mkdir()
    (dest / "D_S_1p00_absorbance.csv").write_text("Wavelength_nm\n1\n")
    try:
        a.out_var.set("")
        a.last_out_dir = None
        a.settings["recent_out"] = []
        assert a._find_run_output(str(inp)) == str(dest)
        a.settings["recent_runs"] = [{"path": str(inp), "n": 1,
                                      "pmin": 1.0, "pmax": 1.0}]
        loaded = []
        monkeypatch.setattr(a, "_load_run_folder", loaded.append)
        assert a._open_recent_run(str(inp)) == "found"
        assert loaded == [str(dest)]
        assert a.settings["recent_runs"][0]["out"] == str(dest)
    finally:
        a.settings["recent_runs"] = saved
        a.settings["recent_out"] = saved_out
        a.out_var.set(out_was)
        a.last_out_dir = last_was
        a._recent_reopen = None


def test_recent_strip_shows_only_whole_entries(a):
    """At a narrow and a wide window the strip shows at least one entry,
    at most four, and no label reaches past the strip's right edge or is
    drawn narrower than its text; a width change re-picks them."""
    import time
    saved = list(a.settings.get("recent_runs", []) or [])
    try:
        a.settings["recent_runs"] = [
            {"path": r"C:\data\June2026\Y04_Arch29_June2026_long_name_%d" % i,
             "n": 10 + i, "pmin": 0.0, "pmax": 40.0 + i} for i in range(6)]
        _load(a, [])
        counts = {}
        with realized("1920x1000"):
            a._render_recent_bar()
            for size in ("1920x1000", "900x1000", "1920x1000"):
                ROOT.geometry(size + "+3200+100")
                for _ in range(8):           # the 60 ms debounce, then draw
                    ROOT.update()
                    time.sleep(0.03)
                bar = a._recent_bar
                assert bar.winfo_ismapped()
                edge = bar.winfo_rootx() + bar.winfo_width()
                shown = [l for l in a._recent_labels if l.winfo_ismapped()]
                assert 1 <= len(shown) <= 4, size
                for l in shown:
                    assert l.winfo_rootx() + l.winfo_reqwidth() <= edge, \
                        (size, l.cget("text"))
                    assert l.winfo_width() >= l.winfo_reqwidth(), \
                        (size, l.cget("text"))
                counts.setdefault(size, []).append(len(shown))
        assert counts["900x1000"][0] < counts["1920x1000"][0]
        assert counts["1920x1000"][0] == counts["1920x1000"][1]
    finally:
        a.settings["recent_runs"] = saved
        a._render_recent_bar()
