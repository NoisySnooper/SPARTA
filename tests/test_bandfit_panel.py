"""The Band fit window (bandfit_panel.py) on the suite's shared App.

Opened for real and parked off-screen at +3200+100: a test run must never
flash a window at the user.
"""
import csv
import tkinter as tk

import numpy as np
import pytest

import bandfit
import bandfit_panel as bp
from conftest import ROOT, gui, make_result, offscreen, shared_app

USES_APP = True

PRESSURES = (0.0, 5.0, 10.0, 15.0)


@pytest.fixture(scope="module")
def a():
    return shared_app()


def _load(a):
    """Four traces, two bands each, a center that shifts with pressure."""
    wl = np.linspace(450.0, 1100.0, 900)
    wn = 1e7 / wl
    rng = np.random.default_rng(11)
    a.results = []
    a.trace_vars.clear()
    for p in PRESSURES:
        y = (bandfit.gaussian(wn, 11000.0 + 50.0 * p, 2400.0, 0.7)
             + bandfit.gaussian(wn, 16000.0 + 30.0 * p, 2800.0, 0.4)
             + 0.05 + rng.normal(0.0, 0.003, wl.size))
        lab = "D S %.2f GPa" % p
        a.results.append(make_result(lab, p, wl=wl, absorb=y))
        a.trace_vars[lab] = tk.BooleanVar(value=True)


def _open(a):
    with offscreen(a):
        win = bp.open_bandfit(a)
        ROOT.update_idletasks()
    view = getattr(a, bp.VIEW_ATTR)
    return win, view


def _setup(view):
    view.set_window(9500, 20500, unit="cm-1")
    view.nb_v.set("2")
    view.base_v.set("constant")


@gui
def test_opens_once_offscreen_and_fits(a):
    _load(a)
    win, view = _open(a)
    try:
        assert win.title() == "Band fit"
        assert win.geometry().endswith("+3200+100")
        # a second open raises the same window, never a twin
        assert bp.open_bandfit(a) is win
        assert [w for w in ROOT.winfo_children()
                if isinstance(w, tk.Toplevel)
                and w.title() == "Band fit"] == [win]
        # the main window stays usable: no grab
        assert win.grab_current() is None
        _setup(view)
        res = view.fit_current()
        assert res is not None and res["converged"], res["message"]
        assert len(view.tree.get_children()) == 2
        first = view.tree.item(view.tree.get_children()[0], "values")
        assert "±" in first[3]                 # center with its error
        q = view.quality.cget("text")
        assert "R²" in q and "Reduced chi-square" in q
        assert 0.5 < res["redchi"] < 2.0 and res["weighting"] == "estimated"
        # smoothed data: the note appears and redchi does not flag the fit
        view.data_v.set("smooth")
        assert view._settings()["check_redchi"] is False
        sm = view.fit_current()
        assert sm is not None
        assert "not meaningful on smoothed" in view.quality.cget("text")
        assert "within the noise" not in sm["message"]
        view.data_v.set("raw")
        # a band missing from the model is flagged
        view.nb_v.set("1")
        one = view.fit_current()
        assert one["redchi"] > 10 and not one["converged"]
        assert "within the noise" in view.status.cget("text")
        view.nb_v.set("2")
        res = view.fit_current()
        # the fit view draws the data, two bands, baseline and the fit
        labels = [l.get_label() for l in view.ax.get_lines()]
        assert {"data", "band 1", "band 2", "baseline", "fit"} <= set(labels)
        assert view.axr.get_lines()                  # residual strip
    finally:
        view.close()
    assert getattr(a, bp.WIN_ATTR) is None


@gui
def test_fit_all_table_series_view_and_save(a, tmp_path):
    _load(a)
    win, view = _open(a)
    try:
        _setup(view)
        n = view.fit_all(sync=True)
        assert n == len(PRESSURES)
        rows = view.rows()
        assert len(rows) == 2 * len(PRESSURES)
        assert [r["pressure"] for r in rows[::2]] == list(PRESSURES)
        assert all(r["converged"] for r in rows), [r["message"] for r in rows]
        for r in rows[::2]:
            want = 11000.0 + 50.0 * r["pressure"]
            assert abs(r["center_cm1"] - want) < 5 * r["center_cm1_err"] + 1
        assert len(view.tree.get_children()) == 2 * len(PRESSURES)
        assert view.view_v.get() == bp.VIEW_SERIES
        for key in ("center", "fwhm", "area", "height"):
            view.param_v.set(key)
            view.redraw()
            assert view.ax.get_ylabel()
        path = view.save_table(str(tmp_path / "bands.csv"))
        with open(path, newline="", encoding="utf-8") as fh:
            got = list(csv.reader(fh))
        assert tuple(got[0]) == bandfit.ROW_COLUMNS
        assert len(got) == 1 + 2 * len(PRESSURES)
        # picking a table row shows that trace's fit
        last = view.tree.get_children()[-1]
        view.tree.selection_set(last)
        ROOT.update()
        assert view.trace_v.get() == a.results[-1]["label"]
        assert view.view_v.get() == bp.VIEW_FIT
    finally:
        view.close()


@gui
def test_ticked_only_and_bad_input_and_units(a):
    _load(a)
    a.trace_vars[a.results[0]["label"]].set(False)
    win, view = _open(a)
    try:
        assert a.results[0]["label"] not in view._labels
        assert len(view._scope()) == len(PRESSURES) - 1
        view.ticked_v.set(False)
        view._refresh_traces()
        assert len(view._labels) == len(PRESSURES)
        # bad input is reported, never raised
        view.lo_v.set("abc")
        assert view.fit_current() is None
        assert "number" in view.status.cget("text")
        view.set_window(9500, 20500, unit="cm-1")
        view.centers_v.set("12000, 16000, 18000")
        assert view.fit_current() is None
        assert "centers" in view.status.cget("text")
        view.centers_v.set("12000, 16000")
        # a unit switch carries the typed numbers over
        view.unit_v.set("nm")
        view._on_unit()
        assert float(view.hi_v.get()) == pytest.approx(1e7 / 9500, abs=0.1)
        assert float(view.lo_v.get()) == pytest.approx(1e7 / 20500, abs=0.1)
        assert view.centers_v.get().startswith("833.3")
        view.nb_v.set("2")
        res = view.fit_current()
        assert res is not None and res["converged"], res["message"]
        assert view.axr.get_xlabel().startswith("Wavelength")
        # the plot's drag sets the window
        view._on_span(500.0, 900.0)
        assert view.lo_v.get() == "500.0" and view.hi_v.get() == "900.0"
    finally:
        view.close()


@gui
def test_no_data_says_so(a):
    a.results = []
    a.trace_vars.clear()
    win, view = _open(a)
    try:
        assert view.fit_current() is None
        assert "Run a folder" in view.status.cget("text")
        assert view.fit_all(sync=True) == 0
        assert view.save_table() is None
    finally:
        view.close()


@gui
def test_survives_a_theme_switch(a):
    _load(a)
    win, view = _open(a)
    was = a.theme_mode.get()
    try:
        _setup(view)
        view.fit_current()
        for theme in ("dark", "black", was):
            a.theme_mode.set(theme)
            ROOT.update()
            assert win.winfo_exists()
            uibg = a._theme_palette()[0]
            assert str(view.tkcanvas.cget("background")) == uibg
            face = a._mpl_colors()[0]
            from matplotlib.colors import to_hex
            assert to_hex(view.fig.get_facecolor()) == to_hex(face)
            assert view.ax.get_lines()
            # minor ticks (the log chi-square axis has them) wear the ink
            # of the major ticks
            for _ax in (view.ax, view.axr):
                for _axis in (_ax.xaxis, _ax.yaxis):
                    assert to_hex(_axis.get_minor_ticks(1)[0]
                                  .tick1line.get_color()) == to_hex(
                        _axis.get_major_ticks(1)[0].tick1line.get_color())
            # the app's own label walk reached this window's labels
            assert str(view.status.cget("background")) == uibg
    finally:
        if a.theme_mode.get() != was:
            a.theme_mode.set(was)
            ROOT.update()
        view.close()


@gui
def test_toolbar_keeps_home_pan_zoom_save(a):
    """No Back / Forward / Subplots; the four left carry an icon on the
    window's own ground in every theme."""
    _load(a)
    win, view = _open(a)
    was = a.theme_mode.get()
    try:
        assert list(view.toolbar._buttons) == list(bp.TOOLBAR_KEEP)
        for theme in ("light", "dark", "black"):
            a.theme_mode.set(theme)
            ROOT.update()
            uibg = a._theme_palette()[0]
            for name, b in view.toolbar._buttons.items():
                assert str(b.cget("image")), (theme, name)
                assert str(b.cget("background")) == uibg, (theme, name)
    finally:
        if a.theme_mode.get() != was:
            a.theme_mode.set(was)
            ROOT.update()
        view.close()