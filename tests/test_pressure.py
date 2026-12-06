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


# ------------------------------------------------- the other gauges ---
# Each expected value is the GSECARS calculator's own expression, written
# out here so a slip in pressure.py cannot hide behind a shared formula.
def _page_smyag(scale, sm, sm0):
    if scale == "hess1992_y1":
        return ((10000000 / sm) - (10000000 / sm0)) * -0.12204
    if scale == "trots2013_y1":
        rat = (sm / sm0) ** -4.43
        return (-471.763 * rat) + 471.763
    rat = (sm / sm0) ** -15.38
    return -167.6349 * (rat - 1)


def _page_borate(scale, bor, bor0):
    c1, c2, c3 = {"rashchenko2015": (4.20, 0.02, 0.036),
                  "jing2013_nonhydro": (3.953, 0.0044, 0.012),
                  "datchi1997": (4.032, 0.00929, 0.0232)}[scale]
    dellam = bor - bor0
    return dellam * c1 * ((1 + (c2 * dellam)) / (1 + (c3 * dellam)))


def _page_edge(dia, dia0):
    diK, diKp = 547, 3.75
    return (diK * (dia - dia0) / dia0) * (1 + 0.5 * (diKp - 1)
                                          * (dia - dia0) / dia0)


def _page_raman(diaP, dia0):
    a, b = -0.00275, 2.61
    c = dia0 - diaP
    D = b * b - (4 * a * c)
    return (-b + D ** 0.5) / (2 * a)


NEW_CASES = [
    ("smyag", "trots2013_y1", [618.2, 620.0, 625.5, 640.0, 660.0], 617.77),
    ("smyag", "trots2013_y2", [618.0, 619.4, 626.0, 645.0], 617.9),
    ("smyag", "hess1992_y1", [617.9, 619.0, 624.0, 633.3], 617.77),
    ("smborate", "rashchenko2015", [685.9, 688.0, 695.2, 710.0, 730.0],
     685.51),
    ("smborate", "jing2013_nonhydro", [686.0, 690.0, 700.0, 712.5],
     685.41),
    ("smborate", "datchi1997", [685.7, 689.3, 701.0, 715.0], 685.51),
    ("diamond_edge", "akahama2006", [1340.0, 1400.0, 1500.0, 1700.0,
                                     1900.0], 1334.0),
    ("diamond_raman", "dubrovinskaia2010", [1335.0, 1360.0, 1420.0,
                                            1600.0, 1850.0], 1333.0),
]


def _page(gauge, scale, x, x0):
    if gauge == "smyag":
        return _page_smyag(scale, x, x0)
    if gauge == "smborate":
        return _page_borate(scale, x, x0)
    if gauge == "diamond_edge":
        return _page_edge(x, x0)
    return _page_raman(x, x0)


@pytest.mark.parametrize("gauge,scale,xs,x0", NEW_CASES)
def test_new_scales_match_the_page(gauge, scale, xs, x0):
    for x in xs:
        want = _page(gauge, scale, x, x0)
        p, _s, prov = P.pressure_from_gauge(gauge, x, 0.0, x0, scale)
        assert p == pytest.approx(want, rel=1e-9, abs=1e-12), x
        assert prov["gauge"] == gauge and prov["scale"] == scale
        assert prov["position"] == x and prov["position0"] == x0


def test_new_scales_literal_numbers():
    # rounded values, so a changed constant cannot hide behind the formula
    def pg(*a):
        return P.pressure_from_gauge(*a)[0]
    assert pg("smyag", 620.0, 0, 617.77) == pytest.approx(7.47, abs=0.01)
    assert pg("smborate", 695.2, 0, 685.51) == pytest.approx(36.02, abs=0.01)
    assert pg("diamond_edge", 1500.0, 0, 1334.0) == pytest.approx(
        79.71, abs=0.01)
    assert pg("diamond_raman", 1420.0, 0, 1333.0) == pytest.approx(
        34.59, abs=0.01)


@pytest.mark.parametrize("gauge,scale,xs,x0", NEW_CASES)
def test_gauge_position_round_trip(gauge, scale, xs, x0):
    for p in (-0.5, 0.0, 0.3, 5.0, 40.0, 120.0):
        x = P.gauge_position(gauge, p, x0, scale)
        assert P.pressure_from_gauge(gauge, x, 0.0, x0, scale)[0] == \
            pytest.approx(p, abs=1e-8)


@pytest.mark.parametrize("scale", P.scale_keys())
def test_gauge_position_ruby_delegates(scale):
    assert P.gauge_position("ruby", 30.0, L0, scale) == \
        P.ruby_wavelength(30.0, L0, scale)


@pytest.mark.parametrize("gauge,scale,xs,x0", NEW_CASES)
def test_new_scale_sigma_matches_central_difference(gauge, scale, xs, x0):
    sx, sx0 = (0.05, 0.02) if P.GAUGES[gauge]["unit"] == "nm" else (1.5, 0.7)
    for x in xs:
        _p, sig, prov = P.pressure_from_gauge(gauge, x, sx, x0, scale,
                                              sigma_position0=sx0)
        h = 1e-5 * x
        dx = (_page(gauge, scale, x + h, x0)
              - _page(gauge, scale, x - h, x0)) / (2 * h)
        dx0 = (_page(gauge, scale, x, x0 + h)
               - _page(gauge, scale, x, x0 - h)) / (2 * h)
        assert sig == pytest.approx(math.hypot(dx * sx, dx0 * sx0),
                                    rel=1e-5)
        assert prov["sigma_wavelength_GPa"] == sig
        assert prov["sigma_scale_GPa"] is None
        assert prov["scale_sigma_included"] is False


def test_dubrovinskaia_no_real_root():
    # nu - nu0 above b^2 / (-4a) = 619.28 cm-1 has no pressure
    p, _s, _prov = P.pressure_from_gauge("diamond_raman", 1333.0 + 619.0)
    assert p > 400
    with pytest.raises(ValueError) as ei:
        P.pressure_from_gauge("diamond_raman", 1333.0 + 620.0)
    assert "beyond the top of this scale" in str(ei.value)


def test_new_gauges_refuse_temperature():
    for g in ("smyag", "smborate", "diamond_edge", "diamond_raman"):
        x = P.gauge_position(g, 10.0)
        with pytest.raises(ValueError):
            P.pressure_from_gauge(g, x, temperature_K=300.0)
        with pytest.raises(ValueError):
            P.pressure_from_gauge(g, x, temp_method="gsecars")


def test_generic_provenance_every_gauge():
    keys = ("gauge", "gauge_label", "unit", "position", "sigma_position",
            "position0", "sigma_position0", "method", "scale",
            "scale_label", "scale_citation", "scale_doi", "pressure_GPa",
            "sigma_GPa", "sigma_wavelength_GPa", "sigma_scale_GPa",
            "scale_sigma_included", "p_max_GPa", "above_calibrated_range",
            "temperature_K", "temperature_shift_nm")
    for g in P.gauge_keys():
        x = P.gauge_position(g, 20.0)
        p, s, prov = P.pressure_from_gauge(g, x, 0.01)
        for k in keys:
            assert k in prov, (g, k)
        assert prov["pressure_GPa"] == p and prov["sigma_GPa"] == s
        assert prov["position0"] == P.GAUGES[g]["position0"]
        assert prov["scale"] == P.gauge_default_scale(g)
    # ruby keeps every pressure_from_r1 key
    _p, _s, prov = P.pressure_from_gauge("ruby", 705.0, 0.03, L0)
    _p2, _s2, prov_r1 = P.pressure_from_r1(705.0, 0.03, L0)
    for k, v in prov_r1.items():
        assert prov[k] == v, k
    assert prov["unit"] == "nm" and prov["gauge"] == "ruby"


def test_above_range_flag_new_scales():
    p, _s, prov = P.pressure_from_gauge(
        "diamond_edge", P.gauge_position("diamond_edge", 320.0))
    assert prov["above_calibrated_range"] and prov["p_max_GPa"] == 310.0
    _p, _s, prov = P.pressure_from_gauge(
        "diamond_raman", P.gauge_position("diamond_raman", 100.0))
    assert not prov["above_calibrated_range"] and prov["p_max_GPa"] == 270.0
    _p, _s, prov = P.pressure_from_gauge(
        "smyag", P.gauge_position("smyag", 100.0))
    assert prov["p_max_GPa"] is None and not prov["above_calibrated_range"]


def test_gauge_registry_sanity():
    assert P.gauge_keys() == ["ruby", "smyag", "smborate", "diamond_edge",
                              "diamond_raman"]
    assert set(P.gauge_keys()) == set(P.GAUGES)
    labels = [P.gauge_label(g) for g in P.gauge_keys()]
    assert len(set(labels)) == len(labels)
    assert P.gauge_scales("ruby") == P.scale_keys()
    assert P.gauge_default_scale("ruby") == "ruby2020"
    assert P.gauge_default_scale("smyag") == "trots2013_y1"
    assert P.gauge_default_scale("smborate") == "rashchenko2015"
    want0 = {"ruby": 694.25, "smyag": 617.77, "smborate": 685.51,
             "diamond_edge": 1334.0, "diamond_raman": 1333.0}
    seen = set()
    for g in P.gauge_keys():
        G = P.GAUGES[g]
        assert G["position0"] == want0[g]
        assert G["unit"] == ("cm-1" if g.startswith("diamond") else "nm")
        assert P.gauge_default_scale(g) in P.gauge_scales(g)
        slabels = [P.gauge_scale_label(g, k) for k in P.gauge_scales(g)]
        assert len(set(slabels)) == len(slabels)
        for k in P.gauge_scales(g):
            assert k not in seen
            seen.add(k)
            s = P.SCALES[k] if g == "ruby" else P.GAUGE_SCALES[k]
            assert s["doi"].startswith("10.") and s["citation"]
    assert set(P.GAUGE_SCALES) == seen - set(P.SCALES)
    with pytest.raises(ValueError):
        P.pressure_from_gauge("nope", 700.0)
    with pytest.raises(ValueError):
        P.pressure_from_gauge("smyag", 620.0, scale="ruby2020")
    assert P.GAUGE_SCALES["akahama2006"]["coeffs"] == (547.0, 3.75)
    assert P.GAUGE_SCALES["dubrovinskaia2010"]["coeffs"] == (-0.00275, 2.61)
    assert P.temp_method_keys() == ["ragan1992", "gsecars"]
    assert P.temp_method_label("ragan1992") == "Ragan et al. 1992"
    assert P.temp_method_label("gsecars") == "Rekhi et al. 1999 (GSECARS)"
    assert P.TEMP_METHODS["gsecars"]["doi"] == "10.1068/htrt161"


# ------------------------------------- GSECARS ruby temperature method ---
def _page_ruby(cond, lam, lam0, temp, reftemp):
    """rubycalc() of the GSECARS page, line for line."""
    k, l, m = 0.46299, 0.0060823, 0.0000010264
    B, A = {"dewaele": (9.61, 1920), "hydro": (7.665, 1904),
            "nonhydro": (5, 1904)}[cond]
    Acorr = A + (k * (temp - reftemp))
    lam0corr = lam0 + (l * (temp - reftemp)) + (m * ((temp - reftemp)
                                                     * (temp - reftemp)))
    if temp <= 80:
        lam0corr = lam0
        Acorr = A
        lam = lam + 0.92
    if (temp > 80) and (temp < 298):
        lam0corr = lam0
        Acorr = A
        deltaT = temp - 298
        corr3 = (deltaT ** 3) * -0.0000000337
        corr2 = (deltaT ** 2) * 0.0000046231
        corr1 = deltaT * 0.0068259498
        lam = lam + 0.00003547 - corr1 - corr2 - corr3
    rat = (lam / lam0corr) ** B
    return (Acorr / B) * rat - (Acorr / B)


_CONDS = {"dewaele2008": "dewaele", "mao1986_hydro": "hydro",
          "mao1978_nonhydro": "nonhydro"}


@pytest.mark.parametrize("scale", sorted(_CONDS))
@pytest.mark.parametrize("T,tref", [(60, 298), (80, 298), (150, 298),
                                    (297.9, 298), (298, 298), (350, 298),
                                    (500, 298), (400, 320)])
def test_gsecars_matches_the_page(scale, T, tref):
    for lam in (695.0, 702.4, 715.0, 731.8):
        want = _page_ruby(_CONDS[scale], lam, L0, T, tref)
        p, _s, prov = P.pressure_from_r1(lam, 0.0, L0, scale,
                                         temperature_K=T, t_ref_K=tref,
                                         temp_method="gsecars")
        assert p == pytest.approx(want, rel=1e-9, abs=1e-12), lam
        assert prov["temp_method"] == "gsecars"
        assert prov["temperature_doi"] == "10.1068/htrt161"
        assert "Rekhi" in prov["temperature_citation"]
        # the same through the general entry point
        p2 = P.pressure_from_gauge("ruby", lam, 0.0, L0, scale, T, tref,
                                   "gsecars")[0]
        assert p2 == p


def test_gsecars_branches_and_provenance():
    k = dict(scale="dewaele2008", temp_method="gsecars")
    _p, _s, lo = P.pressure_from_r1(700.0, 0.0, L0, temperature_K=60, **k)
    assert lo["gsecars_branch"] == "low"
    assert lo["lambda_corrected_nm"] == pytest.approx(700.92)
    assert lo["temperature_shift_nm"] == pytest.approx(-0.92)
    assert lo["A_GPa_used"] == 1920.0 and lo["lambda0_used_nm"] == L0
    _p, _s, po = P.pressure_from_r1(700.0, 0.0, L0, temperature_K=150,
                                    **k)
    d = 150 - 298
    add = 0.00003547 - 0.0068259498 * d - 0.0000046231 * d * d \
        + 0.0000000337 * d ** 3
    assert po["gsecars_branch"] == "poly"
    assert po["temperature_shift_nm"] == pytest.approx(-add, rel=1e-9)
    assert po["t_ref_ignored"] is False
    _p, _s, po2 = P.pressure_from_r1(700.0, 0.0, L0, temperature_K=150,
                                     t_ref_K=290, **k)
    assert po2["t_ref_ignored"] is True
    assert po2["pressure_GPa"] == po["pressure_GPa"]
    _p, _s, rk = P.pressure_from_r1(700.0, 0.0, L0, temperature_K=400,
                                    t_ref_K=320, **k)
    assert rk["gsecars_branch"] == "rekhi"
    assert rk["temperature_shift_nm"] is None
    assert rk["A_GPa_used"] == pytest.approx(1920 + 0.46299 * 80)
    assert rk["lambda0_used_nm"] == pytest.approx(
        L0 + 0.0060823 * 80 + 0.0000010264 * 6400)
    assert rk["lambda_corrected_nm"] == 700.0
    assert rk["t_ref_ignored"] is False
    assert rk["scale_sigma_included"] is False


def test_gsecars_ruby2020():
    # above 298 K the A and l0 correction needs a Mao-type scale
    with pytest.raises(ValueError) as ei:
        P.pressure_from_r1(705.0, 0.0, L0, "ruby2020", temperature_K=350,
                           temp_method="gsecars")
    assert "Dewaele or Mao" in str(ei.value)
    with pytest.raises(ValueError):
        P.pressure_from_gauge("ruby", 705.0, 0.0, L0, "ruby2020", 400, 320,
                              "gsecars")
    # below 298 K only the line moves, so Ruby2020 works
    p, _s, prov = P.pressure_from_r1(705.0, 0.0, L0, "ruby2020",
                                     temperature_K=60,
                                     temp_method="gsecars")
    assert p == pytest.approx(P.ruby_pressure(705.92, L0, "ruby2020"),
                              rel=1e-12)
    # at T = T_ref = 298 nothing is corrected
    p, _s, prov = P.pressure_from_r1(705.0, 0.0, L0, "ruby2020",
                                     temperature_K=298,
                                     temp_method="gsecars")
    assert p == pytest.approx(P.ruby_pressure(705.0, L0, "ruby2020"),
                              rel=1e-12)


@pytest.mark.parametrize("T,tref", [(60, 298), (150, 298), (450, 298),
                                    (400, 320)])
def test_gsecars_sigma_central_difference(T, tref):
    lam, sl, sl0 = 712.0, 0.05, 0.02
    _p, sig, prov = P.pressure_from_r1(lam, sl, L0, "mao1986_hydro", T,
                                       tref, sl0, temp_method="gsecars")
    h = 1e-6
    dl = (_page_ruby("hydro", lam + h, L0, T, tref)
          - _page_ruby("hydro", lam - h, L0, T, tref)) / (2 * h)
    dl0 = (_page_ruby("hydro", lam, L0 + h, T, tref)
           - _page_ruby("hydro", lam, L0 - h, T, tref)) / (2 * h)
    assert sig == pytest.approx(math.hypot(dl * sl, dl0 * sl0), rel=1e-5)
    assert prov["sigma_scale_GPa"] is None


def test_ragan_default_unchanged_by_temp_method():
    for args, kw in (((705.0, 0.03, L0), {}),
                     ((724.13, 0.05, L0, "dewaele2008"), {}),
                     ((712.0, 0.02, L0), {"temperature_K": 450.0}),
                     ((712.0, 0.02, L0, "mao1986_hydro"),
                      {"temperature_K": 120.0, "t_ref_K": 300.0})):
        a = P.pressure_from_r1(*args, **kw)
        b = P.pressure_from_r1(*args, temp_method="ragan1992", **kw)
        assert a[0] == b[0] and a[1] == b[1]
        assert a[2]["temp_method"] == "ragan1992"
        assert a[2]["temperature_shift_nm"] == b[2]["temperature_shift_nm"]
    # the hand-worked number from test_worked_values_from_the_equations
    assert P.pressure_from_r1(724.13, 0.0, L0)[0] == pytest.approx(
        99.985, abs=0.01)
    with pytest.raises(ValueError):
        P.pressure_from_r1(705.0, 0.0, L0, temperature_K=300,
                           temp_method="nope")


def test_pressure_line_other_gauges():
    s = app.App._pressure_note_line(1.234, 0.05, {
        "gauge": "smyag", "gauge_short": "Sm:YAG", "position_word": "line",
        "unit": "nm", "position": 618.2,
        "scale_label": "Trots et al. 2013, Y1 band", "temperature_K": None})
    assert s == ("Sm:YAG pressure: line 618.200 nm, Trots et al. 2013, Y1 "
                 "band, P = 1.23 +/- 0.05 GPa")
    _p, _s, prov = P.pressure_from_gauge("diamond_edge", 1400.0)
    s = app.App._pressure_note_line(12.0, 0.1, prov)
    assert s == ("Diamond anvil Raman edge pressure: edge 1400.0 cm-1, "
                 "Akahama and Kawamura 2006, P = 12.00 +/- 0.10 GPa")
    # ruby with the GSECARS method names it after the temperature
    p, sg, prov = P.pressure_from_r1(705.0, 0.03, L0, "dewaele2008", 350,
                                     temp_method="gsecars")
    s = app.App._pressure_note_line(5.0, 0.1, prov)
    assert s == ("Ruby pressure: R1 705.000 nm, Dewaele et al. 2008, T 350 "
                 "K, Rekhi et al. 1999 (GSECARS), P = 5.00 +/- 0.10 GPa")
    # and not without a temperature
    _p, _s, prov = P.pressure_from_r1(705.0, 0.03, L0,
                                      temp_method="gsecars")
    assert "GSECARS" not in app.App._pressure_note_line(5.0, 0.1, prov)
