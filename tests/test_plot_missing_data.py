"""Missing reads: an all-NaN trace, a dash in the thickness table, inactive-tab caches."""

import numpy as np
import pytest
import warnings
from conftest import gui, make_result, shared_app

USES_APP = True
pytestmark = gui

WL = np.linspace(500.0, 900.0, 400)


@pytest.fixture(scope="module")
def a():
    return shared_app()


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


# ===========================================================================
# 4. an all-NaN trace takes no stacked label
# ===========================================================================
@gui
def test_an_all_nan_trace_takes_no_stacked_label(a):
    """np.nanmedian over an all-NaN trace warns and answers NaN, so the label
    went nowhere and every redraw printed a RuntimeWarning.  Skip the label.

    The warning count is measured against the SAME draw with the dead trace
    unticked, so an unrelated warning somewhere else in the draw cannot make
    this pass or fail by itself.
    """
    good = _res("10.00 GPa", 10.0)
    dead = _res("20.00 GPa", 20.0, absorb=np.full(WL.size, np.nan))
    a._finish_run([dict(good), dict(dead)], [], "r17w2")
    a.mode.set("overlay")
    a.ydata.set("absorbance")
    a.show_smooth.set(False)
    a.show_notch.set(False)
    a.wf_mode.set("2D stacked")
    a.wf_auto_sep.set(False)          # keep _stack_step out of the measurement
    a.wf_step.set("0.5")
    a.wf_label.set(True)

    def _draw_and_count():
        with warnings.catch_warnings(record=True) as rec:
            warnings.simplefilter("always")
            a._redraw_now()
        return sum(1 for w in rec if "All-NaN" in str(w.message))

    a.trace_vars[dead["label"]].set(False)
    base = _draw_and_count()
    a.trace_vars[dead["label"]].set(True)
    withdead = _draw_and_count()
    assert withdead <= base, \
        "the all-NaN trace still raises an All-NaN warning (%d vs %d)" \
        % (withdead, base)

    labels = [t.get_text() for t in a.ax.texts]
    assert "10.0" in labels, "the finite trace lost its stacked label"
    assert "20.0" not in labels, "the all-NaN trace was still labelled"

    a.wf_mode.set("off")
    a.wf_auto_sep.set(True)


# ===========================================================================
# 5. a workbench edit invalidates every session, not only the front one
# ===========================================================================
@gui
def test_a_workbench_edit_reaches_the_inactive_session_caches(a):
    """Every other tab holds its OWN dicts (_capture_session / _tab_load
    rebind the live names onto them), so clearing the live one reaches the
    front tab and nothing else."""
    lbl, other = "10.00 GPa", "20.00 GPa"
    a.notch_cache[lbl] = {"absorbance": None}
    a.notch_cache[other] = {"absorbance": None}
    fake = {"name": "Session 2",
            "notch_cache": {lbl: 1, other: 2},
            "smooth_cache": {lbl: 1, other: 2},
            "nt_cache": {lbl: 1, other: 2}}
    a.sessions.append(fake)
    try:
        # one trace's notch list moved, the detection gates held still
        a._notch_params_changed(gates=False, label=lbl)
        assert lbl not in a.notch_cache
        assert lbl not in fake["notch_cache"], \
            "the inactive session still holds the old cleaning"
        assert lbl not in fake["smooth_cache"]
        assert other in fake["notch_cache"], \
            "a label-scoped edit must not be a global clear"
        assert fake["nt_cache"] == {lbl: 1, other: 2}, \
            "gates=False must leave the detection cache alone"

        # a gate moved: everything goes, in every session
        a._notch_params_changed(gates=True)
        assert fake["notch_cache"] == {}
        assert fake["smooth_cache"] == {}
        assert fake["nt_cache"] == {}
    finally:
        a.sessions.remove(fake)


# ===========================================================================
# 7. the thickness table tolerates a channel with nothing detected
# ===========================================================================
@gui
def test_the_thickness_table_prints_a_dash_for_a_missing_read(a, monkeypatch):
    """The plot already broke its line at a miss; the table has to print
    something for the p-value column too."""
    r = _res("10.00 GPa", 10.0)
    a._finish_run([dict(r)], [], "r17w2")
    monkeypatch.setattr(a, "_nt_result",
                        lambda rr: {"s": None, "b": 12.5, "sp": None,
                                    "bp": 3e-5, "err": None})
    rows = a._thickness_rows()
    assert rows and len(rows) == 1
    _rec, d = rows[0]
    cells = (a._num_or_dash(d["s"], "%.3f"), a._num_or_dash(d["sp"], "%.1e"),
             a._num_or_dash(d["b"], "%.3f"), a._num_or_dash(d["bp"], "%.1e"))
    assert cells == ("-", "-", "12.500", "3.0e-05")
