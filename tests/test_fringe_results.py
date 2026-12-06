"""The series results panels: Layer 2 axis, EOS curves, as-recorded toggle, snapped cold load."""

import fringe_materials
import fringe_panel
import fringe_popout
import numpy as np
import pytest
from conftest import gui, make_result, offscreen, shared_app
from helpers import _one_fringe, _panel_source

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


# ===========================================================================
# the Layer 2 model set and the medium x layer2 cross-product
# ===========================================================================
def _pt(pressure, n_med=1.4, n_l2=1.4):
    return {"pressure": pressure, "A": 63.333, "C": 63.333, "iii": 54.893,
            "n_medium": n_med, "n_layer2": n_l2, "medium": "Ar",
            "layer2": bool(abs(n_med - n_l2) > 1e-12),
            "layer2_name": "KCl"}


@gui
def test_a_series_with_no_layer_2_says_so(a, fw):
    fw._series = [_pt(1.0), _pt(2.0)]
    assert fw._series_has_layer2() is False
    fw._series = [_pt(1.0), _pt(2.0, n_l2=1.9)]
    assert fw._series_has_layer2() is True


@gui
def test_the_layer_2_axis_is_independent_of_the_medium(a, fw):
    """`layer2=` names the material beside the sample and leaves the medium
    where the point recorded it -- which is what makes a cross-product
    meaningful."""
    _load(a, fw, [_two_peak_rec()])
    pt = _pt(HIS_P_GPA, n_med=1.4, n_l2=1.9)
    base = fw._resolve_point(pt)
    if base is None:
        pytest.skip("this triple does not solve")
    assert base["n_medium"] == pytest.approx(1.4)
    assert base["n_layer2"] == pytest.approx(1.9)
    wl = 0.5 * (fringe_panel._f(fw.wlmin_v, 600.0)
                + fringe_panel._f(fw.wlmax_v, 800.0))
    want = fw._index("Ar", HIS_P_GPA, wl)
    only_l2 = fw._resolve_point(pt, layer2="Ar")
    assert only_l2 is not None
    assert only_l2["n_medium"] == pytest.approx(1.4)      # medium untouched
    assert only_l2["n_layer2"] == pytest.approx(want)


@gui
def test_n_s_and_t_s_take_the_cross_product(a, fw):
    """His two check-sets: the medium set drives n_medium and L, the layer 2
    set drives n_layer2 and t_layer2, and n_s / t_s take the product."""
    _load(a, fw, [_two_peak_rec()])
    fw._series = [_pt(1.0, n_l2=1.9)]                 # a real Layer 2
    pts = list(fw._series)
    series = fw._res_series(pts, ["Ar"], ["air"])
    labels = sorted(series)
    assert len(labels) == 3                           # Ar, layer 2 air, Ar x
    cross = [k for k in labels if " x layer 2 " in k]
    assert len(cross) == 1
    assert series[cross[0]]["panels"] == set(("n_s", "t_s"))
    med = [k for k in labels
           if series[k]["medium"] and not series[k]["layer2"]][0]
    assert series[med]["panels"] == set(("n_medium", "L"))
    l2 = [k for k in labels
          if series[k]["layer2"] and not series[k]["medium"]][0]
    assert series[l2]["panels"] == set(("n_layer2", "t_layer2"))


@gui
def test_one_set_alone_still_reaches_n_s_and_t_s(a, fw):
    """An unchecked side is held as recorded, so the product collapses."""
    _load(a, fw, [_two_peak_rec()])
    fw._series = [_pt(1.0, n_l2=1.9)]
    series = fw._res_series(list(fw._series), ["Ar"], [])
    only = series[list(series)[0]]
    assert "n_s" in only["panels"] and "t_s" in only["panels"]


@gui
def test_a_flat_series_keeps_the_medium_curves_on_the_layer_2_panels(a, fw):
    """With no Layer 2 anywhere, n_layer2 IS n_medium, so the medium curve
    belongs on those panels rather than leaving them empty."""
    _load(a, fw, [_two_peak_rec()])
    fw._series = [_pt(1.0)]
    series = fw._res_series(list(fw._series), ["Ar"], [])
    panels = series[list(series)[0]]["panels"]
    assert "n_layer2" in panels and "t_layer2" in panels


@gui
def test_the_as_recorded_toggle_is_re_defaulted_per_series(a, fw):
    """His _res_default_check: a series opens on its recorded curve, once
    per series, so a later toggle is never fought."""
    with offscreen(a):
        win = fw.results_view()
    try:
        fw._res_recorded_v.set(False)
        fw._res_default_check()                 # same series: left alone
        assert bool(fw._res_recorded_v.get()) is False
        fw._res_defaulted_for = "another series"
        fw._res_default_check()                 # a new one: back on
        assert bool(fw._res_recorded_v.get()) is True
    finally:
        fw._close_results()
    assert win is not None


# ===========================================================================
# one EoS var per (panel, eos)
# ===========================================================================
@gui
def test_each_panel_has_its_own_eos_vars(a, fw):
    """Ours filed ONE BooleanVar under all three panel keys, so a tick put
    the curve on every thickness panel.  Vinet on t_s and BM3 on L has to be
    expressible."""
    with offscreen(a):
        fw.results_view()
    try:
        names = sorted(fringe_materials.EOS_MODELS)
        first = names[0]
        v_ts = fw._res_eos_v["t_s"][first]
        v_l = fw._res_eos_v["L"][first]
        assert v_ts is not v_l
        v_ts.set(True)
        v_l.set(False)
        assert bool(v_ts.get()) is True and bool(v_l.get()) is False
        sel = fw._eos_selections()
        assert first in (sel.get("t_s") or [])
        assert first not in (sel.get("L") or [])
    finally:
        fw._close_results()


@gui
def test_the_first_tick_comes_from_the_panel_material(a, fw):
    """His _res_eos_default_for: L follows the medium, t_layer2 the layer 2
    material, t_s has no medium model at all."""
    fw._suspend = True
    try:
        fw.medium_v.set("Ar")
        fw.layer2_on_v.set(False)
    finally:
        fw._suspend = False
    assert fw._res_eos_default_for("L") == fringe_materials.MATERIAL_EOS["Ar"]
    assert fw._res_eos_default_for("t_layer2") == \
        fringe_materials.MATERIAL_EOS["Ar"]
    assert fw._res_eos_default_for("t_s") is None
    assert fw._eos_panel_label("t_s") == "t_s"


# ===========================================================================
# the cold load reads its refined centres
# ===========================================================================
@gui
def test_a_cold_load_is_already_snapped(a, fw):
    """His _update re-fits the auto glyphs on every redraw, so the first
    frame shows 63.333 / 54.893 and t_s 45.744, not the raw peak bins
    63.612 / 55.210 with t_s 46.009.  One snap at the end of the align
    branch is what closes that: running the snap again must not move a
    glyph."""
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    fw._request_redraw(now=True)

    tr = fw._tr()
    before = dict((r, (tr["roles"].get(r) or {}).get("nt_um"))
                  for r in fringe_panel.ROLES)
    assert before["sample"] == pytest.approx(HIS_SAMPLE_UM, abs=0.35)
    assert before["mediumdia"] == pytest.approx(HIS_MEDIUM_UM, abs=0.35)

    fw._autosnap_roles()
    after = dict((r, (tr["roles"].get(r) or {}).get("nt_um"))
                 for r in fringe_panel.ROLES)
    for role in fringe_panel.ROLES:
        if before[role] is None or after[role] is None:
            continue
        assert after[role] == pytest.approx(before[role], abs=1e-9), role


@gui
def test_the_boxes_hold_the_solve_of_the_snapped_positions(a, fw):
    """The align writes its solve, then the snap moves the glyphs; without a
    second write the boxes would describe positions nothing stands on."""
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    fw._request_redraw(now=True)
    sol = fw._solve(quiet=True)
    if sol is None or sol.get("error"):
        pytest.skip("this synthetic pair does not solve")
    assert float(fw.t_v.get()) == pytest.approx(float(sol["t_s"]), abs=5e-3)
    assert float(fw.ns_v.get()) == pytest.approx(float(sol["n_s"]), abs=5e-4)


@gui
def test_no_thickness_spinbox_reaches_300000(a, fw):
    src = _panel_source()
    pop = open(fringe_popout.__file__.replace(".pyc", ".py"),
               encoding="utf-8").read()
    assert "300000.0" not in src
    assert "300000.0" not in pop
