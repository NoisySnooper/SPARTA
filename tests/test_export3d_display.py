"""export3d's display helpers: thinning a trace for the 3D screen and
cutting a trace or a sheet to typed axis limits. Pure numpy, no Tk."""
import numpy as np

import export3d


# ---------------------------------------------------------------------------
# minmax_decimate
# ---------------------------------------------------------------------------
def _spiky(n=5360):
    x = np.linspace(400.0, 1000.0, n)
    z = 0.4 + 0.2 * np.sin(x / 17.0)
    z[n * 2503 // 5360] += 50.0         # one sample wide
    z[n * 4001 // 5360] -= 30.0         # one sample deep
    return x, z


def test_decimation_keeps_a_one_sample_spike_and_dip():
    x, z = _spiky()
    for cap in (1000, 400, 200, 10):
        xd, zd = export3d.minmax_decimate(x, z, cap)
        assert zd.max() == z.max(), cap
        assert zd.min() == z.min(), cap
        assert 2503 in np.flatnonzero(np.isin(x, xd))


def test_decimation_keeps_real_samples_in_order_within_the_bound():
    x, z = _spiky()
    for cap in (1000, 999, 401, 3, 2):
        xd, zd = export3d.minmax_decimate(x, z, cap)
        assert len(xd) <= cap + 2, cap
        assert np.all(np.diff(xd) > 0), cap        # x stays monotonic
        idx = np.searchsorted(x, xd)
        assert np.array_equal(x[idx], xd) and np.array_equal(z[idx], zd)
        assert xd[0] == x[0] and xd[-1] == x[-1], cap
    # a falling axis (cm-1) stays falling
    xd, zd = export3d.minmax_decimate(x[::-1], z[::-1], 500)
    assert np.all(np.diff(xd) < 0)


def test_decimation_leaves_a_short_trace_untouched():
    x, z = _spiky(800)
    for cap in (800, 1000, 0, None):
        xd, zd = export3d.minmax_decimate(x, z, cap)
        assert xd is x and zd is z, cap


def test_decimation_never_picks_a_nan():
    x, z = _spiky(3000)
    z[10:2000:2] = np.nan               # every bin keeps finite samples
    xd, zd = export3d.minmax_decimate(x, z, 300)
    assert np.isfinite(zd).all()
    assert zd.max() == np.nanmax(z)


# ---------------------------------------------------------------------------
# crop_trace_x
# ---------------------------------------------------------------------------
def test_x_cut_ends_flush_on_the_limits_both_directions():
    x = np.linspace(400.0, 1000.0, 601)        # 1 nm steps
    z = x / 100.0
    for lo, hi in ((500.5, 800.25), (800.25, 500.5)):
        xc, zc = export3d.crop_trace_x(x, z, lo, hi)
        assert xc[0] == 500.5 and xc[-1] == 800.25
        assert np.allclose(zc, xc / 100.0)
        assert np.all(np.diff(xc) > 0)
    xc, zc = export3d.crop_trace_x(x[::-1], z[::-1], 500.5, 800.25)
    assert xc[0] == 800.25 and xc[-1] == 500.5
    assert np.all(np.diff(xc) < 0)
    assert np.allclose(zc, xc / 100.0)


def test_x_cut_on_a_sample_adds_nothing_and_a_gap_gives_two_points():
    x = np.arange(10.0)
    z = x * 2.0
    xc, _ = export3d.crop_trace_x(x, z, 2.0, 5.0)
    assert list(xc) == [2.0, 3.0, 4.0, 5.0]
    xc, zc = export3d.crop_trace_x(x, z, 3.2, 3.7)
    assert list(xc) == [3.2, 3.7] and np.allclose(zc, [6.4, 7.4])
    xc, _ = export3d.crop_trace_x(x, z, -5.0, 50.0)
    assert np.array_equal(xc, x)


def test_x_cut_outside_the_trace_is_empty():
    x = np.arange(10.0)
    for lo, hi in ((20.0, 30.0), (-9.0, -1.0)):
        xc, zc = export3d.crop_trace_x(x, x, lo, hi)
        assert xc.size == 0 and zc.size == 0


# ---------------------------------------------------------------------------
# crop_grid_y
# ---------------------------------------------------------------------------
def _grid():
    y = np.array([0.0, 2.0, 4.0, 6.0, 8.0])
    x = np.linspace(0.0, 1.0, 5)
    Z = y[:, None] * 10.0 + x[None, :]
    return export3d.SurfaceGrid(x, y, Z, {"method": "linear"})


def test_y_cut_puts_interpolated_rows_on_the_limits():
    g = _grid()
    c = export3d.crop_grid_y(g, 7.0, 1.0)
    assert list(c.y) == [1.0, 2.0, 4.0, 6.0, 7.0]
    assert np.allclose(c.Z, c.y[:, None] * 10.0 + c.x[None, :])
    assert np.array_equal(c.x, g.x)
    assert c.meta["method"] == "linear" and c.meta["y_crop"] == (1.0, 7.0)
    # rows inside are the grid's own rows, untouched
    assert np.array_equal(c.Z[1:4], g.Z[1:4])


def test_y_cut_with_nothing_left_is_none():
    g = _grid()
    assert export3d.crop_grid_y(g, 9.0, 12.0) is None
    assert export3d.crop_grid_y(g, 4.0, 4.0) is None      # one row only
    c = export3d.crop_grid_y(g, 2.5, 3.5)                 # between two rows
    assert list(c.y) == [2.5, 3.5]


# ---------------------------------------------------------------------------
# the camera, the sheet's paint order and its row colours
# ---------------------------------------------------------------------------
def _ax3d(proj_type="persp"):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(figsize=(6, 5))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111, projection="3d", proj_type=proj_type)
    ax.set_xlim(400.0, 1000.0)
    ax.set_ylim(0.0, 30.0)
    ax.set_zlim(0.0, 2.0)
    ax.set_box_aspect((1.7, 1.2, 0.6))
    return fig, ax


def test_the_eye_from_the_projection_is_where_rays_meet():
    """Every point on a ray through the eye projects to one screen point,
    at every camera, and an orthographic eye is a direction."""
    from mpl_toolkits.mplot3d import proj3d
    fig, ax = _ax3d()
    for el, az in ((22, -60), (22, 0), (8, 180), (55, 90), (-25, 35)):
        ax.view_init(elev=el, azim=az)
        M = ax.get_proj()
        h = export3d.eye_from_proj(M)
        assert h is not None and h[3] == 1.0
        E = h[:3]
        P = np.array([520.0, 7.0, 1.4])
        pts = [E + t * (P - E) for t in (0.3, 0.6, 1.0, 1.7)]
        xy = np.array([proj3d.proj_transform(p[0], p[1], p[2], M)[:2]
                       for p in pts])
        assert np.ptp(xy[:, 0]) < 1e-9 and np.ptp(xy[:, 1]) < 1e-9
        if az == 0:     # straight down the X axis, centred in Y
            assert E[0] > 1000.0 and abs(E[1] - 15.0) < 1e-6
            assert export3d.eye_side(h, 1, 0.0) == 1
            assert export3d.eye_side(h, 1, 30.0) == -1
    fig, ax = _ax3d("ortho")
    ax.view_init(elev=22, azim=0)
    h = export3d.eye_from_proj(ax.get_proj())
    assert h[3] == 0.0 and h[0] > 0.99
    assert export3d.eye_side(h, 0, 1000.0) == 1


def _sheet_scene(ax):
    x = np.linspace(400.0, 1000.0, 60)
    y = np.array([0.0, 5.0, 10.0, 20.0, 30.0])
    Z = 0.5 + 0.8 * np.exp(-((x[None, :] - 600.0 - 8 * y[:, None]) / 60.0)
                           ** 2)
    g = export3d.SurfaceGrid(x, y, Z, {"method": "linear"})
    surf = export3d.surface_artists(ax, g, "viridis", underside=True,
                                    z_clip=(0.0, 2.0))
    return surf, {w._sparta_side: w for w in surf._sparta_underside}


def test_walls_paint_by_facing_against_the_sheet_at_axis_aligned_views():
    """At azimuth 0 and 180 the eye sits inside the series range: both end
    walls are seen from inside and paint before the sheet, the wall facing
    the eye after it. A generic view keeps the same rule."""
    fig, ax = _ax3d()
    surf, walls = _sheet_scene(ax)
    for az, front in ((0, "+x"), (180, "-x"), (-60, ("+x", "-y"))):
        ax.view_init(elev=22, azim=az)
        fig.canvas.draw()
        key = surf.do_3d_projection()
        front = (front,) if isinstance(front, str) else front
        for name in ("-y", "+y", "-x", "+x"):
            k = walls[name].do_3d_projection()
            if name in front:
                assert k <= key, (az, name, k, key)
            else:
                assert k > key, (az, name, k, key)
        for name in ("-y", "+y", "-x", "+x"):
            if name in front:
                assert walls[name].get_zorder() > surf.get_zorder()
            else:
                assert walls[name].get_zorder() < surf.get_zorder()


def test_row_colours_replace_the_map_lookup():
    x = np.linspace(0.0, 1.0, 5)
    y = np.array([0.0, 1.0, 2.0])
    g = export3d.SurfaceGrid(x, y, np.zeros((3, 5)), {})
    rc = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    rgba = export3d.surface_colors(g, "viridis", alpha=0.5, row_colors=rc)
    assert rgba.shape == (3, 5, 4)
    assert np.allclose(rgba[:, 2, :3], rc) and np.allclose(rgba[..., 3], 0.5)
    # a wrong shape is ignored and the map is used
    plain = export3d.surface_colors(g, "viridis")
    assert np.allclose(export3d.surface_colors(g, "viridis",
                                               row_colors=rc[:2]), plain)
