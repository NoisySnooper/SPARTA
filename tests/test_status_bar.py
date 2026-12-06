"""The status line under the plot: what it shows, how it elides, when it takes a row."""

import app
import pytest
import tkinter as tk
from conftest import gui, quiesce, shared_app

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


class mapped(object):
    """Map the shared root OFF-SCREEN for the few asserts that need real
    pixel geometry (rule 58: +3200+100, never visible), then put it back
    the way the rest of the suite expects it."""

    def __init__(self, root, geom="1400x860+3200+100"):
        self.root, self.geom = root, geom

    def __enter__(self):
        self.old = self.root.geometry()
        self.root.geometry(self.geom)
        self.root.deiconify()
        self.root.update_idletasks()
        self.root.update()
        return self.root

    def __exit__(self, *exc):
        self.root.withdraw()
        try:
            self.root.geometry(self.old)
        except tk.TclError:
            pass
        self.root.update_idletasks()
        return False


# ---------------------------------------------------------------- item 1 ---
def test_plot_controls_share_the_status_row(a):
    """The view buttons live ON the status line, not under it, and the
    status line drops to a row of its own only when the row cannot hold
    everything."""
    row = a._center_bar
    wrap = a._center_barwrap
    # the toolbar, the readout and Data table are all in the one row
    kids = set(str(w) for w in row.winfo_children())
    assert str(a._data_btn) in kids
    assert str(a.cursor_lbl) in kids
    assert str(a._tb_strip) in kids
    for key in ("reset", "pan", "zoom", "save"):
        assert a._tb_btns[key].master is a._tb_strip

    # pack order is clip order: the status text is packed LAST, so it is
    # the sacrificial widget and the buttons never are (rule 13 / 14)
    with mapped(a.root, "1920x1080+3200+100"):
        a.cursor_lbl.configure(text="")
        a.status_lbl.configure(text="tab: Plot | shown: 1/1")
        a._bar_split = True                   # force a fresh decision
        a._fit_center_bar()
        a.root.update_idletasks()
        assert a._bar_split is False, "a wide window must fit one row"
        assert len(wrap.winfo_children()) >= 2   # row + the parked row
        one_row = wrap.winfo_height()
        # a long status TRUNCATES on a wide window - it does not evict the
        # buttons and it does not force a second row (rule 14)
        a.status_lbl.configure(text="tab: Plot | mode: Overlay | preset: " +
                               "Nature double column (183 mm) " * 4 +
                               "| shown: 19/19")
        a._fit_center_bar()
        a.root.update_idletasks(); a.root.update()
        assert a._bar_split is False, "a wide window must not split"
        assert a._data_btn.winfo_ismapped()
        assert a.cursor_lbl.winfo_ismapped()

    # a centre pane with no room left gets the two-row bar back
    with mapped(a.root, "1030x700+3200+100"):
        a._fit_center_bar()
        a.root.update_idletasks(); a.root.update()
        assert a._bar_split is True, "a narrow window must give the status "\
                                     "line its own row"
        assert wrap.winfo_height() > one_row, (
            "the split must give the status line a row of its own")
        assert a._data_btn.winfo_ismapped()
        assert a.cursor_lbl.winfo_ismapped()
        a.status_lbl.configure(text="")
        a._fit_center_bar()
    quiesce(a)


# ------------------------------------------------------------------- elide -
def test_the_status_line_elides_instead_of_clipping(a):
    """The counts survive every width, the preset name gives way first, and
    the tooltip carries the whole sentence."""
    long_preset = "★ Nature double column (183 mm), large fonts"
    with mapped(a.root, "1400x860+3200+100"):
        a.preset_sel.set(long_preset)
        a._skipped_count = 7
        a._update_status()
        a.root.update_idletasks()
        full = a._status_full
        assert "skipped: 7" in full and "shown:" in full

        for geom in ("1366x768+3200+100", "1600x900+3200+100",
                     "1920x1080+3200+100"):
            a.root.geometry(geom)
            a.root.update_idletasks()
            a.root.update()
            a._update_status()
            a.root.update_idletasks()
            shown = a.status_lbl.cget("text")
            room = a.status_lbl.winfo_width()
            # what is on the label fits the label - no hard clip
            assert a._F(-1).measure(shown) <= room, geom
            # the two counts are never the casualty
            assert "shown:" in shown and "skipped: 7" in shown, geom
            # anything cut is cut in the MIDDLE, or a whole low-value
            # segment leaves - an ellipsis is never allowed to eat across
            # a separator ("mode: overlay" came out "mode...y" that way).
            # Either way the whole line is one hover away.
            if shown != full:
                gone = [k for k in ("preset: ", "tab: ")
                        if k in full and k not in shown]
                assert ("…" in shown) or gone, geom
                assert full in a._status_tip.text, geom
            else:
                assert a._status_tip.text == a.STATUS_TIP, geom

    # the silent cursor readout costs the status line nothing
    a._set_cursor_readout("")
    assert int(a.cursor_lbl.cget("width")) == 0
    a._set_cursor_readout("x = -12345.678    y = -1.2345")
    assert int(a.cursor_lbl.cget("width")) == a.CURSOR_COLS
    a._set_cursor_readout("")
    quiesce(a)


def test_the_row_split_ignores_whether_the_pointer_is_on_the_plot(a):
    """The cursor readout's RESERVE decides the split, so the bar cannot
    change shape under the pointer."""
    with mapped(a.root, "1400x860+3200+100"):
        a._set_cursor_readout("")
        a._fit_center_bar()
        a.root.update_idletasks()
        empty = a._bar_split
        a._set_cursor_readout("x = -12345.678    y = -1.2345")
        a.root.update_idletasks()
        assert a._bar_split is empty
        a._set_cursor_readout("")
        a.root.update_idletasks()
        assert a._bar_split is empty
    quiesce(a)


def test_mid_elide_keeps_both_ends(a):
    f = a._F(-1)
    text = "Nature double column (183 mm)"
    out = a._mid_elide(text, f, f.measure(text) // 2)
    assert out.startswith("Nat") and out.endswith(")")
    assert "…" in out
    assert f.measure(out) <= f.measure(text) // 2
    assert a._mid_elide(text, f, f.measure(text) + 20) == text
    assert a._mid_elide(text, f, 0) == "…"


# ------------------------------------------------------------------- slow -
def test_the_slow_draws_announce_themselves(a):
    """A draw that blocks the loop for seconds says so first, and only
    those draws do."""
    assert a._draw_cue() == ""             # nothing loaded
    root = a.root
    before = root.cget("cursor")
    a._begin_busy("building the surface…")
    assert root.cget("cursor") == "watch"
    assert a.status_lbl.cget("text") == "building the surface…"
    a._end_busy()
    assert root.cget("cursor") == ""
    # the cue does not become the status line
    a._update_status()
    assert a.status_lbl.cget("text") != "building the surface…"
    root.configure(cursor=before)
    quiesce(a)


# ------------------------------------------------------------ the spacing ---
def test_a_status_label_holds_no_row_until_it_has_something_to_say(a):
    """Both status lines are born unpacked and go through _show_status, so
    the gap under Data files and 3D Printing is the section gap and nothing
    else."""
    for lbl in (a._data_status, a._stl_status):
        assert getattr(lbl, "_status_pack", None), lbl
        a._show_status(lbl, "")
        assert lbl.winfo_manager() == ""
        a._show_status(lbl, "something", app.STATE)
        assert lbl.winfo_manager() == "pack"
        assert lbl.cget("text") == "something"
        assert lbl.cget("fg") == a._state_fg()
        a._show_status(lbl, "trouble", app.WARN)
        assert lbl.cget("fg") == a._semantic_fg(app.SEM_WARN)
        a._show_status(lbl, "")
        assert lbl.winfo_manager() == ""
        assert lbl.cget("text") == ""
    a._show_status(None, "no widget, no crash")


def test_auto_rescan_shows_in_the_status_bar(a):
    a.auto_rescan.set(True)
    a.rescan_interval.set(45)
    a._update_status()
    assert "auto-rescan: 45 s" in a.status_lbl.cget("text")
    a.auto_rescan.set(False)
    a._update_status()
    assert "auto-rescan" not in a.status_lbl.cget("text")
    a._cancel_auto_rescan()
