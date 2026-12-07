"""The 3D plot modes: shape controls, camera write-back, ridges, labels, Surface."""

import app
import export3d
import numpy as np
import pytest
import tkinter as tk
from conftest import gui, quiesce, ROOT, shared_app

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


def _load_series(a, pvals):
    from conftest import make_result
    recs = []
    for p in pvals:
        lbl = "%.2f GPa" % p
        recs.append(make_result(lbl, p, pstr=lbl.split()[0]))
    a._finish_run(recs, [], "r14")

# ---------------------------------------------------------------------------
# synthetic traces
# ---------------------------------------------------------------------------
WL = np.linspace(400.0, 1000.0, 1200)

NT_NM = 25_000.0                     # 25 um of optical thickness


def _fringed(amp=0.12):
    """A raw counts channel carrying one clean diamond fringe at NT_NM."""
    base = 1000.0 + 200.0 * np.exp(-((WL - 700.0) / 120.0) ** 2)
    return base * (1.0 + amp * np.cos(2 * np.pi * 2 * NT_NM / WL))


def _unfringed(seed=1):
    """A raw counts channel the Fisher gate refuses (checked below)."""
    rs = np.random.RandomState(seed)
    return 1000.0 + 0.5 * WL + rs.normal(0.0, 20.0, WL.size)


def _res(label, pval, fringe=True):
    s = _fringed() if fringe else _unfringed()
    b = _fringed(0.10) if fringe else _unfringed(2)
    d = np.ones_like(WL)
    with np.errstate(divide="ignore", invalid="ignore"):
        a = -np.log10((s - d) / (b - d))
    a[~np.isfinite(a)] = np.nan
    return {"label": label, "dac": "D1", "sample": "S1",
            "pressure_str": label.split()[0], "pressure_val": pval, "rep": 1,
            "branch_tag": None, "wl": WL.copy(), "wn": 1e7 / WL,
            "absorbance": a, "dark_c": d, "bg_c": b, "samp_c": s}


def _series():
    """Two compression traces with a fringe, one decompression trace, and
    one trace the detector will refuse."""
    return [_res("1.00 GPa", 1.0), _res("2.00 GPa", 2.0),
            _res("3.00 GPa", 3.0, fringe=False), _res("4.00 GPa", 4.0)]


def _load(a):
    a._finish_run([dict(r) for r in _series()], [], "v149")


# ------------------------------------------------------------- item 5/7 ---
def test_3d_shape_group_and_fill_color(a):
    """The shape controls live under their own subheader, and the fill
    colour is a real, preset-registered setting."""
    assert "wf3d_surf_fill_color" in a._preset_registry()
    assert a.wf3d_surf_fill_color.get() == "auto"
    assert a._surf_fill_kw() is None, "'auto' must not override export3d"
    a.wf3d_surf_fill_color.set("#888888")
    kw = a._surf_fill_kw()
    assert kw["color"] == "#888888"
    assert kw["wall_darken"] == 1.0, "a picked colour must arrive as picked"
    a.wf3d_surf_fill_color.set("theme bg")
    assert a._surf_fill_kw()["color"] == a._mpl_colors()[0]
    a.wf3d_surf_fill_color.set("auto")

    # the subheader exists and the five rows sit after it, before
    # 'Layout & speed'
    heads = [w for w in _walk(a.rframes[0] if hasattr(a, "rframes")
                              else a.root, [])
             if isinstance(w, tk.Label)
             and str(w.cget("text")).strip() in ("3D shape", "Layout & speed",
                                                 "Ridges")]
    names = [str(w.cget("text")).strip() for w in heads]
    assert "3D shape" in names, names
    assert names.index("Ridges") < names.index("3D shape") \
        < names.index("Layout & speed"), names
    quiesce(a)


# ------------------------------------------------------------------- B2 ---
def test_a_mouse_orbit_is_written_back_to_the_camera_fields(a):
    """Dragging the 3D view moves Elevation / Azimuth, so the next redraw
    keeps the angle instead of restoring the old one (B2)."""
    a.wf_mode.set("3D ridge")
    a.wf3d_elev.set(22.0)
    a.wf3d_azim.set(-60.0)
    assert a._wf3d_active()
    # the shared App carries no data, so stand the 3D axes up directly -
    # a drag only ever changes matplotlib's own camera, which is the whole
    # input this method has
    old_ax = a.ax
    a.fig.clf()
    a.ax = a.fig.add_subplot(111, projection="3d")
    try:
        a.ax.view_init(elev=-23.8, azim=130.4)
        assert a._capture_3d_camera() is True
        assert abs(a.wf3d_azim.get() - 130.4) < 1e-6
        assert abs(a.wf3d_elev.get() - (-23.8)) < 1e-6

        # a release that moved nothing rewrites nothing
        assert a._capture_3d_camera() is False

        # azimuth stays wrapped into the slider's range
        a.ax.view_init(elev=22.0, azim=300.0)
        a._capture_3d_camera()
        assert -180.0 <= a.wf3d_azim.get() <= 180.0

        # an elevation the mouse can reach is one the slider can show
        scales = [s for s in a._theme_scales if s.var is a.wf3d_elev]
        assert scales and scales[0].lo == -90 and scales[0].hi == 90
    finally:
        a.ax = old_ax
        a.wf_mode.set("off")
        a.wf3d_elev.set(22.0)
        a.wf3d_azim.set(-60.0)
        a._redraw_now()
        quiesce(a)


# ------------------------------------------------------------------ scale -
def test_a_narrow_canvas_pulls_the_3d_scene_in(a):
    """A 3D axes draws its labels outside the cube, so a narrow canvas has
    to shrink the scene rather than the axes rectangle."""
    fig = a.fig
    old = fig.get_size_inches()
    dpi = float(fig.dpi)
    try:
        fig.set_size_inches(a.WF3D_FIT_W / dpi + 1.0, 6.0)
        assert a._wf3d_fit_zoom() == 1.0        # wide enough: nothing happens
        fig.set_size_inches(436.0 / dpi, 6.0)   # the 1400x860 centre pane
        z = a._wf3d_fit_zoom()
        assert 0.55 <= z < 1.0
        assert abs(z - 436.0 / a.WF3D_FIT_W) < 0.02
        fig.set_size_inches(60.0 / dpi, 6.0)
        assert a._wf3d_fit_zoom() == 0.55       # floored, never inverted
    finally:
        fig.set_size_inches(*old)
    quiesce(a)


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
    # major step moves the ticks off it, which must not blank the labels.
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


def test_3d_shape_mode_surface_detail_the_stl_gate_and_the_colormap_arrows(a):
    """The fourth waterfall mode and the two controls beside it.

    "3D shape" is the Surface look promoted to a mode: it draws the
    continuous sheet without touching the 3D look, every 3D branch reaches
    it through `_wf_is3d`, and Surface detail scales the live quad budget
    without ever lifting a Performance-mode session over the normal
    default. The STL export reads the DATA, not the mode, so it is live
    whenever three traces are shown. The colormap arrows walk the list the
    dropdown is SHOWING, so a filter narrows them with it.
    """
    import colormaps
    import export3d

    assert app.WF_MODES[:4] == ["off", "2D stacked", "3D ridge", "3D shape"]
    assert app.WF_3D == ("3D ridge", "3D shape")
    for mode, is3 in (("off", False), ("2D stacked", False),
                      ("3D ridge", True), ("3D shape", True)):
        a.wf_mode.set(mode)
        assert a._wf_is3d() is is3, mode
    a.wf_mode.set("off")
    assert a.root.bind("<Key-4>"), "key 4 must pick the new mode"
    assert "wf3d_surf_detail" in a._preset_registry()

    budgets = {}
    for perf in (False, True):
        a.perf_mode.set(perf)
        for step in ("draft", "auto", "fine"):
            a.wf3d_surf_detail.set(step)
            budgets[(perf, step)] = a._surface_max_cells()
    a.perf_mode.set(False)
    a.wf3d_surf_detail.set("auto")
    assert (budgets[(False, "draft")] < budgets[(False, "auto")]
            < budgets[(False, "fine")]), budgets
    assert budgets[(False, "auto")] == export3d.DEFAULT_MAX_CELLS, budgets
    for step in ("draft", "auto", "fine"):
        assert budgets[(True, step)] <= export3d.DEFAULT_MAX_CELLS, budgets

    _load(a)
    try:
        look = a.wf3d_look.get()
        a.wf_mode.set("3D shape")
        a._redraw_now()
        quiesce(a)
        kinds = [type(c).__name__ for c in a.ax.collections]
        assert any("Poly3D" in k for k in kinds), kinds
        assert a.wf3d_look.get() == look, "the mode must not rewrite the look"
        assert str(a._stl_btn.cget("state")) == "normal"

        for v in a.trace_vars.values():
            v.set(False)
        a._update_status()
        assert str(a._stl_btn.cget("state")) == "disabled"
        for v in a.trace_vars.values():
            v.set(True)
        a._update_status()
    finally:
        a.wf_mode.set("off")
        quiesce(a)

    vals = list(colormaps.available())
    a.cmap.set(vals[0])
    a._step_cmap(1)
    assert a.cmap.get() == vals[1], a.cmap.get()
    a._step_cmap(-1)
    a._step_cmap(-1)
    assert a.cmap.get() == vals[-1], "the list wraps"
    a.cmap.set(vals[0])
    a.cmap_filter.set("bat")
    ROOT.update_idletasks()
    shown = [str(v) for v in a.cmap_cb.cget("values")]
    a.cmap.set(shown[0])
    a._step_cmap(1)
    assert a.cmap.get() in shown, (a.cmap.get(), shown)
    a.cmap_filter.set("")
    ROOT.update_idletasks()
    a.cmap.set(vals[0])
    for nm in ("_cmap_prev_btn", "_cmap_next_btn",
               "_qa_cmap_prev", "_qa_cmap_next"):
        b = getattr(a, nm, None)
        assert b is not None, nm
        im = b.cget("image")
        if isinstance(im, (tuple, list)):
            im = im[0] if im else ""
        assert str(im), nm + " must carry a drawn glyph"
    row = a._cmap_prev_btn.master
    classes = [w.winfo_class() for w in row.winfo_children()]
    assert classes.count("TButton") == 2 and "TCombobox" in classes, classes


# ------------------------------------------------------------- 3D key ------
def test_3d_key_keeps_location_best_and_follows_the_camera(a, monkeypatch):
    """Location 'best' in 3D ridge and 3D shape is a real loc='best' key,
    placed from the projected data: placed again when the camera turns,
    not rescored when nothing moved. An explicit choice stays put."""
    import plotfast
    _load_series(a, [1.0, 2.0, 3.0, 4.0])
    calls = []
    real = plotfast.best_legend_offset_3d

    def spy(*args, **kw):
        calls.append(1)
        return real(*args, **kw)
    monkeypatch.setattr(plotfast, "best_legend_offset_3d", spy)
    was = (a.wf_mode.get(), a.legend_loc.get(), a.legend_on.get(),
           a.legend_direct.get())
    try:
        a.legend_on.set(True)
        a.legend_direct.set(False)
        for mode in ("3D ridge", "3D shape"):
            a.wf_mode.set(mode)
            a.legend_loc.set("best")
            quiesce(a)
            a._redraw_now()
            quiesce(a)
            a.canvas.draw()
            leg = a.ax.get_legend()
            assert leg is not None, mode
            assert leg._loc == 0, (mode, leg._loc)    # 'best', as shown
            n = len(calls)
            assert n >= 1, mode
            a.canvas.draw()
            assert len(calls) == n, "%s: rescored with nothing moved" % mode
            a.ax.view_init(elev=a.ax.elev, azim=a.ax.azim + 90.0)
            a.canvas.draw()
            assert len(calls) > n, "%s: the turned view was not scored" % mode
            a.legend_loc.set("upper left")
            quiesce(a)
            a._redraw_now()
            quiesce(a)
            a.canvas.draw()
            assert a.ax.get_legend()._loc == 2, mode   # 'upper left'
    finally:
        a.wf_mode.set(was[0])
        a.legend_loc.set(was[1])
        a.legend_on.set(was[2])
        a.legend_direct.set(was[3])
        quiesce(a)


def test_an_unknown_stacked_mode_from_a_file_reads_as_off(a, monkeypatch):
    """A preset, a session or a settings file written by another version
    can carry a Stacked & 3D mode this one does not draw. It loads without
    a fault and the mode reads off."""
    faults = []
    monkeypatch.setattr(a, "_log_fault", lambda *x, **k: faults.append(x))
    was = a.wf_mode.get()
    try:
        for load in (a._apply_preset_data, a._apply_session_snapshot):
            a.wf_mode.set("3D ridge")
            load({"wf_mode": "Not a mode"})
            assert a.wf_mode.get() == "off", load.__name__
        a.wf_mode.set("Not a mode")
        assert a.wf_mode.get() == "off"
        for m in app.WF_MODES:
            a.wf_mode.set(m)
            assert a.wf_mode.get() == m
        assert not faults, faults
    finally:
        a.wf_mode.set(was)
        quiesce(a)


# ---------------------------------------------------------------------------
# typed limits cut the scene; thinning keeps peaks; saved figures
# ---------------------------------------------------------------------------
def _load_wide(a, pvals, n=1200):
    """Traces from 400 to 1000 nm with a band whose centre moves."""
    from conftest import make_result
    wl = np.linspace(400.0, 1000.0, n)
    recs = []
    for p in pvals:
        ab = 0.2 + 0.8 * np.exp(-((wl - (600.0 + 3.0 * p)) / 40.0) ** 2)
        lbl = "%.2f GPa" % p
        recs.append(make_result(lbl, p, pstr=lbl.split()[0], wl=wl,
                                absorb=ab))
    a._finish_run(recs, [], "cut3d")
    for r in a.results:
        a.trace_vars[r["label"]].set(True)
    return wl


def _scene_points(a):
    """(N, 3) data vertices of the 3D scene: ridge walls and ghosts, the
    sheet and its underside, and every data line (ridge lines, marked
    traces, projections); the two-point box-frame edges are not data."""
    vs = []
    src = getattr(a, "_wf3d_draft_src", None) or {}
    sheet = [src.get("surf")] + list(src.get("extras") or [])
    for c in a.ax.collections:
        if hasattr(c, "_ridge_y") or any(c is s for s in sheet):
            vs.append(np.asarray(c._vec)[:3].T)
    for ln in a.ax.lines:
        if hasattr(ln, "_verts3d") and len(ln._verts3d[0]) > 2:
            vs.append(np.column_stack([np.asarray(v, float)
                                       for v in ln._verts3d]))
    return np.vstack(vs) if vs else np.zeros((0, 3))


_CUT_KEYS = ("autoscale", "xmin", "xmax", "ymin", "ymax", "zmin", "zmax",
             "wf_mode", "wf3d_look", "wf3d_project", "flipx", "wf3d_even",
             "legend_on")


def _hold(a, keys=_CUT_KEYS):
    return {k: getattr(a, k).get() for k in keys}


def _put(a, held):
    for k, v in held.items():
        getattr(a, k).set(v)


def test_typed_limits_cut_the_3d_scene_in_both_modes(a, monkeypatch):
    """Auto off with X 500..800 and Y 10..40 typed: nothing drawn lies
    outside the box, walls and the sheet end flush on the X limits, and
    hidden traces keep their colours."""
    _load_wide(a, [0.0, 5.0, 12.0, 20.0, 31.0, 40.0, 47.0])
    held = _hold(a)
    boxes = []
    monkeypatch.setattr(app.messagebox, "showwarning",
                        lambda *x, **k: boxes.append(x))
    try:
        a.wf3d_even.set(False)
        a.legend_on.set(False)
        a.wf3d_project.set("Both")
        a.autoscale.set(False)
        for v, s in ((a.xmin, "800"), (a.xmax, "500"), (a.ymin, "10"),
                     (a.ymax, "40"), (a.zmin, "0"), (a.zmax, "1.5")):
            s and v.set(s)
        for flip in (False, True):
            a.flipx.set(flip)
            for mode, look in (("3D ridge", "Walls + traces"),
                               ("3D ridge", "Traces only"),
                               ("3D shape", "Walls + traces")):
                a.wf_mode.set(mode)
                a.wf3d_look.set(look)
                a._redraw_now()
                quiesce(a)
                v = _scene_points(a)
                tag = (mode, look, flip)
                assert len(v), tag
                assert v[:, 0].min() >= 500 - 1e-9, tag
                assert v[:, 0].max() <= 800 + 1e-9, tag
                assert v[:, 1].min() >= 10 - 1e-9, tag
                assert v[:, 1].max() <= 40 + 1e-9, tag
                # cut flush: the data reaches both limits
                assert abs(v[:, 0].min() - 500) < 1e-9, tag
                assert abs(v[:, 0].max() - 800) < 1e-9, tag
                if mode == "3D shape":
                    g = a._wf3d_draft_src["grid"]
                    assert g.x[0] == 500 and g.x[-1] == 800, tag
                    assert g.y[0] == 10 and g.y[-1] == 40, tag
                    assert g.Z.shape[1] == 400, tag
                    # the cut grid is the full grid's rows, plus the two
                    # boundary rows; colours still span every trace
                    assert a._wf3d_draft_src["color_range"] == (0.0, 47.0)
                elif look == "Walls + traces":
                    ys = sorted(round(c._ridge_y, 6) for c in a.ax.collections
                                if hasattr(c, "_ridge_y"))
                    assert ys == [12.0, 20.0, 31.0, 40.0], ys
            # a new typed X range is a new sheet, not a cached one
            a.wf_mode.set("3D shape")
            a.xmax.set("650")           # typed the other way round
            a._redraw_now()
            quiesce(a)
            assert a._wf3d_draft_src["grid"].x[0] == 650
            a.xmax.set("500")
        assert not boxes, boxes
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def test_auto_limits_leave_the_3d_arrays_alone(a, monkeypatch):
    """With Auto on the cut is never asked for, and a wall carries exactly
    the thinned trace."""
    wl = _load_wide(a, [0.0, 10.0, 20.0, 30.0], n=2400)
    held = _hold(a)
    calls = []
    for nm in ("crop_trace_x", "crop_grid_y"):
        real = getattr(export3d, nm)
        monkeypatch.setattr(export3d, nm,
                            lambda *x, _r=real, _n=nm, **k:
                            calls.append(_n) or _r(*x, **k))
    try:
        a.autoscale.set(True)
        a.xmin.set("500")
        a.xmax.set("800")
        a.wf3d_look.set("Walls + traces")
        for mode in ("3D ridge", "3D shape"):
            a.wf_mode.set(mode)
            a._redraw_now()
            quiesce(a)
        assert calls == []
        a.wf_mode.set("3D ridge")
        a._redraw_now()
        quiesce(a)
        r = sorted(a._shown(), key=lambda q: q["pressure_val"])[0]
        z = a._smoothed(r) if (a.ydata.get() == "absorbance"
                               and a.show_smooth.get()) else r["absorbance"]
        xd, zd = export3d.minmax_decimate(wl, np.asarray(z, float),
                                          int(a.wf3d_detail.get()))
        wall = [c for c in a.ax.collections
                if hasattr(c, "_ridge_y") and c._ridge_y == 0.0][-1]
        body = np.asarray(wall._vec)[:3].T[1:-1]
        assert np.array_equal(body[:, 0], xd)
        assert len(xd) < len(wl)
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def test_limits_with_nothing_inside_leave_an_empty_box_and_a_note(
        a, monkeypatch):
    _load_wide(a, [0.0, 10.0, 20.0, 30.0])
    held = _hold(a)
    seen = []
    monkeypatch.setattr(a, "_report_error", lambda *x, **k: seen.append(x))
    monkeypatch.setattr(a, "_warn_once", lambda *x, **k: seen.append(x))
    for nm in ("showwarning", "showerror", "showinfo"):
        monkeypatch.setattr(app.messagebox, nm,
                            lambda *x, **k: seen.append(x))
    try:
        a.autoscale.set(False)
        a.xmin.set("2000")
        a.xmax.set("3000")
        a.ymin.set("")
        a.ymax.set("")
        for mode in ("3D ridge", "3D shape"):
            a.wf_mode.set(mode)
            a._redraw_now()
            quiesce(a)
            assert seen == [], (mode, seen)
            assert len(_scene_points(a)) == 0, mode
            assert sorted(a.ax.get_xlim()) == [2000.0, 3000.0], mode
            assert a._status_full.startswith("Nothing to draw inside the "
                                              "typed axis limits"), mode
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def _patch_save(a, monkeypatch, path):
    monkeypatch.setattr(app.filedialog, "asksaveasfilename",
                        lambda *x, **k: str(path))
    monkeypatch.setattr(app.os, "startfile", lambda *x, **k: None,
                        raising=False)

    def no_box(*x, **k):
        raise AssertionError("the save failed: %r" % (x,))
    monkeypatch.setattr(app.messagebox, "showerror", no_box)
    a.exp_open.set(False)
    for nm in ("exp_also_png", "exp_also_pdf", "exp_also_svg",
               "exp_also_tif", "exp_gray"):
        getattr(a, nm).set(False)


def test_a_saved_3d_figure_draws_every_sample(a, monkeypatch, tmp_path):
    """3D detail and Performance mode thin ridges for the screen. The file
    gets every sample, and the screen gets its own detail back."""
    from conftest import offscreen
    n = 3000
    _load_wide(a, [0.0, 10.0, 20.0, 30.0], n=n)
    held = _hold(a, ("wf_mode", "wf3d_look", "autoscale"))
    perf, detail = a.perf_mode.get(), a.wf3d_detail.get()
    _patch_save(a, monkeypatch, tmp_path / "full.png")
    seen = []
    real = a.fig.savefig

    def spy(*x, **k):
        seen.append(sorted(set(np.asarray(c._vec).shape[1]
                               for c in a.ax.collections
                               if hasattr(c, "_ridge_y"))))
        return real(*x, **k)
    monkeypatch.setattr(a.fig, "savefig", spy)
    try:
        a.autoscale.set(True)
        a.perf_mode.set(True)
        a.wf3d_detail.set(1000)
        a.wf_mode.set("3D ridge")
        a.wf3d_look.set("Walls + traces")
        a._redraw_now()
        quiesce(a)
        before = [np.asarray(c._vec).shape[1] for c in a.ax.collections
                  if hasattr(c, "_ridge_y")]
        assert before and max(before) <= 402
        with offscreen(a):
            a._save_plot()
        quiesce(a)
        assert (tmp_path / "full.png").exists()
        writes = [s for s in seen if s]
        assert writes and all(s == [n + 2] for s in writes), seen
        after = [np.asarray(c._vec).shape[1] for c in a.ax.collections
                 if hasattr(c, "_ridge_y")]
        assert after == before
        assert not getattr(a, "_wf3d_export_full", False)
    finally:
        a.perf_mode.set(perf)
        a.wf3d_detail.set(detail)
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def test_a_saved_3d_png_does_not_depend_on_the_window(a, monkeypatch,
                                                       tmp_path):
    """The same plot saved from a narrow and a wide canvas is the same
    picture, and the key lies inside every file of one Save, in one place."""
    import matplotlib.legend as mlegend
    from PIL import Image
    from conftest import offscreen
    _load_wide(a, [float(p) for p in range(0, 38, 2)])
    held = _hold(a, ("wf_mode", "wf3d_look", "autoscale", "legend_on",
                     "legend_loc", "legend_direct", "legend_cols",
                     "legend_fs"))
    old = a.fig.get_size_inches()
    draws = []
    real_draw = mlegend.Legend.draw

    def ldraw(self, renderer):
        out = real_draw(self, renderer)
        bb = self.get_window_extent(renderer)
        fb = self.figure.bbox
        draws.append((float(self.figure.dpi), bb.x0 / fb.width,
                      bb.y0 / fb.height, bb.x1 / fb.width,
                      bb.y1 / fb.height))
        return out
    monkeypatch.setattr(mlegend.Legend, "draw", ldraw)
    pics = []
    try:
        a.autoscale.set(True)
        a.legend_on.set(True)
        a.legend_direct.set(False)
        a.legend_loc.set("best")
        a.wf3d_look.set("Walls + traces")
        a.wf_mode.set("3D ridge")
        cols, fs = a.legend_cols.get(), a.legend_fs.get()
        for k, size in enumerate(((4.36, 6.5), (9.36, 8.13))):
            a.fig.set_size_inches(*size)
            a._redraw_now()
            quiesce(a)
            out = tmp_path / ("w%d.png" % k)
            _patch_save(a, monkeypatch, out)
            a.exp_also_pdf.set(True)
            del draws[:]
            with offscreen(a):
                a._save_plot()
            quiesce(a)
            pics.append(np.asarray(Image.open(str(out)).convert("RGB"))
                        .astype(int))
            # the screen keeps its own size and legend controls
            assert tuple(a.fig.get_size_inches()) == size
            assert (a.legend_cols.get(), a.legend_fs.get()) == (cols, fs)
            png = [d for d in draws if d[0] == float(a.dpi.get())]
            pdf = [d for d in draws if d[0] == 72.0]
            assert png and pdf, draws
            for d in png + pdf:                  # whole key in the file
                assert d[1] >= 0 and d[2] >= 0 and d[3] <= 1 and d[4] <= 1, d
            assert np.allclose(png[-1][1:], pdf[-1][1:], atol=0.01), (
                png[-1], pdf[-1])
            m = np.abs(pics[-1] - pics[-1][1, 1]).sum(axis=2) > 24
            assert not m[0].any() and not m[-1].any()
            assert not m[:, 0].any() and not m[:, -1].any()
        assert pics[0].shape == pics[1].shape
        diff = (np.abs(pics[0] - pics[1]).max(axis=2) > 24).mean()
        assert diff < 0.005, diff
    finally:
        a.fig.set_size_inches(*old)
        a.exp_also_pdf.set(False)
        _put(a, held)
        a._redraw_now()
        quiesce(a)


# ------------------------------------------------- camera-dependent parts ---
def _render(a):
    import io
    a.fig.savefig(io.BytesIO(), format="png")


def _frame_state(a):
    """The box frame as drawn: visible edge lines and tick-axis segments."""
    fr = getattr(a.ax, "_sparta_frame", None)
    if fr is None:
        return None
    edges = sorted(tuple(np.round(np.ravel(ln.get_data_3d()), 6))
                   for ln in fr["lines"] if ln is not None
                   and ln.get_visible())
    segs = sorted(tuple(np.round(np.ravel(s), 6))
                  for s in fr["axis_segs"])
    return edges, segs


def test_the_box_frame_follows_the_camera_in_every_frame_mode(a):
    """A camera moved on the axes alone draws the frame a rebuild at that
    angle draws, in every Box frame mode."""
    _load_series(a, [1.0, 2.5, 4.0, 6.0])
    held = _hold(a, ("wf_mode", "wf3d_frame", "wf3d_elev", "wf3d_azim",
                     "wf3d_fr_floor", "wf3d_fr_posts", "wf3d_fr_top",
                     "wf3d_fr_open", "wf3d_fr_axes"))
    try:
        a.wf_mode.set("3D ridge")
        a.wf3d_fr_floor.set(True)
        a.wf3d_fr_posts.set(False)
        a.wf3d_fr_top.set(True)
        a.wf3d_fr_open.set(True)
        a.wf3d_fr_axes.set(True)
        for fmode in ("3 axes", "open front", "floor only", "no top",
                      "custom", "none"):
            for az in (120.0, 30.0, -150.0):
                a.wf3d_frame.set(fmode)
                a.wf3d_elev.set(22.0)
                a.wf3d_azim.set(-60.0)
                a._redraw_now()
                quiesce(a)
                _render(a)
                first = _frame_state(a)
                a.ax.view_init(elev=22.0, azim=az)      # no rebuild
                _render(a)
                moved = _frame_state(a)
                a.wf3d_azim.set(az)
                a._redraw_now()
                quiesce(a)
                _render(a)
                rebuilt = _frame_state(a)
                assert moved == rebuilt, (fmode, az)
                if fmode == "none":
                    assert rebuilt is None
                elif fmode in ("3 axes", "custom"):
                    assert len(rebuilt[1]) == 3, (fmode, rebuilt)
                    assert moved != first, (fmode, az)
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def test_a_mouse_orbit_turns_elevation_and_azimuth_only(a):
    """A drag never rolls the camera, so the fields store what is shown."""
    import matplotlib
    from matplotlib.backend_bases import MouseEvent
    if "axes3d.mouserotationstyle" in matplotlib.rcParams:
        assert matplotlib.rcParams["axes3d.mouserotationstyle"] == "azel"
    _load_series(a, [1.0, 2.5, 4.0, 6.0])
    held = _hold(a, ("wf_mode", "wf3d_elev", "wf3d_azim"))
    try:
        a.wf_mode.set("3D ridge")
        a.wf3d_elev.set(22.0)
        a.wf3d_azim.set(-60.0)
        a._redraw_now()
        quiesce(a)
        _render(a)
        cv = a.canvas
        bb = a.ax.bbox
        x0, y0 = 0.5 * (bb.x0 + bb.x1), 0.5 * (bb.y0 + bb.y1)

        def ev(name, x, y):
            cv.callbacks.process(name, MouseEvent(name, cv, x, y, button=1))
        ev("button_press_event", x0, y0)
        for k in range(1, 13):
            ev("motion_notify_event", x0 + 15 * k, y0 + 4 * k)
        ev("button_release_event", x0 + 180, y0 + 48)
        quiesce(a)
        assert abs(float(getattr(a.ax, "roll", 0.0))) < 1e-9
        assert abs(a.wf3d_azim.get() - float(a.ax.azim)) < 1e-6
        assert abs(a.wf3d_elev.get() - float(a.ax.elev)) < 1e-6
        assert abs(a.wf3d_azim.get() - (-60.0)) > 1.0, "the drag turned"
        # a camera left rolled by any other means is levelled on capture
        a.ax.view_init(elev=30.0, azim=40.0, roll=7.0)
        a._capture_3d_camera()
        assert abs(float(a.ax.roll)) < 1e-9
        assert (a.wf3d_elev.get(), a.wf3d_azim.get()) == (30.0, 40.0)
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def _eye_y(a):
    h = export3d.eye_from_proj(a.ax.get_proj())
    return float(h[1])


def test_walls_and_lines_paint_far_to_near_from_the_eye(a):
    """Parallel ridge planes paint by distance from the eye, farthest
    first, also when the eye is inside the series range (azimuth 0, 180)."""
    pv = [1.0, 2.5, 4.0, 6.0, 8.5, 11.0]
    _load_series(a, pv)
    held = _hold(a, ("wf_mode", "wf3d_look", "wf3d_elev", "wf3d_azim"))
    try:
        a.wf_mode.set("3D ridge")
        for look in ("Walls + traces", "Traces only"):
            a.wf3d_look.set(look)
            a.wf3d_elev.set(22.0)
            a.wf3d_azim.set(-60.0)
            a._redraw_now()
            quiesce(a)
            for az in (0.0, 180.0, -60.0, 35.0):
                a.ax.view_init(elev=22.0, azim=az)
                _render(a)
                ey = _eye_y(a)
                if az in (0.0, 180.0):
                    assert min(pv) < ey < max(pv), (az, ey)
                if look == "Walls + traces":
                    arts = [(c.get_zorder(), c._ridge_y)
                            for c in a.ax.collections
                            if hasattr(c, "_ridge_y")]
                else:
                    items = a.ax._sparta_depth_lines[0]
                    arts = [(b.get_zorder(), y) for y, b, _o in items]
                assert len(arts) == len(pv)
                dist = [abs(y - ey) for _z, y in sorted(arts)]
                assert all(d0 >= d1 - 1e-9 for d0, d1 in
                           zip(dist, dist[1:])), (look, az, dist)
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def test_reverse_colormap_reverses_the_bar_in_2d_and_3d(a):
    """With Reverse on, the bar shows at each value the colour a trace at
    that value gets: continuous and stepped, 2D and 3D, numbers unchanged."""
    from matplotlib.colors import to_rgba
    pv = [1.3, 2.6, 4.1, 6.2, 8.7, 11.1]
    _load_series(a, pv)
    held = _hold(a, ("wf_mode", "cmap_rev", "cmap_shades", "cmap_levels",
                     "colorbar_on", "legend_on"))
    try:
        a.colorbar_on.set(True)
        a.legend_on.set(False)
        for rev in (True, False):
            for shades in ("continuous", "discrete", "auto"):
                for mode in ("off", "3D ridge", "3D shape"):
                    a.cmap_rev.set(rev)
                    a.cmap_shades.set(shades)
                    a.cmap_levels.set(5)
                    a.wf_mode.set(mode)
                    a._redraw_now()
                    quiesce(a)
                    cb = a._last_cbar
                    shown = sorted(a._shown(), key=lambda r: r["pressure_val"])
                    lo, hi = cb.norm.vmin, cb.norm.vmax
                    assert (lo, hi) == (min(pv), max(pv))
                    for r in shown:
                        bar = np.asarray(cb.cmap(cb.norm(r["pressure_val"])))
                        tr = np.asarray(to_rgba(a._trace_color(
                            r, a.cmap.get(), shown)))
                        assert np.max(np.abs(bar - tr)) <= 0.02, (
                            rev, shades, mode, r["label"])
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def test_stepped_traces_on_a_step_boundary_match_the_bar(a):
    """Discrete Shades, Reverse on or off: a trace whose value sits exactly on
    a step boundary takes the step the bar shows at that value."""
    from matplotlib.colors import Normalize, to_rgba
    pv = [0.0, 5.0, 10.0, 20.0, 30.0]       # 5 and 20 sit on 6-step edges
    _load_series(a, pv)
    held = _hold(a, ("wf_mode", "cmap", "cmap_rev", "cmap_shades",
                     "cmap_levels", "lock_colors", "colorbar_on",
                     "legend_on", "trace_colors"))
    try:
        a.trace_colors.set("")
        a.cmap.set("batlow")
        a.colorbar_on.set(True)
        a.legend_on.set(False)
        a.cmap_shades.set("discrete")
        a.cmap_levels.set(6)
        for rev in (True, False):
            for mode in ("off", "3D ridge", "3D shape"):
                a.cmap_rev.set(rev)
                a.wf_mode.set(mode)
                a._redraw_now()
                quiesce(a)
                shown = sorted(a._shown(), key=lambda r: r["pressure_val"])
                assert a._cmap_discrete_n(len(shown)) == 6
                lo = min(r["pressure_val"] for r in shown)
                hi = max(r["pressure_val"] for r in shown)
                cb = a._last_cbar
                assert (cb.norm.vmin, cb.norm.vmax) == (lo, hi)
                key = a._key_cmap(a.cmap.get(), len(shown))
                norm = Normalize(vmin=lo, vmax=hi)
                for r in shown:
                    bar = np.asarray(key(norm(r["pressure_val"])))
                    tr = np.asarray(to_rgba(a._trace_color(
                        r, a.cmap.get(), shown)))
                    assert np.max(np.abs(bar - tr)) <= 1e-6, (
                        rev, mode, r["label"])
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def _sheet_rows(a):
    """(grid y, row colours, ypos per shown trace) of the drawn sheet."""
    src = a._wf3d_draft_src
    return src["grid"], np.asarray(src["row_colors"], float)


def test_sheet_rows_carry_the_trace_colours(a, monkeypatch):
    """At a measured trace's row the sheet takes that trace's colour exactly,
    whatever decides it; between rows a continuous map is evaluated at the
    row's value and a categorical map blends."""
    from matplotlib.colors import to_rgba
    import colormaps
    monkeypatch.setattr(app.messagebox, "showwarning", lambda *x, **k: None)
    pv = [0.0, 0.5, 2.0, 5.0, 9.0, 20.0, 30.0]
    _load_series(a, pv)
    labels = [r["label"] for r in a.results]
    held = _hold(a, ("wf_mode", "cmap", "cmap_rev", "cmap_shades",
                     "lock_colors", "wf3d_even", "autoscale", "xmin", "xmax",
                     "ymin", "ymax", "trace_colors", "wf3d_surf_relief"))

    def check(tag, between=True):
        a.wf_mode.set("3D shape")
        a._redraw_now()
        quiesce(a)
        g, rc = _sheet_rows(a)
        shown = sorted(a._shown(), key=lambda r: r["pressure_val"])
        even = a.wf3d_even.get()
        ypos = ([i * float(a.wf_step.get()) for i in range(len(shown))]
                if even else [r["pressure_val"] for r in shown])
        for r, yv in zip(shown, ypos):
            i = np.flatnonzero(np.abs(g.y - yv) < 1e-9)
            if not i.size:
                continue            # cut away by typed limits
            want = np.asarray(to_rgba(a._trace_color(r, a.cmap.get(),
                                                     shown)))
            assert np.max(np.abs(rc[i[0]] - want)) <= 0.01, (tag, r["label"])
        if not between:
            return
        # the middle of the widest gap
        k = int(np.argmax(np.diff(ypos)))
        ym = 0.5 * (ypos[k] + ypos[k + 1])
        j = int(np.argmin(np.abs(g.y - ym)))
        t = (g.y[j] - ypos[k]) / (ypos[k + 1] - ypos[k])
        ca = np.asarray(to_rgba(a._trace_color(shown[k], a.cmap.get(),
                                               shown)))
        cb = np.asarray(to_rgba(a._trace_color(shown[k + 1], a.cmap.get(),
                                               shown)))
        if colormaps.is_categorical(a.cmap.get()) or a._color_override(
                shown[k]["label"]) is not None:
            want = (1 - t) * ca + t * cb
        else:
            v = shown[k]["pressure_val"] + t * (shown[k + 1]["pressure_val"]
                                                - shown[k]["pressure_val"])
            lo, hi = min(pv), max(pv)
            if not a.lock_colors.get():
                lo = min(r["pressure_val"] for r in shown)
                hi = max(r["pressure_val"] for r in shown)
            f = (v - lo) / (hi - lo)
            if a.cmap_rev.get():
                f = 1 - f
            n = len(a.results) if a.lock_colors.get() else len(shown)
            lv = a._cmap_discrete_n(n)
            if lv:
                f = a._shade_frac(f, lv)
            want = np.asarray(colormaps._continuous_cmap(a.cmap.get())(f))
        assert np.max(np.abs(rc[j] - want)) <= 0.01, (tag, "between")

    try:
        a.wf3d_surf_relief.set(False)
        a.cmap.set("batlow")
        for shades in ("continuous", "auto", "discrete"):
            a.cmap_shades.set(shades)
            check("shades " + shades)
        a.cmap_shades.set("continuous")
        a.cmap_rev.set(True)
        check("reverse")
        a.cmap_rev.set(False)
        for lock in (True, False):
            a.lock_colors.set(lock)
            for lab in labels[1:3]:
                a.trace_vars[lab].set(False)
            check("lock %s, two unticked" % lock)
            for lab in labels:
                a.trace_vars[lab].set(True)
        a.lock_colors.set(True)
        a._set_color_override(labels[3], "#ff00ff")
        check("override")
        a.trace_colors.set("")
        a.wf3d_even.set(True)
        check("even rank spacing")
        a.wf3d_even.set(False)
        a.autoscale.set(False)
        a.xmin.set("500"); a.xmax.set("800")
        a.ymin.set("1"); a.ymax.set("25")
        check("typed limits", between=False)
        a.autoscale.set(True)
        a.cmap.set("tab10")
        check("categorical")
    finally:
        a.trace_colors.set("")
        for lab in labels:
            a.trace_vars[lab].set(True)
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def test_traces_sharing_a_series_value_are_reported_once_per_set(a,
                                                                 monkeypatch):
    """The sheet averages them; the user is told once per distinct set of
    shared values, and a redraw does not repeat it."""
    from conftest import make_result
    boxes = []
    monkeypatch.setattr(app.messagebox, "showwarning",
                        lambda *x, **k: boxes.append(x))
    recs = []
    for i, p in enumerate([1.0, 3.0, 3.0, 6.0, 9.0, 9.0]):
        lbl = "%.2f GPa %d" % (p, i)
        recs.append(make_result(lbl, p, pstr="%g" % p,
                                absorb=np.linspace(0.1, 1.2, 40) + 0.1 * i))
    a._finish_run(recs, [], "dup")
    for r in a.results:
        a.trace_vars[r["label"]].set(True)
    a._warned = set(k for k in getattr(a, "_warned", set())
                    if not str(k).startswith("wf3d_series_merge"))
    held = _hold(a, ("wf_mode",))
    try:
        a.wf_mode.set("3D shape")
        a._redraw_now()
        quiesce(a)
        a._redraw_now()
        quiesce(a)
        merge = [b for b in boxes if "share a" in str(b[1])]
        assert len(merge) == 1, boxes
        txt = merge[0][1]
        assert txt.startswith("4 shown traces share a pressure value")
        assert "3.00 GPa, 9.00 GPa" in txt and "\u2014" not in txt
        log = a.log.get("1.0", "end")
        assert log.count("share a pressure value") == 1
        # another set of shared values is a new message
        a.trace_vars[a.results[1]["label"]].set(False)
        a._redraw_now()
        quiesce(a)
        merge = [b for b in boxes if "share a" in str(b[1])]
        assert len(merge) == 2 and "(9.00 GPa)" in merge[1][1]
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def test_typed_axis_labels_follow_their_quantity_between_2d_and_3d(a):
    _load_series(a, [1.0, 2.5, 4.0, 6.0])
    held = _hold(a, ("wf_mode",))
    try:
        a.wf_mode.set("off")
        a._redraw_now()
        quiesce(a)
        a.ylabel_v.set("Absorbance (OD)")
        a._mark_label_edited(a.ylabel_v)
        a._push_undo("typed")
        for mode in ("3D ridge", "3D shape"):
            a.wf_mode.set(mode)
            a._redraw_now()
            quiesce(a)
            assert a.ax.get_zlabel() == "Absorbance (OD)"
            assert a.ax.get_ylabel() == a._vlabel()
        a.wf_mode.set("off")
        a._redraw_now()
        quiesce(a)
        assert a.ax.get_ylabel() == "Absorbance (OD)"
        # a series label typed in 3D is its own, and survives 2D
        a.wf_mode.set("3D ridge")
        a._redraw_now()
        quiesce(a)
        a.ylabel_v.set("P (GPa)")
        a._mark_label_edited(a.ylabel_v)
        a._redraw_now()
        quiesce(a)
        assert a.ax.get_ylabel() == "P (GPa)"
        a.wf_mode.set("2D stacked")
        a._redraw_now()
        quiesce(a)
        assert a.ax.get_ylabel() == "Absorbance (OD)"
        a.wf_mode.set("3D shape")
        a._redraw_now()
        quiesce(a)
        assert a.ax.get_ylabel() == "P (GPa)"
        assert a.ax.get_zlabel() == "Absorbance (OD)"
        # a stored state comes back as stored, in either mode
        snap3 = a._snapshot()
        a.wf_mode.set("off")
        a._redraw_now()
        quiesce(a)
        snap2 = a._snapshot()
        a._apply_preset_data(dict(snap3))
        quiesce(a)
        a._redraw_now()
        quiesce(a)
        assert (a.ax.get_ylabel(), a.ax.get_zlabel()) == ("P (GPa)",
                                                          "Absorbance (OD)")
        a._apply_preset_data(dict(snap2))
        quiesce(a)
        a._redraw_now()
        quiesce(a)
        assert a.ax.get_ylabel() == "Absorbance (OD)"
        a._restore(snap3)
        quiesce(a)
        a._redraw_now()
        quiesce(a)
        assert (a.ax.get_ylabel(), a.ax.get_zlabel()) == ("P (GPa)",
                                                          "Absorbance (OD)")
        a._restore(snap2)
        quiesce(a)
        a._redraw_now()
        quiesce(a)
        assert a.ax.get_ylabel() == "Absorbance (OD)"
        # an un-typed label keeps autofilling
        a._reset_field(a.ylabel_v, "label")
        a.wf_mode.set("3D ridge")
        a._redraw_now()
        quiesce(a)
        assert a.ax.get_zlabel() == a._ydata_label()
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def test_measured_traces_on_the_sheet_stay_inside_its_x_range(a):
    from conftest import make_result
    recs = []
    for i, (p, lo, hi) in enumerate([(0.0, 400, 900), (5.0, 450, 1000),
                                     (10.0, 420, 800), (20.0, 380, 950)]):
        wl = np.linspace(lo, hi, 300)
        lbl = "%.2f GPa" % p
        recs.append(make_result(lbl, p, pstr=lbl.split()[0], wl=wl,
                                absorb=0.3 + 0.5 * np.exp(
                                    -((wl - 600.0) / 50.0) ** 2)))
    a._finish_run(recs, [], "ranges")
    for r in a.results:
        a.trace_vars[r["label"]].set(True)
    held = _hold(a, ("wf_mode", "autoscale"))
    try:
        a.autoscale.set(True)
        a.wf_mode.set("3D shape")
        a._redraw_now()
        quiesce(a)
        x0, x1 = sorted(a.ax.get_xlim())
        assert (x0, x1) == (450.0, 800.0)
        marked = [ln for ln in a.ax.lines
                  if ln.get_zorder() == a.WF3D_RIDGE_Z]
        assert len(marked) == 4
        for ln in marked:
            xs = np.asarray(ln.get_data_3d()[0], float)
            assert xs.min() >= x0 - 1e-9 and xs.max() <= x1 + 1e-9
            assert abs(xs.min() - x0) < 1e-9 and abs(xs.max() - x1) < 1e-9
        log = a.log.get("1.0", "end")
        assert log.count("the sheet covers 450 to 800 nm") == 1
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


# ------------------------------------------------ colour bar, tick labels ---
_BAR_RECT = {"right": (0.90, 0.20, None, 0.60),
             "left": (0.075, 0.20, None, 0.60),
             "top": (0.28, 0.86, 0.44, None),
             "bottom": (0.28, 0.10, 0.44, None)}
_BAR_MARGIN = {"right": (0.04, 0.80, 0.96, 0.06),
               "left": (0.19, 0.95, 0.96, 0.06),
               "top": (0.04, 0.95, 0.84, 0.06),
               "bottom": (0.04, 0.95, 0.96, 0.17)}


def _bar_gap(a, loc):
    """Figure-fraction space between the 3D axes box and the bar."""
    p = a._last_cbar.ax.get_position()
    s = a.fig.subplotpars
    return {"right": p.x0 - s.right, "left": s.left - p.x1,
            "top": p.y0 - s.top, "bottom": s.bottom - p.y1}[loc]


def test_the_3d_colour_bar_stays_inside_a_narrow_canvas(a):
    """At 436 px the whole bar (bar, ticks, label) is inside the canvas in
    both 3D modes and every location, with the scene held as far from it as
    on a wide canvas; on a wide canvas the bar and the margins are the
    fixed numbers."""
    _load_series(a, [0.0, 0.5, 2.0, 5.0, 9.0, 20.0, 30.0])
    held = _hold(a, ("wf_mode", "colorbar_on", "cbar_orient", "legend_on"))
    old = a.fig.get_size_inches()
    try:
        a.colorbar_on.set(True)
        a.legend_on.set(False)
        for mode in ("3D ridge", "3D shape"):
            a.wf_mode.set(mode)
            for loc in ("right", "left", "top", "bottom"):
                a.cbar_orient.set(loc)
                a.fig.set_size_inches(9.36, 8.13)
                a._redraw_now()
                quiesce(a)
                assert a._wf3d_cbar_loc == loc
                p = a._last_cbar.ax.get_position()
                want = _BAR_RECT[loc]
                got = (p.x0, p.y0, p.width, p.height)
                for w, g in zip(want, got):
                    if w is not None:
                        assert abs(w - g) < 1e-9, (mode, loc, got)
                s = a.fig.subplotpars
                assert np.allclose((s.left, s.right, s.top, s.bottom),
                                   _BAR_MARGIN[loc], atol=1e-9), (mode, loc)
                wide_gap = _bar_gap(a, loc)
                a.fig.set_size_inches(4.36, 6.5)
                a._redraw_now()
                quiesce(a)
                a.canvas.draw()
                rend = a.fig.canvas.get_renderer()
                W, H = a.fig.bbox.width, a.fig.bbox.height
                tb = a._last_cbar.ax.get_tightbbox(rend)
                assert (tb.x0 >= 2 and tb.y0 >= 2 and tb.x1 <= W - 2
                        and tb.y1 <= H - 2), (mode, loc, tb.extents, W, H)
                assert _bar_gap(a, loc) >= wide_gap - 1e-9, (mode, loc)
    finally:
        a.fig.set_size_inches(*old)
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def _drawn_labels(axis):
    """Pixel boxes of the tick labels as the last draw placed them, the
    number of tick marks drawn, the label locations and the indices (in
    location order) of the labels shown. The labels are read off the
    ticks: get_ticklabels() would move them."""
    rend = axis.figure.canvas.get_renderer()
    lo, hi = sorted(axis.get_view_interval())
    eps = 1e-9 * max(1.0, abs(hi - lo))
    ticks = [t for t in list(axis.majorTicks)
             if lo - eps <= t.get_loc() <= hi + eps]
    marks = sum(int(t.tick1line.get_visible()) for t in ticks)
    ticks = sorted((t for t in ticks if t.label1.get_text().strip()),
                   key=lambda t: t.get_loc())
    out, kept = [], []
    for i, t in enumerate(ticks):
        if t.label1.get_visible():
            out.append((t.label1.get_window_extent(rend),
                        rend.points_to_pixels(t.label1.get_fontsize())))
            kept.append(i)
    return out, marks, [t.get_loc() for t in ticks], kept


def _shown_labels(axis):
    lo, hi = sorted(axis.get_view_interval())
    eps = 1e-9 * max(1.0, abs(hi - lo))
    return [t.label1.get_text() for t in list(axis.majorTicks)
            if lo - eps <= t.get_loc() <= hi + eps
            and t.label1.get_visible() and t.label1.get_text().strip()]


def _ticks_in(axis):
    lo, hi = sorted(axis.get_view_interval())
    eps = 1e-9 * max(1.0, abs(hi - lo))
    return sum(1 for v in axis.get_ticklocs() if lo - eps <= v <= hi + eps)


def _pairs(labels):
    """Kept labels that overlap, or sit on one line closer than a quarter
    of the font size (two numbers read as one)."""
    n = 0
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            (p, fp), (q, fq) = labels[i], labels[j]
            ox = min(p.x1, q.x1) - max(p.x0, q.x0)
            oy = min(p.y1, q.y1) - max(p.y0, q.y0)
            if oy > 1 and (ox > 1 or -ox < 0.25 * max(fp, fq)):
                n += 1
    return n


def _even_locs(locs):
    if len(locs) < 3:
        return False
    d = np.diff(np.asarray(locs, float))
    return bool(np.allclose(d, d[0], rtol=1e-6, atol=1e-9))


def test_thin_pick_strides_even_ticks_and_keeps_numbers_apart():
    pick = app.App._wf3d_thin_pick
    gy, gx = 0.7, 0.35
    size = [14.0] * 8
    # eight labels on one line, 26 px wide and 4 px apart edge to edge
    # (under 0.35 * 14 px): every other one is 34 px from the next kept
    row = [(30.0 * i, 0.0, 30.0 * i + 26.0, 14.0) for i in range(8)]
    assert pick(row, list(range(8)), size, gy, gx) == [0, 2, 4, 6]
    # the same boxes at irregular locations: greedy, the last one swapped in
    assert pick(row, [0, 1, 2, 4, 5, 7, 8, 11], size, gy, gx) == [
        0, 2, 4, 7]
    # two numbers on one line 1 px apart are not both kept
    two = [(0.0, 0.0, 20.0, 14.0), (21.0, 0.0, 41.0, 14.0),
           (80.0, 0.0, 100.0, 14.0)]
    assert pick(two, [0.0, 0.1, 5.0], size[:3], gy, gx) == [0, 2]
    # stacked lines need only the small vertical gap
    col = [(0.0, 15.0 * i, 20.0, 15.0 * i + 14.0) for i in range(4)]
    assert pick(col, [0, 1, 2, 3], size[:4], gy, gx) == [0, 1, 2, 3]
    # irregular locations keep the first and the last when they fit
    assert pick(col, [0, 1, 5, 6], size[:4], gy, gx) == [0, 1, 2, 3]
    # end on: everything on one spot keeps nothing
    pile = [(0.0, 0.0, 20.0, 14.0)] * 5
    assert pick(pile, [0, 1, 2, 3, 4], size[:5], gy, gx) == []
    assert pick(pile, [0, 1, 3, 7, 8], size[:5], gy, gx) == []
    assert pick(pile[:1], [0.0], size[:1], gy, gx) == [0]


def test_3d_tick_labels_never_sit_on_each_other(a):
    """Close series values and an axis seen end on draw no two tick labels
    over each other, or side by side close enough to read as one number,
    at any camera; evenly spaced ticks keep evenly spaced labels; every
    trace keeps its tick mark, an axis that is not end on keeps at least 2
    labels, and a label hidden at one camera comes back when the camera
    moves back."""
    held = _hold(a, ("wf_mode", "wf3d_even", "wf3d_elev", "wf3d_azim",
                     "wf3d_zoom", "legend_on", "colorbar_on"))
    old = a.fig.get_size_inches()
    names = ("x", "y", "z")
    try:
        a.legend_on.set(False)
        a.colorbar_on.set(False)
        a.fig.set_size_inches(4.36, 6.5)
        for pv, even in (([0.0, 0.5, 2.0, 5.0, 9.0, 20.0, 30.0], False),
                         ([float(p) for p in range(0, 38, 2)], True)):
            _load_series(a, pv)
            a.wf3d_even.set(even)
            a.wf_mode.set("3D ridge")
            for cam, endon in (((22.0, -60.0), None), ((8.0, -90.0), "y"),
                               ((8.0, 0.0), "x"), ((89.0, -90.0), "z")):
                a.wf3d_elev.set(cam[0])
                a.wf3d_azim.set(cam[1])
                a._redraw_now()
                quiesce(a)
                a.canvas.draw()
                for nm in names:
                    axis = getattr(a.ax, nm + "axis")
                    labels, marks, locs, kept = _drawn_labels(axis)
                    nt = _ticks_in(axis)
                    where = (pv, even, cam, nm, kept)
                    assert _pairs(labels) == 0, where
                    assert marks == nt, where
                    if nm == "y":
                        assert nt == len(pv), (even, nt)
                    if nm == endon:
                        assert len(labels) <= 2, where
                    else:
                        assert len(labels) >= min(2, nt), where
                    if _even_locs(locs) and len(kept) >= 3:
                        assert len(set(np.diff(kept))) == 1, where
            # the camera turned on the same axes, without a rebuild: the
            # labels the Front camera hides draw again once it turns back
            a.ax.view_init(elev=22.0, azim=-60.0)
            a.canvas.draw()
            shown = _shown_labels(a.ax.yaxis)
            assert len(shown) >= 2, (pv, even, shown)
            a.ax.view_init(elev=8.0, azim=-90.0)
            a.canvas.draw()
            front = _shown_labels(a.ax.yaxis)
            assert len(front) <= 2 and len(front) < len(pv), (pv, front)
            a.ax.view_init(elev=22.0, azim=-60.0)
            a.canvas.draw()
            assert _shown_labels(a.ax.yaxis) == shown, (pv, even)
            for nm in names:
                labels = _drawn_labels(getattr(a.ax, nm + "axis"))[0]
                assert _pairs(labels) == 0, (pv, even, nm)
    finally:
        a.fig.set_size_inches(*old)
        _put(a, held)
        a._redraw_now()
        quiesce(a)


# ------------------------------------------------------------ mark color ---
def test_mark_color_is_registered_and_lists_its_choices(a):
    assert "wf3d_mark_color" in a._preset_registry()
    assert a._defaults["wf3d_mark_color"] == "auto"
    assert a.wf3d_mark_color.get() == "auto"
    assert tuple(a._wf3d_mark_cb.cget("values")) == a.WF3D_MARK_COLORS


def test_mark_color_follows_the_mark_checkbox(a):
    held = a.wf3d_surf_ridges.get()
    try:
        a.wf3d_surf_ridges.set(False)
        assert str(a._wf3d_mark_cb.cget("state")) == "disabled"
        for b in a._wf3d_mark_arrows:
            assert b.instate(["disabled"])
        a.wf3d_surf_ridges.set(True)
        assert str(a._wf3d_mark_cb.cget("state")) == "readonly"
        for b in a._wf3d_mark_arrows:
            assert not b.instate(["disabled"])
    finally:
        a.wf3d_surf_ridges.set(held)
        quiesce(a)


def _marked_colours(a, monkeypatch):
    """Draw 3D shape once; return ({y: drawn rgb}, {y: trace rgb})."""
    from matplotlib.colors import to_rgb
    seen = {}
    orig = a._surface_marked_ridges

    def spy(shown, ridges, ypos, zlo, zhi, cmap_name, lw, basis=None):
        seen.update(shown=shown, ypos=list(ypos), cmap=cmap_name,
                    basis=basis)
        return orig(shown, ridges, ypos, zlo, zhi, cmap_name, lw, basis)

    monkeypatch.setattr(a, "_surface_marked_ridges", spy)
    try:
        a._redraw_now()
        quiesce(a)
    finally:
        monkeypatch.undo()
    assert seen, "3D shape did not mark the traces"
    want = {}
    for r, y in zip(seen["shown"], seen["ypos"]):
        s = a._trace_color(r, seen["cmap"], seen["shown"], seen["basis"])
        want[round(float(y), 9)] = tuple(float(c) for c in s[:3])
    got = {}
    for ln in a.ax.lines:
        if ln.get_zorder() != a.WF3D_RIDGE_Z:
            continue
        y = round(float(np.asarray(ln.get_data_3d()[1], float)[0]), 9)
        got.setdefault(y, []).append(to_rgb(ln.get_color()))
    assert set(got) == set(want)
    return got, want


def _close(c1, c2):
    return all(abs(p - q) <= 1e-6 for p, q in zip(c1, c2))


def test_mark_color_paints_each_choice(a, monkeypatch):
    from matplotlib.colors import to_rgb
    _load_series(a, (1.0, 2.0, 3.0, 4.0, 5.0))
    for r in a.results:
        a.trace_vars[r["label"]].set(True)
    held = _hold(a, ("wf_mode", "wf3d_surf_ridges", "wf3d_mark_color",
                     "wf3d_edge_color", "cmap"))
    try:
        a.cmap.set("viridis")
        a.wf_mode.set("3D shape")
        a.wf3d_surf_ridges.set(True)
        a.wf3d_edge_color.set("auto")
        D, L = a.WF3D_MARK_DARK, a.WF3D_MARK_LIGHT

        def lum(s):
            return 0.2126 * s[0] + 0.7152 * s[1] + 0.0722 * s[2]

        def dk(s):
            return tuple(c * D for c in s)

        def lt(s):
            return tuple(c + (1.0 - c) * L for c in s)

        def bw(s):
            return (0.0, 0.0, 0.0) if lum(s) > 0.5 else (1.0, 1.0, 1.0)

        rule = {"auto": bw,
                "shade": lambda s: dk(s) if lum(s) > 0.5 else lt(s),
                "darker": dk,
                "lighter": lt,
                "black": lambda s: to_rgb("black"),
                "white": lambda s: to_rgb("white"),
                "gray": lambda s: to_rgb("gray")}
        assert set(rule) == set(a.WF3D_MARK_COLORS)
        for opt in a.WF3D_MARK_COLORS:
            a.wf3d_mark_color.set(opt)
            got, want = _marked_colours(a, monkeypatch)
            for y, cols in got.items():
                for c in cols:
                    assert _close(c, rule[opt](want[y])), (opt, c, want[y])
            if opt == "shade":
                # traces on both sides of the luminance split, so both
                # branches of 'shade' were drawn and checked
                ls = [lum(s) for s in want.values()]
                assert min(ls) <= 0.5 < max(ls), ls
            if opt == "auto":
                auto_got = got

        # an unknown value draws exactly what 'auto' draws
        a.wf3d_mark_color.set("trace")
        got, _ = _marked_colours(a, monkeypatch)
        assert got == auto_got

        # 'auto' still yields to a fixed 3D line color
        a.wf3d_mark_color.set("auto")
        a.wf3d_edge_color.set("red")
        got, _ = _marked_colours(a, monkeypatch)
        for cols in got.values():
            for c in cols:
                assert _close(c, to_rgb("red"))
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


# ------------------------------------------------------------ mark width ---
def test_mark_width_is_registered_and_defaults_to_one(a):
    assert "wf3d_mark_lw" in a._preset_registry()
    assert a._defaults["wf3d_mark_lw"] == 1.0
    assert a.wf3d_mark_lw.get() == 1.0


def test_mark_width_row_follows_the_mark_checkbox(a):
    sc, ent = a._wf3d_mark_lw_row[:2]
    btns = a._wf3d_mark_lw_row[2:]
    assert btns, "the reset button is part of the row"
    held = (a.wf3d_surf_ridges.get(), a.wf3d_mark_lw.get())
    try:
        a.wf3d_surf_ridges.set(False)
        assert str(sc.cget("state")) == "disabled"
        assert ent.instate(["disabled"])
        for b in btns:
            assert b.instate(["disabled"])
        # a click on the disabled scale leaves the value alone
        a.wf3d_mark_lw.set(1.5)
        ev = type("E", (), {"x": 1})()
        sc._jump(ev)
        assert a.wf3d_mark_lw.get() == 1.5
        a.wf3d_surf_ridges.set(True)
        assert str(sc.cget("state")) == "normal"
        assert not ent.instate(["disabled"])
        for b in btns:
            assert not b.instate(["disabled"])
        assert ent.get() == "1.50"
    finally:
        a.wf3d_surf_ridges.set(held[0])
        a.wf3d_mark_lw.set(held[1])
        quiesce(a)


def _marked_widths(a, monkeypatch):
    """Draw 3D shape once; return ({y: [drawn widths]}, {y: trace})."""
    seen = {}
    orig = a._surface_marked_ridges

    def spy(shown, ridges, ypos, *rest):
        seen.update(shown=shown, ypos=list(ypos))
        return orig(shown, ridges, ypos, *rest)

    monkeypatch.setattr(a, "_surface_marked_ridges", spy)
    try:
        a._redraw_now()
        quiesce(a)
    finally:
        monkeypatch.undo()
    assert seen, "3D shape did not mark the traces"
    traces = {round(float(y), 9): r
              for r, y in zip(seen["shown"], seen["ypos"])}
    got = {}
    for ln in a.ax.lines:
        if ln.get_zorder() != a.WF3D_RIDGE_Z:
            continue
        y = round(float(np.asarray(ln.get_data_3d()[1], float)[0]), 9)
        got.setdefault(y, []).append(float(ln.get_linewidth()))
    assert set(got) == set(traces)
    return got, traces


def test_mark_width_sets_the_marked_lines_alone(a, monkeypatch):
    _load_series(a, (1.0, 2.0, 3.0))
    for r in a.results:
        a.trace_vars[r["label"]].set(True)
    held = _hold(a, ("wf_mode", "wf3d_surf_ridges", "wf3d_mark_lw",
                     "wf3d_lw"))
    try:
        a.wf_mode.set("3D shape")
        a.wf3d_surf_ridges.set(True)
        a.wf3d_mark_lw.set(2.5)
        got, traces = _marked_widths(a, monkeypatch)
        for y, ws in got.items():
            want = float(a._trace_line_kw(traces[y], 2.5)["lw"])
            for w in ws:
                assert abs(w - want) <= 1e-9, (w, want)
        a.wf3d_lw.set(3.0)
        again, _ = _marked_widths(a, monkeypatch)
        assert again == got
    finally:
        _put(a, held)
        a._redraw_now()
        quiesce(a)


def test_an_old_preset_gives_the_marks_its_3d_line_width(a):
    held = (a.wf3d_lw.get(), a.wf3d_mark_lw.get())
    try:
        a._apply_preset_data({"wf3d_lw": 2.0})
        assert a.wf3d_mark_lw.get() == 2.0
        a._apply_preset_data({"wf3d_lw": 2.0, "wf3d_mark_lw": 0.8})
        assert a.wf3d_mark_lw.get() == 0.8
    finally:
        a.wf3d_lw.set(held[0])
        a.wf3d_mark_lw.set(held[1])
        quiesce(a)
