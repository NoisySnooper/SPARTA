"""One defringe pipeline, read per trace.

Unticking every notch (or setting the fundamental to none) must stop the
defringe, and an EMPTY centre list must reach the core as empty, never as
its `None` default.  The main plot, a Run's CSVs and the thickness read all
clean through `fringe_apply`, which makes the same
`fringe_detect.compute_channel_fit` call the workbench draws from, for every
pressure.  This file pins the result:

  * NO FRINGE, NO CLEANING -- a channel the detector passes over is
    left exactly as it came in: no notch, no low-pass, applied False, nt_um
    None.  His gate, and it is what makes `applied` and `nt_um` agree;
  * THREE STATES, once a fringe IS detected -- a list notches those centres,
    [] notches nothing, None lets the core detect this spectrum's own
    fundamental.  The low-pass is independent of the LIST: on is on;
  * EVERY PRESSURE -- the workbench answers for every loaded trace.  Live for
    the one on screen, its committed copy for a trace it has filed, its GLOBAL
    controls for the rest, and the same global recipe off the fr_ settings
    keys when the Fringe tab has never been built.  No fallback path is left;
  * ONE MASTER SWITCH -- df governs the MAIN PLOT.  It does not
    govern the workbench's own cleaned curve, which draws whenever something
    is being filtered, as his window does.  Export > Defringed CSV is an
    explicit action and ignores the switch too;
  * INVALIDATION -- a global control reaches every trace, a notch tick reaches
    one.

The pure-module half needs no Tk.  The App half runs against the suite's ONE
shared App (tests/conftest.py).
"""
import os
import time

import numpy as np
import pytest

import fringe_apply
import fringe_panel
from conftest import gui, make_result, shared_app
from helpers import _plain_overlay

USES_APP = True

NT_UM = 30.0                      # the synthetic fringe, in micron of n*t
NT_NM = NT_UM * 1000.0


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
# 7. the App: per-trace consumption  (every test here carries @gui)
# ===========================================================================
@pytest.fixture(scope="module")
def a():
    return shared_app()


@pytest.fixture
def fw(a):
    """The workbench with a clean slate, put back afterwards."""
    w = a._fringe
    w.build()
    keep = (dict(w._chan), dict(w._trace), dict(w._disk), dict(w._inputs),
            w._label, w._local, list(a.results))
    # the low-pass boxes and their settings keys: a cutoff a test types
    # would otherwise decide what a later Defringed CSV is cleaned with
    keep_lp = {c: (bool(w.lp_on_v[c].get()), w.lp_v[c].get())
               for c in fringe_panel.CHANNELS}
    keep_lp_keys = {k: w.settings[k] for k in list(w.settings)
                    if k.startswith("fr_lp")}
    for d in (w._chan, w._trace, w._disk, w._inputs, w._cache):
        d.clear()
    w._dk_cache = {}
    w._dk_sig = None
    a.notch_cache.clear()
    yield w
    for d, src in ((w._chan, keep[0]), (w._trace, keep[1]),
                   (w._disk, keep[2]), (w._inputs, keep[3])):
        d.clear()
        d.update(src)
    w._label = keep[4]
    w._local = keep[5]
    a.results = keep[6]
    w._suspend = True
    try:
        for c, (on, cut) in keep_lp.items():
            w.lp_on_v[c].set(on)
            w.lp_v[c].set(cut)
    finally:
        w._suspend = False
    for k in [k for k in w.settings if k.startswith("fr_lp")]:
        if k not in keep_lp_keys:
            del w.settings[k]
    w.settings.update(keep_lp_keys)
    w._dk_cache = {}
    w._dk_sig = None
    a.notch_cache.clear()


def _load(a, fw, recs, label=None):
    """Make `recs` the loaded series, without touching the disk."""
    a.results = list(recs)
    fw._local = None
    fw._dk_cache = {}
    fw._dk_sig = None
    fw._label = label if label is not None else recs[0]["label"]


def _ticked(a, recs, shown):
    """Put `recs` on the plot with `shown` (labels) ticked."""
    import tkinter as tk
    a.results = list(recs)
    a.trace_vars = {r["label"]: tk.BooleanVar(value=(r["label"] in shown))
                    for r in recs}


@gui
def test_stem_agrees_with_the_workbench(a, fw):
    """The app matches a record to a recipe by the workbench's own key."""
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    assert a._trace_stem(r) == fw._stem_of(r["label"])
    assert fw._dkey(r["label"]) == "stem:" + a._trace_stem(r)


@gui
def test_an_unvisited_pressure_gets_the_global_recipe(a, fw):
    """(c) No pressure falls through to a second path."""
    r20 = _rec("20 GPa", 20.0, stem="s_20p0")
    r30 = _rec("30 GPa", 30.0, stem="s_30p0")
    _load(a, fw, [r20, r30], label="20 GPa")
    fw.lp_on_v["Sample"].set(True)
    fw.lp_v["Sample"].set("18")
    try:
        rp = a._defringe_recipe(r30)           # never opened in the workbench
        assert rp is not None
        assert rp["source"] == "global"
        kw = a._notch_kw("samp_c", recipe=rp)
        # its OWN fundamental, not another pressure's peaks
        assert kw["notch_centers_nm"] is None
        # under the panel's global low-pass and edge
        assert kw["lowpass"] is True
        assert kw["lp_cutoff_um"] == pytest.approx(18.0)
        assert kw["lp_edge_shape"] in fringe_panel.LP_EDGE_SHAPES
        assert kw["cfg"] is not None
    finally:
        fw.lp_on_v["Sample"].set(False)


@gui
def test_the_loaded_trace_reads_live(a, fw):
    """An edit on the chart reaches the main plot without a commit."""
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    ch = fw._ch("Sample")
    ch["default_centers"] = [NT_UM]
    ch["user_centers"] = [NT_UM * 2.0]
    rp = a._defringe_recipe(r)
    assert rp["source"] == "live"
    kw = a._notch_kw("samp_c", recipe=rp)
    assert kw["notch_centers_nm"] == [NT_NM, NT_NM * 2.0]
    assert kw["notch_halfwidths_um"] == [fw._width_of("Sample", NT_UM)] * 2
    assert "add_fundamental" not in kw       # the fundamental is in the list
    # the channel nobody touched falls to the global controls on its own
    assert rp["channels"]["bg_c"]["notch_centers_nm"] is None


@gui
def test_unticking_every_notch_sends_an_empty_list(a, fw):
    """Matthew's first defect, at the recipe boundary."""
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    ch = fw._ch("Sample")
    ch["default_centers"] = [NT_UM]
    ch["unticked"] = {NT_UM}
    kw = a._notch_kw("samp_c", r)
    assert kw["notch_centers_nm"] == []
    assert "add_fundamental" not in kw


@gui
def test_a_cleared_fundamental_sends_an_empty_list(a, fw):
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    ch = fw._ch("Sample")
    ch["default_centers"] = [NT_UM]
    ch["unticked"] = {NT_UM}
    ch["user_fundamental"] = fringe_panel.FUND_NONE
    kw = a._notch_kw("samp_c", r)
    assert kw["notch_centers_nm"] == []
    assert kw.get("add_fundamental") is not True


@gui
def test_a_trace_whose_detection_never_ran_stays_automatic(a, fw):
    """(f) [] means a deliberate nothing, never 'no information yet'.

    A channel restored from a saved session with no defaults, no pin and no
    picks holds no answer, so it stays on the automatic path.
    """
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    ch = fw._ch("Sample")
    ch["default_centers"] = []
    ch["user_centers"] = []
    ch["user_fundamental"] = None
    entry = fw._recipe_channel(ch, None, "Sample")
    assert entry["notch_centers_nm"] is None
    assert "add_fundamental" not in entry


@gui
def test_each_trace_is_cleaned_at_its_own_list(a, fw):
    """The one-snapshot-for-all-pressures behaviour is what died."""
    r20 = _rec("20 GPa", 20.0, stem="s_20p0")
    r30 = _rec("30 GPa", 30.0, stem="s_30p0")
    _load(a, fw, [r20, r30], label="20 GPa")
    fw._ch("Sample", "20 GPa")["user_centers"] = [NT_UM]
    fw._ch("Sample", "30 GPa")["user_centers"] = [NT_UM * 2.0]
    fw._commit("30 GPa")             # off screen: its committed copy answers
    kw20 = a._notch_kw("samp_c", r20)
    kw30 = a._notch_kw("samp_c", r30)
    assert kw20["notch_centers_nm"] == [NT_NM]
    assert kw30["notch_centers_nm"] == [NT_NM * 2.0]


@gui
def test_a_trace_off_screen_reads_its_committed_copy(a, fw):
    r20 = _rec("20 GPa", 20.0, stem="s_20p0")
    r30 = _rec("30 GPa", 30.0, stem="s_30p0")
    _load(a, fw, [r20, r30], label="20 GPa")
    fw._ch("Sample", "30 GPa")["user_centers"] = [NT_UM]
    fw._commit("30 GPa")
    fw._ch("Sample", "30 GPa")["user_centers"] = [NT_UM * 3.0]   # uncommitted
    rp = a._defringe_recipe(r30)
    assert rp["source"] == "committed"
    assert rp["channels"]["samp_c"]["notch_centers_nm"] == [NT_NM]


@gui
def test_a_restored_trace_asks_for_the_fundamental(a, fw):
    """State read back from a saved session holds the picks; the detector
    holds the fundamental they were picked beside."""
    r = _rec("20 GPa", 20.0, stem="s_20p0")
    r2 = _rec("30 GPa", 30.0, stem="s_30p0")
    _load(a, fw, [r, r2], label="30 GPa")
    dk = fw._dkey("20 GPa")
    fw._apply_trace_state(dk, {"chan": {"Sample": {
        "user_centers": [NT_UM * 2.0], "removed": [], "unticked": [],
        "user_fundamental": None, "widths": {}}}})
    fw._disk[dk] = fw._mem_state("20 GPa")
    kw = a._notch_kw("samp_c", r)
    assert kw["notch_centers_nm"] == [NT_NM * 2.0]
    assert kw["add_fundamental"] is True


@gui
def test_committed_default_centres_travel(a, fw):
    """Once the fundamental IS known for that trace, it travels with the
    picks and nothing has to be asked of the detector."""
    r = _rec("20 GPa", 20.0, stem="s_20p0")
    r2 = _rec("30 GPa", 30.0, stem="s_30p0")
    _load(a, fw, [r, r2], label="20 GPa")
    ch = fw._ch("Sample")
    ch["default_centers"] = [NT_UM]
    ch["user_centers"] = [NT_UM * 2.0]
    fw._commit("20 GPa")
    assert fw._disk[fw._dkey()]["chan"]["Sample"]["default_centers"] == [NT_UM]
    fw._label = "30 GPa"                      # step away
    fw._dk_cache = {}
    kw = a._notch_kw("samp_c", r)
    assert kw["notch_centers_nm"] == [NT_NM, NT_NM * 2.0]
    assert "add_fundamental" not in kw


@gui
def test_the_low_pass_travels_per_trace(a, fw):
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    fw._ch("Sample")["default_centers"] = [NT_UM]
    fw.lp_on_v["Sample"].set(True)
    fw.lp_v["Sample"].set("15")
    try:
        kw = a._notch_kw("samp_c", r)
        assert kw["lowpass"] is True
        assert kw["lp_cutoff_um"] == pytest.approx(15.0)
    finally:
        fw.lp_on_v["Sample"].set(False)


@gui
def test_the_recipe_carries_the_detection_window(a, fw):
    """The wavelength window was never carried before: the cleaning ran
    under the old module's legacy band whatever the Detection card said."""
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    fw._ch("Sample")["default_centers"] = [NT_UM]
    rp = a._defringe_recipe(r)
    assert rp["cfg"] is not None
    assert rp["cfg"].fit_wl_min_nm == pytest.approx(float(fw.wlmin_v.get()))
    assert a._notch_kw("samp_c", recipe=rp)["cfg"] is rp["cfg"]


@gui
def test_recipes_by_stem_cover_every_loaded_trace(a, fw):
    """(d) Every pressure is in the map, visited or not."""
    r20 = _rec("20 GPa", 20.0, stem="s_20p0")
    r30 = _rec("30 GPa", 30.0, stem="s_30p0")
    _load(a, fw, [r20, r30], label="20 GPa")
    fw._ch("Sample", "20 GPa")["user_centers"] = [NT_UM]
    recipes = a._defringe_recipes()
    assert set(recipes) >= {"s_20p0", "s_30p0"}
    assert recipes["s_30p0"]["source"] == "global"
    kw, bgk, sk = a._recipe_kwargs(recipes["s_20p0"])
    assert sk["notch_centers_nm"] == [NT_NM]
    assert set(kw) >= {"halfwidth_um", "nt_min_nm", "nt_max_nm", "pvalue_max"}


@gui
def test_the_worker_recipe_covers_a_stem_the_map_never_saw(a, fw):
    """A Run reduces spectra the main thread has never held."""
    r = _rec("20 GPa", 20.0, stem="s_20p0")
    _load(a, fw, [r])
    fresh = _rec("45 GPa", 45.0, stem="s_45p0")
    glob = fringe_panel.global_recipe(a.settings, fw)
    rp = a._worker_recipe({}, glob, dict(a.settings), None, fresh)
    assert rp["source"] == "global"
    assert rp["cfg"] is not None
    assert rp["channels"]["samp_c"]["notch_centers_nm"] is None


@gui
def test_recipe_provenance_is_json_types(a, fw):
    r = _rec("20 GPa", 20.0, stem="s_20p0")
    _load(a, fw, [r])
    fw._ch("Sample")["user_centers"] = [NT_UM]
    import json
    prov = a._recipe_provenance(a._defringe_recipes())
    json.dumps(prov)                          # a FringeConfig would raise
    assert prov["s_20p0"]["channels"]["samp_c"]["notch_centers_nm"] == [NT_NM]
    assert len(prov["s_20p0"]["wl_window_nm"]) == 2


@gui
def test_the_legacy_snapshot_key_is_dropped(a):
    """'Write to defringe' is retired and nothing reads its snapshot."""
    a.settings["fr_apply_centers"] = {"samp_c": {"notch_centers_nm": [NT_NM]}}
    try:
        a._migrate_apply_centers()
        assert "fr_apply_centers" not in a.settings
        assert getattr(a, "_df_legacy_centers", None) in (None, {})
    finally:
        a.settings.pop("fr_apply_centers", None)


# ===========================================================================
# 8. the master switch
# ===========================================================================
@gui
def test_df_off_leaves_the_main_plot_raw(a, fw):
    """(e) The main plot draws the record's own absorbance."""
    r = _rec("20 GPa", 20.0, stem="s_20p0")
    _ticked(a, [r], {"20 GPa"})
    keep = a.show_notch.get()
    try:
        a.show_notch.set(False)
        assert a._abs(r) is r["absorbance"]
        assert a._channel(r, "sample") is r["samp_c"]
        a.show_notch.set(True)
        assert a._abs(r) is not r["absorbance"]
    finally:
        a.show_notch.set(keep)
        a.notch_cache.clear()


@gui
def test_df_does_not_reach_the_workbench_filtered_curve(a, fw):
    """(e) The right column draws the cleaned curve
    whenever something is being filtered, as his window always does.

    df ships OFF, so gating on it meant a fresh install opened this
    workbench with no red curve at all -- next to his program, that reads as
    the low-pass doing nothing.  The switch still governs the main plot,
    which is what `_df_on` is for.
    """
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    fw._ch("Sample")["default_centers"] = [NT_UM]
    keep = a.show_notch.get()
    try:
        a.show_notch.set(True)
        assert fw._df_on() is True
        assert fw._show_clean("Sample") is True
        a.show_notch.set(False)
        assert fw._df_on() is False           # still the main plot's switch
        assert fw._show_clean("Sample") is True
    finally:
        a.show_notch.set(keep)


@gui
def test_nothing_masked_means_no_filtered_curve(a, fw):
    """With every notch off and no low-pass there is nothing to draw."""
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    ch = fw._ch("Sample")
    ch["default_centers"] = [NT_UM]
    ch["unticked"] = {NT_UM}
    keep = bool(fw.lp_on_v["Sample"].get())
    try:
        fw.lp_on_v["Sample"].set(False)
        assert fw._show_clean("Sample") is False
    finally:
        fw.lp_on_v["Sample"].set(keep)


@gui
def test_the_switch_repaints_the_workbench(a, fw):
    assert callable(getattr(fw, "on_defringe_switch", None))
    seen = []
    keep = a.show_notch.get()
    try:
        fw.on_defringe_switch = lambda: seen.append(True)
        a.show_notch.set(False)
        a._toggle_notch()
        assert seen == [True]
    finally:
        del fw.on_defringe_switch        # the class method answers again
        a.show_notch.set(keep)


@gui
def test_the_export_is_explicit_and_ignores_the_switch(a, fw, tmp_path):
    """The export cleans whatever df says, into the trace's OWN CSV.

    No standalone {stem}_absorbance_notch.csv: the columns
    join the absorbance file the reduction already writes.
    """
    import engine
    r = _rec("20 GPa", 20.0, stem="s_20p0")
    _load(a, fw, [r])
    keep = a.show_notch.get()
    try:
        a.show_notch.set(False)
        rp = a._defringe_recipe(r)
        kw, bgk, sk = a._recipe_kwargs(rp)
        cols = fringe_apply.notch_columns(r, bg_kw=bgk, s_kw=sk, **kw)
        assert cols["applied_s"] is True
        path = engine.write_absorbance_csv(
            r, str(tmp_path),
            extra=[(h, cols[h]) for h in ("Absorbance_notch",
                                          "Background_notch", "Sample_notch")])
        assert os.path.isfile(path)
        assert path.endswith("_absorbance.csv")
        assert not path.endswith("_absorbance_notch.csv")
    finally:
        a.show_notch.set(keep)


# ===========================================================================
# 9. the pass walks what is on screen, on the Run worker
# ===========================================================================
@gui
def test_the_report_walks_the_shown_traces_only(a, fw, monkeypatch):
    recs = [_rec("20 GPa", 20.0, stem="s_20p0"),
            _rec("30 GPa", 30.0, stem="s_30p0"),
            _rec("40 GPa", 40.0, stem="s_40p0")]
    _ticked(a, recs, {"30 GPa"})
    seen = []
    real = a._notch_result
    monkeypatch.setattr(a, "_notch_result",
                        lambda r: (seen.append(r["label"]), real(r))[1])
    a._defringe_report(quiet=True)
    assert seen == ["30 GPa"]


@gui
def test_the_pass_fills_only_what_is_shown(a, fw, monkeypatch):
    recs = [_rec("20 GPa", 20.0, stem="s_20p0"),
            _rec("30 GPa", 30.0, stem="s_30p0")]
    _ticked(a, recs, {"20 GPa"})
    monkeypatch.setattr(a, "_run_busy", lambda: True)   # inline branch
    done = []
    a._defringe_pass(then=lambda: done.append(True))
    assert done == [True]
    assert set(a.notch_cache) == {"20 GPa"}


@gui
def test_the_pass_runs_on_the_worker_and_hands_back(a, fw):
    """Off the drawing thread, with the Run's own progress machinery."""
    recs = [_rec("20 GPa", 20.0, stem="s_20p0")]
    _ticked(a, recs, {"20 GPa"})
    done = []
    a._defringe_pass(then=lambda: done.append(True))
    deadline = time.time() + 20.0
    while a._df_queue is not None and time.time() < deadline:
        a.root.update()
        time.sleep(0.01)
    assert a._df_queue is None
    assert done == [True]
    assert "20 GPa" in a.notch_cache
    assert a.run_btn.cget("text") == "Run"
    assert not a._run_busy()


@gui
def test_a_cancelled_pass_says_so_and_puts_the_switch_back(a, fw, monkeypatch):
    recs = [_rec("%d GPa" % p, float(p), stem="s_%d" % p)
            for p in (20, 30, 40, 50)]
    _ticked(a, recs, {r["label"] for r in recs})
    real = fringe_apply.clean_channel

    def slow(*args, **kw):                    # so Cancel lands mid-pass
        time.sleep(0.05)
        return real(*args, **kw)

    monkeypatch.setattr(fringe_apply, "clean_channel", slow)
    a.show_notch.set(True)
    try:
        a._toggle_notch()
        a._cancel_run()                       # the Escape / button path
        deadline = time.time() + 20.0
        while a._df_queue is not None and time.time() < deadline:
            a.root.update()
            time.sleep(0.01)
        assert a._df_queue is None
        assert a.show_notch.get() is False
    finally:
        a.show_notch.set(False)
        a.notch_cache.clear()


# ===========================================================================
# 10. invalidation
# ===========================================================================
@gui
def test_one_trace_s_edit_drops_one_cached_result(a, fw):
    recs = [_rec("20 GPa", 20.0, stem="s_20p0"),
            _rec("30 GPa", 30.0, stem="s_30p0")]
    _ticked(a, recs, {"20 GPa", "30 GPa"})
    for r in recs:
        a._notch_result(r)
    a._nt_cache["20 GPa"] = {"s": 1.0, "b": 1.0, "sp": 0.0, "bp": 0.0,
                             "err": None}
    a._notch_params_changed(gates=False, label="20 GPa")
    assert "20 GPa" not in a.notch_cache
    assert "30 GPa" in a.notch_cache
    assert "20 GPa" in a._nt_cache            # the gates held still
    a._notch_params_changed()
    assert a.notch_cache == {}
    assert a._nt_cache == {}


@gui
def test_a_notch_edit_reaches_the_host_for_that_trace(a, fw):
    """_invalidate is the workbench's own 'this changed' call."""
    seen = []
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    try:
        a._notch_params_changed = (lambda gates=True, label=None:
                                   seen.append((gates, label)))
        fw._invalidate(now=False)
        assert seen == [(False, "20 GPa")]
    finally:
        del a._notch_params_changed          # the class method answers again
        if fw._after is not None:            # the debounced redraw it queued
            try:
                a.root.after_cancel(fw._after)
            except Exception:
                pass
            fw._after = None


@gui
def test_a_global_low_pass_change_drops_every_cached_result(a, fw):
    """A global control reaches every trace the panel holds nothing for, so
    the whole cache goes and the main plot is redrawn."""
    seen = []
    recs = [_rec("20 GPa", 20.0, stem="s_20p0"),
            _rec("30 GPa", 30.0, stem="s_30p0")]
    _ticked(a, recs, {"20 GPa", "30 GPa"})
    _load(a, fw, recs, label="20 GPa")
    for r in recs:
        a._notch_result(r)
    assert set(a.notch_cache) == {"20 GPa", "30 GPa"}
    try:
        a._notch_params_changed = (lambda gates=True, label=None:
                                   seen.append((gates, label)))
        fw._on_lp_toggle("Sample")
        assert seen == [(False, None)]
    finally:
        del a._notch_params_changed
        if fw._after is not None:
            try:
                a.root.after_cancel(fw._after)
            except Exception:
                pass
            fw._after = None
    a._notch_params_changed(gates=False, label=None)
    assert a.notch_cache == {}


@gui
def test_the_gates_reach_every_trace_and_the_thickness_read(a, fw):
    seen = []
    r = _rec("20 GPa", 20.0)
    _load(a, fw, [r])
    try:
        a._notch_params_changed = (lambda gates=True, label=None:
                                   seen.append((gates, label)))
        fw._on_detect_var()
        fw._on_hw_var()
        assert seen == [(True, None), (True, None)]
    finally:
        del a._notch_params_changed
        if fw._after is not None:
            try:
                a.root.after_cancel(fw._after)
            except Exception:
                pass
            fw._after = None


WL = np.linspace(500.0, 900.0, 400)


# ---------------------------------------------------------------------------
# records
# ---------------------------------------------------------------------------
def _res(label, pval, absorb=None):
    """An engine-style record with real counts, or with an absorbance that is
    NaN end to end (a raw-only [S+B] trace)."""
    d = np.ones_like(WL)
    b = 1200.0 + 40.0 * np.sin(WL / 11.0)
    s = 600.0 + 20.0 * np.sin(WL / 9.0)
    if absorb is None:
        with np.errstate(divide="ignore", invalid="ignore"):
            absorb = -np.log10((s - d) / (b - d))
        absorb = np.where(np.isfinite(absorb), absorb, np.nan)
    return make_result(label, pval, wl=WL.copy(), samp=s, bg=b, dark=d,
                       absorb=absorb)


def _lp_only(wl_nm, counts, **kw):
    """What the low-pass-only path returns: a mask ran, nothing was detected.

    `applied` True with `nt_um` None is the exact pair that killed the redraw.
    Deterministic and cheap, so the test asserts on an equality rather than on
    a detector's judgement."""
    y = np.asarray(counts, float)
    return {"clean": y - 3.0, "applied": True, "pvalue": 1.0,
            "nt_um": None, "centers_nm": None}


def _lines(a):
    return {lbl: ln for ln, lbl in a._pick_map.items()}


# ===========================================================================
# 2. df ON repaints even when a channel was cleaned without a fringe
# ===========================================================================
@gui
def test_df_on_repaints_when_a_channel_has_no_detected_fringe(a, monkeypatch):
    """THE regression.  Every shown trace ends up drawn with the CLEANED
    absorbance, and the report says 'low-pass only' instead of raising."""
    recs = [_res("10.00 GPa", 10.0), _res("20.00 GPa", 20.0)]
    a._finish_run([dict(r) for r in recs], [], "r17w2")
    _plain_overlay(a)
    monkeypatch.setitem(a.settings, "fr_suppress_report", False)
    monkeypatch.setattr(fringe_apply, "clean_channel", _lp_only)
    monkeypatch.setattr(a, "_run_busy", lambda: True)   # the in-line branch
    a.notch_cache.clear()
    a.log.delete("1.0", "end")

    a.show_notch.set(True)
    a._toggle_notch()                     # must not raise, must not stall
    a._redraw_now()

    lines = _lines(a)
    assert set(lines) == {"10.00 GPa", "20.00 GPa"}
    for r in a.results:
        nr = a._notch_result(r)
        assert nr["s_applied"] is True and nr["s_nt"] is None
        assert nr["b_applied"] is True and nr["b_nt"] is None
        drawn = np.asarray(lines[r["label"]].get_ydata(), float)
        assert np.allclose(drawn, nr["absorbance"], equal_nan=True), \
            "%s is not drawn with the cleaned absorbance" % r["label"]
        assert not np.allclose(drawn, np.asarray(r["absorbance"], float),
                               equal_nan=True), \
            "%s is still drawn RAW with df on" % r["label"]

    txt = a.log.get("1.0", "end")
    assert "low-pass only" in txt or "n*t=-" in txt
    assert "Defringe report failed" not in txt
    assert "Fringe detected in" in txt          # the report ran to its end

    a.show_notch.set(False)
    a._toggle_notch()
