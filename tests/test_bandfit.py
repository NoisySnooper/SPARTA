"""Band fitting core (bandfit.py): recovery, overlap, failure, series, CSV.

Pure numpy / scipy: no Tk, no App.
"""
import csv
import math

import numpy as np
import pytest

import bandfit as bf

X = np.linspace(9000.0, 22000.0, 2600)


def _noisy(y, sd=0.01, seed=0):
    return y + np.random.default_rng(seed).normal(0.0, sd, y.size)


def _within(fit, true, key, k=4.0):
    v, e = fit[key], fit[key + "_err"]
    assert np.isfinite(e) and e > 0, (key, e)
    assert abs(v - true) <= k * e, (key, v, true, e)


def test_shapes_have_their_fwhm_and_area():
    x = np.linspace(-5000, 5000, 200001)
    for shape in bf.SHAPES:
        y = bf.band_values(shape, x, 0.0, 300.0, 2.0, 0.3)
        assert y.max() == pytest.approx(2.0)
        above = x[y >= 1.0]
        assert above[-1] - above[0] == pytest.approx(300.0, abs=0.2)
        if shape == "gaussian":   # Lorentz tails run past +-5000
            # trapezoid rule by hand: np.trapz is gone in numpy 2
            num = float(np.sum(0.5 * (y[1:] + y[:-1]) * np.diff(x)))
            assert bf.band_area(shape, 300.0, 2.0) == pytest.approx(num,
                                                                     rel=1e-6)
    assert bf.band_area("lorentzian", 300.0, 2.0) == pytest.approx(
        math.pi / 2 * 600.0)


def test_recovers_two_gaussians_within_uncertainty():
    true = [(12000.0, 2500.0, 0.8), (16500.0, 3000.0, 0.5)]
    y = sum(bf.gaussian(X, *b) for b in true) + 0.1 + 2e-5 * (X - 9000)
    res = bf.fit_bands(X, _noisy(y), 2, "gaussian", "linear", (9500, 21500))
    assert res["ok"] and res["converged"], res["message"]
    assert res["message"] == "Fit converged."
    assert res["weighting"] == "estimated"
    assert res["noise_sigma"] == pytest.approx(0.01, rel=0.1)
    assert res["r2"] > 0.99
    for b, (c, w, h) in zip(res["bands"], true):
        _within(b, c, "center")
        _within(b, w, "fwhm")
        _within(b, h, "height")
        _within(b, bf.band_area("gaussian", w, h), "area")


def test_redchi_is_dimensionless_and_catches_a_missing_band():
    true = [(12000.0, 2500.0, 0.8), (16500.0, 3000.0, 0.5)]
    y = sum(bf.gaussian(X, *b) for b in true) + 0.1 + 2e-5 * (X - 9000)
    for sd, seed in ((0.01, 0), (0.002, 1), (0.05, 2)):
        yn = _noisy(y, sd, seed)
        good = bf.fit_bands(X, yn, 2, "gaussian", "linear", (9500, 21500))
        assert 0.5 < good["redchi"] < 2.0, (sd, good["redchi"])
        assert good["converged"], good["message"]
        # the estimate and a supplied sigma agree, and so do the errors
        sup = bf.fit_bands(X, yn, 2, "gaussian", "linear", (9500, 21500),
                           sigma=sd)
        assert sup["weighting"] == "supplied"
        assert 0.5 < sup["redchi"] < 2.0
        for a_, b_ in zip(good["bands"], sup["bands"]):
            assert a_["center_err"] == pytest.approx(b_["center_err"],
                                                     rel=1e-3)
    short = bf.fit_bands(X, _noisy(y, 0.01), 1, "gaussian", "linear",
                         (9500, 21500))
    assert short["redchi"] > 10.0
    assert not short["converged"]
    assert "within the noise" in short["message"]
    # smoothed data: the check can be switched off
    off = bf.fit_bands(X, _noisy(y, 0.01), 1, "gaussian", "linear",
                       (9500, 21500), check_redchi=False)
    assert "within the noise" not in off["message"]


def test_estimate_noise():
    assert bf.estimate_noise(_noisy(np.zeros(5000), 0.02, 9)) == \
        pytest.approx(0.02, rel=0.05)
    assert np.isnan(bf.estimate_noise(np.ones(100)))
    assert np.isnan(bf.estimate_noise(np.arange(5.0)))


def test_recovers_lorentzian_and_pvoigt():
    y = bf.lorentzian(X, 14000.0, 1800.0, 0.6) + 0.05
    res = bf.fit_bands(X, _noisy(y, 0.005, 3), 1, "lorentzian", "constant",
                       (10000, 19000))
    assert res["converged"], res["message"]
    _within(res["bands"][0], 14000.0, "center")
    _within(res["bands"][0], 1800.0, "fwhm")
    y = bf.pseudo_voigt(X, 15000.0, 2200.0, 0.7, 0.4) + 0.02
    res = bf.fit_bands(X, _noisy(y, 0.003, 4), 1, "pvoigt", "linear",
                       (9200, 21800))
    assert res["converged"], res["message"]
    b = res["bands"][0]
    _within(b, 0.4, "eta")
    _within(b, 2200.0, "fwhm")
    _within(b, bf.band_area("pvoigt", 2200.0, 0.7, 0.4), "area")


def test_overlapping_bands_auto_and_supplied_centers():
    # 0.6 FWHM apart: one visible maximum and a shoulder
    true = [(14000.0, 2000.0, 0.9), (15200.0, 2000.0, 0.6)]
    y = sum(bf.gaussian(X, *b) for b in true) + 0.05
    yn = _noisy(y, 0.004, 7)
    for centers in (None, [13500.0, 15800.0]):
        res = bf.fit_bands(X, yn, 2, "gaussian", "constant",
                           (10000, 20000), centers=centers)
        assert res["converged"], res["message"]
        got = sorted(res["bands"], key=lambda b: b["center"])
        for b, (c, w, h) in zip(got, true):
            _within(b, c, "center")
            _within(b, w, "fwhm")
            _within(b, h, "height")


def test_evaluate_reproduces_fit():
    y = bf.gaussian(X, 13000.0, 2000.0, 0.5) + 0.2 - 1e-5 * (X - 9000)
    res = bf.fit_bands(X, _noisy(y, 0.002), 1, "gaussian", "linear",
                       (9500, 20000))
    total, comps, base = bf.evaluate(res, res["x"])
    assert np.allclose(total, res["yfit"])
    assert np.allclose(comps[0] + base, total)


@pytest.mark.parametrize("case", ["few", "nan", "flat", "edge"])
def test_failures_report_instead_of_raising(case):
    if case == "few":
        res = bf.fit_bands(X[:6], X[:6] * 0, 2, "gaussian", "linear")
        assert not res["ok"] and "Too few points" in res["message"]
    elif case == "nan":
        res = bf.fit_bands(X, np.full(X.size, np.nan), 1)
        assert not res["ok"]
    elif case == "flat":
        res = bf.fit_bands(X, _noisy(np.zeros(X.size), 0.01, 5), 1,
                           "gaussian", "linear", (10000, 20000))
        assert res["ok"] and not res["converged"]
        assert res["message"].startswith("Fit not trustworthy")
    else:
        # a band centered outside the window pins its center to the edge
        y = bf.gaussian(X, 8000.0, 3000.0, 1.0) + 0.01
        res = bf.fit_bands(X, _noisy(y, 0.002), 1, "gaussian", "none",
                           (12000, 20000))
        assert not res["converged"]
        assert "limit" in res["message"] or "support" in res["message"]
    assert isinstance(res["message"], str) and res["message"]


def test_bad_arguments_raise():
    with pytest.raises(ValueError):
        bf.fit_bands(X, X * 0, 1, shape="triangle")
    with pytest.raises(ValueError):
        bf.fit_bands(X, X * 0, 1, baseline="cubic")
    with pytest.raises(ValueError):
        bf.fit_bands(X, X * 0, 0)


def _records():
    """Five traces, out of pressure order, a band that blue-shifts."""
    out = []
    wl = np.linspace(450.0, 1100.0, 1500)
    wn = 1e7 / wl
    for p in (8.0, 0.0, 4.0, 16.0, 12.0):
        c = 11000.0 + 60.0 * p
        a = bf.gaussian(wn, c, 2400.0, 0.7) + 0.08
        a = _noisy(a, 0.004, int(p))
        out.append({"label": "S %.1f GPa" % p, "pressure_val": p,
                    "pressure_str": "%gp0" % p, "wl": wl, "wn": wn,
                    "absorbance": a})
    return out


def test_fit_series_pressure_order_and_seeding(tmp_path):
    recs = _records()
    rows, fits = bf.fit_series(recs, (9500, 20000), 1, "gaussian",
                               "constant")
    ps = [r["pressure"] for r in rows]
    assert ps == sorted(ps) and len(rows) == 5 and len(fits) == 5
    for r in rows:
        assert r["converged"], r["message"]
        want = 11000.0 + 60.0 * r["pressure"]
        assert abs(r["center_cm1"] - want) <= 4 * r["center_cm1_err"]
        assert r["center_nm"] == pytest.approx(1e7 / r["center_cm1"])
    path = str(tmp_path / "bands.csv")
    n = bf.write_bandfit_csv(rows, path)
    assert n == 5
    with open(path, newline="", encoding="utf-8") as fh:
        got = list(csv.reader(fh))
    assert tuple(got[0]) == bf.ROW_COLUMNS
    assert len(got) == 6
    i = bf.ROW_COLUMNS.index("center_cm1")
    assert float(got[1][i]) == pytest.approx(rows[0]["center_cm1"])
    assert got[1][bf.ROW_COLUMNS.index("converged")] == "yes"


def test_series_survives_a_bad_trace(tmp_path):
    recs = _records()
    recs.append({"label": "broken", "pressure_val": None, "wl": recs[0]["wl"],
                 "wn": recs[0]["wn"],
                 "absorbance": np.full(recs[0]["wl"].size, np.nan)})
    rows, fits = bf.fit_series(recs, (9500, 20000), 2, "gaussian", "linear")
    assert fits[-1][0]["label"] == "broken"
    assert not fits[-1][1]["ok"]
    assert len(rows) == 12
    path = str(tmp_path / "b.csv")
    bf.write_bandfit_csv(rows, path)
    with open(path, newline="", encoding="utf-8") as fh:
        last = list(csv.reader(fh))[-1]
    assert last[bf.ROW_COLUMNS.index("center_cm1")] == ""   # NaN is blank


def test_unit_conversion():
    assert bf.nm_to_cm1(500.0) == pytest.approx(20000.0)
    assert bf.cm1_to_nm(20000.0) == pytest.approx(500.0)
    assert np.isnan(bf.nm_to_cm1(0.0))
