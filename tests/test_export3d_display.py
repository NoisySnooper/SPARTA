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
