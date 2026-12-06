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
