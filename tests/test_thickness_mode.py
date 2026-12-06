"""Thickness mode: rows, table, status line and D-list matching, through the App."""

import numpy as np
import pytest
from conftest import gui, offscreen, quiesce, ROOT, shared_app
from helpers import _mark_d, _reset_decomp

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()

# ---------------------------------------------------------------------------
# synthetic traces
# ---------------------------------------------------------------------------
WL = np.linspace(400.0, 1000.0, 1200)

NT_NM = 25_000.0                     # 25 um of optical thickness


def _fringed(amp=0.12):
    """A raw counts channel carrying one clean diamond fringe at NT_NM."""
    base = 1000.0 + 200.0 * np.exp(-((WL - 700.0) / 120.0) ** 2)
    return base * (1.0 + amp * np.cos(2 * np.pi * 2 * NT_NM / WL))


def _unfringed(seed=1):
    """A raw counts channel the Fisher gate refuses (checked below)."""
    rs = np.random.RandomState(seed)
    return 1000.0 + 0.5 * WL + rs.normal(0.0, 20.0, WL.size)


def _res(label, pval, fringe=True):
    s = _fringed() if fringe else _unfringed()
    b = _fringed(0.10) if fringe else _unfringed(2)
    d = np.ones_like(WL)
    with np.errstate(divide="ignore", invalid="ignore"):
        a = -np.log10((s - d) / (b - d))
    a[~np.isfinite(a)] = np.nan
    return {"label": label, "dac": "D1", "sample": "S1",
            "pressure_str": label.split()[0], "pressure_val": pval, "rep": 1,
            "branch_tag": None, "wl": WL.copy(), "wn": 1e7 / WL,
            "absorbance": a, "dark_c": d, "bg_c": b, "samp_c": s}


def _series():
    """Two compression traces with a fringe, one decompression trace, and
    one trace the detector will refuse."""
    return [_res("1.00 GPa", 1.0), _res("2.00 GPa", 2.0),
            _res("3.00 GPa", 3.0, fringe=False), _res("4.00 GPa", 4.0)]


def _load(a):
    a._finish_run([dict(r) for r in _series()], [], "v149")


# ---------------------------------------------------------------------------
# item 3 - no reserved blank line under the join-points row
# ---------------------------------------------------------------------------
def test_thickness_status_line_takes_its_space_back(a):
    lab = a._thick_status
    a._set_thick_status("")
    ROOT.update_idletasks()
    assert not lab.winfo_ismapped(), "an empty status line must not be packed"
    a._set_thick_status("detecting fringes in 3 trace(s)")
    ROOT.update_idletasks()
    assert lab.winfo_ismapped()
    # and it lands ABOVE the separator, not after the readout row. There
    # is no 'Advanced' fold, so the separator is always packed and the anchor is simply
    # itself again.
    sibs = lab.master.pack_slaves()
    assert sibs.index(lab) < sibs.index(a._thick_sep)
    a._set_thick_status("")
    ROOT.update_idletasks()
    assert not lab.winfo_ismapped()


# ------------------------------------------------------------------- wait -
def test_thickness_mode_says_what_it_is_waiting_for(a):
    """Thickness with nothing loaded gets a line, and gives it back on the
    way out of the mode."""
    a.mode.set("thickness")
    a._redraw_now()
    quiesce(a)
    assert "Run a folder first" in a._thick_status.cget("text")
    # packed (the tab it lives on need not be the visible one here)
    assert a._thick_status.winfo_manager() == "pack"
    a.mode.set("overlay")
    a._redraw_now()
    quiesce(a)
    assert a._thick_status.cget("text") == ""
    assert a._thick_status.winfo_manager() == ""


# ---------------------------------------------------------------------------
# Thickness plot mode
# ---------------------------------------------------------------------------
def test_thickness_rows_plot_table_and_cache(a):
    """One load, one detection pass, everything Thickness mode promises:
    the rows match the fringe detector, the gates own the cache, the
    plot breaks its line at a miss and marks it, the axis labels follow the
    Series variable, the 3D ridge cannot hijack the mode, the D branch takes
    the decompression style, and the table lists every trace."""
    from tkinter import ttk
    import tkinter as tk

    _reset_decomp(a)
    _load(a)
    _mark_d(a, [])
    rows = a._thickness_rows()
    assert [r["pressure_val"] for r, _ in rows] == [1.0, 2.0, 3.0, 4.0]
    got = {r["pressure_val"]: d["s"] for r, d in rows}
    assert got[3.0] is None                       # the refused trace
    for p in (1.0, 2.0, 4.0):
        assert got[p] is not None
        assert abs(got[p] - NT_NM * 1e-3) < 0.5

    a.mode.set("thickness")
    a.thick_S.set(True)
    a.thick_B.set(False)
    a.thick_miss.set(True)
    a.legend_on.set(True)
    a._redraw_now()
    lines = a.ax.get_lines()
    assert lines, "thickness mode drew nothing"
    ys = np.asarray(lines[0].get_ydata(), float)
    assert ys.size == 4
    assert np.isnan(ys[2])                        # the miss BREAKS the line
    assert np.isfinite(ys[[0, 1, 3]]).all()
    assert lines[0].get_marker() == "o"
    # the miss marker: a down triangle, hollow, just above the axis
    tri = [ln for ln in lines if ln.get_marker() == "v"]
    assert len(tri) == 1
    assert list(tri[0].get_xdata()) == [3.0]
    ylo, yhi = a.ax.get_ylim()
    assert ylo < float(tri[0].get_ydata()[0]) < ylo + 0.4 * (yhi - ylo)
    assert "n*t for" in a._thick_status.cget("text")
    assert "missed by the detector" in a._thick_status.cget("text")

    assert a.xlabel_v.get() == a._vlabel()
    assert "Optical thickness" in a.ylabel_v.get()

    # the 3D ridge must never hijack this mode
    a.wf_mode.set("3D ridge")
    a._redraw_now()
    assert a.ax.name != "3d"
    assert not a._wf3d_active()
    a.wf_mode.set("off")

    # the decompression branch takes the D style here too
    _mark_d(a, ["4.00 GPa"])
    a.decomp_style.set("dotted")
    a._redraw_now()
    styles = [ln.get_linestyle() for ln in a.ax.get_lines()
              if ln.get_marker() == "o"]
    assert "-" in styles and ":" in styles

    with offscreen(a):
        a._thickness_table()
        win = [w for w in ROOT.winfo_children()
               if isinstance(w, tk.Toplevel)][-1]
        win.update_idletasks()
        tv = [w for w in win.winfo_children()
              if isinstance(w, ttk.Treeview)][0]
        trows = tv.get_children()
        assert len(trows) == 4
        assert [tv.item(r, "values") for r in trows][2][2] == "-"  # the miss
        win.destroy()

    a.mode.set("overlay")
    assert a._nt_cache                    # the gates own the cache
    a._notch_params_changed()
    assert not a._nt_cache


# ---------------------------------------------------------------------------
# t as a plottable quantity
# ---------------------------------------------------------------------------
def test_t_is_supplied_per_trace_and_alpha_plots_without_guessing(a):
    """The t column is a CONSTANT column over the trace's own grid (so it
    divides a spectrum with no shape rules of its own), it is NaN on a
    trace with no confident fringe, and the alpha builtin then draws a gap
    there instead of inventing a number."""
    _reset_decomp(a)
    _load(a)
    good = next(r for r in a.results if r["pressure_val"] == 1.0)
    miss = next(r for r in a.results if r["pressure_val"] == 3.0)
    cg = a._formula_columns(good, {"t"})
    cm = a._formula_columns(miss, {"t"})
    assert cg["t"].shape == good["wl"].shape
    assert abs(float(cg["t"][0]) - NT_NM * 1e-3) < 0.5
    assert np.isnan(cm["t"]).all()
    # a formula that never mentions t must not pay for the detection
    assert "t" not in a._formula_columns(good, {"A"})

    q = next(x for x in a.quantities
             if x["name"] == "Absorption coefficient")
    a._qty_sel.set(q["key"])
    a._on_qty_row_pick()
    ROOT.update_idletasks()
    a._redraw_now()
    qmap = a._qty_map(a._shown())
    assert qmap is not None and len(qmap) == 4
    finite = {lbl: bool(np.isfinite(v).any()) for lbl, v in qmap.items()}
    assert finite["1.00 GPa"] is True
    assert finite["3.00 GPa"] is False            # NaN t -> a gap, not a guess


def test_the_dlist_match_is_nearest_unique_and_reports_what_it_missed(a):
    """Every (value, trace) pair inside the tolerance, best first, both
    sides dropping out once used -- that is what stops two listed values
    from claiming one trace between them."""
    _reset_decomp(a)
    _load(a)                       # traces at 1.0, 2.0, 3.0, 4.0
    hits, misses = a._match_dlist([2.0, 4.0])
    assert sorted(lbl for _v, lbl, _d in hits) == ["2.00 GPa", "4.00 GPa"]
    assert misses == []

    # inside the tolerance, and off by less than a hair
    hits, misses = a._match_dlist([2.02])
    assert [lbl for _v, lbl, _d in hits] == ["2.00 GPa"]
    assert hits[0][2] == pytest.approx(0.02)

    # two values that straddle ONE trace: the nearer takes it, the other
    # is reported as a miss rather than doubling up
    hits, misses = a._match_dlist([1.98, 2.03])
    assert len(hits) == 1 and hits[0][0] == 1.98
    assert misses == [2.03]

    # outside the tolerance nothing is guessed
    assert a._match_dlist([9.9]) == ([], [9.9])
    assert a._match_dlist([2.0], tol=0.0)[0] == [(2.0, "2.00 GPa", 0.0)]


def test_applying_a_dlist_moves_the_branch_and_survives_a_rebuild(a):
    """The D checkbox IS the manual branch, so one apply has to reach the
    legend tag, the Thickness plot's split and every other consumer -- and
    the stored list has to come back on the next rebuild."""
    _reset_decomp(a)
    _load(a)
    _mark_d(a, [])
    assert {r["label"]: a._branch_of(r) for r in a.results} == {
        "1.00 GPa": "C", "2.00 GPa": "C", "3.00 GPa": "C", "4.00 GPa": "C"}

    hits, misses = a._apply_dlist([2.0, 4.0], source="Arch29 D List.csv")
    assert len(hits) == 2 and misses == []
    assert a._branch_of(a.results[1]) == "D"
    assert a._branch_of(a.results[3]) == "D"
    assert a._branch_of(a.results[0]) == "C"

    # a list is silent about what it does not mention: an auto-detected _D
    # name is evidence of its own and must not be cleared
    a.dvars["1.00 GPa"].set(True)
    a._apply_dlist([2.0], announce=False)
    assert a._branch_of(a.results[0]) == "D"

    # stored per {DAC}_{Sample}, re-applied where the D vars are born
    was = a.settings.get("fr_dlists")
    try:
        _mark_d(a, [])
        a.settings["fr_dlists"] = {a._dlist_key(): {"pressures": [2.0, 4.0]}}
        a._build_trace_checks()
        ROOT.update_idletasks()
        assert a._branch_of(a.results[1]) == "D"
        assert a._branch_of(a.results[3]) == "D"
    finally:
        if was is None:
            a.settings.pop("fr_dlists", None)
        else:
            a.settings["fr_dlists"] = was
        _mark_d(a, [])
