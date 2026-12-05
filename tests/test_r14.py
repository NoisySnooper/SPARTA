"""Round R14: the surfaces this round moved, added or renamed.

One lean file for the whole round, in the shape the earlier round files
take (tests/TESTING_POLICY.md rule 5). Each test pins ONE contract and
nothing else, because every one of these was reported by a user:

  - the top bar's Settings dropdown really holds the controls that left
    the bar (app font, text size, helper tips, performance mode, the
    tutorial and About), and it opens and shuts;
  - Detection is a card in the Fringe column again, with its own gates,
    and the Panels row reveals it;
  - the Defringe switch at the head of that column holds the App's own
    ``show_notch``, so the two boxes cannot disagree;
  - the four new 3D switches exist at their measured defaults and are
    remembered;
  - a settings file that says Graphics 'rich' converts to 'best', and so
    does every saved preset;
  - the marked measured traces draw above the sheet;
  - the workbench pop-out can fill the screen.

Nothing here is ever visible: the Settings panel is a Toplevel the app
positions for itself, so the one test that opens it builds it fully
transparent (rule: the GUI is never visible during a test run).
"""
import contextlib

import pytest

import app
import export3d
import fringe_panel
import fringe_popout
import ui_prefs
from conftest import ROOT, by_text, gui, shared_app, walk

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


@contextlib.contextmanager
def ghost():
    """Build every Toplevel of the block fully transparent.

    ``conftest.offscreen`` parks a window at +3200+100, but the Settings
    panel sets its own position under the gear and clamps that to the
    monitor, so parking it is not enough. Alpha 0 is.
    """
    import tkinter as tk
    orig = tk.Toplevel

    class _Ghost(orig):
        def __init__(self, *args, **kw):
            orig.__init__(self, *args, **kw)
            try:
                self.attributes("-alpha", 0.0)
            except tk.TclError:
                pass

    tk.Toplevel = _Ghost
    try:
        yield
    finally:
        tk.Toplevel = orig


# ---------------------------------------------------------------------------
# A3: the top bar's Settings dropdown
# ---------------------------------------------------------------------------
def test_settings_dropdown_holds_the_controls_that_left_the_bar(a):
    assert a._settings_gear_btn.winfo_exists()
    assert not a._settings_menu_open()
    with ghost():
        a._toggle_settings_menu()
        ROOT.update_idletasks()
        assert a._settings_menu_open()
        win = a._settings_win
        try:
            for label in ("Settings", "Font", "Text size", "Helper tips",
                          "Performance mode", "Tutorial", "About"):
                assert by_text(win, label) is not None, label
            # the widgets are the app's own, on the app's own variables
            assert a._app_font_cb.cget("textvariable") == str(a.app_font)
            assert a._ui_size_cb.cget("textvariable") == str(a._ui_size_pick)
            switches = [w for w in walk(win)
                        if w.winfo_class() == "TCheckbutton"]
            held = {str(w.cget("variable")) for w in switches}
            assert str(a.tooltips_on) in held
            assert str(a.app_perf_mode) in held
        finally:
            a._toggle_settings_menu()
    ROOT.update_idletasks()
    assert not a._settings_menu_open()
    # and the moved controls left no widget behind on the bar
    assert not a._ui_size_cb.winfo_exists()


# ---------------------------------------------------------------------------
# B1 / B2: the Detection card and the Defringe switch
# ---------------------------------------------------------------------------
def test_detection_is_a_card_again_and_panels_reveals_it(a):
    fw = a._fringe
    fw.build()
    assert "Detection" in fringe_panel.FRINGE_SECTIONS
    rec = next((r for r in a._collapsibles if r["key"] == "Detection"), None)
    assert rec is not None, "Detection is not a collapsible card"
    assert rec["cat"] == "Fringe"
    # it sits above FFT removal in the column
    order = [r["key"] for r in a._collapsibles if r["cat"] == "Fringe"]
    assert order.index("Detection") < order.index("FFT removal")
    # its gates are the panel's own variables
    for var in ("wlmin_v", "wlmax_v", "ntmin_v", "ntmax_v", "pmax_v",
                "tol_v", "suppress_v"):
        assert getattr(fw, var, None) is not None, var
    for cap in ("Window (nm)", "n*t band (um)", "Fisher p", "Agree tol"):
        assert by_text(rec["body"], cap) is not None, cap
    assert set(fw._rep) == {"nt", "p", "corr"}
    # the Panels row opens the card rather than a window
    was = len(ROOT.winfo_children())
    a._set_collapsed(rec, True)
    assert fw._open_detection() is rec["cont"]
    ROOT.update_idletasks()
    assert not rec["collapsed"]
    assert len(ROOT.winfo_children()) == was, "a window opened"


def test_the_defringe_switch_is_the_apps_own_variable(a):
    fw = a._fringe
    fw.build()
    assert fw._df_cb.winfo_exists()
    assert str(fw._df_cb.cget("variable")) == str(a.show_notch)
    assert fw._df_cb.cget("text") == "Defringe (df)"


# ---------------------------------------------------------------------------
# C: the 3D switches, the Graphics rename, the ridge lines
# ---------------------------------------------------------------------------
def test_the_new_3d_switches_default_and_are_remembered(a):
    reg = a._preset_registry()
    wanted = {"wf3d_aa": False, "wf3d_draft_orbit": True,
              "wf3d_grid_mesh": False,
              "wf3d_relief_strength": export3d.DEFAULT_RELIEF}
    for key, want in wanted.items():
        var = getattr(a, key, None)
        assert var is not None, key
        assert key in reg, key
        assert a._defaults[key] == want, key
        assert var.get() == want, key
    keep = a.settings.get("wf3d_grid_mesh")
    try:
        a.wf3d_grid_mesh.set(True)
        a._wf3d_store_opt("wf3d_grid_mesh", a.wf3d_grid_mesh)
        assert a.settings["wf3d_grid_mesh"] is True
    finally:
        a.wf3d_grid_mesh.set(False)
        if keep is None:
            a.settings.pop("wf3d_grid_mesh", None)
        else:
            a.settings["wf3d_grid_mesh"] = keep


def test_graphics_rich_becomes_best_in_settings_and_in_a_preset(a):
    assert app.App.GFX_ORDER[-1] == "best"
    assert "rich" not in app.App.GFX_ORDER
    assert app.App.GFX_RENAMED == {"rich": "best"}
    keep = dict(a.settings)
    try:
        a.settings["wf3d_graphics"] = "rich"
        a.settings["presets"] = {"MyOld3D": {"wf3d_graphics": "rich"},
                                 "Fine": {"wf3d_graphics": "high"}}
        a._migrate_settings()
        assert a.settings["wf3d_graphics"] == "best"
        assert a.settings["presets"]["MyOld3D"]["wf3d_graphics"] == "best"
        assert a.settings["presets"]["Fine"]["wf3d_graphics"] == "high"
        assert any("best" in line for line in a._gfx_migrated)
    finally:
        a.settings.clear()
        a.settings.update(keep)


def test_the_marked_traces_draw_above_the_sheet():
    # mplot3d leaves a Line3D out of its collection depth sort, so the
    # lines are pinned above every polygon of the surface (R14 item C).
    assert app.App.WF3D_RIDGE_Z == 100
    src = app.App._surface_marked_ridges.__doc__ or ""
    assert "WF3D_RIDGE_Z" in src
    import inspect
    body = inspect.getsource(app.App._surface_marked_ridges)
    assert "set_zorder(self.WF3D_RIDGE_Z)" in body


def _load_series(a, pvals):
    from conftest import make_result
    recs = []
    for p in pvals:
        lbl = "%.2f GPa" % p
        recs.append(make_result(lbl, p, pstr=lbl.split()[0]))
    a._finish_run(recs, [], "r14")


def test_traces_only_ridges_paint_far_to_near_at_every_camera(a):
    # Plain Line3D artists paint in the order they were added, so the
    # traces-only ridge re-ranks them from the live camera on every draw of
    # the axes, a mouse orbit or an export included.
    import io
    from mpl_toolkits.mplot3d import proj3d
    from conftest import quiesce
    pv = [1.0, 2.5, 4.0, 6.0, 8.5, 11.0]
    _load_series(a, pv)
    a.dash_decomp.set(True)
    a.decomp_style.set("bicolor")
    for lbl, v in a.dvars.items():
        v.set(lbl == "6.00 GPa")
    a.wf_mode.set("3D ridge")
    a.wf3d_look.set("Traces only")
    a.wf3d_elev.set(26.0)
    a.wf3d_azim.set(-60.0)
    a._redraw_now()
    quiesce(a)

    def render():
        a.fig.savefig(io.BytesIO(), format="png")
        items, xm, zm = a.ax._sparta_depth_lines
        M = a.ax.get_proj()
        depth = [float(proj3d.proj_transform(xm, y, zm, M)[2])
                 for y, _b, _o in items]
        far_first = sorted(range(len(items)), key=lambda i: -depth[i])
        by_z = sorted(range(len(items)),
                      key=lambda i: items[i][1].get_zorder())
        return items, depth, far_first, by_z

    seen = {}
    try:
        for azim in (-60.0, 120.0):
            if azim != -60.0:
                # the camera moves on the axes alone, no redraw
                a.ax.view_init(elev=26.0, azim=azim)
            items, depth, far_first, by_z = render()
            assert len(items) == len(pv), azim
            assert len(set(depth)) == len(depth), (azim, depth)
            assert by_z == far_first, (azim, by_z, far_first)
            zs = [items[i][1].get_zorder() for i in far_first]
            assert all(z0 < z1 for z0, z1 in zip(zs, zs[1:])), (azim, zs)
            for k, i in enumerate(far_first):
                _y, base, over = items[i]
                assert 1.6 < base.get_zorder() < 2.0, (azim, i)
                if pv[i] == 6.0:
                    assert over is not None, "the D trace carries its overlay"
                    oz = over.get_zorder()
                    assert base.get_zorder() < oz < 2.0, (azim, oz)
                    if k + 1 < len(far_first):
                        nxt = items[far_first[k + 1]][1].get_zorder()
                        assert oz < nxt, (azim, oz, nxt)
                else:
                    assert over is None, (azim, i)
            seen[azim] = far_first
        # low series values sit nearest the viewer at azim -60
        assert seen[-60.0] == list(range(len(pv)))[::-1], seen
        assert seen[120.0] == seen[-60.0][::-1], seen
    finally:
        quiesce(a)


def test_a_typed_y_step_keeps_the_3d_series_labels(a):
    # set_yticklabels pins an exact {tick: label} lookup, and a typed Y
    # major step moves the ticks off it, which used to blank the labels.
    from conftest import quiesce
    pv = [1.0, 2.0, 3.5, 5.0, 6.0, 7.5, 9.0, 10.0, 12.0, 13.5]
    _load_series(a, pv)
    key = str(a.ymaj)

    def labels():
        yx = a.ax.yaxis
        locs = [float(v) for v in yx.get_majorticklocs()]
        return locs, list(yx.get_major_formatter().format_ticks(locs))

    def num(s):
        return float(s.replace("−", "-").strip("$ "))

    try:
        # Even off: real series units, the typed step wins outright
        a.wf_mode.set("3D ridge")
        a.wf3d_even.set(False)
        a.ymaj.set("2")
        a._tick_edited[key] = True
        a._redraw_now()
        locs, labs = labels()
        assert len(locs) >= 3, locs
        for v, s in zip(locs, labs):
            assert s.strip(), (v, labs)
            assert abs(num(s) - v) < 1e-6, (v, s)
            assert abs(v / 2.0 - round(v / 2.0)) < 1e-9, (v, locs)
        # no typed step: one tick per trace again
        a.ymaj.set("")
        a._tick_edited[key] = False
        a._redraw_now()
        locs, labs = labels()
        assert locs == pytest.approx(pv), locs
        assert labs == ["%.1f" % p for p in pv], labs
        # Even on, in the other 3D mode: every third trace is labelled
        a.wf_mode.set("3D shape")
        a.wf3d_even.set(True)
        step = float(a.wf_step.get())
        a.ymaj.set("%.10g" % (3 * step))
        a._tick_edited[key] = True
        a._redraw_now()
        locs, labs = labels()
        ypos = [i * step for i in range(len(pv))]
        tol = 1e-6 * (ypos[-1] - ypos[0])
        hit = set()
        for v, s in zip(locs, labs):
            near = [i for i, y in enumerate(ypos) if abs(y - v) <= tol]
            if near:
                assert s == "%.1f" % pv[near[0]], (v, s, labs)
                hit.add(near[0])
            else:
                assert s == "", (v, s)
        assert hit == {i for i in range(len(pv)) if i % 3 == 0}, (hit, locs)
    finally:
        a.ymaj.set("")
        a._tick_edited[key] = False
        quiesce(a)


# ---------------------------------------------------------------------------
# B3: the pop-out fills the screen
# ---------------------------------------------------------------------------
def test_the_popout_can_fill_the_screen():
    assert callable(getattr(fringe_popout.MatthewWindow,
                            "toggle_fullscreen", None))
    tips = fringe_popout.TIPS
    assert "F11" in tips["full_on"]
    assert "F11" in tips["full_off"] and "Escape" in tips["full_off"]


# ---------------------------------------------------------------------------
# the guided tour covers the round
# ---------------------------------------------------------------------------
def test_the_tour_teaches_every_r14_surface():
    import guide_tour
    keys = [s.key for s in guide_tour.TOUR_STEPS]
    for key in ("settings", "settings_rows", "fringe_df", "fringe_detect",
                "surface3d_look"):
        assert key in keys, key
    assert "advanced" not in keys
    assert not hasattr(guide_tour, "open_adv")
    assert guide_tour.SETTINGS_STEPS == frozenset(("settings",
                                                   "settings_rows"))
    # ui_prefs no longer carries the tier table the removed step read
    assert not hasattr(ui_prefs, "SECTION_TIERS")
