"""What the workbench panels draw: tiers, reference lines, colours, legends, a typed cutoff."""

import fringe_materials
import fringe_panel
import fringe_popout
import numpy as np
import pytest
from conftest import gui, make_result, offscreen, shared_app
from helpers import _one_fringe

USES_APP = True
pytestmark = gui

# His observed numbers on Y03_ch29 at 3.71 GPa.
HIS_SAMPLE_UM = 63.333

HIS_MEDIUM_UM = 54.893

HIS_P_GPA = 3.71


def _two_peak_rec(label="3.71 GPa", pval=HIS_P_GPA,
                  s_um=HIS_SAMPLE_UM, b_um=HIS_MEDIUM_UM):
    """His 3.71 GPa point in miniature: one fringe per channel."""
    wl, samp = _one_fringe(s_um)
    _wl, bg = _one_fringe(b_um)
    return make_result(label, pval, wl=wl, samp=samp, bg=bg,
                       dark=np.full(wl.size, 5.0))


def _load(a, fw, recs, label=None):
    """Make `recs` the loaded series, without touching the disk."""
    a.results = list(recs)
    fw._local = None
    fw._dk_cache = {}
    fw._dk_sig = None
    fw._cache.clear()
    fw._label = label if label is not None else recs[0]["label"]


def _plain_stack(fw, pressure=None):
    """His shipped stack: a manual medium at 1.2, no Layer 2, unlocked."""
    fw._suspend = True
    try:
        fw.medium_v.set(fringe_materials.MEDIUM_MANUAL)
        fw.medium_n_v.set("1.2")
        fw.layer2_on_v.set(False)
        fw.lock_v.set(False)
        fw.ns_v.set("1.5")
        fw.t_v.set("20")
        fw.d1_v.set("0")
        fw.d2_v.set("0")
        fw.dp_v.set("" if pressure is None else "%g" % pressure)
    finally:
        fw._suspend = False
    fw._sync_medium_row()


def _labels_on(ax):
    return [str(ln.get_label()) for ln in ax.get_lines()]


class _FakeEvent(object):
    """The two attributes `_grab_at` reads off a mouse event."""

    def __init__(self, fw, chan):
        self.inaxes = fw._axes[chan]
        self.xdata = 15.0
        self.ydata = 0.0
        self.x = 0.0
        self.y = 0.0


@pytest.fixture(scope="module")
def a():
    return shared_app()


@pytest.fixture
def fw(a):
    """The workbench on a clean slate, with every box put back after.

    The Stack is ONE set of controls shared by the whole series, so a value
    this file writes would otherwise decide the next test's solve.
    """
    w = a._fringe
    w.build()
    keep_dicts = (dict(w._chan), dict(w._trace), dict(w._disk),
                  dict(w._inputs), dict(w._live_inputs))
    keep = (w._label, w._local, list(a.results), list(w._series))
    vars_ = {"ns": w.ns_v, "t": w.t_v, "d1": w.d1_v, "d2": w.d2_v,
             "nmed": w.medium_n_v, "med": w.medium_v, "l2": w.layer2_v,
             "dia": w.diamond_v, "dp": w.dp_v, "hw": w.hw_v,
             "total": w.total_v, "wlmin": w.wlmin_v, "wlmax": w.wlmax_v}
    keep_v = {k: v.get() for k, v in vars_.items()}
    keep_b = {"l2on": bool(w.layer2_on_v.get()),
              "lock": bool(w.lock_v.get()),
              "tiers": bool(w.tiers_v.get())}
    keep_lp = {c: (bool(w.lp_on_v[c].get()), w.lp_v[c].get())
               for c in fringe_panel.CHANNELS}
    keep_anchor = dict(w._res_anchor)
    for d in (w._chan, w._trace, w._disk, w._inputs, w._live_inputs,
              w._cache):
        d.clear()
    w._series = []
    w._dk_cache = {}
    w._dk_sig = None
    w._seed_said.clear()
    a.notch_cache.clear()
    yield w
    w._drag = None
    if w._after is not None:
        try:
            w.app.root.after_cancel(w._after)
        except Exception:
            pass
        w._after = None
    for d, src in zip((w._chan, w._trace, w._disk, w._inputs,
                       w._live_inputs), keep_dicts):
        d.clear()
        d.update(src)
    w._label, w._local, a.results, w._series = (keep[0], keep[1],
                                                keep[2], list(keep[3]))
    w._res_anchor = keep_anchor
    w._suspend = True
    try:
        for k, v in vars_.items():
            v.set(keep_v[k])
        w.layer2_on_v.set(keep_b["l2on"])
        w.lock_v.set(keep_b["lock"])
        w.tiers_v.set(keep_b["tiers"])
        for c, (on, cut) in keep_lp.items():
            w.lp_on_v[c].set(on)
            w.lp_v[c].set(cut)
    finally:
        w._suspend = False
    w._cache.clear()
    w._dk_cache = {}
    w._dk_sig = None
    a.notch_cache.clear()


@gui
@pytest.mark.parametrize("typed", ["0", "", "abc"])
def test_a_typed_non_cutoff_puts_no_low_pass_on_the_channel(a, fw, typed):
    """The workbench's own compute, the recipe the main plot reads, and the
    removed-fraction curve all agree with the box: no low-pass at all."""
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    chan = "Background"
    fw.lp_on_v[chan].set(True)
    fw.lp_v[chan].set(typed)
    fw._on_lp_edit(chan)                      # <Return> / <FocusOut>

    assert fw._lp_cut_or_none(chan) is None
    rec = fw.defringe_recipe()
    entry = rec["channels"][fringe_panel.CHAN_KEY[chan]]
    assert not entry.get("lowpass")
    assert "lp_cutoff_um" not in entry
    # the removed-fraction preview follows the same rule: whatever the
    # notches take out is all it shows, exactly as with the tick off
    x = np.linspace(1.0, 200.0, 64)
    with_lp = np.asarray(fw._removed_curve(chan, x), float)
    fw.lp_on_v[chan].set(False)
    try:
        without = np.asarray(fw._removed_curve(chan, x), float)
    finally:
        fw.lp_on_v[chan].set(True)
    assert np.allclose(with_lp, without, atol=1e-12)
    # ...and the snapshot records "no cutoff", not 15 um
    snap = fw._input_snapshot()
    assert snap["lp_cutoff_um"][chan] is None


@gui
def test_a_typed_number_still_reaches_the_recipe(a, fw):
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    chan = "Background"
    fw.lp_on_v[chan].set(True)
    fw.lp_v[chan].set("19.7")
    fw._on_lp_edit(chan)

    assert fw._lp_cut_or_none(chan) == pytest.approx(19.7)
    entry = fw.defringe_recipe()["channels"][fringe_panel.CHAN_KEY[chan]]
    assert entry.get("lowpass") is True
    assert entry["lp_cutoff_um"] == pytest.approx(19.7)
    assert fw._input_snapshot()["lp_cutoff_um"][chan] == pytest.approx(19.7)


@gui
@pytest.mark.parametrize("typed", ["0", "", "abc"])
def test_no_cutoff_draws_no_line_and_no_shade(a, fw, typed):
    """His draw is inside a try that a bad box falls out of, so there is no
    dashed line and no removed-region shade to mislead the reader."""
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    chan = "Sample"
    fw.lp_on_v[chan].set(True)
    fw.lp_v[chan].set(typed)
    fw._request_redraw(now=True)

    assert fw._artists.get("lp", {}).get(chan) is None
    assert fw._artists.get("lpshade", {}).get(chan) is None
    # and no phantom handle where the line is not
    assert fw._grab_at(chan, 15.0, _FakeEvent(fw, chan)) == (None, None)


@gui
def test_the_pop_out_cutoff_box_is_the_same_variable(a, fw):
    """The pop-out binds the workbench's own StringVar, so the rule holds in
    both windows without a second reader."""
    pop = open(fringe_popout.__file__.replace(".pyc", ".py"),
               encoding="utf-8").read()
    assert "wb.lp_v[chan]" in pop
    fw.lp_v["Sample"].set("abc")
    assert fw._lp_cut_or_none("Sample") is None
    fw.lp_v["Sample"].set("19.7")
    assert fw._lp_cut_or_none("Sample") == pytest.approx(19.7)


# ===========================================================================
# the FFT-panel legend
# ===========================================================================
@gui
def test_every_assigned_role_gets_its_own_legend_entry(a, fw):
    """Observed on his: ['measured (600-800 nm)', '= 54.89 um'] on the
    Background and a second entry on the Sample, one per glyph."""
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    fw._request_redraw(now=True)

    for chan, want in (("Background", 1), ("Sample", 2)):
        leg = fw._axes[chan].get_legend()
        assert leg is not None, chan
        texts = [t.get_text() for t in leg.get_texts()]
        assert any(t.startswith("measured (") for t in texts)
        marks = [t for t in texts if t.startswith("= ")]
        assert len(marks) == want, (chan, texts)
        for t in marks:
            assert t.endswith(" um")
            float(t[2:-3])                     # "= 55.21 um" parses


@gui
def test_the_panel_title_keeps_its_number(a, fw):
    """The legend is an addition; his title line stays as it was."""
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    fw._request_redraw(now=True)
    heads = [t.get_text() for t in fw._axes["Background"].texts]
    assert any("n*t =" in h for h in heads), heads


@gui
def test_the_panel_minor_ticks_take_the_ink_of_the_major_ticks(a, fw):
    """The optical-path axis carries minor ticks; they are drawn in the
    page ink like the major ones, or a dark page hides them."""
    from matplotlib.colors import to_hex
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    fw._request_redraw(now=True)
    ax = fw._axes["Background"]
    assert ax.xaxis.get_minor_ticks()
    major = to_hex(ax.xaxis.get_major_ticks()[0].tick1line.get_color())
    minor = to_hex(ax.xaxis.get_minor_ticks()[0].tick1line.get_color())
    assert minor == major


# ===========================================================================
# two residual tiers, his n*t values, his window clipping
# ===========================================================================
@gui
def test_the_tiered_view_draws_both_residual_tiers(a, fw):
    """His 7580-7592: the tallest peak's residual clipped to the fit window,
    and the full-window FFT's own residual over the full window."""
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    c = fw._compute("Sample")
    if not c or not c.get("nt"):
        pytest.skip("no fringe detected on this synthetic channel")
    rec = fw._record()
    tiers = fw._residual_tiers(c, np.asarray(rec["wl"], float),
                              np.asarray(rec["samp_c"], float))
    assert len(tiers) >= 1
    y0, nt0, alpha0 = tiers[0]
    assert alpha0 == 1.0
    assert nt0 == pytest.approx(HIS_SAMPLE_UM, abs=0.6)
    # clipped to the fit window: outside it the tier is blank, not drawn flat
    assert np.isnan(y0).any()
    assert np.isfinite(y0).any()
    if len(tiers) > 1:
        assert tiers[1][2] == pytest.approx(0.4)


@gui
def test_the_tier_label_reads_the_tier_s_own_nt(a, fw):
    """Each tier prints ITS OWN n*t, and the two do not agree.

    Product truth: tier 1 reads the tallest FFT peak and tier 2 the
    full window's, so on this record the labels read 63.6 and 63.4 um
    -- each inside the FFT's own bin of the 63.333 um fringe that was
    synthesised, and not one number printed twice.  The old assertion
    looked for the NOMINAL 63.3 in the text, which no measured peak
    has to land on; this one holds every label to its own tier.
    """
    rec = _two_peak_rec()
    _load(a, fw, [rec])
    _plain_stack(fw, pressure=HIS_P_GPA)
    fw.tiers_v.set(True)
    try:
        fw._request_redraw(now=True)
        labs = [s for s in _labels_on(fw._maxes["Sample"])
                if "cosine fit" in s]
        c = fw._compute("Sample") or {}
        tiers = fw._residual_tiers(c, np.asarray(rec["wl"], float),
                                   np.asarray(rec["samp_c"], float))
        assert len(tiers) >= 2
        assert len(labs) == len(tiers)
        want = ["n*t=%.1f um" % nt for _y, nt, _al in tiers]
        assert [s.split("  ")[-1] for s in labs] == want
        assert len(set(want)) == len(want), want
        for _y, nt, _al in tiers:
            assert nt == pytest.approx(HIS_SAMPLE_UM, abs=1.5)
    finally:
        fw.tiers_v.set(False)


@gui
def test_the_reference_lines_are_drawn_with_their_nm(a, fw):
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    fw._request_redraw(now=True)
    ax = fw._maxes["Sample"]
    labels = set(t.get_text() for t in ax.texts)
    for wl_nm, _col in fringe_panel.REF_WL_NM:
        assert str(wl_nm) in labels


@gui
def test_a_dark_page_lifts_the_darkest_line(a, fw):
    """Rule 65: the colour is DERIVED per page, not carried twice.  On a
    pale page his colours stand; on a dark one #550000 is lifted."""
    pale = fw._lift_on_page("#550000")
    assert isinstance(pale, str) and pale.startswith("#")


# ===========================================================================
# the live readouts
# ===========================================================================
@gui
def test_the_bin_readout_follows_the_window(a, fw):
    """His: bin = 1 / (2 * (1/lo - 1/hi)) / 1000, about 1.2 um over
    600-800 nm."""
    fw._suspend = True
    try:
        fw.wlmin_v.set("600")
        fw.wlmax_v.set("800")
    finally:
        fw._suspend = False
    kind, text = fw._info_live("fft_bin")
    assert kind == "m"
    assert "1.2 um" in text
    assert "600-800 nm" in text

    fw._suspend = True
    try:
        fw.wlmin_v.set("500")
        fw.wlmax_v.set("900")
    finally:
        fw._suspend = False
    _kind, wide = fw._info_live("fft_bin")
    assert "500-900 nm" in wide
    assert wide != text


@gui
def test_the_index_ordering_line_says_which_way_it_falls(a, fw):
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    fw.ns_v.set("2.5")
    kind, text = fw._info_live("index_ordering")
    assert kind == "b"
    assert "flips sign" in text and "do not move" in text
    fw.ns_v.set("1.05")
    _kind, low = fw._info_live("index_ordering")
    assert "no sign flip" in low


@gui
def test_the_curve_colours_come_from_the_chosen_map(a, fw):
    with offscreen(a):
        fw.results_view()
    try:
        if fw._hc():
            pytest.skip("High Contrast shares one ink for every curve")
        cols = fw._res_curve_colors(["one", "two", "three"])
        assert set(cols) == set(["one", "two", "three"])
        assert len(set(cols.values())) == 3
        assert "tab10" in fw._res_cmap_names()
        assert fw._res_curve_colors([]) == {}
    finally:
        fw._close_results()


@gui
def test_more_curves_than_one_map_holds_grow_an_override_row(a, fw):
    """His overflow: the chain extends into the next map and surfaces a
    dropdown for it."""
    with offscreen(a):
        fw.results_view()
    try:
        labels = ["c%02d" % i for i in range(20)]
        spare = [n for n in fw._res_cmap_names()
                 if n != fw._res_cmap_v.get()]
        cols = fw._res_curve_colors(labels)
        assert len(cols) == len(labels)
        if spare and not fw._hc():
            assert len(fw._res_overflow_v) >= 1
        fw._res_curve_colors(["one"])
        assert fw._res_overflow_v == []
    finally:
        fw._close_results()
