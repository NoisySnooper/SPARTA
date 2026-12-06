"""The defringe detection gate, measured notch centres and the no-UI config, without a window."""

import fringe_apply
import fringe_detect
import fringe_panel
import numpy as np
import pytest
from helpers import _flat

NT_UM = 30.0

GATE = dict(halfwidth_um=3.0, nt_min_nm=8000.0, nt_max_nm=300000.0)


# ---------------------------------------------------------------------------
# synthetic spectra
# ---------------------------------------------------------------------------
def _fringed(nt_um=NT_UM, amp=0.06, n=1400, lo=500.0, hi=900.0):
    """Counts with ONE clean fringe of optical path n*t."""
    wl = np.linspace(lo, hi, n)
    base = 1000.0 * (1.0 + 0.30 * (wl - lo) / (hi - lo))
    return wl, base * (1.0 + amp * np.cos(4.0 * np.pi * nt_um * 1000.0 / wl))


def _two_peak(n=3000, lo=380.0, hi=1050.0):
    """A long fringe on the red side and a strong SHORT one on the blue.

    The full range alone latches on the short peak; the narrow fit window and
    the wide window both see the long one and agree.  A single full-window read
    gives 8.99 um on the demo channel while the cleaning notches 26.39 um.
    """
    wl = np.linspace(lo, hi, n)
    base = 1000.0 * (1.0 + 0.3 * (wl - lo) / (hi - lo))
    w_short = np.clip((650.0 - wl) / 250.0, 0.0, 1.0)
    w_long = np.clip((wl - 620.0) / 120.0, 0.0, 1.0)
    return wl, base * (1.0
                       + 0.05 * w_long * np.cos(4.0 * np.pi * 26000.0 / wl)
                       + 0.25 * w_short * np.cos(4.0 * np.pi * 9000.0 / wl))


# ===========================================================================
# 1. NO FRINGE, NO MASK  (at the source)
# ===========================================================================
def test_the_core_runs_no_mask_without_a_detection():
    """His gate (17752).  No accepted n*t, no notch and no low-pass."""
    wl, y = _flat()
    fit, I_notch, nt, defaults = fringe_detect.compute_channel_fit(
        wl, y, run_fits=False, notch_centers_nm=[], lowpass=True,
        lp_cutoff_um=8.0)
    assert nt is None and defaults == []
    assert fit["no_fringe"] is True
    assert np.isnan(I_notch).all()
    assert "I_notch_1x" not in (fit["fft_info"] or {})


def test_a_named_centre_needs_a_detection_too():
    """The gate is on the DETECTION, so it governs the picks as well."""
    wl, y = _flat()
    fit, I_notch, nt, _d = fringe_detect.compute_channel_fit(
        wl, y, run_fits=False, notch_centers_nm=[12000.0],
        notch_halfwidths_um=[3.0])
    assert nt is None
    assert np.isnan(I_notch).all()
    assert "I_notch_1x" not in (fit["fft_info"] or {})


def test_the_three_states_still_hold_once_a_fringe_is_there():
    """[] is a decision, and the low-pass is independent of the LIST."""
    wl, y = _fringed()
    empty, _I, nt, _d = fringe_detect.compute_channel_fit(
        wl, y, run_fits=False, notch_centers_nm=[])
    assert nt is not None
    assert np.allclose(empty["fft_info"]["I_notch_1x"], y,
                       rtol=0, atol=1e-6 * np.ptp(y))

    lp_only, _I2, _nt2, _d2 = fringe_detect.compute_channel_fit(
        wl, y, run_fits=False, notch_centers_nm=[], lowpass=True,
        lp_cutoff_um=8.0)
    got = lp_only["fft_info"]["I_notch_1x"]
    assert not np.allclose(got, y, rtol=0, atol=1e-6 * np.ptp(y))
    assert np.ptp(got) < np.ptp(y)


def test_clean_channel_hands_back_the_input_on_a_fringe_free_channel():
    wl, y = _flat()
    out = fringe_apply.clean_channel(wl, y, notch_centers_nm=[], lowpass=True,
                                     lp_cutoff_um=8.0, **GATE)
    assert out["applied"] is False
    assert out["nt_um"] is None
    assert np.array_equal(out["clean"], y)
    assert out["clean"] is not y                  # a copy, not the caller's


# ===========================================================================
# 2. THE THICKNESS READ
# ===========================================================================
def test_detect_nt_is_the_cleanings_own_n_t():
    """The read and the cleaning corroborate the same 2 of 3 windows.

    One full-range FFT would latch on this spectrum's
    short blue-side fringe -- 8.9 um against the 26.4 um the mask uses.
    """
    wl, y = _two_peak()
    _fit, _I, nt, _d = fringe_detect.compute_channel_fit(wl, y,
                                                         run_fits=False)
    read, pv = fringe_apply.detect_nt(wl, y)
    assert nt is not None
    assert read == float(nt) * 1e-3               # the same number, bit for bit
    assert pv < 1e-4

    full_only, _info = fringe_detect.fft_initial_guess(wl, y)
    assert full_only is not None
    # the old read, and it is a different peak altogether
    assert abs(float(full_only) * 1e-3 - read) > 1.0


def test_detect_nt_stays_notch_set_independent_and_gated():
    """It takes no centres, and a channel with no confident fringe reports
    nothing rather than a guess."""
    import inspect
    args = inspect.signature(fringe_apply.detect_nt).parameters
    assert "notch_centers_nm" not in args
    assert fringe_apply.detect_nt(*_flat(), **GATE)[0] is None


def test_the_exact_centre_is_what_reproduces_his_mask():
    """Given his measured centre, our core is bit-identical to the automatic
    path; given the rounded key it is not."""
    wl, y = _fringed()
    _fit, _I, nt, _d = fringe_detect.compute_channel_fit(wl, y,
                                                         run_fits=False)
    key = round(float(nt) / 1000.0, 2)
    assert key * 1000.0 != float(nt)              # the drift the fix removes

    auto = fringe_apply.clean_channel(wl, y, **GATE)
    exact = fringe_apply.clean_channel(wl, y, notch_centers_nm=[float(nt)],
                                       notch_halfwidths_um=[3.0], **GATE)
    quant = fringe_apply.clean_channel(wl, y,
                                       notch_centers_nm=[key * 1000.0],
                                       notch_halfwidths_um=[3.0], **GATE)
    assert np.array_equal(exact["clean"], auto["clean"])
    assert not np.array_equal(quant["clean"], auto["clean"])


# ===========================================================================
# 4. the settings key the resolution floor travels on
# ===========================================================================
def test_the_band_floor_is_a_settings_key_the_no_ui_config_reads():
    assert fringe_panel.SETTINGS_DEFAULTS["fr_band_floor"] is True
    assert fringe_panel.global_cfg({}, None, None).band_res_floor is True
    off = fringe_panel.global_cfg({"fr_band_floor": False}, None, None)
    assert off.band_res_floor is False


def test_the_no_ui_config_states_the_channels_own_cutoff():
    """Honesty: the cutoff that cleans travels as a keyword, but a config
    describing the Background must quote the Background's number."""
    s = {"fr_lp_bg_um": 40.0, "fr_lp_s_um": 12.0}
    bg = fringe_panel.global_cfg(s, None, None, chan="Background")
    sa = fringe_panel.global_cfg(s, None, None, chan="Sample")
    assert bg.lp_cutoff_um == pytest.approx(40.0)
    assert sa.lp_cutoff_um == pytest.approx(12.0)
    assert fringe_panel.global_cfg(s, None, None).lp_cutoff_um == \
        pytest.approx(12.0)                        # unnamed keeps the Sample


def test_the_engine_gate_is_his():
    """No change was made here, and none was needed: the core already reads
    `lowpass and lp_cutoff_um and > 0`, so None means no mask."""
    import fringe_notch
    src = open(fringe_notch.__file__.replace(".pyc", ".py"),
               encoding="utf-8").read()
    assert "if lowpass and lp_cutoff_um and lp_cutoff_um > 0:" in src
