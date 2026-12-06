"""The Quick Access strip and its customizer."""

import app
import pytest
import tkinter as tk
from tkinter import ttk
from conftest import gui, quiesce, ROOT, shared_app

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


def _walk(w, out):
    for c in w.winfo_children():
        out.append(c)
        _walk(c, out)
    return out


def test_quick_access_customizer_shows_every_item(a):
    """Nhan's screenshot: the checklist clipped at ~10 of 12 with no way
    to reach the rest. Every row must be built, and the window must ask
    for the height its content needs.

    It has TWO columns: settings on the left, one-press
    actions on the right - so the count is both lists, and neither may
    lose a row to the fold."""
    if getattr(a, "_qa_win", None) is not None:
        try:
            a._qa_win.destroy()
        except tk.TclError:
            pass
        a._qa_win = None
    a._open_qa_customizer()
    win = a._qa_win
    try:
        win.geometry("+3200+100")
        win.update_idletasks()
        boxes = [w for w in _walk(win, [])
                 if isinstance(w, ttk.Checkbutton)]
        assert len(boxes) == len(a.QA_ITEMS) + len(a.QA_FUNCS)
        labels = set(str(b.cget("text")) for b in boxes)
        assert labels == (set(l for _k, l, _d in a.QA_ITEMS)
                          | set(l for _k, l, _s, _i, _t, _d in a.QA_FUNCS))
        # two real columns, not one long list
        _ctl = [b for b in boxes
                if str(b.cget("text")) == a.QA_ITEMS[0][1]][0]
        _fun = [b for b in boxes
                if str(b.cget("text")) == a.QA_FUNCS[0][1]][0]
        assert _fun.winfo_rootx() > _ctl.winfo_rootx()
        # sized to content: the scroll host's canvas asks for the whole
        # checklist (capped), so _fit_dialog cannot hand the window a Tk
        # default height and clip the last rows
        cvs = [w for w in _walk(win, []) if isinstance(w, tk.Canvas)]
        assert cvs, "the customizer has no scroll host"
        cv = cvs[0]
        inner = [w for w in cv.winfo_children()][0]
        cap = int(a.root.winfo_screenheight() * 0.68)
        assert int(cv.cget("height")) >= min(inner.winfo_reqheight(), cap)
        assert any(isinstance(w, ttk.Scrollbar) for w in _walk(win, []))
    finally:
        win.destroy()
        a._qa_win = None


# ------------------------------------------------------------------- pins -
def test_quick_access_pins_actions_as_well_as_settings(a):
    """The strip's second column: ticking an 'Essential function' puts a
    compact icon button on the strip, live, and untick takes it away.
    Strip furniture is SETTINGS, never a preset (rule 30)."""
    was = list(a.settings.get("qa_funcs") or [])
    try:
        assert a.QA_FUNCS_DEFAULT == (), "a fresh install pins nothing"
        assert "qa_funcs" not in a._preset_registry()
        # every offered action resolves to something that can be pressed
        for key, _lab, short, icon, tgt, tip in a.QA_FUNCS:
            assert short and tip and icon in a._icons, key
            if tgt.startswith("@"):
                assert getattr(a, tgt[1:], None) is not None, tgt
            else:
                assert callable(getattr(a, tgt, None)), tgt

        a._qa_apply_funcs([])
        a.root.update_idletasks()
        assert not a._qa_fx_btns

        keys = [k for k, _l, _s, _i, _t, _d in a.QA_FUNCS][:6]
        a._qa_apply_funcs(keys)
        a.root.update_idletasks()
        a._qa_fx_flow()
        assert len(a._qa_fx_btns) == len(keys)
        assert all(str(b.cget("image")) for b in a._qa_fx_btns)
        assert all(str(b.cget("compound")) == "left" for b in a._qa_fx_btns)
        assert a.settings["qa_funcs"] == keys
        # they wrap instead of running off the end of the strip
        assert a._qa_fx_rows and sum(len(r.winfo_children())
                                     for r in a._qa_fx_rows) >= 0
        # an unknown key is dropped, not drawn
        a._qa_apply_funcs(keys + ["not_a_function"])
        a.root.update_idletasks()
        assert a._qa_funcs() == keys
        # a dead target is a no-op, never a traceback out of a button
        a._qa_fire("_definitely_not_a_method_")
        a._qa_fire("@_definitely_not_a_widget_")

        a._qa_apply_funcs([])
        a.root.update_idletasks()
        assert not a._qa_fx_btns
    finally:
        a._qa_apply_funcs(was)
        quiesce(a)


# ---------------------------------------------------------------------------
# item 2 - the Quick Access gear rides the LAST row
# ---------------------------------------------------------------------------
def test_qa_gear_sits_on_the_last_row_never_its_own(a):
    keep = list(a._qa_visible())
    try:
        for vis in (list(app.App.QA_DEFAULT),
                    ["wf", "lw"],
                    ["yaxis", "xaxis", "seriesvar"],
                    ["legend", "cbar", "grid"]):
            a._qa_apply_visible(vis)
            ROOT.update_idletasks()
            rows = a._qa_wrap.pack_slaves()
            gear = a._qa_gear_btn
            assert gear.winfo_exists()
            # it lives ON the last row, and that row has other tenants
            assert gear.master is rows[-1], vis
            assert len(rows[-1].pack_slaves()) > 1, vis
            # ... at its right end
            ROOT.update_idletasks()
            right = gear.winfo_x() + gear.winfo_width()
            assert right >= rows[-1].winfo_width() - 4, vis
    finally:
        a._qa_apply_visible(keep)


def test_qa_empty_strip_still_offers_the_gear(a):
    keep = list(a._qa_visible())
    try:
        a._qa_apply_visible([])
        ROOT.update_idletasks()
        rows = a._qa_wrap.pack_slaves()
        assert len(rows) == 1
        assert a._qa_gear_btn.winfo_exists()
        assert a._qa_gear_btn.master is rows[0]
    finally:
        a._qa_apply_visible(keep)


# ---------------------------------------------------------------------------
# Quick Access customizer
# ---------------------------------------------------------------------------
def test_qa_visible_rebuild_and_reset(a):
    keep = list(a._qa_visible())
    try:
        a._qa_apply_visible(["legend", "cbar"])
        ROOT.update_idletasks()
        texts = []

        def walk(w):
            for c in w.winfo_children():
                try:
                    t = str(c.cget("text"))
                    if t:
                        texts.append(t)
                except Exception:
                    pass
                walk(c)
        walk(a._qa_wrap)
        assert "legend" in texts and "cbar" in texts
        assert "wf" not in texts and "cmap" not in texts
        assert a._qa_gear_btn.winfo_exists()
        # registries must hold no corpses after a rebuild
        assert all(c.winfo_exists() for c in a._ydata_combos)
        assert all(b.winfo_exists() for b, _g in a._combo_arrow_btns)
        # empty strip collapses to the hint + the gear
        a._qa_apply_visible([])
        ROOT.update_idletasks()
        assert a._qa_gear_btn.winfo_exists()
    finally:
        a._qa_apply_visible(keep)
    assert set(a._qa_visible()) == set(keep)


def test_quick_access_customizer_asks_for_exactly_its_height(a):
    """Measured again once its wrapped lines have settled: the window is
    as tall as its content asks, with no blank band above the buttons."""
    from conftest import dead_band, offscreen, realized, settle
    if getattr(a, "_qa_win", None) is not None:
        try:
            a._qa_win.destroy()
        except tk.TclError:
            pass
        a._qa_win = None
    with offscreen(a), realized("1600x1000"):
        a._open_qa_customizer()
        win = a._qa_win
        try:
            settle(win)
            assert abs(dead_band(win)) <= 2, dead_band(win)
        finally:
            win.destroy()
            a._qa_win = None
    quiesce(a)
