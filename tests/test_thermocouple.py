"""Thermocouple voltage to temperature (thermocouple.py), without a window.

The converter dialog is in test_thermocouple_dialog.py."""

import pytest

import thermocouple as TC


# Typed from the GSECARS page: (type, upper boundary, k0, last nonzero
# coefficient index, its value, stated error).
PAGE_BLOCKS = (
    ("S", 1.874, 0.00000000E+00, 9, 2.79786260E+00, 0.02),
    ("S", 11.95, 1.29150718E+01, 9, 8.21127213E-09, 0.01),
    ("S", 17.536, -8.08780112E+01, 5, 2.08161889E-04, 0.0002),
    ("S", None, 5.33387513E+04, 4, 6.24720542E-01, 0.002),
    ("R", 1.923, 0.00000000E+00, 10, -3.31877690E+00, 0.02),
    ("R", 13.228, 1.33458451E+01, 9, 6.48197622E-08, 0.005),
    ("R", 19.739, -8.19959942E+01, 5, 1.49229009E-04, 0.0005),
    ("R", None, 3.40617784E+04, 4, 2.56074023E-01, 0.001),
    ("B", 2.431, 9.84233210E+01, 8, -2.47428600E+00, 0.03),
    ("B", None, 2.13150710E+02, 8, -2.48785850E-06, 0.02),
)


def test_every_block_matches_the_page():
    """Ten blocks; for each the boundary, k0, the last nonzero coefficient
    and the stated error are the page's, and the rest of k is zero."""
    got = [(t, i) for t in TC.TYPES for i in range(len(TC.BLOCKS[t]))]
    assert len(got) == 10
    counters = dict((t, 0) for t in TC.TYPES)
    for t, hi, k0, last, klast, err in PAGE_BLOCKS:
        i = counters[t]
        counters[t] += 1
        bhi, k, berr = TC.BLOCKS[t][i]
        assert len(k) == 11, (t, i)
        assert bhi == hi, (t, i)
        assert k[0] == k0, (t, i)
        assert k[last] == klast, (t, i)
        assert all(c == 0.0 for c in k[last + 1:]), (t, i)
        assert berr == err, (t, i)


def test_its90_table_points():
    """NIST table points, cold junction at 0 C, within 0.2 C."""
    for t, mv, want in (("S", 9.587, 1000.0), ("S", 15.582, 1500.0),
                        ("R", 10.506, 1000.0), ("R", 17.451, 1500.0),
                        ("B", 4.834, 1000.0), ("B", 10.099, 1500.0)):
        tc, _err, _rng = TC.emf_to_temperature(t, mv)
        assert abs(tc - want) < 0.2, (t, mv, tc)
        r = TC.convert(t, mv)
        assert abs(r["T_C"] - tc) < 1e-12, (t, mv)
        assert abs(r["T_K"] - (tc + 273.15)) < 1e-9, (t, mv)


def test_ranges_are_continuous_and_boundaries_use_the_lower_range():
    for t in TC.TYPES:
        blocks = TC.BLOCKS[t]
        for i in range(len(blocks) - 1):
            hi = blocks[i][0]
            below = TC.emf_to_temperature(t, hi - 1e-6)[0]
            above = TC.emf_to_temperature(t, hi + 1e-6)[0]
            assert abs(below - above) < 0.1, (t, hi, below, above)
            # exactly on the boundary: the range below, by its error
            tc, err, rng = TC.emf_to_temperature(t, hi)
            assert err == blocks[i][2], (t, hi)
            assert rng.endswith("%g mV" % hi), (t, hi, rng)
            assert abs(tc - TC._poly(blocks[i][1], hi)) < 1e-12, (t, hi)


# ---------------------------------------------------------- cold junction --
def _page_coeff(t, volt, state):
    """The page's get_coeff: strict conditions; on no match the previous
    coefficients stay (``state`` holds them)."""
    for i, (hi, k, err) in enumerate(TC.BLOCKS[t]):
        lo = TC.BLOCKS[t][i - 1][0] if i else None
        ok = (lo is None or volt > lo) and (hi is None or volt < hi)
        if ok:
            state["k"], state["err"] = k, err
    return state


def _page_calc(state, volt):
    k = state["k"]
    return sum(k[i] * volt ** i for i in range(11))


def _page_correction(t, tref):
    """The cold-junction search of the page's go_4_temp, line for line."""
    state = {}
    find_corr = 0
    volt = 0.0
    _page_coeff(t, volt, state)
    ww = 90000.0
    vcorr = 0.0
    while find_corr < 0.5:
        tc = _page_calc(state, volt)
        diff = (tc - tref) * (tc - tref)
        if diff > ww:
            vcorr = volt
            find_corr = 1
        volt = volt + 0.0001
        ww = diff
    return vcorr, state


def _page_temperature(t, mv, vcorr, state):
    """The rest of go_4_temp: get_coeff on the total, calc_temp."""
    volt = mv + vcorr
    _page_coeff(t, volt, state)
    return _page_calc(state, volt)


def test_cold_junction_agrees_with_the_page_loop():
    """Types S and R, cold junction 0 to 250 C, voltages across the
    range: the root find and the page's stepping agree within 0.05 C, and
    the page sits at most two steps above the root."""
    worst = 0.0
    for t in ("S", "R"):
        lo, hi = TC.FIT_RANGE_MV[t]
        for tref in (0.0, 20.0, 25.0, 50.0, 100.0, 150.0, 200.0, 250.0):
            cj = TC.cold_junction_emf(t, tref)
            vcorr, state = _page_correction(t, tref)
            assert -1e-9 <= vcorr - cj <= 0.0002 + 1e-9, (t, tref, vcorr, cj)
            for j in range(13):
                mv = 0.05 + j * (hi - 0.3) / 12.0
                page_t = _page_temperature(t, mv, vcorr, dict(state))
                ours = TC.convert(t, mv, tref)["T_C"]
                worst = max(worst, abs(ours - page_t))
                assert abs(ours - page_t) < 0.05, (t, tref, mv, ours, page_t)
    assert worst > 0.0


def test_cold_junction_emf_rules():
    # type B: 0 below the polynomial's value at V = 0 (98.4 C)
    f0 = TC._poly(TC.BLOCKS["B"][0][1], 0.0)
    assert 98.0 < f0 < 99.0
    for tref in (-20.0, 0.0, 25.0, 90.0, f0):
        assert TC.cold_junction_emf("B", tref) == 0.0, tref
    assert TC.cold_junction_emf("B", 150.0) > 0.0
    # S and R: 0 at 0 C, the root of the lowest polynomial above it
    for t in ("S", "R"):
        assert TC.cold_junction_emf(t, 0.0) == 0.0
        e = TC.cold_junction_emf(t, 25.0)
        assert abs(TC._poly(TC.BLOCKS[t][0][1], e) - 25.0) < 1e-6
        # a cold junction below 0 C has a negative EMF
        assert TC.cold_junction_emf(t, -20.0) < 0.0
    # S at 25 C is 0.143 mV (NIST table)
    assert abs(TC.cold_junction_emf("S", 25.0) - 0.143) < 0.001
    r = TC.convert("S", 9.587, 25.0)
    assert abs(r["emf_total_mV"] - (9.587 + r["emf_cold_junction_mV"])) \
        < 1e-12


def test_notes_fire_where_specified():
    assert TC.convert("S", 9.587, 25.0)["notes"] == []
    n = TC.convert("S", 9.587, 300.0)["notes"]
    assert any("250" in s for s in n), n
    n = TC.convert("S", 19.0)["notes"]
    assert any("outside" in s for s in n), n
    n = TC.convert("R", -0.3)["notes"]
    assert any("outside" in s for s in n), n
    n = TC.convert("B", 0.1)["notes"]
    assert any("outside" in s for s in n), n
    # type B's polynomial starts at 98.4 C, so a result under 90 C needs
    # a voltage below 0
    r = TC.convert("B", -0.05)
    assert r["T_C"] < 90.0
    assert any("above about 90" in s for s in r["notes"]), r["notes"]
    assert TC.convert("B", 4.834)["notes"] == []
    for t in TC.TYPES:
        for s in TC.convert(t, 30.0, 400.0)["notes"]:
            assert s.endswith("."), s


def test_bad_input_raises_valueerror():
    for bad in ("x", "", None, float("nan"), float("inf"), True, [1]):
        with pytest.raises(ValueError):
            TC.convert("S", bad)
        with pytest.raises(ValueError):
            TC.convert("S", 1.0, bad)
    for bad in ("K", "", None, 3, "Type Q"):
        with pytest.raises(ValueError):
            TC.convert(bad, 1.0)
    # what is accepted
    assert TC.convert("s", "9,587")["type"] == "S"
    assert TC.convert("Type R", 1)["type"] == "R"
    assert TC.convert(TC.TYPE_LABELS["B"], 4.834)["type"] == "B"
