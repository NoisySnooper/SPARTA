"""The Data panel: folder menu, folder cards, skipped files and drag and drop."""

import os
import pytest
import struct
import sys
from conftest import gui, make_result, ROOT, shared_app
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
