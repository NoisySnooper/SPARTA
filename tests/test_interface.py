"""The interface: banners, simple view, busy cue and section help.

  * a Run that skipped files says so in a banner above the plot (with a
    Details list and Copy), never in a message box, and the next Run
    clears it;
  * Simple view: one switch in the Plotting Options title row, default
    Full, remembered in the settings file only; Find still finds every
    section and going to a hidden one turns on Full view;
  * the left panel's Export... button wears the primary style;
  * busy cues: a wait cursor and a status line around one blocking call,
    always given back;
  * section help: a "?" on each section header opens the Guide at that
    section's entry, and every entry exists.

Runs against the suite's ONE shared App (tests/conftest.py).
"""
import pytest
import tkinter as tk
from tkinter import ttk

import app
from conftest import (gui, make_result, offscreen, quiesce, realized,
                      shared_app, CLIPBOARD)

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


@pytest.fixture
def full_view(a):
    """Every test leaves the panel in Full view with no search typed."""
    yield
    try:
        a._ph_active = False
        a.section_search.set("")
    except tk.TclError:
        pass
    if a._simple_on():
        a.simple_view.set(False)
        a._on_simple_view()
    a.settings.pop("simple_view", None)
    quiesce(a)


def _three(tag=""):
    return [make_result("Y04 A %.2f GPa%s" % (p, tag), p) for p in
            (1.0, 2.0, 3.0)]


SKIPS = [{"raw": "vis_Y04_x_bad.001", "reason": "pressure 'x' not numeric"},
         {"raw": "README.txt", "reason": "segment is not numeric"},
         {"raw": "odd_name.002", "reason": "does not match vis_DAC_SAMPLE"}]


def _rec(a, key):
    for r in a._collapsibles:
        if r["key"] == key:
            return r
    raise KeyError(key)


# ------------------------------------------------------ skipped files ---
def test_skipped_files_raise_a_banner_not_a_message_box(a, monkeypatch):
    boxes = []
    for name in ("showwarning", "showinfo", "showerror", "askyesno"):
        monkeypatch.setattr(app.messagebox, name,
                            lambda *x, **k: boxes.append(x))
    a._finish_run(_three(), list(SKIPS), "dest")
    a.root.update_idletasks()
    assert boxes == []
    assert a.skip_banner.winfo_manager() == "pack"
    assert a.skip_banner_lbl.cget("text").strip() == "3 files were skipped."
    assert a.skip_banner_btn.cget("text") == "Details"
    # directly above the plot pane, built like the raw-only banner
    slaves = a.skip_banner.master.pack_slaves()
    assert slaves.index(a.skip_banner) < slaves.index(a._center_pw)
    assert type(a.skip_banner_btn) is type(a.raw_banner_btn)
    assert a.skip_banner_lbl.cget("font") == a.raw_banner_lbl.cget("font")
    # dismissible
    a.skip_banner_x.invoke()
    assert a.skip_banner.winfo_manager() == ""


def test_the_banner_stacks_above_the_raw_only_line(a):
    a._finish_run(_three(), list(SKIPS), "dest")
    a._show_raw_banner(2, "background")
    a.root.update_idletasks()
    slaves = a.skip_banner.master.pack_slaves()
    assert (slaves.index(a.skip_banner) < slaves.index(a.raw_banner)
            < slaves.index(a._center_pw))
    a._hide_raw_banner()
    a._hide_skip_banner()


def test_paperwork_alone_raises_no_banner_and_the_next_run_clears_it(a):
    a._finish_run(_three(), list(SKIPS), "dest")
    assert a.skip_banner.winfo_manager() == "pack"
    a._finish_run(_three(), [], "dest")
    assert a.skip_banner.winfo_manager() == ""
    a._finish_run(_three(), [{"raw": "README.txt", "reason": "x"}], "dest")
    assert a.skip_banner.winfo_manager() == ""
    # pressing Run takes the line down before the worker starts, and a
    # session switch does too
    import inspect
    src = inspect.getsource(app.App._run)
    assert src.index("_hide_skip_banner") < src.index("threading.Thread")
    for fn in (app.App._tab_load, app.App._new_session):
        assert "_hide_skip_banner" in inspect.getsource(fn)


def test_details_lists_every_skip_and_copies_it(a):
    a._finish_run(_three(), list(SKIPS), "dest")
    with offscreen(a):
        win = a._skip_banner_details()
        try:
            assert win.title() == "Skipped files"
            assert win.wm_transient()
            assert win.bind("<Escape>")
            assert a._skip_banner_details() is win      # one at a time
            body = a._skip_text.get("1.0", "end-1c").splitlines()
            assert len(body) == 3
            for s, line in zip(SKIPS, body):
                assert line.startswith(s["raw"]) and s["reason"] in line
            CLIPBOARD.text = ""
            a._skip_copy_btn.invoke()
            assert CLIPBOARD.text.splitlines() == body
            # not modal: the program keeps working behind it
            assert win.grab_current() is None
        finally:
            win.destroy()
    a._hide_skip_banner()


# --------------------------------------------------------- Simple view ---
def test_simple_view_defaults_to_full_and_lives_in_settings_only(a, full_view):
    assert a._simple_on() is False
    assert a.SIMPLE_VIEW_SECTIONS <= set(a.SECTION_ORDER)
    assert all(not r.get("hidden") for r in a._collapsibles)
    # the switch sits in the Plotting Options title row
    row = a._simple_sw.master
    assert any(isinstance(w, tk.Label) and
               w.cget("text") == "Plotting Options"
               for w in row.winfo_children())
    assert a._simple_lbl.master is row
    assert "simple_view" not in a._preset_registry()
    assert "simple_view" not in a._snapshot()
    assert "simple_view" not in str(sorted(a._capture_session("x")))


def test_simple_view_hides_and_full_view_restores_the_order(a, full_view):
    def order():
        out = {}
        for cat, fr in a._tab_frames.items():
            keys = {str(r["cont"]): r["key"] for r in a._collapsibles}
            out[cat] = [keys[str(w)] for w in fr.pack_slaves()
                        if str(w) in keys]
        return out
    before = order()
    a.simple_view.set(True)
    a._on_simple_view()
    assert a.settings["simple_view"] is True
    for r in a._collapsibles:
        kept = r["key"] in a.SIMPLE_VIEW_SECTIONS
        assert bool(r.get("hidden")) is (not kept), r["key"]
        assert (r["cont"].winfo_manager() == "pack") is kept, r["key"]
    simple = order()
    for cat, keys in before.items():
        assert simple[cat] == [k for k in keys
                               if k in a.SIMPLE_VIEW_SECTIONS], cat
    a.simple_view.set(False)
    a._on_simple_view()
    assert a.settings["simple_view"] is False
    assert order() == before


def test_find_still_finds_a_hidden_section_and_going_there_is_full(
        a, full_view):
    a.simple_view.set(True)
    a._on_simple_view()
    tick = _rec(a, "Ticks")
    assert tick["cont"].winfo_manager() == ""
    a._ph_active = False
    a.section_search.set("minor")          # a word only Ticks carries
    assert tick["cont"].winfo_manager() == "pack"
    assert not tick["collapsed"]
    assert tick["full_tag"].winfo_manager() == "pack"
    # a kept section that misses stays on screen, folded
    pm = _rec(a, "Plot mode")
    assert pm["cont"].winfo_manager() == "pack" and pm["collapsed"]
    # clearing the box folds the hidden one away again
    a.section_search.set("")
    assert tick["cont"].winfo_manager() == ""
    # Enter goes to the first hit: hidden, so Full view and its tab
    a.section_search.set("minor")
    a._find_go()
    assert a._simple_on() is False
    assert a.settings["simple_view"] is False
    assert str(a.rnotebook.tab(a.rnotebook.select(), "text")).strip() \
        == "Axes"
    assert tick["full_tag"].winfo_manager() == ""


def test_a_drag_in_simple_view_keeps_the_hidden_slots(a, full_view):
    a.simple_view.set(True)
    a._on_simple_view()
    vis = ["Limits & scale", "Axis"]           # the two kept Axes sections
    out = a._merge_hidden_order("Axes", vis)
    assert out == ["Limits & scale", "Axis", "Ticks", "Frame & grid"]
    a.simple_view.set(False)
    a._on_simple_view()
    assert a._merge_hidden_order("Axes", vis) == vis


def test_the_tour_lifts_simple_view_and_puts_it_back(a, full_view):
    import guide_tour
    a.simple_view.set(True)
    a._on_simple_view()
    assert guide_tour._lift_simple_view(a) is True
    assert all(not r.get("hidden") for r in a._collapsibles)
    assert a.settings["simple_view"] is True       # not saved as Full
    guide_tour._restore_simple_view(a)
    assert a._simple_on() is True


# -------------------------------------------------------------- Export ---
def test_export_is_the_primary_button_beside_run(a):
    b = a._export_btn
    assert isinstance(b, app.RoundButton)
    assert getattr(b, "_tier", None) == "primary"
    assert b.cget("text") == "Export…"
    assert isinstance(a._openout_btn, ttk.Button)
    assert isinstance(a.load_prev_btn, ttk.Button)
    assert isinstance(a._export_data_btn, ttk.Button)


@pytest.mark.parametrize("size", ["1024x640", "1280x800", "1600x1000"])
def test_the_run_label_is_whole_at_every_width(a, size):
    """At the minimum window Run would be clipped to "Ru"; Open output
    gives up its words instead, and wide windows keep the long label."""
    with realized(size):
        a.root.update()
        run, opn = a.run_btn, a._openout_btn
        content = run.winfo_reqwidth() - a._ttk_btn_metrics()[1]
        assert run.winfo_width() >= content
        assert run.master is a._export_btn.master is opn.master
        assert run.master.winfo_height() < 2 * run.winfo_reqheight()
        text = str(opn.cget("text"))
        if size == "1024x640":
            assert text in ("Open", "")
        else:
            assert text == "Open output"

# ---------------------------------------------------------- busy cues ---
def test_the_busy_cue_is_always_given_back(a):
    cw = a.canvas.get_tk_widget()
    root_cur = str(a.root.cget("cursor"))
    cw_cur = str(cw.cget("cursor"))
    with pytest.raises(RuntimeError):
        with a._busy_cue("Saving the figure…"):
            assert str(a.root.cget("cursor")) == "watch"
            assert str(cw.cget("cursor")) == "watch"
            assert a.status_lbl.cget("text") == "Saving the figure…"
            with a._busy_cue("inner"):              # nested: outer text
                assert a.status_lbl.cget("text") == \
                    "Saving the figure…"
            assert str(a.root.cget("cursor")) == "watch"
            raise RuntimeError("boom")
    assert str(a.root.cget("cursor")) == root_cur
    assert str(cw.cget("cursor")) == cw_cur
    assert a._busy_depth == 0
    assert a.status_lbl.cget("text") != "Saving the figure…"


@pytest.mark.parametrize("size", ["1600x1000", "1024x640"])
def test_the_status_line_drops_the_busy_text_afterwards(a, size):
    """When the cue ends the status line goes back to the normal sentence,
    wide or narrow: the busy text must not be taken for a line someone
    else wrote and kept on screen."""
    a._finish_run(_three(), [], "dest")
    quiesce(a)
    with realized(size):
        a.root.update()
        with a._busy_cue("Saving the figure…"):
            pass
        a.root.update()
        text = str(a.status_lbl.cget("text"))
        assert "Saving the figure" not in text
        assert "Saving the figure" not in a._status_source()
        assert "shown: 3/3" in text
    quiesce(a)


def test_an_export_restores_the_dialog_cursor(a, tmp_path):
    a._finish_run(_three(), [], "dest")
    with offscreen(a):
        win = a._open_export_dialog()
        try:
            a._export_dest.set(str(tmp_path))
            seen = []
            orig = a._write_final_csvs

            def spy(*x, **k):
                seen.append(str(win.cget("cursor")))
                return orig(*x, **k)
            a._write_final_csvs = spy
            try:
                assert a._export_dialog_write() is not None
            finally:
                del a._write_final_csvs
            assert seen == ["watch"]
            assert str(win.cget("cursor")) == ""
        finally:
            win.grab_release()
            win.destroy()


# -------------------------------------------------------- section help ---
def _headings(a, view):
    return set(t for tag, t in a._ref_segments(view) if tag == "h")


def test_every_section_help_target_exists_in_the_guide(a):
    import guide_tour
    guide_tour.build_fringe(a)
    keys = set(r["key"] for r in a._collapsibles)
    views = a._ref_views()
    for key, (view, heading) in a.SECTION_HELP.items():
        assert key in keys, key
        assert view in views, (key, view)
        assert heading in _headings(a, view), (key, view, heading)


def test_each_mapped_section_wears_a_question_mark(a):
    import guide_tour
    guide_tour.build_fringe(a)
    for r in a._collapsibles:
        hb = r.get("help_btn")
        if r["key"] in a.SECTION_HELP:
            assert hb is not None, r["key"]
            assert hb.master is r["caret"].master       # in the header
            assert str(hb.cget("takefocus")) == "1"      # keyboard path
            assert hb.bind("<Return>") and hb.bind("<Button-1>")
        else:
            assert hb is None, r["key"]


def test_the_question_mark_opens_the_guide_at_the_entry(a):
    keep = a.ref_kind.get()
    try:
        with realized("1600x1000"):
            rec = _rec(a, "Legend")
            was = rec["collapsed"]
            assert a._open_section_help("Legend") is True
            a.root.update_idletasks()
            assert a.ref_kind.get() == "Style tab"
            assert rec["collapsed"] == was           # the section is untouched
            top = a.ref.index("@0,0")
            line = a.ref.get(top + " linestart", top + " lineend")
            assert line == "STYLE > LEGEND"
    finally:
        a.ref_kind.set(keep)


# ------------------------------------------------- one "?" on Fringe ---
def _fringe_recs(a):
    import fringe_panel
    import guide_tour
    guide_tour.build_fringe(a)
    return [_rec(a, t) for t in fringe_panel.FRINGE_SECTIONS]


def _glyphs(a, rec):
    """The help glyphs in a section header (the app's own register)."""
    hdr = rec["caret"].master
    return [w for w in hdr.winfo_children()
            if w in getattr(a, "_help_btns", [])]


def test_every_fringe_section_wears_one_question_mark_in_the_app_slot(a):
    """One "?" per Fringe header, the app's own glyph packed exactly as
    `_group` packs it, so the theme pass re-stamps it and it stands at the
    same x as on every other tab."""
    recs = _fringe_recs(a)
    ref = _rec(a, "Axis")["help_btn"].pack_info()
    for r in recs:
        g = _glyphs(a, r)
        assert len(g) == 1, (r["key"], len(g))
        assert g[0] is r["help_btn"], r["key"]
        pi = g[0].pack_info()
        assert (pi["side"], str(pi["padx"])) == (ref["side"],
                                                 str(ref["padx"])), r["key"]
        assert str(g[0].cget("takefocus")) == "1", r["key"]
        for seq in ("<Button-1>", "<Return>", "<Key-space>"):
            assert g[0].bind(seq), (r["key"], seq)
    nb = a.rnotebook
    keep = nb.index(nb.select())
    try:
        with realized("1600x1000"):
            a._select_tab_named("Fringe")
            a.root.update_idletasks()
            a.root.update()
            xs = set(_glyphs(a, r)[0].winfo_rootx() for r in recs)
            assert len(xs) == 1, xs
    finally:
        nb.select(keep)
        a._on_tab_changed()
        quiesce(a)


def test_a_math_section_question_mark_opens_its_math_with_a_guide_link(
        a, monkeypatch):
    """Stack has a math window: its "?" opens it, and the window's foot
    carries Open in Guide (to the Stack entry) and Close.  Pressure point
    has none: its "?" opens the Guide as on the other tabs."""
    import fringe_panel
    recs = dict((r["key"], r) for r in _fringe_recs(a))
    fw = a._fringe
    calls = []
    monkeypatch.setattr(a, "_open_section_help",
                        lambda k: calls.append(k) or True)
    assert recs["Stack"]["help_btn"]._sparta_tip.text == \
        fringe_panel.INFO_TIP
    nb = a.rnotebook
    keep = nb.index(nb.select())
    try:
        with offscreen(a), realized("1600x1000"):
            a._select_tab_named("Fringe")
            a.root.update_idletasks()
            a.root.update()
            recs["Stack"]["help_btn"].event_generate("<Button-1>", x=2, y=2)
            a.root.update()
            win = fw._info
            assert win is not None and win.winfo_exists()
            assert fw._info_topic == "Stack"
            assert calls == [], "the math window, not the Guide"
            btns = [w for w in _walk_all(win)
                    if isinstance(w, ttk.Button)]
            names = [str(b.cget("text")).strip() for b in btns]
            guide = [b for b, n in zip(btns, names)
                     if n.endswith("Open in Guide")]
            assert guide and any(n.endswith("Close") for n in names), names
            guide[0].invoke()
            assert calls == ["Stack"]
            fw._close_info()
            recs["Pressure point"]["help_btn"].event_generate(
                "<Button-1>", x=2, y=2)
            a.root.update()
            assert calls == ["Stack", "Pressure point"]
            assert fw._info is None
    finally:
        fw._close_info()
        nb.select(keep)
        a._on_tab_changed()
        quiesce(a)


def _walk_all(w):
    out = []
    for c in w.winfo_children():
        out.append(c)
        out.extend(_walk_all(c))
    return out
