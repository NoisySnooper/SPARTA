"""Fast draw path helpers without a window: decimation, plans, legend offset, blit."""

import io
import matplotlib
import numpy as np
import plotfast
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure


# ============================================================ decimation ===
def _columns(x, x0, x1, npx):
    return np.clip(np.floor((x - x0) / (x1 - x0) * npx), 0,
                   npx - 1).astype(int)


# =============================================================== planner ===
def _ok(old, new, cur, ctx):
    return None


# ======================================================== legend "best" ===
def _stock_best(leg, renderer):
    """matplotlib's own answer, with the box matplotlib would ask about."""
    box = leg._legend_box
    try:
        bb = box.get_bbox(renderer)
        w, h, xd, yd = bb.width, bb.height, -bb.x0, -bb.y0
    except AttributeError:                          # matplotlib < 3.7
        w, h, xd, yd = box.get_extent(renderer)
    x, y = leg._find_best_position(w, h, renderer)
    return (w, h, xd, yd), (x + xd, y + yd)


# ============================================================ blit layer ===
def _figure_with_legend():
    fig = Figure(figsize=(6.4, 5.0), dpi=100)
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    x = np.linspace(400.0, 1000.0, 300)
    lines = [ax.plot(x, np.sin(x / 90.0 + i) + 0.4 * i, lw=1.2,
                     label="t%d" % i)[0] for i in range(5)]
    ax.axvline(700, color="k", lw=0.8)
    ax.text(820, 1.0, "note", zorder=6)
    ax.grid(True)
    leg = ax.legend(loc="upper right")
    ax.set_xlabel("x")
    ax.set_title("title")
    return fig, canvas, ax, lines, leg


def _delta(a, b):
    return int(np.abs(a.astype(np.int16) - b.astype(np.int16)).max())


def test_decimation_keeps_the_envelope_of_every_pixel_column():
    """Min and max of each column survive: a peak one sample wide and the
    noise band of a spectrum look the same thinned as whole."""
    rng = np.random.RandomState(3)
    x = np.linspace(400.0, 1000.0, 40000)
    y = np.sin(x / 40.0) + 0.3 * rng.randn(x.size)
    y[12345] = 9.0                                  # a one-sample spike
    dx, dy = plotfast.decimate_minmax(x, y, 400.0, 1000.0, 500)
    assert dx.size <= 2 * 502
    assert 9.0 in dy
    col, dcol = _columns(x, 400, 1000, 500), _columns(dx, 400, 1000, 500)
    for c in range(500):
        assert y[col == c].min() == dy[dcol == c].min()
        assert y[col == c].max() == dy[dcol == c].max()
    assert np.all(np.diff(dx) >= 0)                 # original order kept


def test_decimation_of_a_flipped_axis_gives_the_same_points():
    rng = np.random.RandomState(4)
    x = np.linspace(0.0, 1.0, 9000)
    y = rng.randn(x.size)
    fx, fy = plotfast.decimate_minmax(x, y, 0.0, 1.0, 300)
    rx, ry = plotfast.decimate_minmax(x, y, 1.0, 0.0, 300)
    assert fx.size <= 2 * 302 and rx.size <= 2 * 302
    for a, b in ((fx, fy), (rx, ry)):
        col = _columns(a, 0, 1, 300)
        full = _columns(x, 0, 1, 300)
        for c in (0, 150, 299):
            assert y[full == c].max() == b[col == c].max()


def test_decimation_keeps_a_gap_as_a_gap():
    """A NaN breaks the line; the thinned line breaks in the same place."""
    x = np.linspace(0.0, 1.0, 6000)
    y = np.sin(x * 50)
    y[2000:2400] = np.nan
    dx, dy = plotfast.decimate_minmax(x, y, 0.0, 1.0, 200)
    bad = np.flatnonzero(~np.isfinite(dy))
    assert bad.size >= 1
    assert dx[bad[0] - 1] < x[2000] and dx[bad[-1] + 1] >= x[2400]


def test_decimation_keeps_the_point_the_view_is_entered_from():
    """Zoomed in, the stretch outside the view collapses, but its LAST
    point stays: the first visible segment starts from where it did."""
    x = np.linspace(0.0, 100.0, 20000)
    y = np.sin(x)
    x0, x1 = 40.0, 41.0
    dx, dy = plotfast.decimate_minmax(x, y, x0, x1, 400)
    left = x[x < x0][-1]
    right = x[x > x1][0]
    assert left in dx and right in dx
    assert dx.size < 1200


def test_four_points_per_column_keeps_first_and_last():
    x = np.linspace(0.0, 1.0, 8000)
    y = np.cos(x * 300)
    col = np.floor(x * 100).astype(int)
    idx = plotfast.decimate_indices(col, y, per_column=4)
    starts = np.flatnonzero(np.diff(col)) + 1
    for s in (starts[0], starts[40], starts[-1]):
        assert s in idx and s - 1 in idx
    assert idx.size <= 4 * 101


def test_a_short_curve_is_left_alone():
    x = np.linspace(0, 1, 300)
    y = x ** 2
    dx, dy = plotfast.decimate_minmax(x, y, 0, 1, 500)
    assert dx is not None and dx.size == 300 and np.array_equal(dy, y)
    fig = Figure()
    FigureCanvasAgg(fig)
    ln, = fig.add_subplot(111).plot(x, y)
    assert plotfast.line_decimated(ln) is None
    assert plotfast.heavy_lines(fig) == []


def test_a_line_with_markers_or_steps_is_never_thinned():
    """markevery counts points and a step joins neighbours: both would
    draw something else from thinned data."""
    fig = Figure()
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    x = np.linspace(0, 1, 5000)
    m, = ax.plot(x, np.sin(x * 90), marker="o", markevery=200)
    s, = ax.plot(x, np.sin(x * 90), drawstyle="steps-mid")
    plain, = ax.plot(x, np.sin(x * 90))
    fig.canvas.draw()
    assert plotfast.line_decimated(m) is None
    assert plotfast.line_decimated(s) is None
    assert plotfast.line_decimated(plain) is not None
    assert plotfast.heavy_lines(fig) == [s, plain]


def test_draft_lines_always_puts_the_full_data_back():
    fig = Figure(figsize=(6, 5), dpi=100)
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    x = np.linspace(400.0, 1000.0, 5000)
    y = np.sin(x / 9.0)
    ln, = ax.plot(x, y)
    canvas.draw()
    before = np.array(canvas.buffer_rgba())
    with plotfast.draft_lines([ln]) as n:
        assert n == 1
        assert len(ln.get_xdata()) < 5000           # thinned inside
        canvas.draw()
    assert np.array_equal(ln.get_xdata(), x)
    assert np.array_equal(ln.get_ydata(), y)
    canvas.draw()
    assert np.array_equal(before, np.array(canvas.buffer_rgba()))
    with pytest.raises(RuntimeError):
        with plotfast.draft_lines([ln]):
            raise RuntimeError("the draw failed")
    assert np.array_equal(ln.get_ydata(), y)        # even then


def test_plan_is_fast_only_when_every_changed_control_has_a_willing_rule():
    prev = {"lw": 1.0, "cmap": "viridis", "legend_alpha": 0.9}
    ctx = {"ok": True}
    rules = {"lw": _ok, "legend_alpha": _ok}
    p = plotfast.plan_redraw(prev, dict(prev, lw=2.0), rules, ctx)
    assert p.fast and p.keys == ("lw",)
    p = plotfast.plan_redraw(prev, dict(prev, lw=2.0, legend_alpha=0.5),
                             rules, ctx)
    assert p.fast and p.keys == ("legend_alpha", "lw")


def test_plan_any_doubt_is_a_full_rebuild():
    prev = {"lw": 1.0, "cmap": "viridis"}
    cur = dict(prev, lw=2.0)
    rules = {"lw": _ok}
    ctx = {"ok": True}

    def full(*args):
        p = plotfast.plan_redraw(*args)
        assert not p.fast and p.kind == plotfast.FULL and p.reason
        return p.reason

    assert "no snapshot" in full(None, cur, rules, ctx)
    assert "no snapshot" in full(prev, None, rules, ctx)
    full(prev, cur, rules, None)                    # no standing figure
    assert "busy" in full(prev, cur, rules, {"ok": False, "why": "busy"})
    assert "nothing" in full(prev, dict(prev), rules, ctx)
    assert "cmap" in full(prev, dict(cur, cmap="magma"), rules, ctx)
    assert "new_key" in full(prev, dict(cur, new_key=1), rules, ctx)
    assert "gone" in full(dict(prev, gone=1), cur, rules, ctx)
    assert "too wide" in full(prev, cur,
                              {"lw": lambda o, n, c, x: "too wide"}, ctx)

    def boom(old, new, cur, ctx):
        raise ValueError("half-typed")
    assert "rule failed" in full(prev, cur, {"lw": boom}, ctx)


def test_best_legend_offset_is_matplotlibs_answer_exactly():
    """Same arithmetic on the same numbers: equal to the last bit, over
    spectra-like curves, gaps, flipped and log axes, bars and scatters."""
    rng = np.random.RandomState(11)
    checked = 0
    for trial in range(40):
        fig = Figure(figsize=(rng.uniform(4, 9), rng.uniform(3, 7)), dpi=100)
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_subplot(111)
        n = int(rng.choice([50, 700, 5360]))
        xs = np.linspace(380.0, 1070.0, n)
        if trial % 7 == 3:
            xs = xs[::-1]
        for i in range(int(rng.randint(1, 20))):
            yy = (np.abs(np.sin(xs / rng.uniform(20, 300)
                                + rng.uniform(0, 6))) * rng.uniform(0.2, 3)
                  + 0.05 * rng.randn(n) + rng.uniform(0, 2))
            if trial % 5 == 1:
                yy[int(n * 0.4):int(n * 0.45)] = np.nan
            ax.plot(xs, yy, lw=1, label="trace %d" % i)
        if trial % 4 == 0:
            ax.bar([500, 800], [1, 2], width=40)
        if trial % 6 == 2:
            ax.scatter(xs[::max(1, n // 30)],
                       np.ones_like(xs[::max(1, n // 30)]))
        if trial % 9 == 4:
            ax.set_xlim(1070, 380)
        if trial % 8 == 5:
            ax.set_yscale("log")
        leg = ax.legend(loc="best", ncol=1 + trial % 3, fontsize=7)
        canvas.draw()
        r = canvas.get_renderer()
        (w, h, xd, yd), want = _stock_best(leg, r)
        got = plotfast.best_legend_offset(leg, w, h, xd, yd, r)
        assert got is None or tuple(got) == tuple(want), trial
        checked += got is not None
    assert checked >= 35           # it answers, it does not just decline


def test_best_legend_offset_declines_what_it_does_not_model():
    fig = Figure()
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    ax.plot([0, 1], [0, 1], label="a")
    leg = ax.legend(loc="upper left")
    canvas.draw()
    assert plotfast.best_legend_offset(leg, 50, 20, 0, 0,
                                       canvas.get_renderer()) is None


def test_a_thinned_frame_cannot_decide_where_the_legend_sits():
    """loc="best" counts curve points. pin_legends makes the legend settle
    from the FULL curves before a frame is drawn from thinned ones."""
    def build():
        fig = Figure(figsize=(6.4, 7.4), dpi=100)
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_subplot(111)
        rng = np.random.RandomState(5)
        x = np.linspace(380.0, 1070.0, 5360)
        lines = [ax.plot(x, np.abs(np.sin(x / (30 + 9 * i))) * (1 + i / 4.0)
                         + 0.2 * rng.randn(x.size), label="t%d" % i)[0]
                 for i in range(12)]
        return fig, canvas, ax.legend(loc="best", ncol=2, fontsize=8), lines

    fig, canvas, leg, _ = build()
    canvas.draw()
    want = leg.get_window_extent(canvas.get_renderer()).bounds

    fig, canvas, leg, lines = build()
    plotfast.pin_legends(fig, canvas.get_renderer())
    pinned = leg.get_window_extent(canvas.get_renderer()).bounds
    with plotfast.draft_lines(lines, px=4.0):
        canvas.draw()
    canvas.draw()
    assert pinned == want
    assert leg.get_window_extent(canvas.get_renderer()).bounds == want


def test_blit_frame_of_restyled_lines_matches_a_full_draw():
    """Background, the moving lines, the kept foreground: together they
    are the full picture (to a rounding step of the alpha blend)."""
    fig, canvas, ax, lines, leg = _figure_with_legend()
    canvas.draw()
    layer = plotfast.BlitLayer(canvas, fig, ax, lines)
    assert layer.capture() and layer.valid()
    for ln in lines:
        ln.set_linewidth(2.6)
    layer.frame()
    frame = np.array(canvas.buffer_rgba())
    canvas.draw()
    full = np.array(canvas.buffer_rgba())
    assert _delta(frame, full) <= 2
    # the capture left no artist hidden
    assert not any(a.get_animated() for a in ax.get_children())


def test_blit_frame_of_a_restyled_legend_matches_a_full_draw():
    fig, canvas, ax, lines, leg = _figure_with_legend()
    canvas.draw()
    layer = plotfast.BlitLayer(canvas, fig, ax, [leg])
    assert layer.capture()
    leg.get_frame().set_alpha(0.25)
    leg.get_frame().set_linewidth(2.0)
    layer.frame()
    frame = np.array(canvas.buffer_rgba())
    canvas.draw()
    assert _delta(frame, np.array(canvas.buffer_rgba())) <= 2


def test_blit_layer_refuses_an_artist_that_is_not_in_the_axes():
    fig, canvas, ax, lines, leg = _figure_with_legend()
    other = Figure().add_subplot(111).plot([0, 1], [0, 1])[0]
    assert plotfast.BlitLayer(canvas, fig, ax, [other]).capture() is False


def test_blit_layer_goes_stale_when_the_canvas_changes_size():
    fig, canvas, ax, lines, leg = _figure_with_legend()
    canvas.draw()
    layer = plotfast.BlitLayer(canvas, fig, ax, lines)
    assert layer.capture() and layer.valid()
    fig.set_size_inches(5.0, 4.0)
    canvas.draw()
    assert not layer.valid()


def test_the_matplotlib_names_the_fast_paths_lean_on_exist():
    """The legend search and the blit layer call a few private matplotlib
    names. They are the same in 3.7 (the Windows 7 build) and 3.10; this
    says so loudly if a later matplotlib renames one."""
    from matplotlib.legend import Legend
    for name in ("_auto_legend_data", "_get_anchored_bbox", "_findoffset",
                 "_find_best_position", "codes"):
        assert hasattr(Legend, name), name
    for name in ("copy_from_bbox", "restore_region", "get_renderer"):
        assert hasattr(FigureCanvasAgg, name), name
    assert tuple(int(p) for p in matplotlib.__version__.split(".")[:2]) \
        >= (3, 7)


def test_saved_figure_is_untouched_by_a_thinned_frame():
    """PNG bytes of a figure before and after it was drawn thin once."""
    fig, canvas, ax, lines, leg = _figure_with_legend()
    x = np.linspace(400.0, 1000.0, 6000)
    heavy, = ax.plot(x, np.sin(x / 3.0))

    def png():
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=120)
        return buf.getvalue()

    before = png()
    with plotfast.draft_lines([heavy]) as n:
        assert n == 1
        canvas.draw()
    assert png() == before


# ===================================================== 3D legend "best" ===
def _box_size(leg, renderer):
    """The (width, height, xdescent, ydescent) the packer asks about."""
    box = leg._legend_box
    try:
        bb = box.get_bbox(renderer)
        return bb.width, bb.height, -bb.x0, -bb.y0
    except AttributeError:                          # matplotlib < 3.7
        return box.get_extent(renderer)


def _scene_3d(azim, cells=12):
    """A 3D axes with a dense lid of points over half the top of the box and
    a flat sheet on the floor, viewed from azimuth `azim`. Zoomed so the
    lid reaches the top corners of the axes, where the key wants to go."""
    from mpl_toolkits.mplot3d import Axes3D        # noqa: F401 (projection)
    fig = Figure(figsize=(6.4, 5.0), dpi=100)
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_subplot(111, projection="3d")
    gx, gy = np.meshgrid(np.linspace(0.0, 1.0, 30),
                         np.linspace(-1.0, 1.0, 60))
    ax.plot(gx.ravel(), gy.ravel(), np.ones(gx.size), ls="none",
            marker=".", ms=2, label="lid")
    g = np.linspace(-1.0, 1.0, cells)
    X, Y = np.meshgrid(g, g)
    ax.plot_surface(X, Y, np.full_like(X, -1.0), alpha=0.3)
    ax.plot([-1.0, 1.0], [-1.0, -1.0], [-1.0, -1.0], label="edge")
    for setlim in (ax.set_xlim, ax.set_ylim, ax.set_zlim):
        setlim(-1.0, 1.0)
    ax.set_box_aspect((1, 1, 1), zoom=1.8)
    ax.view_init(elev=25, azim=azim)
    leg = ax.legend(loc="best")
    canvas.draw()
    return fig, canvas, ax, leg


def _projected_points(ax):
    """The display points of the lines and the sheet, gathered here without
    plotfast so the count below checks the scorer instead of repeating it."""
    pts = []
    for ln in ax.lines:
        pts.append(ln.get_transform().transform(ln.get_path().vertices))
    for col in ax.collections:
        for p in col.get_paths():
            pts.append(col.get_transform().transform(p.vertices))
    return np.concatenate(pts)


def _candidate_counts(leg, renderer, pts):
    from matplotlib.transforms import Bbox
    w, h, xd, yd = _box_size(leg, renderer)
    box = Bbox.from_bounds(0, 0, w, h)
    out = {}
    for idx in range(1, len(leg.codes)):
        l, b = leg._get_anchored_bbox(idx, box, leg.get_bbox_to_anchor(),
                                      renderer)
        inside = ((l < pts[:, 0]) & (pts[:, 0] < l + w)
                  & (b < pts[:, 1]) & (pts[:, 1] < b + h))
        out[idx] = (int(inside.sum()), (l + xd, b + yd))
    return out


def test_3d_best_legend_takes_the_emptiest_candidate_and_follows_the_view():
    """At every azimuth the chosen box holds the fewest projected vertices
    of matplotlib's nine candidates (the first empty one in code order when
    there is one), and when the camera brings the data under the first
    spot the key goes somewhere else."""
    picks, counts = [], []
    for azim in (-60.0, 30.0, 120.0, 210.0):
        fig, canvas, ax, leg = _scene_3d(azim)
        r = canvas.get_renderer()
        w, h, xd, yd = _box_size(leg, r)
        got = plotfast.best_legend_offset_3d(leg, w, h, xd, yd, r)
        assert got is not None, azim
        cand = _candidate_counts(leg, r, _projected_points(ax))
        # 'right' (5) and 'center right' (7) are the same box
        idx = sorted(k for k, (_n, xy) in cand.items()
                     if np.allclose(xy, got, rtol=0, atol=1e-9))
        assert idx, (azim, got)
        low = min(n for n, _xy in cand.values())
        assert cand[idx[0]][0] == low, (azim, idx[0], cand)
        if low == 0:
            assert idx[0] == min(k for k, (n, _) in cand.items() if n == 0)
        picks.append(idx[0])
        counts.append({k: n for k, (n, _xy) in cand.items()})
    assert len(set(picks)) >= 2, picks
    # the data moved under the first spot at some later view, and the key
    # left it there
    assert any(c[picks[0]] > c[p] and p != picks[0]
               for c, p in zip(counts[1:], picks[1:])), (picks, counts)


def test_3d_best_legend_declines_2d_axes_and_other_locations():
    fig = Figure()
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    ax.plot([0, 1], [0, 1], label="a")
    leg = ax.legend(loc="best")
    canvas.draw()
    r = canvas.get_renderer()
    assert plotfast.best_legend_offset_3d(leg, 50, 20, 0, 0, r) is None
    fig, canvas, ax, leg = _scene_3d(-60.0)
    leg.set_loc("upper left") if hasattr(leg, "set_loc") else setattr(
        leg, "_loc", 2)
    assert plotfast.best_legend_offset_3d(leg, 50, 20, 0, 0,
                                          canvas.get_renderer()) is None


def test_3d_best_legend_scorer_is_cheap_on_a_large_surface():
    """A 90 x 90 sheet is about 8,000 polygons and 40,000 vertices. The
    scorer runs on every orbit frame, so it must stay a small part of one;
    the bound is generous so a slow machine does not fail it."""
    import time
    fig, canvas, ax, leg = _scene_3d(-60.0, cells=91)
    r = canvas.get_renderer()
    w, h, xd, yd = _box_size(leg, r)
    plotfast.best_legend_offset_3d(leg, w, h, xd, yd, r)     # warm
    t0 = time.perf_counter()
    for _ in range(5):
        assert plotfast.best_legend_offset_3d(leg, w, h, xd, yd, r) \
            is not None
    per = (time.perf_counter() - t0) / 5.0
    assert per < 0.25, "%.1f ms per placement" % (per * 1000.0)
