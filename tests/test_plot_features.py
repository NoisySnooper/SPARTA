"""v1.5.1 F1: the plot features of DATA > COMPARE & QUALITY and Heat map.

  * defaults: no extra artist, the trace lines carry the plain channel, and
    a CSV is the bytes engine writes;
  * reference difference and ratio: overlay, 2D stacked, smoothed, Inspect,
    the Y label, the quiet fall-back when the reference goes away;
  * the validity mask: which record, the legend entries, the majority rule;
  * the repeat spread: the band is the drawn curve plus and minus the SD;
  * the heat map: the mesh is specops.heatmap_grid, the colorbar label,
    the compression-only note, key 5;
  * every control round-trips through a preset and a session tab;
  * the analysis columns appear only when asked and hold specops' values;
  * the disabled states.

Runs against the suite's ONE shared App (tests/conftest.py).
"""
import csv
import os

import numpy as np
import pytest

import app
import engine
import specops
from conftest import (gui, make_result, offscreen, open_dialog, quiesce,
                      shared_app)

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


N = 120


def _rec(label, pval, k=0.0, reps=None, tag=None, weak=False, pstr=None):
    wl = np.linspace(450.0, 950.0, N)
    absb = 0.3 + 0.5 * np.exp(-((wl - 600.0 - 20 * k) / 40.0) ** 2) + 0.01 * k
    bg = np.full(N, 1000.0)
    if weak:
        bg[:15] = 2.0                       # weak reference light at the start
    r = make_result(label, pval, wl=wl, absorb=absb, bg=bg,
                    samp=np.full(N, 500.0), dark=np.ones(N) + 0.01 *
                    np.sin(np.arange(N)), tag=tag, pstr=pstr)
    if reps:
        rng = np.random.RandomState(int(pval * 10))
        r["rep_abs"] = np.vstack([absb + 0.02 * rng.randn(N)
                                  for _ in range(reps)])
        r["rep_ids"] = list(range(reps))
    return r


def _load(a, recs):
    a._finish_run([dict(r) for r in recs], [], "dest")


def _draw(a):
    quiesce(a)
    a._redraw_now()
    quiesce(a)


def _trace_lines(a):
    return [ln for ln in a.ax.get_lines() if ln in a._pick_map]


def _line_of(a, label):
    for ln, lab in a._pick_map.items():
        if lab == label:
            return ln
    raise KeyError(label)


def _reset(a):
    a.cmp_ref.set(app.REF_NONE)
    a.cmp_kind.set("difference")
    a.mask_on.set(False)
    a.spread_on.set(False)
    a.wf_mode.set("off")
    a.mode.set("overlay")
    a.show_smooth.set(False)
    a._sel_trace = None
    for v in a.analysis_vars.values():
        v.set(False)


@pytest.fixture
def three(a):
    recs = [_rec("Y04 S 1.00 GPa", 1.0, 0, reps=3, weak=True),
            _rec("Y04 S 2.00 GPa", 2.0, 1, weak=True),
            _rec("Y04 S 3.00 GPa", 3.0, 2, reps=2)]
    _load(a, recs)
    _reset(a)
    yield recs
    _reset(a)


# ------------------------------------------------------------- defaults ----
def test_defaults_are_off_and_registered(a):
    reg = a._preset_registry()
    for k, d in (("cmp_ref", app.REF_NONE), ("cmp_kind", "difference"),
                 ("mask_on", False), ("spread_on", False)):
        assert k in reg
        assert a._defaults[k] == d
    assert app.WF_MODES[-1] == app.HEATMAP_MODE
    assert a.root.bind("<Key-5>")
    assert a._section_cat[app.CMP_SECTION] == "Data"


def test_defaults_draw_nothing_extra(a, three):
    _draw(a)
    lines = _trace_lines(a)
    assert len(lines) == 3
    for r in three:
        assert np.allclose(_line_of(a, r["label"]).get_ydata(),
                           r["absorbance"])
    assert not a.ax.collections
    assert a.ax.get_ylabel() == a._ydata_label()


def test_defaults_csv_is_engines_bytes(a, three, tmp_path):
    for k in app.EXPORT_PRODUCT_DEFAULTS:
        a.export_products[k].set(False)
    try:
        d1, d2 = tmp_path / "app", tmp_path / "eng"
        res = a._write_final_csvs(three, str(d1))
        res2 = a._write_final_csvs(three, str(tmp_path / "app2"),
                                   analysis=a._analysis_ticks())
        assert res["columns"] == [] and res2["columns"] == []
        os.makedirs(str(d2))
        for r in three:
            p = engine.write_absorbance_csv(r, str(d2))
            nm = os.path.basename(p)
            with open(p, "rb") as f:
                want = f.read()
            for d in (d1, tmp_path / "app2"):
                with open(str(d / nm), "rb") as f:
                    assert f.read() == want
    finally:
        for k, v in app.EXPORT_PRODUCT_DEFAULTS.items():
            a.export_products[k].set(v)


# ------------------------------------------------------------ reference ----
def test_reference_difference_and_ratio_overlay(a, three):
    ref = three[1]
    a.cmp_ref.set(ref["label"])
    _draw(a)
    for r in three:
        want = specops.reference_transform(r["wl"], r["absorbance"],
                                           ref["wl"], ref["absorbance"],
                                           "difference")
        got = _line_of(a, r["label"]).get_ydata()
        assert np.allclose(got, want, equal_nan=True)
    assert np.allclose(_line_of(a, ref["label"]).get_ydata(), 0.0)
    assert "difference from" in a.ax.get_ylabel()
    assert ref["label"] in a.ax.get_ylabel()
    a.cmp_kind.set("ratio")
    _draw(a)
    assert np.allclose(_line_of(a, ref["label"]).get_ydata(), 1.0)
    r = three[0]
    want = specops.reference_transform(r["wl"], r["absorbance"], ref["wl"],
                                       ref["absorbance"], "ratio")
    assert np.allclose(_line_of(a, r["label"]).get_ydata(), want)
    assert "ratio to" in a.ax.get_ylabel()


def test_reference_stacked_and_smoothed(a, three):
    ref = three[0]
    a.cmp_ref.set(ref["label"])
    a.wf_mode.set("2D stacked")
    a.wf_auto_sep.set(False)
    a.wf_step.set("0.5")
    try:
        _draw(a)
        r = three[2]
        want = specops.reference_transform(r["wl"], r["absorbance"],
                                           ref["wl"], ref["absorbance"],
                                           "difference") + 2 * 0.5
        assert np.allclose(_line_of(a, r["label"]).get_ydata(), want)
        a.wf_mode.set("off")
        a.show_smooth.set(True)
        _draw(a)
        want = specops.reference_transform(r["wl"], a._smoothed(r),
                                           ref["wl"], a._smoothed(ref),
                                           "difference")
        assert np.allclose(_line_of(a, r["label"]).get_ydata(), want,
                           equal_nan=True)
    finally:
        a.wf_auto_sep.set(True)
        a.wf_step.set("0.2")


def test_reference_in_inspect(a, three):
    ref = three[2]
    a.cmp_ref.set(ref["label"])
    a.mode.set("inspect")
    a.inspect_p.set(three[0]["label"])
    a.ins_A.set(True)
    _draw(a)
    twins = [x for x in a.fig.axes if x is not a.ax and x.get_lines()]
    assert twins
    ln = twins[0].get_lines()[0]
    r = three[0]
    want = specops.reference_transform(r["wl"], r["absorbance"], ref["wl"],
                                       ref["absorbance"], "difference")
    assert np.allclose(ln.get_ydata(), want)
    assert ref["label"] in twins[0].get_ylabel()


def test_reference_falls_back_quietly(a, three):
    a.cmp_ref.set("gone 9.99 GPa")
    _draw(a)
    assert a.cmp_ref.get() == app.REF_NONE
    assert np.allclose(_line_of(a, three[0]["label"]).get_ydata(),
                       three[0]["absorbance"])


# ----------------------------------------------------------------- mask ----
def _mask_cols(ax):
    from matplotlib.collections import PolyCollection
    return [c for c in ax.collections if isinstance(c, PolyCollection)
            and c.get_label() in specops.REASON_NAMES]


def test_mask_majority_and_selection(a, three):
    a.mask_on.set(True)
    _draw(a)
    cols = _mask_cols(a.ax)
    # two of three traces have a weak reference at the start: majority
    assert [c.get_label() for c in cols] == ["weak reference"]
    x = three[0]["wl"]
    want = specops.mask_runs(np.arange(N) < 15, x)
    got = cols[0].get_paths()[0].vertices
    assert np.isclose(got[:, 0].min(), want[0, 0])
    assert np.isclose(got[:, 0].max(), want[0, 1])
    leg = a.ax.get_legend()
    assert leg is not None
    assert "weak reference" in [t.get_text() for t in leg.get_texts()]
    # the selected trace has no weak region: nothing to shade
    a._sel_trace = three[2]["label"]
    _draw(a)
    assert _mask_cols(a.ax) == []


def test_mask_in_inspect_uses_the_inspected_record(a, three):
    a.mask_on.set(True)
    a.mode.set("inspect")
    a.inspect_p.set(three[0]["label"])
    _draw(a)
    assert [c.get_label() for c in _mask_cols(a.ax)] == ["weak reference"]
    a.inspect_p.set(three[2]["label"])
    _draw(a)
    assert _mask_cols(a.ax) == []


# --------------------------------------------------------------- spread ----
def test_spread_band_is_curve_plus_minus_sd(a, three):
    a.spread_on.set(True)
    _draw(a)
    from matplotlib.collections import PolyCollection
    bands = [c for c in a.ax.collections if isinstance(c, PolyCollection)
             and c.get_label().startswith("_")]
    assert len(bands) == 2            # the trace with one take has none
    r = three[0]
    _m, sd, _n = specops.repeat_stats(r["rep_abs"])
    v = bands[0].get_paths()[0].vertices
    top = r["absorbance"] + sd
    assert np.isclose(v[:, 1].max(), np.nanmax(top))
    ln = _line_of(a, r["label"])
    assert bands[0].get_zorder() < ln.get_zorder()


def test_spread_disabled_states(a, three):
    a._sync_feature_states()
    assert not a._spread_check.instate(["disabled"])
    a.cmp_ref.set(three[0]["label"])
    a._sync_feature_states()
    assert a._spread_check.instate(["disabled"])
    assert "reference" in a._cmp_tips["spread"].text
    a.cmp_ref.set(app.REF_NONE)
    a.wf_mode.set("3D ridge")
    a._sync_feature_states()
    for w in (a._spread_check, a._mask_check):
        assert w.instate(["disabled"])
    assert str(a._ref_combo.cget("state")) == "disabled"
    a.wf_mode.set("off")
    a.ydata.set("sample")
    a._sync_feature_states()
    assert str(a._ref_combo.cget("state")) == "disabled"
    assert not a._mask_check.instate(["disabled"])
    a.ydata.set("absorbance")
    _load(a, [_rec("Z 1.00 GPa", 1.0), _rec("Z 2.00 GPa", 2.0)])
    a._sync_feature_states()
    assert a._spread_check.instate(["disabled"])
    assert "retakes" in a._cmp_tips["spread"].text


# ------------------------------------------------------------- heat map ----
def test_heat_map_is_the_specops_grid(a, three):
    a.wf_mode.set(app.HEATMAP_MODE)
    _draw(a)
    from matplotlib.collections import QuadMesh
    meshes = [c for c in a.ax.collections if isinstance(c, QuadMesh)]
    assert len(meshes) == 1
    px = a.canvas.get_tk_widget().winfo_width()
    nx = a._heat_nx
    assert nx == (min(app.HEATMAP_NX_MAX, px) if px > 2 else 600)
    xe, pe, Z = specops.heatmap_grid(three, x_unit="wl", nx=nx)
    got = np.ma.filled(meshes[0].get_array(), np.nan).reshape(Z.shape)
    assert np.allclose(got, Z, equal_nan=True), nx
    assert meshes[0].get_rasterized()
    assert a._last_cbar.ax.get_ylabel() == a._ydata_label()
    assert a.ax.get_ylabel() == a._vlabel()


def test_heat_map_compression_only_note(a):
    recs = [_rec("Q 1.00 GPa", 1.0, tag="C"), _rec("Q 2.00 GPa", 2.0),
            _rec("Q 1.50 GPa [D]", 1.5, tag="D")]
    _load(a, recs)
    _reset(a)
    a.dvars["Q 1.50 GPa [D]"].set(True)
    a.wf_mode.set(app.HEATMAP_MODE)
    try:
        _draw(a)
        assert "Compression branch only" in [t.get_text()
                                             for t in a.ax.texts]
        assert a._heat_mesh.get_array().size // \
            max(1, a._heat_mesh.get_coordinates().shape[1] - 1) == 2
    finally:
        _reset(a)


# ------------------------------------------------------- round trips -------
def test_controls_round_trip_preset_and_session(a, three):
    data = {"cmp_ref": three[1]["label"], "cmp_kind": "ratio",
            "mask_on": True, "spread_on": True, "wf_mode": app.HEATMAP_MODE}
    a._apply_preset_data(dict(data))
    snap = {k: v.get() for k, v in a._preset_registry().items()}
    for k, v in data.items():
        assert snap[k] == v
    _reset(a)
    a._apply_preset_data(snap)
    for k, v in data.items():
        assert a._preset_registry()[k].get() == v
    # an old preset without the keys leaves them alone
    a._apply_preset_data({"lw": 1.0})
    assert a.cmp_kind.get() == "ratio"
    a._store_active()
    a._new_session(name="other")
    assert a.cmp_ref.get() == app.REF_NONE
    assert a.mask_on.get() is False
    a._switch_session(0)
    for k, v in data.items():
        assert a._preset_registry()[k].get() == v


# ------------------------------------------------------------- export -----
def _header(path):
    with open(path, newline="", encoding="utf-8") as f:
        return next(csv.reader(f))


def _col(path, start):
    with open(path, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        h = next(rd)
        i = [j for j, x in enumerate(h) if x.startswith(start)][0]
        return np.array([float(row[i]) if row[i] else np.nan for row in rd])


def test_analysis_columns_only_when_asked(a, three, tmp_path):
    for k in app.EXPORT_PRODUCT_DEFAULTS:
        a.export_products[k].set(False)
    try:
        ref = three[1]
        # reference columns need a reference
        res = a._write_final_csvs(three, str(tmp_path / "n"),
                                  analysis=["ref_diff"])
        assert res["columns"] == []
        a.cmp_ref.set(ref["label"])
        res = a._write_final_csvs(three, str(tmp_path / "y"),
                                  analysis=list(app.ANALYSIS_COLUMN_ORDER))
        p = res["paths"][0]
        h = _header(p)
        assert h[:6] == list(engine.ABSORBANCE_BASE_COLUMNS)
        assert h[6] == "Absorbance_minus_ref [ref: %s]" % ref["label"]
        assert h[7] == "Absorbance_over_ref [ref: %s]" % ref["label"]
        assert h[8].startswith("Valid [ref_frac 0.01; n_sigma 3; "
                               "sat_ceiling 4]")
        assert h[9:] == list(app.REPEAT_COLUMNS)
        r = three[0]
        assert np.allclose(_col(p, "Absorbance_minus_ref"),
                           specops.reference_transform(
                               r["wl"], r["absorbance"], ref["wl"],
                               ref["absorbance"], "difference"))
        m, _rs = specops.validity_mask(r)
        assert np.array_equal(_col(p, "Valid"), m.astype(float))
        mean, sd, n = specops.repeat_stats(r["rep_abs"])
        assert np.allclose(_col(p, "Absorbance_mean"), mean)
        assert np.allclose(_col(p, "Absorbance_sd"), sd)
        assert np.array_equal(_col(p, "N_repeats"), n)
        cp = res["params"]["column_params"]["analysis"]
        assert cp["reference"] == ref["label"]
        # the dialog ticks: reference rows count only with a reference
        a.analysis_vars["ref_diff"].set(True)
        a.analysis_vars["valid"].set(True)
        assert a._analysis_ticks() == ["ref_diff", "valid"]
        a.cmp_ref.set(app.REF_NONE)
        assert a._analysis_ticks() == ["valid"]
    finally:
        for k, v in app.EXPORT_PRODUCT_DEFAULTS.items():
            a.export_products[k].set(v)


def test_export_dialog_offers_reference_rows_only_with_a_reference(a, three):
    with offscreen(a):
        win = open_dialog(a._open_export_dialog)
        try:
            rows = a._analysis_checks
            assert rows["valid"].winfo_manager()
            assert rows["repeats"].winfo_manager()
            assert not rows["ref_diff"].winfo_manager()
            a.cmp_ref.set(three[0]["label"])
            assert rows["ref_diff"].winfo_manager()
            assert rows["ref_ratio"].winfo_manager()
            a.cmp_ref.set(app.REF_NONE)
            assert not rows["ref_ratio"].winfo_manager()
        finally:
            win.destroy()
