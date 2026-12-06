"""Themes, fonts and icons: every theme resolves and survives a switch."""

import app
import pytest
import tkinter.font as tkfont
import ui_prefs
from conftest import gui, img, ROOT, shared_app, walk
from helpers import _body

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


# ---------------------------------------------------------------- item 4 ---
def test_theme_box_is_exactly_as_wide_as_its_longest_name(a):
    """No elision, no slack."""
    import app as A
    cb = a._theme_combo
    a.root.update_idletasks()
    f = a._combo_font()
    zero = max(1, f.measure("0"))
    need = max(f.measure(s) for s in A.THEME_LABELS.values())
    room = int(cb.cget("width")) * zero
    assert room >= need, "the longest theme name would elide"
    assert room - need < zero * 2, "more than a glyph of dead width"


# ---------------------------------------------------------------------------
# App font (the Dyslexic faces live in this control)
# ---------------------------------------------------------------------------
def test_dyslexic_themes_are_gone(a):
    for th in ui_prefs.RETIRED_THEMES:
        assert th not in app.THEME_LABELS
        assert th not in a._themes()
    assert app.THEME_FUNCTIONAL == 6


def test_colorblind_dark_theme_rows_resolve(a):
    keep = a.theme_mode.get()
    try:
        a.theme_mode.set("colorblinddark")
        assert "colorblinddark" in app.THEME_LABELS
        assert a._themes()["colorblinddark"]["base"] == "dark"
        assert set(a._brand()) >= {"ac1", "ac2", "ac3", "ink", "hov"}
        ubg, fg, fld, _pb, _pf = a._theme_palette()
        assert ubg != fld
        assert a._section_palette() is not None
    finally:
        a.theme_mode.set(keep)


def test_app_font_switches_the_face_and_reverts(a):
    keep = a.app_font.get()
    try:
        a.app_font.set("OpenDyslexic")
        assert a._dys_on()
        assert a._ui_faces()[0] == app.DYS_FONT
    finally:
        a.app_font.set(keep)
    assert not a._dys_on()
    assert a._ui_faces()[0] == app.UI_FONT


def test_retired_theme_migrates_to_a_font(a):
    for old, (new_theme, new_font) in ui_prefs.RETIRED_THEMES.items():
        assert ui_prefs.live_theme(old) == new_theme
        assert new_theme in a._themes() or new_theme in (
            "light", "white", "dark", "black")
        assert new_font == "OpenDyslexic"
        assert ui_prefs.retired_note(old)


def test_theme_dropdown_grouping_and_divider_guard(a):
    vals = list(a._theme_combo.cget("values"))
    # the functional block, then the divider. There are no Dyslexic
    # themes (the face is an App font, ui_prefs.APP_FONTS), and
    # Colorblind Safe Dark is listed.
    assert vals[:6] == ["Standard Light", "Kinda Dark", "Black Hole",
                        "High Contrast", "Colorblind Safe",
                        "Colorblind Safe Dark"]
    assert not [v for v in vals if "Dyslexic" in v]
    assert vals[6] == app.THEME_DIVIDER
    assert app.THEME_DIVIDER not in app.THEME_LABELS.values()
    before = a.theme_mode.get()
    a._theme_combo.set(app.THEME_DIVIDER)
    a._theme_combo._to_code()
    ROOT.update_idletasks()
    assert a.theme_mode.get() == before                 # no theme switch
    assert a._theme_combo.get() == app.THEME_LABELS[before]


# ---- everything that must survive a THEME SWITCH -------------------------
def test_icons_glyphs_and_formula_cues_all_survive_a_theme_switch(a):
    """One walk over the themes, because each switch regenerates every icon
    and every typeset formula and costs ~1.9 s.  Asserted together: the
    notebook tab icons, the card-title hdr:: glyphs, and the three cues on
    the active formula row."""
    labels = [str(a.rnotebook.tab(t, "text")).strip()
              for t in a.rnotebook.tabs()]
    # the tab order; the strip itself is covered by
    # test_right_notebook_order_active_tab_by_name_and_the_strip_refits
    assert labels == ["Plot", "Axes", "Style", "Data", "Fringe", "Export"]
    # house rule: one space of air between the glyph and the label
    assert all(str(a.rnotebook.tab(t, "text")).startswith(" ")
               for t in a.rnotebook.tabs())
    named = [m for m in a._lf_markers
             if m.winfo_exists() and getattr(m, "_hdr_icon", None)]
    assert {getattr(m, "_hdr_icon") for m in named} >= {
        "folder", "folder_open", "log", "book"}

    a._qty_sel.set(a.quantities[0]["key"])
    a._refresh_quantity_rows()
    ROOT.update_idletasks()
    body = _body(a, "Formulas")

    def weight(blk, q):
        lab = [w for w in walk(blk) if w.winfo_class() == "Label"
               and str(w.cget("text")).startswith(q["name"])][0]
        return tkfont.nametofont(str(lab.cget("font"))).actual("weight")

    was = a.theme_mode.get()
    try:
        for th in ("dark", "highcontrast", "colorblind", "light"):
            a.theme_mode.set(th)
            ROOT.update_idletasks()
            for t in a.rnotebook.tabs():
                lab = str(a.rnotebook.tab(t, "text")).strip()
                assert "tab::" + lab in a._icons, (th, lab)
                assert str(a.rnotebook.tab(t, "image")), (th, lab)
                assert str(a.rnotebook.tab(t, "compound")) == "left", (th, lab)
            for m in named:
                assert img(m), (th, m._hdr_icon)
            # the three cues on the active formula row
            tags = [w for w in walk(body) if w.winfo_class() == "Label"
                    and str(w.cget("text")) == "on plot"]
            assert len(tags) == 1, th                    # the text carrier
            assert str(tags[0].cget("fg")).lower() \
                == str(a._brand()["ac1"]).lower(), th
            rows = {k: blk for k, blk, _m in a._qty_rows}
            uibg = str(a._theme_palette()[0]).lower()
            act = rows[a.quantities[0]["key"]]
            other = rows[a.quantities[1]["key"]]
            assert str(act.cget("bg")).lower() != uibg, th       # the tint
            assert str(other.cget("bg")).lower() == uibg, th
            assert weight(act, a.quantities[0]) == "bold", th
            assert weight(other, a.quantities[1]) == "normal", th
    finally:
        a.theme_mode.set(was)
        ROOT.update_idletasks()

    # ... and all three cues follow the radio, not the theme
    a._qty_sel.set(a.quantities[1]["key"])
    a._on_qty_row_pick()
    ROOT.update_idletasks()
    rows = {k: blk for k, blk, _m in a._qty_rows}
    uibg = str(a._theme_palette()[0]).lower()
    assert str(rows[a.quantities[1]["key"]].cget("bg")).lower() != uibg
    assert str(rows[a.quantities[0]["key"]].cget("bg")).lower() == uibg
    assert len([w for w in walk(body) if w.winfo_class() == "Label"
                and str(w.cget("text")) == "on plot"]) == 1


def test_icon_map_covers_buttons_without_breaking_any_of_them(a):
    """_iconize_buttons walks EVERY button in the window; the walk must not
    raise on any of them, and every label the map claims must come back
    wearing a glyph from the live set."""
    a._iconize_buttons()
    mine = [w for w in (getattr(a, n, None)
                        for n in ("left", "center", "right_outer"))
            if w is not None] + [a.nuke_btn.master]
    seen = []
    for rt in mine:
        for w in walk(rt):
            if w.winfo_class() == "TButton":
                seen.append((str(w.cget("text")), img(w)))
    assert len(seen) > 40, "the walk found almost no buttons"
    live = set(str(v) for v in a._icons.values())
    got = dict(seen)
    # a sample of the labels the map claims, in BOTH ellipsis spellings
    checked = 0
    for lab in ("Rescan", "New\u2026", "Edit\u2026", "Delete", "Copy log",
                "Export settings", "Reset all", "Save formula CSVs\u2026",
                "Smoothing settings...", "Save project...",
                "Open project...", "Load", "Copy figure", "Apply"):
        if lab in got:
            checked += 1
            assert got[lab], "%r lost its icon" % lab
            assert got[lab] in live, "%r wears a dead image" % lab
    assert checked >= 10, "the sample labels no longer exist"


# ---------------------------------------------------------------- ticks ----
def test_minor_ticks_take_the_major_tick_colour_on_a_dark_theme(a):
    """tick_params colours only the major ticks unless told otherwise, and
    a minor tick left black cannot be seen on a dark page. Overlay X and
    Y, the colorbar, the 3D axes and the Inspect right axis, in one theme
    switch."""
    from conftest import make_result, quiesce
    from matplotlib.colors import to_hex

    def same(axis, where):
        major = to_hex(axis.get_major_ticks(1)[0].tick1line.get_color())
        minor = to_hex(axis.get_minor_ticks(1)[0].tick1line.get_color())
        assert minor == major, (where, major, minor)
        return major

    def draw():
        quiesce(a)
        a._redraw_now()
        quiesce(a)
        a.canvas.draw()

    recs = [make_result("%.2f GPa" % p, p) for p in (1.0, 2.0, 3.0)]
    a._finish_run(recs, [], "ticks")
    keep = [(v, v.get()) for v in (a.theme_mode, a.mode, a.wf_mode,
                                   a.minor_ticks, a.cmap, a.colorbar_on,
                                   a.legend_on)]
    try:
        a.theme_mode.set("solarized")
        ROOT.update_idletasks()
        a.mode.set("overlay")
        a.wf_mode.set("off")
        a.minor_ticks.set(True)
        a.cmap.set("viridis")
        a.legend_on.set(False)
        a.colorbar_on.set(True)
        a._last_cbar = None
        draw()
        for nm, axis in (("x", a.ax.xaxis), ("y", a.ax.yaxis)):
            assert axis.get_minor_ticks(), nm + ": no minor ticks drawn"
            major = same(axis, "overlay " + nm)
            assert major != "#000000", "overlay ticks stayed black"
        assert a._last_cbar is not None
        same(a._last_cbar.ax.yaxis, "colorbar")
        a.colorbar_on.set(False)
        a.wf_mode.set("3D ridge")
        draw()
        for nm in ("x", "y", "z"):
            same(getattr(a.ax, nm + "axis"), "3D " + nm)
        a.wf_mode.set("off")
        a.mode.set("inspect")
        a.inspect_p.set(recs[0]["label"])
        a.ins_A.set(True)
        draw()
        twins = [x for x in a.fig.axes if x is not a.ax]
        assert twins, "no right axis in Inspect"
        same(twins[0].yaxis, "inspect right axis")
    finally:
        for v, val in keep:
            v.set(val)
        ROOT.update_idletasks()
        quiesce(a)
