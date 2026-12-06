"""Ruby pressure scales (pressure.py), without a window.

The calculator dialog is in test_pressure_dialog.py."""
import math

import pytest


import pressure as P
import app


L0 = 694.25


# ------------------------------------------------------------ constants ---
def test_published_constants():
    s = P.SCALES
    assert (s["ruby2020"]["A"], s["ruby2020"]["B"]) == (1870.0, 5.63)
    assert (s["ruby2020"]["sigma_A"], s["ruby2020"]["sigma_B"]) == (10.0,
                                                                     0.03)
    assert (s["dewaele2008"]["A"], s["dewaele2008"]["B"]) == (1920.0, 9.61)
    assert (s["mao1986_hydro"]["A"], s["mao1986_hydro"]["B"]) == (1904.0,
                                                                   7.665)
    assert (s["mao1978_nonhydro"]["A"],
            s["mao1978_nonhydro"]["B"]) == (1904.0, 5.0)
    assert P.DEFAULT_SCALE == "ruby2020"
    for k in P.scale_keys():
        assert s[k]["doi"] and s[k]["citation"]
    assert P.TEMP_CORRECTION["coeffs_cm1"] == (14423.0, 4.49e-2, -4.81e-4,
                                               3.71e-7)


# ---------------------------------------------------------- the scales ---
def test_zero_at_lambda0_every_scale():
    for k in P.scale_keys():
        assert P.ruby_pressure(L0, L0, k) == pytest.approx(0.0, abs=1e-12)


def test_initial_slope_is_A_over_lambda0():
    # every form reduces to P = A dl / l0 for a small shift
    d = 1e-4
    for k in P.scale_keys():
        slope = P.ruby_pressure(L0 + d, L0, k) / d
        assert slope == pytest.approx(P.SCALES[k]["A"] / L0, rel=1e-3)


def test_worked_values_from_the_equations():
    # values worked by hand from each paper's equation at 724.13 nm
    y = (724.13 - L0) / L0
    assert P.ruby_pressure(724.13, L0) == pytest.approx(
        1870.0 * y * (1 + 5.63 * y), rel=1e-12)
    x = 724.13 / L0
    assert P.ruby_pressure(724.13, L0, "dewaele2008") == pytest.approx(
        1920.0 / 9.61 * (x ** 9.61 - 1), rel=1e-12)
    assert P.ruby_pressure(724.13, L0, "mao1986_hydro") == pytest.approx(
        1904.0 / 7.665 * (x ** 7.665 - 1), rel=1e-12)
    # literal numbers, so a changed constant cannot hide behind the formula
    assert P.ruby_pressure(724.13, L0) == pytest.approx(99.985, abs=0.01)
    assert P.ruby_pressure(724.13, L0, "dewaele2008") == pytest.approx(
        99.743, abs=0.01)
    assert P.ruby_pressure(724.13, L0, "mao1986_hydro") == pytest.approx(
        94.705, abs=0.01)
    assert P.ruby_pressure(724.13, L0, "mao1978_nonhydro") == pytest.approx(
        89.311, abs=0.01)


def test_known_ordering_near_100_GPa():
    # Mao 1986 reads low at 100 GPa against Dewaele 2008 / Ruby2020, which
    # agree to well under 1 GPa there
    p20 = P.ruby_pressure(724.13, L0, "ruby2020")
    pd = P.ruby_pressure(724.13, L0, "dewaele2008")
    pm = P.ruby_pressure(724.13, L0, "mao1986_hydro")
    assert abs(p20 - pd) < 1.0
    assert pm < pd - 3.0


@pytest.mark.parametrize("scale", P.scale_keys())
@pytest.mark.parametrize("p", [-1.0, 0.0, 0.5, 10.0, 50.0, 150.0, 300.0])
def test_inverse_round_trip(scale, p):
    lam = P.ruby_wavelength(p, L0, scale)
    assert P.ruby_pressure(lam, L0, scale) == pytest.approx(p, abs=1e-9)


def test_inverse_rejects_impossible_pressure():
    with pytest.raises(ValueError):
        P.ruby_wavelength(-1e5, L0, "ruby2020")
    with pytest.raises(ValueError):
        P.ruby_wavelength(-1e5, L0, "mao1986_hydro")


@pytest.mark.parametrize("bad", [0, -1, "x", None, float("nan"),
                                 float("inf")])
def test_bad_inputs_raise_valueerror(bad):
    with pytest.raises(ValueError):
        P.ruby_pressure(bad, L0)
    with pytest.raises(ValueError):
        P.ruby_pressure(700.0, bad)


def test_unknown_scale():
    with pytest.raises(ValueError):
        P.ruby_pressure(700.0, L0, "nope")
    assert P.ruby_pressure(700.0, L0, " Ruby2020 ") == P.ruby_pressure(700.0)


# --------------------------------------------------------- uncertainty ---
@pytest.mark.parametrize("scale", P.scale_keys())
def test_sigma_matches_numerical_derivative(scale):
    lam, sl, sl0 = 712.0, 0.05, 0.02
    r = P.ruby_pressure_sigma(lam, sl, L0, sl0, scale)
    h = 1e-6
    dl = (P.ruby_pressure(lam + h, L0, scale)
          - P.ruby_pressure(lam - h, L0, scale)) / (2 * h)
    dl0 = (P.ruby_pressure(lam, L0 + h, scale)
           - P.ruby_pressure(lam, L0 - h, scale)) / (2 * h)
    assert r["sigma_wavelength"] == pytest.approx(
        math.hypot(dl * sl, dl0 * sl0), rel=1e-5)


def test_scale_sigma_ruby2020_numerical():
    lam = 724.13
    s = dict(P.SCALES["ruby2020"])
    r = P.ruby_pressure_sigma(lam, 0.0, L0, scale="ruby2020")
    y = (lam - L0) / L0

    def f(A, B):
        return A * y * (1 + B * y)
    dA = (f(s["A"] + 1e-3, s["B"]) - f(s["A"] - 1e-3, s["B"])) / 2e-3
    dB = (f(s["A"], s["B"] + 1e-6) - f(s["A"], s["B"] - 1e-6)) / 2e-6
    want = math.hypot(dA * 10.0, dB * 0.03)
    assert r["sigma_scale"] == pytest.approx(want, rel=1e-6)
    assert r["sigma"] == pytest.approx(want, rel=1e-9)  # no wavelength part
    assert r["scale_sigma_known"]


def test_mao_dewaele_have_no_stated_scale_sigma():
    for k in ("dewaele2008", "mao1986_hydro", "mao1978_nonhydro"):
        r = P.ruby_pressure_sigma(710.0, 0.05, L0, scale=k)
        assert r["sigma_scale"] is None and not r["scale_sigma_known"]
        assert r["sigma"] == r["sigma_wavelength"]


def test_mao_B_derivative_numerical():
    s = P.SCALES["mao1986_hydro"]
    lam = 720.0
    out = P._p_and_grad(lam, L0, s)
    x = lam / L0

    def f(A, B):
        return A / B * (x ** B - 1)
    dB = (f(s["A"], s["B"] + 1e-6) - f(s["A"], s["B"] - 1e-6)) / 2e-6
    dA = (f(s["A"] + 1e-3, s["B"]) - f(s["A"] - 1e-3, s["B"])) / 2e-3
    assert out[3] == pytest.approx(dA, rel=1e-6)
    assert out[4] == pytest.approx(dB, rel=1e-5)


# --------------------------------------------------------- temperature ---
def test_temperature_shift():
    assert P.r1_temperature_shift_nm(298.0) == pytest.approx(0.0, abs=1e-12)
    # about +0.0069 nm/K near room temperature (Ragan et al. 1992 slope)
    assert P.r1_temperature_shift_nm(299.0) == pytest.approx(0.0069,
                                                             abs=2e-4)
    assert P.r1_temperature_shift_nm(80.0) < -0.8
    assert P.r1_temperature_shift_nm(500.0) > 1.3
    with pytest.raises(ValueError):
        P.r1_temperature_shift_nm(700.0)
    with pytest.raises(ValueError):
        P.r1_temperature_shift_nm(5.0)
    assert P.r1_temperature_shift_nm(700.0, allow_extrapolation=True) > 0


def test_temperature_correction_removes_thermal_shift():
    # a ruby at 0 GPa and 450 K reads 0 GPa once corrected
    lam = L0 + P.r1_temperature_shift_nm(450.0, lambda_nm=L0)
    p, s, prov = P.pressure_from_r1(lam, 0.0, L0, temperature_K=450.0)
    assert p == pytest.approx(0.0, abs=0.02)
    assert prov["temperature_shift_nm"] > 0
    assert prov["temperature_doi"] == "10.1063/1.351951"
    p_raw, _s, prov2 = P.pressure_from_r1(lam, 0.0, L0)
    assert p_raw > 2.0 and prov2["temperature_shift_nm"] is None


def test_conversions():
    assert P.nm_to_wavenumber(500.0) == pytest.approx(20000.0)
    assert P.wavenumber_to_nm(20000.0) == pytest.approx(500.0)
    assert P.wavenumber_to_nm(P.nm_to_wavenumber(694.25)) == \
        pytest.approx(694.25)
    with pytest.raises(ValueError):
        P.nm_to_wavenumber(0)


def test_provenance_is_complete():
    p, s, prov = P.pressure_from_r1(705.0, 0.03, L0)
    assert prov["pressure_GPa"] == p and prov["sigma_GPa"] == s
    for k in ("method", "scale", "scale_citation", "scale_doi", "A_GPa", "B",
              "lambda_nm", "sigma_lambda_nm", "lambda0_nm", "temperature_K"):
        assert k in prov
    assert prov["scale"] == "ruby2020"


def test_scale_keys_labels_and_mao78_citation():
    assert P.scale_keys() == ["ruby2020", "dewaele2008", "mao1986_hydro",
                              "mao1978_nonhydro"]
    assert P.scale_label("mao1986_hydro") == \
        "Mao et al. 1986, quasi-hydrostatic"
    m78 = P.SCALES["mao1978_nonhydro"]
    assert m78["label"] == "Mao et al. 1978, non-hydrostatic"
    assert "1978" in m78["citation"] and "1986" not in m78["citation"]
    assert m78["doi"] == "10.1063/1.325277"
    assert "mao1986_nonhydro" not in P.SCALES


def test_calibrated_range_flag_never_blocks():
    want = {"ruby2020": 150.0, "mao1986_hydro": 80.0,
            "mao1978_nonhydro": 100.0, "dewaele2008": None}
    for k, pmax in want.items():
        assert P.SCALES[k]["p_max_GPa"] == pmax
        lo = P.ruby_wavelength(20.0, L0, k)
        hi = P.ruby_wavelength(200.0, L0, k)
        p, _s, prov = P.pressure_from_r1(lo, 0.0, L0, k)
        assert prov["p_max_GPa"] == pmax
        assert prov["above_calibrated_range"] is False
        p, _s, prov = P.pressure_from_r1(hi, 0.0, L0, k)   # no raise
        assert p == pytest.approx(200.0)
        assert prov["above_calibrated_range"] is (pmax is not None)


def test_pure_module_has_no_gui_imports():
    import ast
    src = open(P.__file__, encoding="utf-8").read()
    names = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add((node.module or "").split(".")[0])
    assert names <= {"math"}, names


def test_pressure_line_without_temperature():
    s = app.App._pressure_note_line(5.0, 0.1, {"lambda_nm": 696.0,
                                               "scale_label": "X",
                                               "temperature_K": None})
    assert s == "Ruby pressure: R1 696.000 nm, X, P = 5.00 +/- 0.10 GPa"
