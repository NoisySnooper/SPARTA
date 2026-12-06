"""Low-pass edge shapes and cutoff reading, pure functions only."""

import fringe_config
import fringe_notch
import fringe_panel
import numpy as np
import pytest
from helpers import _panel_source


# ---------------------------------------------------------------------------
# 1. the edge itself -- pure numpy, no Tk
# ---------------------------------------------------------------------------
def _freqs(n=601, hi=80000.0):
    return np.linspace(0.0, hi, n)


# ---------------------------------------------------------------------------
# 2. preview == apply: one mask, two readings of it
# ---------------------------------------------------------------------------
def _synthetic(nt_nm=22000.0, n=2048):
    wn = np.linspace(1.0 / 900.0, 1.0 / 500.0, n)
    rng = np.random.default_rng(11)
    sig = (1.0 + 0.2 * np.cos(4.0 * np.pi * nt_nm * wn)
           + 0.02 * rng.standard_normal(n))
    wl = np.linspace(500.0, 900.0, 1500)
    raw = 1.0 + 0.2 * np.cos(4.0 * np.pi * nt_nm / wl)
    return wn, sig, wl, raw


def _applied_mask(centers_nm, widths_um, cut_um, roll_um, shape):
    """The mask `defringe_fft_notch` multiplies into the rfft, rebuilt from
    its own documented pieces and read on the n*t um axis (freqs / 2000).

    The frequency grid is the mirror-padded one the function uses, so the
    comparison is against the mask as APPLIED, not a convenient stand-in.
    """
    wn, sig, _wl, _raw = _synthetic()
    dw = float(np.median(np.abs(np.diff(wn))))
    padded, _pad, _n, n_pad = fringe_notch._mirror_pad(sig)
    freqs = np.fft.rfftfreq(n_pad, d=dw)
    assert padded.size == n_pad
    notch = np.ones_like(freqs)
    for c, hw in zip(centers_nm, widths_um):
        fc = 2.0 * float(c)
        notch = notch * (1.0 - np.exp(-0.5 * ((freqs - fc)
                                              / (2000.0 * hw)) ** 2))
    notch = notch * fringe_notch.lowpass_keep(freqs, 2000.0 * cut_um,
                                              2000.0 * roll_um, shape)
    return freqs / 2000.0, 1.0 - notch


class _Box(object):
    """The smallest thing that reads like a tk variable."""

    def __init__(self, text):
        self._text = text

    def get(self):
        return self._text


def test_tanh_is_the_source_expression_bit_for_bit():
    """The shipped shape must be the source's own arithmetic, not a rewrite.

    His mask is `0.5 * (1 - tanh((f - f_cut) / max(roll, 1e-9)))` at :6547.
    Anything that merely agrees to 1e-15 would move every existing number.
    """
    f = _freqs()
    cut, roll = 2000.0 * 15.0, 2000.0 * 2.0
    want = 0.5 * (1.0 - np.tanh((f - cut) / max(roll, 1e-9)))
    got = fringe_notch.lowpass_keep(f, cut, roll, "tanh")
    assert np.array_equal(want, got)


def test_default_shape_and_width_are_the_vendored_ones():
    cfg = fringe_config.DEFAULT_CONFIG
    assert cfg.lp_edge_shape == "tanh"
    assert cfg.lp_rolloff_um == 2.0
    f = _freqs()
    # shape=None and rolloff=None both read the config. The width is in the
    # CALLER's unit (the one-unit contract in the docstring), so the same
    # check on the frequency axis reads cfg.lp_rolloff_um as a frequency;
    # defringe_fft_notch is what converts um -> freq (fringe_notch.py:254).
    assert np.array_equal(fringe_notch.lowpass_keep(f, 30000.0),
                          fringe_notch.lowpass_keep(f, 30000.0,
                                                    cfg.lp_rolloff_um,
                                                    cfg.lp_edge_shape))
    x_um = f / 2000.0
    assert np.array_equal(fringe_notch.lowpass_keep(x_um, 15.0),
                          fringe_notch.lowpass_keep(x_um, 15.0, 2.0, "tanh"))


def test_erf_edge_matches_its_own_definition():
    f = _freqs()
    cut, roll = 30000.0, 4000.0
    got = fringe_notch.lowpass_keep(f, cut, roll, "erf")
    import math
    want = np.array([0.5 * (1.0 - math.erf((v - cut) / roll)) for v in f])
    assert np.allclose(got, want, rtol=0, atol=1e-12)


def test_hard_edge_is_a_step_at_the_cutoff():
    x = np.array([9.0, 10.0, 10.0001, 40.0])
    keep = fringe_notch.lowpass_keep(x, 10.0, 2.0, "hard")
    assert list(keep) == [1.0, 1.0, 0.0, 0.0]


def test_the_three_shapes_all_pass_the_cutoff_at_a_half():
    """Every edge keeps half the signal AT the cutoff except the hard one,
    which is the point of calling it hard."""
    cut = 30000.0
    at = np.array([cut])
    assert fringe_notch.lowpass_keep(at, cut, 4000.0, "tanh")[0] == 0.5
    assert abs(fringe_notch.lowpass_keep(at, cut, 4000.0, "erf")[0]
               - 0.5) < 1e-12
    assert fringe_notch.lowpass_keep(at, cut, 4000.0, "hard")[0] == 1.0


def test_width_controls_the_roll_off():
    """A wider roll-off keeps more just past the cutoff, for both sigmoids."""
    x = np.array([32000.0])
    for shape in ("tanh", "erf"):
        narrow = fringe_notch.lowpass_keep(x, 30000.0, 1000.0, shape)[0]
        wide = fringe_notch.lowpass_keep(x, 30000.0, 8000.0, shape)[0]
        assert wide > narrow


def test_erf_falls_faster_than_tanh_at_one_width_out():
    """The documented pair: one width past the cutoff, tanh keeps ~12% and
    the error function ~8%."""
    x = np.array([34000.0])                 # cutoff 30000 + one width 4000
    t = fringe_notch.lowpass_keep(x, 30000.0, 4000.0, "tanh")[0]
    e = fringe_notch.lowpass_keep(x, 30000.0, 4000.0, "erf")[0]
    assert 0.11 < t < 0.13
    assert 0.07 < e < 0.09
    assert e < t


def test_unknown_shape_is_refused():
    with pytest.raises(ValueError):
        fringe_notch.lowpass_keep(_freqs(), 30000.0, 4000.0, "logistic")
    with pytest.raises(ValueError):
        fringe_config.FringeConfig(lp_edge_shape="logistic")


def test_zero_rolloff_does_not_divide_by_zero():
    keep = fringe_notch.lowpass_keep(_freqs(), 30000.0, 0.0, "tanh")
    assert np.all(np.isfinite(keep))


@pytest.mark.parametrize("shape", ["tanh", "erf", "hard"])
def test_preview_curve_equals_the_applied_mask(shape):
    """The whole point of the shared helper: the dotted curve the panel
    draws is the mask the spectrum is cleaned with, sampled on the same
    axis -- for every shape, not just the shipped one."""
    centers_nm = [22000.0, 44000.0]
    widths = [3.0, 2.0]
    x_um, removed_applied = _applied_mask(centers_nm, widths, 15.0, 2.0,
                                          shape)
    removed_preview = fringe_notch.removed_profile_um(
        x_um, [c / 1000.0 for c in centers_nm], widths,
        lowpass=True, lp_cutoff_um=15.0, lp_rolloff_um=2.0,
        lp_edge_shape=shape)
    assert np.allclose(removed_preview, removed_applied, rtol=0, atol=1e-12)


def test_preview_notch_sigma_is_the_half_width_in_micron():
    """In um the notch's sigma IS its +-reach, which is what makes the two
    spaces agree without a conversion factor."""
    x = np.array([15.0, 18.0])              # centre, and one half-width out
    removed = fringe_notch.removed_profile_um(x, [15.0], [3.0])
    assert removed[0] == pytest.approx(1.0)
    assert removed[1] == pytest.approx(1.0 - (1.0 - np.exp(-0.5)))


def test_preview_refuses_a_zero_half_width():
    with pytest.raises(ValueError):
        fringe_notch.removed_profile_um(np.array([1.0]), [15.0], [0.0])


def test_untouched_defaults_leave_the_cleaned_spectrum_alone():
    """Bit parity, end to end: the shipped shape and width through the real
    entry point must equal the expression the vendored core carried."""
    wn, sig, wl, raw = _synthetic()
    kw = dict(nt_fft_nm=22000.0, notch_centers_nm=[22000.0, 44000.0],
              notch_halfwidths_um=[3.0, 2.0], lowpass=True,
              lp_cutoff_um=15.0)
    a = fringe_notch.defringe_fft_notch(wn, sig, wl, raw, **kw)
    b = fringe_notch.defringe_fft_notch(wn, sig, wl, raw,
                                        lp_edge_shape="tanh",
                                        lp_rolloff_um=2.0, **kw)
    assert np.array_equal(a[0], b[0])
    assert np.array_equal(a[2], b[2])
    # ...and a different edge is a different answer, or the control is a lie
    c = fringe_notch.defringe_fft_notch(wn, sig, wl, raw,
                                        lp_edge_shape="erf", **kw)
    assert not np.array_equal(a[0], c[0])


def test_config_carries_the_edge_into_the_mask():
    """A caller that only hands over a cfg still gets its edge: this is the
    route the workbench and the defringe recipe both use."""
    wn, sig, wl, raw = _synthetic()
    kw = dict(nt_fft_nm=22000.0, notch_centers_nm=[22000.0],
              notch_halfwidths_um=[3.0], lowpass=True, lp_cutoff_um=15.0)
    cfg = fringe_config.DEFAULT_CONFIG.evolve(lp_edge_shape="erf",
                                              lp_rolloff_um=5.0)
    with_cfg = fringe_notch.defringe_fft_notch(wn, sig, wl, raw, cfg=cfg,
                                               **kw)
    explicit = fringe_notch.defringe_fft_notch(wn, sig, wl, raw,
                                               lp_edge_shape="erf",
                                               lp_rolloff_um=5.0, **kw)
    assert np.array_equal(with_cfg[0], explicit[0])


def test_clean_channel_takes_the_edge():
    """The per-trace recipe's route into the main plot's cleaning."""
    import fringe_apply
    wn, sig, wl, raw = _synthetic()
    y = 1.0 + 0.2 * np.cos(4.0 * np.pi * 22000.0 / wl)
    kw = dict(notch_centers_nm=[22000.0], notch_halfwidths_um=[3.0],
              lowpass=True, lp_cutoff_um=15.0)
    soft = fringe_apply.clean_channel(wl, y, **kw)
    hard = fringe_apply.clean_channel(wl, y, lp_edge_shape="hard", **kw)
    assert soft["applied"] and hard["applied"]
    assert not np.array_equal(soft["clean"], hard["clean"])


# ===========================================================================
# a typed cutoff of 0, blank or non-numeric is NO low-pass
# ===========================================================================
@pytest.mark.parametrize("typed", ["0", "0.0", "-4", "", "   ", "abc",
                                   "nan"])
def test_a_box_with_no_usable_cutoff_reads_as_none(typed):
    """His reader hands None on anything that will not parse, and his gate
    drops a cutoff at or below zero.  One reader answers for every call
    site."""
    assert fringe_panel._lp_cut_um(_Box(typed)) is None


@pytest.mark.parametrize("typed,want", [("19.7", 19.7), ("250", 250.0),
                                        (" 55.21 ", 55.21), ("1", 1.0)])
def test_a_box_with_a_number_reads_as_that_number(typed, want):
    assert fringe_panel._lp_cut_um(_Box(typed)) == pytest.approx(want)


def test_the_15_um_fallback_and_the_1e_3_floor_are_gone():
    """The shape the defect was made of -- `max(_f(self.lp_v[c], 15.0),
    1e-3)` -- must not stand over any cutoff.  The fr_lp_*_um SETTINGS
    keys keep a numeric fallback on purpose: a stored setting is a number.
    """
    src = _panel_source()
    assert "max(_f(self.lp_v" not in src
    assert 'kw["lp_cutoff_um"] = max(' not in src
    assert "lp_cutoff_um=max(" not in src
    assert src.count("_lp_cut_or_none(") >= 8
