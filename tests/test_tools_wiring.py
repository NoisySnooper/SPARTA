"""v1.5.1 tool windows and the small Compare & quality follow-ups.

  * Tools menu (top bar) and Ctrl+B / Ctrl+P open Band fit and the
    Pressure calculator, once each; Band fit with nothing loaded says so
    on the status line and opens nothing;
  * the calculator's Apply copies 'P +/- sigma GPa', adds one dated line
    to the folder notes and changes no trace's pressure;
  * Export note, the repeat-spread label, the disabled-state reason and
    the mask tooltip use the program's real words;
  * Valid and N_repeats are written as whole numbers;
  * the heat map draws the first branch with a series value.
"""
import csv
import os

import numpy as np
import pytest

import app
import notes_store
import specops
from conftest import (CLIPBOARD, ROOT, gui, make_result, offscreen, quiesce,
                      realized, shared_app, toplevels)

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


N = 60


def _rec(label, pval, tag=None, reps=None):
    wl = np.linspace(450.0, 950.0, N)
    absb = 0.3 + 0.4 * np.exp(-((wl - 620.0) / 40.0) ** 2) + 0.01 * pval
    r = make_result(label, pval, wl=wl, absorb=absb,
                    bg=np.full(N, 1000.0), samp=np.full(N, 500.0),
                    dark=np.ones(N), tag=tag)
    if reps:
        rng = np.random.RandomState(int(pval * 10))
        r["rep_abs"] = np.vstack([absb + 0.02 * rng.randn(N)
                                  for _ in range(reps)])
        r["rep_ids"] = list(range(reps))
    return r


def _load(a, recs, dest="dest"):
    a._finish_run([dict(r) for r in recs], [], dest)


@pytest.fixture
def notes_off(a):
    yield
    a._set_notes_dir(None)


# ------------------------------------------------------------ entry points
def test_shortcuts_and_menu(a):
    assert a.root.bind("<Control-b>")
    assert a.root.bind("<Control-p>")
    assert "Ctrl+B" in app.SHORTCUTS_TEXT
    assert "Ctrl+P" in app.SHORTCUTS_TEXT
    m = a._tools_menu_items()
    try:
        labels = [m.entrycget(i, "label") for i in range(m.index("end") + 1)]
        accels = [m.entrycget(i, "accelerator")
                  for i in range(m.index("end") + 1)]
    finally:
        m.destroy()
    assert labels == ["Band fit…", "Pressure calculator…"]
    assert accels == ["Ctrl+B", "Ctrl+P"]
    assert a._tools_btn.winfo_exists()
    # first item of the right-hand cluster (the Undo frame NUKE keeps clear
    # of); the brand side gains nothing
    assert a._tools_btn.master is a.undo_btn.master
    assert a._tools_btn not in a._titles_f.winfo_children()


def test_bandfit_needs_traces(a):
    before = len(toplevels())
    assert a._open_bandfit() is None
    assert len(toplevels()) == before
    assert a._status_full == app.BANDFIT_NEEDS_DATA


def test_bandfit_opens_once(a):
    _load(a, [_rec("B 1.00 GPa", 1.0), _rec("B 2.00 GPa", 2.0)])
    with offscreen(a):
        w1 = a._open_bandfit()
        a.root.update_idletasks()
        w2 = a._open_bandfit()
    assert w1 is not None and w1 is w2
    assert w1.winfo_exists()
    assert a._bandfit_win is w1
    n = sum(1 for t in toplevels() if t.title() == "Band fit")
    assert n == 1
    # a new load reaches the open window
    _load(a, [_rec("B 3.00 GPa", 3.0)])
    assert a._bandfit_view._labels == ["B 3.00 GPa"]
    w1.destroy()


def test_pressure_calc_opens_once(a):
    with offscreen(a):
        c1 = a._open_pressure_calc()
        c2 = a._open_pressure_calc()
    try:
        assert c1 is c2
        assert c1.on_apply == a._pressure_applied
        assert str(c1.apply_btn.cget("text")) == app.PRESSURE_APPLY_LABEL
        assert c1.apply_tip == app.PRESSURE_APPLY_TIP
        assert "No trace is changed" in app.PRESSURE_APPLY_TIP
        assert str(c1.apply_btn.cget("state")) != "disabled" \
            or c1.result is None
    finally:
        c1.close()
    assert a._pressure_calc is None


def test_pressure_apply_writes_notes_and_clipboard(a, tmp_path, notes_off):
    out = tmp_path / "run_absorbance"
    out.mkdir()
    (out / "D_S_1p00_absorbance.csv").write_text("Wavelength_nm\n1\n")
    recs = [_rec("P 1.00 GPa", 1.0)]
    _load(a, recs, str(out))
    assert a._notes_dir_get() == os.path.abspath(str(out))
    p_before = [r["pressure_val"] for r in a.results]
    prov = {"lambda_nm": 697.123, "scale_label": "Ruby2020 (Shen et al. "
            "2020)", "temperature_K": 300.0}
    assert a._pressure_applied(12.345, 0.067, prov) is None
    assert a.root.clipboard_get() == "12.35 +/- 0.07 GPa"
    assert CLIPBOARD.text == "12.35 +/- 0.07 GPa"         # never the real one
    text = notes_store.read(str(out))
    line = [ln for ln in text.splitlines() if "Ruby pressure" in ln]
    assert len(line) == 1
    assert line[0].endswith("Ruby pressure: R1 697.123 nm, Ruby2020 "
                            "(Shen et al. 2020), T 300 K, P = 12.35 +/- "
                            "0.07 GPa")
    assert line[0][:4].isdigit()                       # dated
    assert [r["pressure_val"] for r in a.results] == p_before


def test_pressure_line_without_temperature():
    s = app.App._pressure_note_line(5.0, 0.1, {"lambda_nm": 696.0,
                                               "scale_label": "X",
                                               "temperature_K": None})
    assert s == "Ruby pressure: R1 696.000 nm, X, P = 5.00 +/- 0.10 GPa"


def test_pressure_apply_with_no_folder(a, notes_off):
    a._set_notes_dir(None)
    a._pressure_applied(1.0, 0.1, {})
    assert a.root.clipboard_get() == "1.00 +/- 0.10 GPa"


# ---------------------------------------------------------- follow-ups a-f
def test_export_note_names_the_columns_card():
    assert app.EXPORT_SYNC_NOTE.startswith("The Columns ticks")
    assert "Analysis columns are for this export only" in \
        app.EXPORT_SYNC_NOTE


def test_spread_label_and_reasons(a):
    assert a._spread_check.cget("text") == "Show repeat spread (±1 SD)"
    tip = a.CMP_TIPS["mask"]
    for name in specops.REASON_NAMES[1:]:
        assert name in tip
    assert "missing" not in tip
    _load(a, [_rec("R 1.00 GPa", 1.0, reps=2)])
    a.ydata.set("sample")
    try:
        why = a._feature_block()
        assert why["spread"] == "Absorbance only. Set Y axis to absorbance."
    finally:
        a.ydata.set("absorbance")


def _cols(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    return rows[0], rows[1:]


def test_valid_and_n_repeats_are_whole_numbers(a, tmp_path):
    _load(a, [_rec("W 1.00 GPa", 1.0, reps=3)])
    for k in ("valid", "repeats"):
        a.analysis_vars[k].set(True)
    try:
        res = a._write_final_csvs(a.results, str(tmp_path),
                                  analysis=a._analysis_ticks())
    finally:
        for v in a.analysis_vars.values():
            v.set(False)
    head, rows = _cols(res["paths"][0])
    iv = [i for i, h in enumerate(head) if h.startswith("Valid [")][0]
    inn = head.index("N_repeats")
    assert set(r[iv] for r in rows) <= {"0", "1"}
    assert set(r[inn] for r in rows) == {"3"}
    # the float columns are untouched
    im = head.index("Absorbance_mean")
    assert all("." in r[im] or "e" in r[im] for r in rows)


def test_heat_map_falls_back_to_a_branch_with_pressure(a):
    c1, c2 = _rec("H 1.00 GPa", 1.0, tag="C"), _rec("H 2.00 GPa", 2.0,
                                                    tag="C")
    d1, d2 = _rec("H 1.50 GPa [D]", 1.5, tag="D"), _rec("H 2.50 GPa [D]",
                                                        2.5, tag="D")
    for r in (c1, c2):
        r["pressure_val"] = float("nan")
    _load(a, [c1, c2, d1, d2])
    for lab in ("H 1.50 GPa [D]", "H 2.50 GPa [D]"):
        if lab in a.dvars:
            a.dvars[lab].set(True)
    a.wf_mode.set(app.HEATMAP_MODE)
    quiesce(a)
    a._redraw_now()
    quiesce(a)
    txt = [t.get_text() for t in a.ax.texts]
    assert "Decompression branch only" in txt
    assert "No shown trace has a series value." not in txt
    assert a._heat_mesh is not None


def test_new_controls_survive_a_theme_switch(a):
    was = a.theme_mode.get()
    a.ref_kind.set("My notes")
    try:
        for mode in ("dark", "black"):
            a.theme_mode.set(mode)
            quiesce(a)
            assert a._tools_btn.winfo_exists()
            assert all(b.winfo_exists()
                       for b in a._notes_scope_btns.values())
            assert a._notes_scope_row.winfo_manager() == "pack"
    finally:
        a.theme_mode.set(was)
        quiesce(a)


def _rect(w):
    return (w.winfo_rootx(), w.winfo_rooty(),
            w.winfo_rootx() + w.winfo_width(),
            w.winfo_rooty() + w.winfo_height())


def _touch(p, q):
    """Overlapping OR touching (a shared edge counts)."""
    return p[0] <= q[2] and q[0] <= p[2] and p[1] < q[3] and q[1] < p[3]


def _bar_parts(a):
    return {"brand": a._titles_f, "nuke": a.nuke_btn, "tools": a._tools_btn,
            "undo": a.undo_btn, "redo": a.redo_btn,
            "gear": a._settings_gear_btn, "theme": a._theme_combo.master,
            "left": a.left_btn, "right": a.right_btn}


@pytest.mark.parametrize("order", ["build_then_size", "size_then_build"])
@pytest.mark.parametrize("size", ["1024x700", "1280x800", "1600x1000"])
def test_top_bar_widgets_never_touch(a, size, order):
    """Tools is the first item of the right-hand cluster, left of Undo, and
    no two top-bar widgets overlap or touch.

    size_then_build: the bar is laid out while the window is still
    unmapped, as when a window is sized before the App is built. That is
    the case where NUKE used to keep its centred place() over the cluster:
    every <Configure> came while unmapped, and none came after mapping."""
    if order == "size_then_build":
        ROOT.withdraw()
        a._nuke_place = None
        a.nuke_btn.place_configure(relx=0.5, x=0, rely=0.5, anchor="center")
        ROOT.geometry(size + "+3200+100")
        ROOT.update_idletasks()
    with realized(size):
        ROOT.update()
        parts = _bar_parts(a)
        assert a._tools_btn.master is a.undo_btn.master
        rs = dict((k, _rect(w)) for k, w in parts.items())
        assert rs["tools"][2] <= rs["undo"][0]          # left of Undo
        assert rs["brand"][2] < rs["nuke"][0]           # brand side clear
        ks = sorted(rs)
        bad = [(p, q) for i, p in enumerate(ks) for q in ks[i + 1:]
               if _touch(rs[p], rs[q])]
        assert not bad, (size, order, bad)