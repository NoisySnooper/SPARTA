"""Window layout: top bar, panels, sashes, section cards and the right notebook."""

import app
import contextlib
import math
import pytest
import re
import time
import tkinter as tk
import tkinter.font as tkfont
import types
import ui_prefs
from tkinter import ttk
from conftest import (gui, img, kids, OFF, offscreen, quiesce, realized, ROOT,
                      shared_app, walk)
from helpers import _body, _inside

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


def _walk(w, out):
    for c in w.winfo_children():
        out.append(c)
        _walk(c, out)
    return out


class mapped(object):
    """Map the shared root OFF-SCREEN for the asserts that need real pixel
    geometry (rule 58: +3200+100, never visible), then put it back."""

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


# ---- round-3: sash drag, both modes ---------------------------------------
class _Motion(object):
    def __init__(self, x_root):
        self.x_root = x_root


@contextlib.contextmanager
def _sash_probe(a, perf):
    """Count real sash_place calls, and park the paned window off-screen so
    a performance-mode ghost line can never flash at the user."""
    ROOT.update_idletasks()
    calls = []
    real = a.pw.sash_place

    def counting(i, x, y):
        calls.append((i, x))
        return real(i, x, y)

    a.pw.sash_place = counting
    a.pw.winfo_rootx = lambda: 3200
    a.pw.winfo_rooty = lambda: 100
    a.app_perf_mode.set(bool(perf))
    try:
        yield calls
    finally:
        a._sash_ghost(None)
        a._sash_drag = None
        a.app_perf_mode.set(False)
        for attr in ("sash_place", "winfo_rootx", "winfo_rooty"):
            try:
                delattr(a.pw, attr)
            except AttributeError:
                pass


def _drag(a, idx, n=40, per=0.01):
    lim = a._sash_limits(idx)
    if lim is None or lim[1] - lim[0] < n + 4:
        pytest.skip("window too narrow to drag sash %d" % idx)
    lo = lim[0] + 2
    a._start_sash_drag(a._sash_handles[idx])
    t0 = time.monotonic()
    for i in range(n):
        a._drag_sash(idx, _Motion(3200 + lo + i))
        time.sleep(per)
    return time.monotonic() - t0


def _assert_tabs_fit(a, tag):
    """No right-panel tab may be narrower than its own glyph + label.

    sv_ttk bakes 32 px of horizontal air into its tab element, which is a
    fixed pixel figure at every DPI and every App text size; six tabs then
    overflowed the panel and every label lost its tail ("Plo", "Expor",
    "Fring").  `_fit_tab_padding` measures the air instead, so this is the
    assertion that keeps it honest.
    """
    nb = a.rnotebook
    st = ttk.Style()
    fnt = tkfont.Font(font=st.lookup("TNotebook.Tab", "font"))
    # Tk 8.6.14 hands lookup() back as a tuple of ints; Tk 8.6.9 (the Win7
    # runtime) as a tuple of Tcl string objects whose str() is
    # "<string object: '8'>".  Take the first element and dig the number out
    # rather than parsing the container's repr.
    raw = st.lookup("TNotebook.Tab", "padding")
    if isinstance(raw, (tuple, list)):
        raw = raw[0] if raw else 0
    m = re.search(r"-?\d+(?:\.\d+)?", str(raw))
    px = int(float(m.group(0))) if m else 0

    # what each tab was actually given: scan the strip
    width = nb.winfo_width()
    spans, cur, start = {}, None, 0
    for x in range(width):
        try:
            idx = nb.index("@%d,%d" % (x, 12))
        except tk.TclError:
            idx = None
        if idx != cur:
            if cur is not None:
                spans[cur] = x - start
            cur, start = idx, x
    if cur is not None:
        spans[cur] = width - start

    bad = []
    for i, t in enumerate(nb.tabs()):
        text = str(nb.tab(t, "text"))
        im = nb.tab(t, "image")
        if isinstance(im, (tuple, list)):
            im = im[0] if im else ""
        iw = (int(a.root.tk.call("image", "width", str(im)))
              if str(im) else 0)
        need = fnt.measure(text) + iw
        got = spans.get(i, 0) - 2 * px
        if got < need:
            bad.append("%s: %r needs %d px, got %d" % (tag, text, need, got))
    assert not bad, bad


def _tab_extents(nb):
    """{tab index: drawn width in px}, by hit-testing the strip."""
    ext = {}
    for x in range(0, nb.winfo_width()):
        try:
            i = nb.index("@%d,%d" % (x, 12))
        except tk.TclError:
            continue
        lo, hi = ext.get(i, (x, x))
        ext[i] = (min(lo, x), max(hi, x))
    return dict((i, hi - lo + 1) for i, (lo, hi) in ext.items())


# ---------------------------------------------------------------- item 2 ---
def test_scroll_host_carries_a_scrollbar_only_when_it_must(a):
    """_scroll_host: content shorter than the room shows no bar, taller
    shows one, and the canvas asks for the CONTENT's height rather than
    Tk's stock canvas size."""
    win = tk.Toplevel(a.root)
    win.geometry("300x200+3200+100")
    try:
        host, body = a._scroll_host(win)
        host.pack(fill="both", expand=True)
        lbl = ttk.Label(body, text="one line")
        lbl.pack()
        win.update_idletasks()
        host._sparta_sync()
        win.update_idletasks()
        cv = host._sparta_canvas
        assert int(cv.cget("height")) == max(60, body.winfo_reqheight())
        bars = [w for w in _walk(host, []) if isinstance(w, ttk.Scrollbar)]
        assert len(bars) == 1
        assert not bars[0].winfo_ismapped(), "a bar nobody needs"

        for i in range(60):
            ttk.Label(body, text="row %d" % i).pack()
        win.update_idletasks()
        host._sparta_sync()
        win.update_idletasks()
        assert bars[0].winfo_ismapped(), "content past the fold, no bar"
    finally:
        win.destroy()


# ------------------------------------------------------------------ panels -
def test_both_panel_buttons_sit_together_at_the_right(a):
    """The pair lives at the FAR RIGHT of
    the top bar, left-panel control first and right-panel control
    outermost, with nothing parked beside the wordmark."""
    with mapped(a.root, "1366x768+3200+100"):
        top = a._titles_f.master
        x0 = top.winfo_rootx()
        left = a.left_btn.winfo_rootx() - x0
        right = a.right_btn.winfo_rootx() - x0
        mark_end = (a._titles_f.winfo_rootx() - x0
                    + a._titles_f.winfo_width())
        assert mark_end < left < right
        assert left > top.winfo_width() * 0.8
        # a pair, one PAD_X apart, in the order the panels sit on screen
        assert (a.right_btn.winfo_rootx()
                - (a.left_btn.winfo_rootx() + a.left_btn.winfo_width())
                == app.PAD_X)
        # and the mapping is still each button to its own panel
        assert a.left_btn.cget("command") != a.right_btn.cget("command")
    quiesce(a)


# --------------------------------------------------------- settings + guide -
def test_a_saved_section_order_learns_data_files(a):
    """Nhan's own settings hold a dragged order written before the section
    existed, and _reorder_sections packs an unknown key AFTER everything it
    knows -- which is why his build showed Data files last. The migration
    gives it its factory slot."""
    keep = a.settings.get("section_order")
    try:
        a.settings["section_order"] = {
            "Export": ["Figure", "Export", "3D Printing"],
            "Plot": ["Plot mode"]}
        a._migrate_settings()
        seq = a.settings["section_order"]["Export"]
        assert seq == ["Figure", "Export", "Data files", "3D Printing"]
        assert a.settings["section_order"]["Plot"] == ["Plot mode"]
        a._migrate_settings()                      # idempotent
        assert a.settings["section_order"]["Export"].count("Data files") == 1
    finally:
        if keep is None:
            a.settings.pop("section_order", None)
        else:
            a.settings["section_order"] = keep


def test_the_advanced_tier_split_is_gone(a):
    """Every row of every section is visible: there is no Advanced tier.

    What is pinned is the ABSENCE of the tier
    machinery: the table, the App methods that read it, the per-section
    records it wrote, and the settings key it saved."""
    for name in ("SECTION_TIERS", "ADV_TITLE", "ADV_KEY", "SIMPLE",
                 "ADVANCED", "tier_names"):
        assert not hasattr(ui_prefs, name), name
    for name in ("_set_adv", "_toggle_adv", "_apply_tiers", "_row_name",
                 "_build_adv_fold", "_adv_state", "_ROW_SKIP"):
        assert not hasattr(app.App, name), name
    for rec in a._collapsibles:
        for key in ("adv_hdr", "adv_rows", "adv_open", "adv_sep"):
            assert key not in rec, (rec["key"], key)
    assert "adv_collapsed" not in a.settings
    # section-level collapse is untouched by the reversal
    assert all("collapsed" in r for r in a._collapsibles)


# ---------------------------------------------------------------------------
# Collapse-all section reorder
# ---------------------------------------------------------------------------
def test_section_drag_reorders_persists_and_click_still_toggles(a):
    keep_order = dict(a.settings.get("section_order") or {})
    keep_collapsed = {r["key"]: r["collapsed"] for r in a._collapsibles}
    try:
        rec = next(r for r in a._collapsibles if r["key"] == "Smoothing")
        # a plain click (press + release, no motion) still toggles
        was = rec["collapsed"]
        ev = types.SimpleNamespace(y_root=400)
        a._sec_press(rec, ev)
        a._sec_release(rec, ev)
        assert rec["collapsed"] != was
        # expanded tab: motion never goes live
        a._collapse_all(False)
        a._sec_press(rec, types.SimpleNamespace(y_root=400))
        a._sec_motion(rec, types.SimpleNamespace(y_root=460))
        assert not (a._sec_drag and a._sec_drag.get("live"))
        a._sec_release(rec, types.SimpleNamespace(y_root=460))
        # collapse-all: the same gesture reorders and persists
        a._collapse_all(True)
        ROOT.update_idletasks()
        y0 = rec["cont"].winfo_rooty()
        a._sec_press(rec, types.SimpleNamespace(y_root=y0 + 2))
        a._sec_motion(rec, types.SimpleNamespace(y_root=y0 + 30))
        assert a._sec_drag and a._sec_drag["live"]
        end = next(r for r in a._collapsibles if r["key"] == "Formulas")
        y1 = end["cont"].winfo_rooty() + end["cont"].winfo_height() + 4
        a._sec_release(rec, types.SimpleNamespace(y_root=y1))
        order = [r["key"] for r in a._sec_order_now("Data")]
        assert order[-1] == "Smoothing", order
        assert a.settings["section_order"]["Data"] == order
    finally:
        a.settings["section_order"] = keep_order
        a._reorder_sections()
        for r in a._collapsibles:
            a._set_collapsed(r, keep_collapsed[r["key"]])
        a._all_collapsed = False
        a._sync_collapse_btn()
        a._heal_tab_scroll()


def test_reorder_honors_saved_order_and_unknown_keys(a):
    keep = dict(a.settings.get("section_order") or {})
    try:
        a.settings["section_order"] = {"Data": ["Formulas", "Traces"]}
        a._reorder_sections()
        ROOT.update_idletasks()
        order = [r["key"] for r in a._sec_order_now("Data")]
        # saved keys lead in saved order; the key the saved list never
        # met (Smoothing) keeps a slot after them instead of vanishing
        assert order == ["Formulas", "Traces", "Smoothing",
                         "Compare & quality"], order
    finally:
        a.settings["section_order"] = keep
        a._reorder_sections()
        a._heal_tab_scroll()


# ---- where every control lives ---------------------------------------------
def test_moved_controls_live_in_their_new_homes(a):
    pm, tr, ex = _body(a, "Plot mode"), _body(a, "Traces"), _body(a, "Export")
    # the Variable row and the Auto-rescan controls open the Plot mode box
    rows = pm.winfo_children()
    assert _inside(pm, a._xvar_combo)
    assert _inside(rows[0], a._xvar_combo)              # first row
    assert _inside(pm, a._auto_rescan_sw)
    assert _inside(pm, a._rescan_spin)
    assert _inside(rows[1], a._auto_rescan_sw)          # second row
    assert not _inside(a.left, a._auto_rescan_sw)
    assert [w.cget("text") for w in kids(rows[1], "Label")] == \
        ["Auto rescan", "every", "s"]
    # the branch-tagged CSVs are a tick in EXPORT > DATA FILES,
    # so Traces keeps only its own D-list export, and the one export
    # button on the Export tab lives in Data files, not in Export
    assert not hasattr(a, "_cd_export_btn")
    assert [w.cget("text") for w in tr.winfo_children()
            if w.winfo_class() == "TButton"] == \
        ["Export D list (CSV) by selection"]
    assert not _inside(ex, a._export_data_btn)
    # PANEL_GUIDE points at the new homes. Headings are "TAB > SECTION",
    # so the Auto-rescan text has to sit inside the PLOT > PLOT MODE
    # block (the guide's sections are separated by a blank line).
    assert "PLOT > PLOT MODE\n" in app.PANEL_GUIDE
    _pm = app.PANEL_GUIDE.split("PLOT > PLOT MODE\n", 1)[1].split("\n\n", 1)[0]
    assert "Auto rescan" in _pm
    # the branch-tagged writer is not a
    # button in Traces that the guide points AT, it is a row of the new
    # EXPORT > DATA FILES section, and the DATA > TRACES block points at
    # it.  Both ends are pinned so the pair cannot drift.
    # the products are ONE CSV per trace, so that row names
    # the FILE NAME rule and reads 'C/D tag in file name'.  The retired
    # label is pinned absent as well, and the live one is matched over
    # collapsed whitespace because the guide wraps at 72 columns.
    assert "EXPORT > DATA FILES\n" in app.PANEL_GUIDE
    _tr = app.PANEL_GUIDE.split("DATA > TRACES\n", 1)[1].split("\n\n", 1)[0]
    assert "EXPORT >" in " ".join(_tr.split())
    assert "C/D tag in file name" in " ".join(app.PANEL_GUIDE.split())
    assert "C/D-tagged CSV" not in app.PANEL_GUIDE
    # the guide spells a definition with a colon, never
    # with the " - " prose dash the register bans.
    assert "Branch tags:" in app.PANEL_GUIDE

    # the spine controls share one box, Text color stays in Colors
    fg, ax, col = (_body(a, "Frame & grid"), _body(a, "Axis"),
                   _body(a, "Colors & colormap"))
    lw = [w for w in walk(ROOT) if w.winfo_class() == "TEntry"
          and str(w.cget("textvariable")) == str(a.spine_lw)][0]
    acol = [w for w in walk(ROOT) if w.winfo_class() == "TCombobox"
            and str(w.cget("textvariable")) == str(a.axis_color)][0]
    tcol = [w for w in walk(ROOT) if w.winfo_class() == "TCombobox"
            and str(w.cget("textvariable")) == str(a.text_color)][0]
    assert _inside(fg, lw) and not _inside(ax, lw)
    assert _inside(fg, acol) and not _inside(col, acol)
    assert _inside(col, tcol)
    assert "Spines" in [str(w.cget("text")) for w in walk(fg)
                        if w.winfo_class() == "Label"]

    # there is no Defringe section. The df switch lives on
    # as a variable (Quick Access owns the box); every parameter it uses
    # comes from the fringe workbench, with or without its widgets.
    assert hasattr(a, "show_notch")
    for gone in ("notch_width", "notch_nt_min", "notch_nt_max",
                 "notch_pmax", "suppress_fringe_report"):
        assert not hasattr(a, gone), gone
    assert "df_adv_collapsed" not in a._ccards
    assert "Defringe" not in [rec["key"] for rec in a._collapsibles]
    kw = a._notch_params()
    assert set(kw) == {"halfwidth_um", "nt_min_nm", "nt_max_nm",
                       "pvalue_max"}
    assert kw["halfwidth_um"] > 0 and kw["nt_min_nm"] < kw["nt_max_nm"]


def test_the_deleted_controls_are_really_gone_and_the_pickers_are_singular(a):
    """Five retired buttons stay gone, the Y-data picker has one home plus
    Quick Access, and the zoom axis is a readonly combobox."""
    labels = [str(w.cget("text")) for w in walk(a.right_outer)
              if w.winfo_class() == "TButton"]
    for gone in ("Auto fit", "Expand all", "Apply ticks", "Sync H from V",
                 "Reset all to defaults"):
        assert gone not in labels, gone
    assert "Apply limits" in labels and "Reset axes" in labels
    assert labels.count("Auto") == 2         # Ticks and Waterfall keep theirs
    assert not hasattr(app.App, "_reset_defaults")
    assert not hasattr(app.App, "_sync_marker_style")

    cbs = [w for w in walk(ROOT) if w.winfo_class() == "TCombobox"
           and str(w.cget("textvariable")) == str(a.zoom2d_axis)]
    assert len(cbs) == 1
    assert list(cbs[0].cget("values")) == ["both", "X", "Y"]
    assert str(cbs[0].cget("state")) == "readonly"
    assert not [w for w in walk(ROOT) if w.winfo_class() == "TRadiobutton"
                and str(w.cget("variable")) == str(a.zoom2d_axis)]

    ys = [w for w in walk(ROOT) if w.winfo_class() == "TCombobox"
          and str(w.cget("textvariable")) == str(a.ydata)]
    assert len(ys) == 2
    assert "Overlay Y" not in [str(w.cget("text")) for w in walk(ROOT)
                               if w.winfo_class() == "Label"]


def test_sash_drag_default_mode_is_throttled_live(a):
    with _sash_probe(a, perf=False) as calls:
        dur = _drag(a, 0)
        during = len(calls)
        assert a._sash_ghost_win is None         # no ghost in this mode
        a._end_sash_drag()
        assert len(calls) - during == 1, "exactly one apply on release"
        cap = math.ceil(dur / (app.SASH_LIVE_MS / 1000.0)) + 1
        assert during <= cap, "%d applies in %.3f s (cap %d)" % (during, dur,
                                                                 cap)
        assert during >= 1, "the default mode must still resize live"


def test_sash_drag_perf_mode_ghosts_applies_once_and_escape_cancels(a):
    with _sash_probe(a, perf=True) as calls:
        _drag(a, 0)
        assert calls == [], "performance mode must not relayout while dragging"
        g = a._sash_ghost_win
        assert g is not None and g.winfo_exists()
        # root-relative placement (read the requested geometry: the strip is
        # deliberately never update()d into view during a test run)
        assert int(g.geometry().split("+")[1]) >= 3200, g.geometry()
        a._end_sash_drag()
        assert len(calls) == 1, "exactly one apply on release"
        assert a._sash_ghost_win is None and not g.winfo_exists()

    with _sash_probe(a, perf=True) as calls:
        before = a.pw.sash_coord(0)[0]
        _drag(a, 0, n=6)
        g = a._sash_ghost_win
        assert g is not None
        assert a._cancel_sash_drag() == "break"
        assert a._sash_ghost_win is None and not g.winfo_exists()
        a._end_sash_drag()                       # release after Escape
        assert calls == [], "a cancelled drag must apply nothing"
        assert a.pw.sash_coord(0)[0] == before
        assert a._cancel_sash_drag() is None     # idle Escape is a no-op


def test_sash_limits_clamp_and_double_click_resets_that_pane(a):
    ROOT.update_idletasks()
    lim = a._sash_limits(0)
    if lim is None:
        pytest.skip("no sash")
    lo, hi = lim
    assert lo >= a._pane_widths()[0]
    assert a._clamp_sash(0, -9999) == lo
    assert a._clamp_sash(0, 99999) == hi
    assert a._sash_limits(9) is None

    lmin, lw, rmin, rw = a._pane_widths()
    total = a.pw.winfo_width()
    if lw + rw + 400 + 12 > total:
        pytest.skip("window narrower than the tuned defaults + center min")
    sw = int(a.pw.cget("sashwidth"))
    a.pw.sash_place(0, lw + 170, 1)
    ROOT.update_idletasks()
    assert a.pw.sash_coord(0)[0] != lw          # really dragged away
    a._reset_sash(0)
    ROOT.update_idletasks()
    assert a.pw.sash_coord(0)[0] == lw          # LEFT pane back to default
    a.pw.sash_place(1, total - 170, 1)
    ROOT.update_idletasks()
    a._reset_sash(1)
    ROOT.update_idletasks()
    # the right pane is measured off the trailing edge, not from x=0
    assert a.pw.sash_coord(1)[0] == total - rw - sw
    assert a._reset_sash(9) is None             # out-of-range is a no-op


def test_sections_toggle_is_one_flip_label_button(a):
    """One button whose label always names the next click -- and it keeps
    working across a theme apply.

    `_apply_brand` regenerates `self._icons`, which frees the PhotoImage the
    Sections button is still showing; every later `configure()` on it then
    raises TclError.  `_sync_collapse_btn` therefore stamps the IMAGE first,
    so the dead reference is cleared before the text is written.  The theme
    apply below is the proof; no `_heal_collapse_btn` workaround is needed."""
    assert not hasattr(a, "_expand_btn")
    a._apply_brand()                     # frees every icon the buttons hold
    ROOT.update_idletasks()
    a._collapse_all(False)
    ROOT.update_idletasks()
    assert a._collapse_btn.cget("text") == "Collapse all"
    a._toggle_collapse_all()
    ROOT.update_idletasks()
    assert a._collapse_btn.cget("text") == "Expand all"
    assert all(r["collapsed"] for r in a._collapsibles)
    a._toggle_collapse_all()
    ROOT.update_idletasks()
    assert a._collapse_btn.cget("text") == "Collapse all"
    assert not any(r["collapsed"] for r in a._collapsibles)


def test_sections_survive_collapse_cycle_and_tab_switch(a):
    """Collapse all / Expand all, then a tab switch, must not
    lose sections (Nhan's live shot: Data tab down to Smoothing + Traces,
    Formulas gone).

    The mechanism: five of the six pages change height while HIDDEN, a
    hidden page's canvas performs no redisplay, and without an Expose on
    re-select (the off-screen root here never gets one - same as a window
    parked past a monitor edge) the embedded content frame keeps its stale
    geometry or stays unmapped.  `_heal_tab_scroll` re-asserts the scroll
    geometry on every tab change and after every collapse pass; before it,
    this walk left whole pages empty."""
    nb = a.rnotebook
    names = [str(nb.tab(t, "text")).strip() for t in nb.tabs()]
    with realized():
        def sweep(tag):
            for i, name in enumerate(names):
                nb.select(i)
                ROOT.update()
                inner = a._tab_frames[name]
                assert inner.winfo_ismapped(), \
                    "%s: %s page content unmapped" % (tag, name)
                ih = inner.winfo_height()
                for r in a._collapsibles:
                    if r.get("cat") != name:
                        continue
                    c = r["cont"]
                    assert c.winfo_ismapped(), \
                        "%s: %s section %r unmapped" % (tag, name, r["key"])
                    assert c.winfo_y() + c.winfo_height() <= ih + 1, \
                        "%s: %s section %r clipped" % (tag, name, r["key"])
        sweep("walk1")
        sweep("walk2")
        a._collapse_all(True)
        ROOT.update()
        sweep("collapsed")
        a._collapse_all(False)
        ROOT.update()
        sweep("expanded")
        nb.select(0)


def test_panel_toggles_are_icon_buttons_with_the_words_in_the_tooltip(a):
    for btn, tip, word in ((a.left_btn, a._left_tip, "left"),
                           (a.right_btn, a._right_tip, "right")):
        assert img(btn), "%s button has no glyph" % word
        assert str(btn.cget("compound")) == "image"
        assert not str(btn.cget("text"))
        # the tooltip
        # states the function, "Hide ..." / "Show ..."
        assert tip.text.startswith("Hide")
    assert img(a.undo_btn) and img(a.redo_btn)
    try:
        a._toggle_left()
        ROOT.update_idletasks()
        assert a._left_tip.text.startswith("Show")
        assert img(a.left_btn) == str(a._icons["panel_l_off"])
    finally:
        a._toggle_left()
        ROOT.update_idletasks()
    assert a._left_tip.text.startswith("Hide")
    assert img(a.left_btn) == str(a._icons["panel_l"])


# ---- everything pixel-shaped, in ONE realized root -------------------------
def test_card_borders_and_the_nuke_air_at_1920(a):
    """Pixel-shaped assertions need a root with real geometry, and realizing
    the root forces a full relayout -- so all three share one block.

    (1) a collapsed card is only (top_inset + pad) tall, so its body window
    must not reach over the hairline the canvas draws at y = h - 2 (a
    grow='both' card must not, even with its body height floored at 8 px);
    (2) the same for the two folder cards in the live tree;
    (3) NUKE keeps its clear air on a 1920-wide top bar."""
    with realized("1920x1080"):
        with offscreen(a):
            win = tk.Toplevel(ROOT)
            win.geometry("420x320" + OFF)
            try:
                for grow in ("both", "x"):
                    key = "probe_%s_collapsed" % grow
                    card = a._card(win, grow=grow)
                    card.pack(fill="both", expand=(grow == "both"), pady=4)
                    card.set_title(a._lf_header(card, "Probe"))
                    body = a._collapsible_card(card, key)
                    for _i in range(3):
                        a._lbl(body, text="content line").pack(anchor="w")
                    win.update()
                    win.update_idletasks()
                    try:
                        for collapsed in (True, False):
                            a._card_toggle(key, collapsed)
                            win.update()
                            win.update_idletasks()
                            h = card.winfo_height()
                            assert h >= 8, (grow, collapsed, h)
                            top = card.coords(card._win)[1]
                            bot = top + card.body.winfo_height()
                            drawn = [card.coords(i)
                                     for i in card.find_withtag("card")
                                     if card.type(i) == "line"]
                            assert any(abs(ln[1] - (h - 2)) < 1.5
                                       for ln in drawn), \
                                "grow=%s collapsed=%s: no bottom border" \
                                % (grow, collapsed)
                            assert bot < h - 2, \
                                "grow=%s collapsed=%s: body (%.0f..%.0f) " \
                                "covers the border at %d" % (grow, collapsed,
                                                             top, bot, h - 2)
                    finally:
                        a._ccards.pop(key, None)
                        a.settings.pop(key, None)
            finally:
                win.destroy()
                ROOT.update_idletasks()

        for key in ("in_collapsed", "out_collapsed"):
            card = a._ccards[key]["card"]
            try:
                a._card_toggle(key, True)
                ROOT.update_idletasks()
                ROOT.update()
                h = card.winfo_height()
                assert h >= 8, (key, h)
                drawn = [card.coords(i) for i in card.find_withtag("card")
                         if card.type(i) == "line"]
                assert any(abs(ln[1] - (h - 2)) < 1.5 for ln in drawn), \
                    "%s: no bottom border while collapsed" % key
                top = card.coords(card._win)[1]
                assert top + card.body.winfo_height() < h - 2, \
                    "%s: the body covers the border" % key
            finally:
                a._card_toggle(key, False)
                ROOT.update_idletasks()

        top = a.nuke_btn.master
        a._size_nuke()
        ROOT.update_idletasks()
        assert top.winfo_width() == 1920, top.winfo_width()
        nx, nw = a.nuke_btn.winfo_x(), a.nuke_btn.winfo_width()
        gaps = []
        for c in top.winfo_children():
            if c is a.nuke_btn:
                continue
            x0, x1 = c.winfo_x(), c.winfo_x() + c.winfo_width()
            assert not (x0 < nx + nw and x1 > nx), \
                "%s overlaps NUKE" % c.winfo_class()
            gaps.append(nx - x1 if x1 <= nx else x0 - (nx + nw))
        assert min(gaps) >= a.NUKE_AIR, \
            "NUKE has only %d px of air, want %d" % (min(gaps), a.NUKE_AIR)

        _assert_tabs_fit(a, "1920x1080")


def test_right_notebook_order_active_tab_by_name_and_the_strip_refits(a):
    """Three claims about the six-tab strip.

    ORDER is Plot, Axes, Style, Data, Fringe, Export, with Defringe the
    first card in Fringe and the Data tab reflowed without it.

    PERSISTENCE is by tab NAME, because the order is free to move; an int
    left by an older settings file is read once through the order THAT
    build shipped and rewritten as a name.

    THE DISAPPEARING TAB. `_fit_tab_padding` hands the tabs every pixel of
    slack there is, so a fit made at one panel width leaves the strip too
    wide at a narrower one -- and ttk::notebook answers an over-wide strip
    by SQUEEZING the tabs until the right-most labels render clipped, which
    is the tab that "disappeared" after a Collapse all / Expand all pass.
    A width change schedules
    a re-fit, and no label may ever be given less room than it needs.
    """
    nb = a.rnotebook
    names = a._tab_names()
    assert names == ["Plot", "Axes", "Style", "Data", "Fringe",
                     "Export"], names
    # there is no standalone Defringe section: the FFT removal card
    # in the workbench IS the defringe control.
    assert "Defringe" not in a._section_cat
    assert a._section_cat["FFT removal"] == "Fringe"
    per = {}
    for rec in a._collapsibles:
        per.setdefault(a._section_cat.get(rec["key"]), []).append(rec["key"])
    assert per["Fringe"][0] == "Stack", per["Fringe"]
    assert per["Data"] == ["Smoothing", "Compare & quality", "Traces",
                           "Formulas"], per["Data"]

    # _restore_tab runs on a root.after(80) the suite may never have flushed
    was_tab = a.settings.get("active_tab")
    was_ready = getattr(a, "_tabs_ready", False)
    try:
        a._tabs_ready = True
        nb.select(names.index("Fringe"))
        # <<NotebookTabChanged>> is a real event, not an idle task
        ROOT.update_idletasks(); ROOT.update()
        assert a.settings["active_tab"] == "Fringe", a.settings.get("active_tab")
        # the one-time migration, through the old order
        for stored, want in ((4, "Export"), (5, "Fringe"), ("3", "Data")):
            a.settings["active_tab"] = stored
            a._tabs_ready = False
            a._restore_tab()
            ROOT.update_idletasks()
            assert a.settings["active_tab"] == want, (stored, want)
            assert a._tab_names()[nb.index("current")] == want, stored
        a.settings["active_tab"] = "No Such Tab"       # must not raise
        a._tabs_ready = False
        a._restore_tab()
    finally:
        a.settings["active_tab"] = was_tab
        a._tabs_ready = was_ready
        nb.select(0)
        ROOT.update_idletasks()

    with realized("1600x950"):
        # a width change arms the debounced re-fit
        a._tabfit_w = None
        a._on_rnb_configure()
        assert getattr(a, "_tabfit_job", None), "a resize must schedule a fit"
        ROOT.after_cancel(a._tabfit_job)
        a._tabfit_job = None

        for pane in (514, 380):
            a.pw.paneconfigure(a.right_outer, width=pane, minsize=80)
            ROOT.update_idletasks(); ROOT.update()
            a._collapse_all(True)
            a._collapse_all(False)
            ROOT.update_idletasks(); ROOT.update()
            a._fit_tab_padding()                  # what <Configure> queues
            ROOT.update_idletasks(); ROOT.update()
            assert len(nb.tabs()) == 6, pane
            drawn = _tab_extents(nb)
            assert len(drawn) == 6, (pane, drawn)
            fnt = tkfont.Font(
                font=ttk.Style().lookup("TNotebook.Tab", "font"))
            for i, t in enumerate(nb.tabs()):
                txt = str(nb.tab(t, "text"))
                im = nb.tab(t, "image")
                if isinstance(im, (tuple, list)):
                    im = im[0] if im else ""
                need = fnt.measure(txt)
                if str(im):
                    need += int(ROOT.tk.call("image", "width", str(im)))
                assert drawn[i] >= need, (pane, txt, drawn[i], need)
        a.pw.paneconfigure(a.right_outer, width=a._pane_widths()[3],
                           minsize=a._pane_widths()[2])
        ROOT.update_idletasks()
