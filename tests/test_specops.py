"""Spectral operations (specops.py): reference transform, validity mask,
mask runs, repeat statistics, heat map grid.

Pure module: no App, no Tk.
"""
import os
import sys
import warnings

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import specops as so  # noqa: E402
import smoothing


# ---------------------------------------------------------------- helpers
def _record(n=500, seed=0, pressure=1.0):
    """Synthetic record built the same way engine.process_group builds one."""
    rng = np.random.default_rng(seed)
    wl = np.linspace(400.0, 900.0, n)
    dark = 1000.0 + rng.normal(0, 5.0, n)
    lamp = 1000.0 + 50000.0 * np.exp(-((wl - 650.0) / 90.0) ** 2)
    bg = lamp + rng.normal(0, 5.0, n)
    trans = 10 ** (-(0.3 + 0.5 * np.exp(-((wl - 600.0) / 20.0) ** 2)))
    samp = 1000.0 + (lamp - 1000.0) * trans + rng.normal(0, 5.0, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        a = -np.log10((samp - dark) / (bg - dark))
    a[~np.isfinite(a)] = np.nan
    return {"wl": wl, "wn": 1e7 / wl, "absorbance": a, "dark_c": dark,
            "bg_c": bg, "samp_c": samp, "pressure_val": pressure}


# ---------------------------------------------------------------- reference
def test_reference_difference_same_grid():
    wl = np.linspace(500, 600, 11)
    a = np.arange(11.0)
    out = so.reference_transform(wl, a, wl, np.ones(11), "difference")
    assert np.allclose(out, a - 1)


def test_reference_ratio_guarded_and_interp():
    wl = np.array([1.0, 2.0, 3.0, 4.0])
    wr = np.array([0.0, 2.0, 4.0])
    ar = np.array([2.0, 0.0, 4.0])          # crosses zero at wl = 2
    out = so.reference_transform(wl, np.ones(4), wr, ar, "ratio")
    assert out[0] == pytest.approx(1.0)      # ref interp 1.0
    assert np.isnan(out[1])                  # |ref| = 0 < eps
    assert out[2] == pytest.approx(0.5)      # ref interp 2.0


def test_reference_outside_range_and_descending():
    wl = np.array([350.0, 450.0, 550.0, 650.0])
    wr = np.array([600.0, 500.0, 400.0])     # descending reference
    ar = np.array([3.0, 2.0, 1.0])
    out = so.reference_transform(wl, np.zeros(4), wr, ar, "difference")
    assert np.isnan(out[0]) and np.isnan(out[3])
    assert out[1] == pytest.approx(-1.5)
    assert out[2] == pytest.approx(-2.5)
    # descending trace grid gives the reversed answer
    out2 = so.reference_transform(wl[::-1], np.zeros(4), wr, ar)
    assert np.array_equal(np.isnan(out2), np.isnan(out[::-1]))
    assert np.allclose(out2[1:3], out[::-1][1:3])


def test_reference_nan_gap_not_bridged():
    wr = np.array([0.0, 1.0, 2.0, 3.0])
    ar = np.array([1.0, np.nan, 1.0, 1.0])
    wl = np.array([0.5, 1.5, 2.5])
    out = so.reference_transform(wl, np.ones(3), wr, ar, "difference")
    assert np.isnan(out[0]) and np.isnan(out[1])
    assert out[2] == pytest.approx(0.0)


def test_reference_bad_kind():
    with pytest.raises(ValueError):
        so.reference_transform([1], [1], [1], [1], "sum")


# ---------------------------------------------------------------- validity
def test_dark_noise_recovers_sigma():
    rng = np.random.default_rng(1)
    d = 1000 + np.linspace(0, 200, 20000) + rng.normal(0, 4.0, 20000)
    d[::500] += 5000                         # hot pixels ignored
    assert so.dark_noise(d) == pytest.approx(4.0, rel=0.05)
    assert np.isnan(so.dark_noise([1.0, np.nan]))


def test_validity_clean_record_mostly_valid():
    r = _record()
    m, why = so.validity_mask(r)
    assert m.dtype == bool and why.dtype == np.uint8
    assert m.shape == r["absorbance"].shape
    # the lamp is strong in the middle: centre is valid
    assert m[200:300].all()
    assert np.array_equal(m, why == so.REASON_OK)


def test_validity_weak_reference():
    r = _record()
    ref = r["bg_c"] - r["dark_c"]
    m, why = so.validity_mask(r, ref_frac=0.01)
    weak = ref < 0.01 * ref.max()
    assert weak.any()
    assert (why[weak] == so.REASON_WEAK_REF).all()
    assert not m[weak].any()


def test_validity_noise_floor_and_saturation():
    r = _record()
    r["samp_c"] = r["samp_c"].copy()
    r["samp_c"][240:250] = r["dark_c"][240:250] + 1.0     # at the floor
    a = r["absorbance"].copy()
    a[260:265] = 4.5                                    # saturated
    r["absorbance"] = a
    m, why = so.validity_mask(r)
    assert (why[240:250] == so.REASON_NOISE_FLOOR).all()
    assert (why[260:265] == so.REASON_SATURATED).all()
    _, why2 = so.validity_mask(r, sat_ceiling=None)
    assert (why2[260:265] == so.REASON_OK).all()


def test_validity_nonfinite_and_missing_channels():
    r = _record()
    r["absorbance"] = r["absorbance"].copy()
    r["absorbance"][250] = np.nan
    m, why = so.validity_mask(r)
    assert why[250] == so.REASON_NONFINITE and not m[250]
    raw = {"absorbance": np.full(5, np.nan), "samp_c": np.ones(5),
           "bg_c": np.full(5, np.nan), "dark_c": np.full(5, np.nan)}
    m, why = so.validity_mask(raw)
    assert not m.any() and (why == so.REASON_NONFINITE).all()


def test_reason_names_cover_codes():
    assert so.REASON_NAMES[so.REASON_WEAK_REF] == "weak reference"
    assert len(so.REASON_NAMES) == 5


# ---------------------------------------------------------------- runs
def test_mask_runs_indices():
    m = np.array([0, 1, 1, 0, 1, 0, 0, 1], bool)
    assert so.mask_runs(m).tolist() == [[1, 3], [4, 5], [7, 8]]
    assert so.mask_runs(np.zeros(4, bool)).shape == (0, 2)
    assert so.mask_runs(np.ones(3, bool)).tolist() == [[0, 3]]
    assert so.mask_runs(np.zeros(0, bool)).shape == (0, 2)


def test_mask_runs_x_spans():
    x = np.array([10.0, 11.0, 12.0, 13.0, 14.0])
    m = np.array([1, 0, 1, 0, 1], bool)
    sp = so.mask_runs(m, x)
    assert np.allclose(sp, [[10.0, 10.5], [11.5, 12.5], [13.5, 14.0]])
    sp_d = so.mask_runs(m[::-1], x[::-1])    # descending x
    assert np.allclose(np.sort(sp_d, axis=0), np.sort(sp, axis=0))
    assert (sp_d[:, 0] <= sp_d[:, 1]).all()


# ---------------------------------------------------------------- repeats
def test_repeat_stats_basic_and_nan():
    x = np.array([[1.0, 2.0, np.nan],
                  [3.0, 2.0, 5.0],
                  [5.0, np.nan, np.nan]])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        mean, sd, cnt = so.repeat_stats(x)
    assert np.allclose(mean, [3.0, 2.0, 5.0])
    assert sd[0] == pytest.approx(2.0)
    assert sd[1] == pytest.approx(0.0)
    assert np.isnan(sd[2])
    assert cnt.tolist() == [3, 2, 1]


def test_repeat_stats_single_retake_and_all_nan():
    mean, sd, cnt = so.repeat_stats(np.array([1.0, np.nan, 3.0]))
    assert np.allclose(mean[[0, 2]], [1.0, 3.0]) and np.isnan(mean[1])
    assert np.isnan(sd).all()
    assert cnt.tolist() == [1, 0, 1]


def test_repeat_stats_matches_numpy_and_rejects_ragged():
    rng = np.random.default_rng(3)
    x = rng.normal(size=(4, 50))
    mean, sd, _ = so.repeat_stats(list(x))
    assert np.allclose(mean, x.mean(0))
    assert np.allclose(sd, x.std(0, ddof=1))
    with pytest.raises(ValueError):
        so.repeat_stats([np.ones(3), np.ones(4)])


# ---------------------------------------------------------------- heatmap
def test_heatmap_shapes_and_sorting():
    recs = [_record(pressure=p, seed=i) for i, p in enumerate([5.0, 1.0, 3.0])]
    xe, pe, Z, order = so.heatmap_grid(recs, nx=100, return_order=True)
    assert xe.shape == (101,) and Z.shape == (3, 100)
    assert pe.shape == (4,)
    assert np.all(np.diff(pe) > 0) and np.all(np.diff(xe) > 0)
    assert order.tolist() == [1, 2, 0]
    assert np.allclose(pe, [0.0, 2.0, 4.0, 6.0])


def test_heatmap_bin_average_keeps_narrow_band():
    wl = np.linspace(400, 800, 4001)
    y = np.zeros_like(wl)
    y[2000] = 100.0                          # one-point band
    rec = {"wl": wl, "absorbance": y, "pressure_val": 2.0}
    xe, pe, Z = so.heatmap_grid([rec], nx=40)
    assert Z.shape == (1, 40)
    assert np.nansum(Z) * (4001 / 40) == pytest.approx(100.0, rel=0.05)
    assert np.allclose(pe, [1.5, 2.5])       # single trace: +-0.5 GPa


def test_heatmap_duplicate_pressures_separate_rows():
    recs = [_record(pressure=p, seed=i) for i, p in enumerate([1.0, 2.0, 2.0])]
    xe, pe, Z = so.heatmap_grid(recs, nx=50)
    assert Z.shape == (3, 50)
    assert np.allclose(pe, [0.5, 1.5, 2.0, 2.5])


def test_heatmap_descending_wl_and_wn_unit():
    r = _record(n=300)
    rd = {k: (v[::-1] if isinstance(v, np.ndarray) else v)
          for k, v in r.items()}
    a = so.heatmap_grid([r], nx=60)[2]
    b = so.heatmap_grid([rd], nx=60)[2]
    assert np.allclose(a, b, equal_nan=True)
    xe, _, Zn = so.heatmap_grid([r], x_unit="wn", nx=300)
    assert np.all(np.diff(xe) > 0)
    assert xe[0] == pytest.approx(1e7 / 900) and xe[-1] == pytest.approx(1e7 / 400)
    # sparse end of the wn grid is filled by interpolation, not left empty
    assert np.isfinite(Zn).sum() > 0.95 * Zn.size


def test_heatmap_nan_gap_stays_nan_and_skips_bad_records():
    r = _record(n=400)
    r["absorbance"] = r["absorbance"].copy()
    r["absorbance"][100:200] = np.nan
    bad = dict(r, pressure_val=float("nan"))
    xe, pe, Z, order = so.heatmap_grid([bad, r], nx=400, return_order=True)
    assert order.tolist() == [1]
    centres = 0.5 * (xe[1:] + xe[:-1])
    gap = (centres > r["wl"][101]) & (centres < r["wl"][198])
    assert np.isnan(Z[0, gap]).all()
    e = so.heatmap_grid([], nx=10)
    assert e[2].shape == (0, 0)


def test_heatmap_callable_y_key_and_x_range():
    r = _record(n=200)
    xe, _, Z = so.heatmap_grid([r], y_key=lambda rec: rec["bg_c"] * 0 + 7.0,
                               x_range=(800, 500), nx=30)
    assert xe[0] == pytest.approx(500) and xe[-1] == pytest.approx(800)
    assert np.allclose(Z, 7.0)


def test_no_gui_imports():
    import re
    with open(so.__file__, encoding="utf-8") as fh:
        src = fh.read()
    assert not re.search(r"^\s*(import|from)\s+(tkinter|matplotlib)",
                         src, re.M)


# ------------------------------------------------------------------- clamp -
def _legacy_density(y, win, min_pts):
    """smoothing._density without the window clamp, as a reference."""
    finite = np.isfinite(y).astype(float)
    half = int(win // 2)
    kernel = np.ones(2 * half + 1)
    counts = np.convolve(finite, kernel, mode="same")
    y[counts < min_pts] = np.nan


def _noisy(n, seed=1):
    rng = np.random.default_rng(seed)
    x = np.linspace(400.0, 1000.0, n)
    y = 0.8 + 0.3 * np.sin(x / 37.0) + 0.02 * rng.standard_normal(n)
    y[n // 7] = 9.9                  # saturation hit
    y[n // 5:n // 5 + 3] = np.nan    # a NaN island
    y[n // 3] += 1.5                 # a spike for Hampel
    y[2 * n // 3] += 0.9             # a jump for step 5
    return x, y


def test_smoothing_clamp_leaves_normal_traces_byte_identical(monkeypatch):
    """The window clamp must be invisible on every trace long enough for
    the requested window: the output is compared BYTE FOR BYTE against the
    pre-fix _density, not merely 'close'.  Four (length, window) pairs cover
    the shape of the space: a real spectrum, the shortest trace the clamp
    still leaves alone, and both odd/even window parities."""
    for n, win in ((5360, 50), (2000, 49), (101, 50), (51, 1)):
        x, y = _noisy(n)
        params = dict(smoothing.DEFAULTS, density_win=win)
        monkeypatch.setattr(smoothing, "_density", _legacy_density)
        before = smoothing.smooth_curve(x, y, params)
        monkeypatch.undo()
        after = smoothing.smooth_curve(x, y, params)
        assert (np.ascontiguousarray(before, dtype="<f8").tobytes()
                == np.ascontiguousarray(after, dtype="<f8").tobytes()), (n, win)


def test_smoothing_degenerate_length_or_window_does_not_crash():
    """np.convolve(mode='same') returns max(len(y), len(kernel)), so a
    kernel longer than the trace produced a mask longer than y:
    'IndexError: boolean index did not match indexed array' for any trace
    of <= density_win points (and ValueError at length 0).  The clamp turns
    an absurd window into 'the whole trace', which is what was asked for."""
    for n in (0, 1, 2, 12, 50, 51):
        x, y = (np.linspace(400.0, 1000.0, n), np.linspace(0.1, 1.0, n))
        assert len(smoothing.smooth_curve(x, y)) == n, n
    x, y = _noisy(5360)
    for win in (6000, 100000, 0, -5):
        out = smoothing.smooth_curve(x, y, dict(smoothing.DEFAULTS,
                                                density_win=win))
        assert len(out) == 5360, win
