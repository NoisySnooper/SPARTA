"""The defringe core without a window: gates, notch lists, recipes, configs."""

import fringe_apply
import fringe_panel
import numpy as np
import pytest
from conftest import make_result
from helpers import _flat

NT_UM = 30.0                      # the synthetic fringe, in micron of n*t

NT_NM = NT_UM * 1000.0

GATE = dict(halfwidth_um=3.0, nt_min_nm=8000.0, nt_max_nm=300000.0)


# ---------------------------------------------------------------------------
# synthetic spectra
# ---------------------------------------------------------------------------
def _fringed(nt_um=NT_UM, amp=0.06, n=1400, lo=500.0, hi=900.0):
    """Counts with ONE clean interference fringe of optical path n*t.

    The vendored core's convention: a layer of optical path n*t modulates a
    channel as cos(4 pi n*t / lambda), with n*t in nm.
    """
    wl = np.linspace(lo, hi, n)
    base = 1000.0 * (1.0 + 0.30 * (wl - lo) / (hi - lo))   # lamp envelope
    y = base * (1.0 + amp * np.cos(4.0 * np.pi * nt_um * 1000.0 / wl))
    return wl, y


def _rec(label, pval, nt_um=NT_UM, stem=None):
    """An engine-style record whose two raw channels carry a fringe."""
    wl, samp = _fringed(nt_um)
    _wl, bg = _fringed(nt_um + 6.0)
    r = make_result(label, pval, wl=wl, samp=samp, bg=bg,
                    dark=np.ones(wl.size))
    if stem:
        r["stem"] = stem
    return r


# ===========================================================================
# 1. the three states of a notch list
# ===========================================================================
def test_none_lets_the_detector_choose():
    """The automatic path: detect, gate, notch the fundamental."""
    wl, y = _fringed()
    out = fringe_apply.clean_channel(wl, y, **GATE)
    assert out["applied"] is True
    assert out["nt_um"] == pytest.approx(NT_UM, rel=0.05)
    assert out["pvalue"] < 1e-4
    assert not np.allclose(out["clean"], y)
    # centers_nm reports what the CALLER named, and it named nothing
    assert out["centers_nm"] is None


def test_none_leaves_a_flat_channel_alone():
    """No confident fringe, no automatic notch."""
    wl, y = _flat()
    out = fringe_apply.clean_channel(wl, y, **GATE)
    assert out["applied"] is False
    assert np.array_equal(out["clean"], y)


def test_an_empty_list_notches_nothing_and_the_clean_is_the_raw():
    """(a) THE fix.  [] is a decision: every box unticked, nothing removed.

    With no low-pass either there is no mask at all, so the returned
    spectrum is the input, value for value.
    """
    wl, y = _fringed()
    out = fringe_apply.clean_channel(wl, y, notch_centers_nm=[],
                                     notch_halfwidths_um=[], **GATE)
    assert out["applied"] is False
    assert np.array_equal(out["clean"], y)
    assert out["centers_nm"] == []
    # the detector still ran, so the report can still say what it found
    assert out["nt_um"] == pytest.approx(NT_UM, rel=0.05)


def test_an_empty_list_still_takes_the_low_pass():
    """(b) The low-pass is independent of the notch list.

    A cutoff far above every fringe in the spectrum passes it whole, so the
    result tracks the raw counts; the same cutoff dropped under the fringe
    removes it.  Either way something was applied.
    """
    wl, y = _fringed()
    wide = fringe_apply.clean_channel(wl, y, notch_centers_nm=[], lowpass=True,
                                      lp_cutoff_um=2000.0, **GATE)
    assert wide["applied"] is True
    assert np.allclose(wide["clean"], y, rtol=0, atol=1e-6 * np.ptp(y))

    tight = fringe_apply.clean_channel(wl, y, notch_centers_nm=[],
                                       lowpass=True, lp_cutoff_um=8.0, **GATE)
    assert tight["applied"] is True
    assert np.ptp(tight["clean"]) < np.ptp(y)


def test_applied_never_comes_without_a_thickness():
    """The pair a caller reports from.  `applied` True always travels with a
    number, so a report can print n*t beside it without guarding -- which is
    the crash a report must never hit."""
    wl, fringed = _fringed()
    _wl, flat = _flat()
    for y in (fringed, flat):
        for kw in ({}, dict(notch_centers_nm=[]),
                   dict(lowpass=True, lp_cutoff_um=8.0),
                   dict(notch_centers_nm=[NT_NM], notch_halfwidths_um=[3.0])):
            out = fringe_apply.clean_channel(wl, y, **dict(GATE, **kw))
            assert (out["nt_um"] is not None) or (out["applied"] is False)


def test_a_named_list_waits_for_the_p_gate():
    """A p gate no spectrum can clear stops the named centre too.

    The gate is the detection, and the detection is what the whole mask
    stage hangs on -- so it governs the picks as well as the automatic path.
    """
    gate = dict(GATE, pvalue_max=1e-300)
    wl, y = _fringed()
    auto = fringe_apply.clean_channel(wl, y, **gate)
    assert auto["applied"] is False
    assert np.array_equal(auto["clean"], y)

    picked = fringe_apply.clean_channel(wl, y, notch_centers_nm=[NT_NM],
                                        notch_halfwidths_um=[3.0], **gate)
    assert picked["applied"] is False
    assert picked["nt_um"] is None
    assert np.array_equal(picked["clean"], y)
    # it still reports what the CALLER named, so a panel can say what it asked
    assert picked["centers_nm"] == [NT_NM]


def test_a_named_list_waits_for_a_detection():
    """A search band that holds no peak: nothing is cut."""
    wl, y = _fringed()
    out = fringe_apply.clean_channel(wl, y, notch_centers_nm=[NT_NM],
                                     notch_halfwidths_um=[3.0],
                                     halfwidth_um=3.0,
                                     nt_min_nm=180000.0, nt_max_nm=300000.0)
    assert out["applied"] is False
    assert np.array_equal(out["clean"], y)


def test_the_core_honours_an_empty_list_directly():
    """The same grammar one level down, where the mask is built.

    The fringe IS there and the detector finds it; the empty list says to
    leave it alone, so the mask is all-pass and the notched spectrum is the
    raw one.  An empty list must never fall back to notching the
    fundamental.
    """
    import fringe_detect
    wl, y = _fringed()
    fit, _I, nt, _d = fringe_detect.compute_channel_fit(
        wl, y, run_fits=False, notch_centers_nm=[])
    fi = fit["fft_info"]
    assert nt is not None                       # the fringe IS there
    assert np.allclose(fi["I_notch_1x"], y, rtol=0, atol=1e-6 * np.ptp(y))

    auto, _I2, _nt2, _d2 = fringe_detect.compute_channel_fit(
        wl, y, run_fits=False)                  # None: the detector decides
    assert not np.allclose(auto["fft_info"]["I_notch_1x"], y,
                           rtol=0, atol=1e-6 * np.ptp(y))


def test_nan_points_come_back_as_nan():
    wl, y = _fringed()
    y = y.copy()
    y[10:14] = np.nan
    out = fringe_apply.clean_channel(wl, y, **GATE)
    assert out["applied"] is True
    assert np.all(np.isnan(out["clean"][10:14]))
    assert np.all(np.isfinite(out["clean"][20:-20]))


# ===========================================================================
# 2. add_fundamental: the picks without the centre they were picked beside
# ===========================================================================
def test_add_fundamental_brings_the_detected_centre_in():
    wl, y = _fringed()
    out = fringe_apply.clean_channel(wl, y, notch_centers_nm=[NT_NM * 2.0],
                                     add_fundamental=True, **GATE)
    assert out["applied"] is True
    assert len(out["centers_nm"]) == 2
    assert out["centers_nm"][0] == pytest.approx(NT_NM, rel=0.05)
    assert out["centers_nm"][1] == NT_NM * 2.0


def test_add_fundamental_never_doubles_a_centre():
    """Two Gaussians at one centre cut twice as deep, so a pick already on
    the fundamental stands alone."""
    wl, y = _fringed()
    out = fringe_apply.clean_channel(wl, y, notch_centers_nm=[NT_NM],
                                     add_fundamental=True, **GATE)
    assert out["centers_nm"] == [NT_NM]


def test_widths_stay_parallel_to_their_centres():
    wl, y = _fringed()
    wide = fringe_apply.clean_channel(wl, y, notch_centers_nm=[NT_NM * 2.0],
                                      notch_halfwidths_um=[9.0],
                                      add_fundamental=True, **GATE)
    narrow = fringe_apply.clean_channel(wl, y, notch_centers_nm=[NT_NM * 2.0],
                                        notch_halfwidths_um=[0.5],
                                        add_fundamental=True, **GATE)
    assert not np.allclose(wide["clean"], narrow["clean"])


# ===========================================================================
# 3. the detector the thickness plot reads
# ===========================================================================
def test_detect_nt_is_notch_set_independent():
    """n*t is a MEASUREMENT of the dominant fringe, so it takes no centres."""
    wl, y = _fringed()
    nt, pv = fringe_apply.detect_nt(wl, y, **GATE)
    assert nt == pytest.approx(NT_UM, rel=0.05)
    assert pv < 1e-4
    assert fringe_apply.detect_nt(*_flat(), **GATE)[0] is None


# ===========================================================================
# 4. the notch columns of a trace's CSV  (no standalone notch file)
# ===========================================================================
def test_the_columns_take_per_channel_kwargs(monkeypatch):
    """The two channels carry different fringes and are cleaned apart.

    Background is cleaned first, then Sample, which is the order the ratio is
    formed in.
    """
    seen = []
    real = fringe_apply.clean_channel

    def spy(wl, counts, *a, **kw):
        seen.append(dict(kw))
        return real(wl, counts, *a, **kw)

    monkeypatch.setattr(fringe_apply, "clean_channel", spy)
    r = _rec("20 GPa", 20.0)
    cols = fringe_apply.notch_columns(
        r, halfwidth_um=3.0,
        bg_kw={"notch_centers_nm": [NT_NM]},
        s_kw={"notch_centers_nm": [NT_NM * 2.0]})
    assert cols["applied_bg"] is True and cols["applied_s"] is True
    assert [kw["notch_centers_nm"] for kw in seen] == [[NT_NM],
                                                       [NT_NM * 2.0]]
    assert all(kw["halfwidth_um"] == 3.0 for kw in seen)


def test_the_columns_match_the_pipeline_and_reach_the_csv(tmp_path):
    """Sample_notch IS what clean_channel returns, and it lands in the file.

    The three columns live in the trace's own absorbance CSV, so the
    round trip through engine's writer is part of the contract.
    """
    import csv
    import engine
    r = _rec("20 GPa", 20.0, stem="s_20p0")
    kw = dict(GATE)
    cols = fringe_apply.notch_columns(r, **kw)
    want = fringe_apply.clean_channel(r["wl"], r["samp_c"], **kw)["clean"]
    assert np.allclose(cols["Sample_notch"], want)
    assert cols["nt_s_um"] == pytest.approx(NT_UM, rel=0.05)
    assert cols["p_s"] < 1e-4

    path = engine.write_absorbance_csv(
        r, str(tmp_path),
        extra=[(h, cols[h]) for h in ("Absorbance_notch", "Background_notch",
                                      "Sample_notch")])
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    assert head == ["Wavelength_nm", "Wavenumber_cm-1", "Absorbance", "Dark",
                    "Background", "Sample", "Absorbance_notch",
                    "Background_notch", "Sample_notch"]
    col = np.array([float(row[head.index("Sample_notch")]) for row in rows[1:]])
    assert np.allclose(col, want)


def test_an_uncleaned_channel_leaves_a_blank_column(tmp_path):
    """Nothing notched, nothing low-passed: two blank channel columns.

    Absorbance_notch is filled all the same -- with nothing removed it is the
    straight absorbance -- so the merged CSV never carries a hole there.
    """
    import csv
    import engine
    r = _rec("20 GPa", 20.0, stem="s_20p0")
    cols = fringe_apply.notch_columns(r, notch_centers_nm=[], **GATE)
    assert cols["applied_bg"] is False and cols["applied_s"] is False
    assert np.isnan(cols["Background_notch"]).all()
    assert np.isnan(cols["Sample_notch"]).all()
    straight = np.log10((r["bg_c"] - r["dark_c"])
                        / (r["samp_c"] - r["dark_c"]))
    assert np.allclose(cols["Absorbance_notch"], straight, equal_nan=True)

    path = engine.write_absorbance_csv(
        r, str(tmp_path),
        extra=[(h, cols[h]) for h in ("Absorbance_notch", "Background_notch",
                                      "Sample_notch")])
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    i_bg, i_s = head.index("Background_notch"), head.index("Sample_notch")
    assert all(row[i_bg] == "" and row[i_s] == "" for row in rows[1:])
    assert all(row[head.index("Absorbance_notch")] != "" for row in rows[1:])


# ===========================================================================
# 5. the retirement of the old module
# ===========================================================================
def test_the_old_module_is_gone():
    with pytest.raises(ImportError):
        __import__("defringe")


def test_no_fractional_width_convention_survives():
    """Half-widths are absolute n*t um everywhere. 'width_fracs' survives
    only as the upstream sweep's own result key, which is a list of swept
    values rather than a convention."""
    import inspect

    import fringe_notch
    src = inspect.getsource(fringe_notch)
    assert "width_frac=" not in src            # the retired keyword
    assert "LEGACY_CONFIG" not in src


def test_write_to_defringe_is_retired():
    assert not hasattr(fringe_panel.FringeWorkbench, "_write_to_defringe")
    assert "fr_apply_centers" not in fringe_panel.SETTINGS_DEFAULTS
    assert "fr_apply_centers" not in fringe_panel.C_SETTINGS_DEFAULTS


def test_defringe_state_is_gates_only():
    """It carries the series-wide numbers, and no centres at all."""
    st = fringe_panel.defringe_state({"fr_apply_centers": {"bg_c": {}}}, None)
    assert sorted(st) == ["halfwidth_um", "nt_max_um", "nt_min_um",
                          "pvalue_max"]


# ===========================================================================
# 6. the global recipe, with no UI at all
# ===========================================================================
def test_the_settings_only_recipe_is_a_whole_recipe():
    """A Run before the Fringe tab is ever opened still has an answer."""
    rp = fringe_panel.global_recipe({}, None, rec={"pressure_val": 20.0},
                                    folder=None)
    assert rp["source"] == "global"
    assert sorted(rp["gates"]) == ["halfwidth_um", "nt_max_nm", "nt_min_nm",
                                   "pvalue_max"]
    for key in ("bg_c", "samp_c"):
        # automatic: each spectrum is cleaned at its OWN detected fundamental
        assert rp["channels"][key]["notch_centers_nm"] is None
    assert rp["cfg"] is not None


def test_the_settings_only_recipe_carries_the_saved_low_pass():
    s = {"fr_lp_s_on": True, "fr_lp_s_um": 22.0, "fr_lp_s_shape": "erf",
         "fr_lp_s_roll": 4.0, "fr_lp_bg_on": False}
    rp = fringe_panel.global_recipe(s, None)
    samp = rp["channels"]["samp_c"]
    assert samp["lowpass"] is True
    assert samp["lp_cutoff_um"] == pytest.approx(22.0)
    assert samp["lp_edge_shape"] == "erf"
    assert samp["lp_rolloff_um"] == pytest.approx(4.0)
    assert "lowpass" not in rp["channels"]["bg_c"]


def test_the_settings_only_config_is_the_saved_detection_card():
    """global_cfg is the no-UI twin of _cfg_for: same window, same band."""
    s = {"fr_wl_min": 640.0, "fr_wl_max": 760.0, "fr_nt_min_um": 9.0,
         "fr_nt_max_um": 120.0, "fr_pvalue_max": 1e-3, "fr_halfwidth_um": 4.5}
    cfg = fringe_panel.global_cfg(s, None, None)
    assert cfg.fit_wl_min_nm == pytest.approx(640.0)
    assert cfg.fit_wl_max_nm == pytest.approx(760.0)
    assert cfg.fringe_nt_min_nm == pytest.approx(9000.0)
    assert cfg.fringe_nt_max_nm == pytest.approx(120000.0)
    assert cfg.fringe_pvalue_max == pytest.approx(1e-3)
    assert cfg.notch_halfwidth_um == pytest.approx(4.5)


def test_the_settings_only_config_follows_the_lamp_date():
    """The acquisition folder's month moves the fine band, as the batch does."""
    base = fringe_panel.global_cfg({}, None, None)
    dated = fringe_panel.global_cfg({}, None, "X/Y03_ch29_Nov2025_ProcessedCSV")
    assert dated.fine_wn_lo != base.fine_wn_lo


def test_a_wavelength_override_reaches_the_settings_only_config():
    s = {"fr_wl_overrides": {"/data/run7": [610.0, 690.0]}}
    cfg = fringe_panel.global_cfg(s, None, "/data/run7")
    assert cfg.fit_wl_min_nm == pytest.approx(610.0)
    assert cfg.fit_wl_max_nm == pytest.approx(690.0)
