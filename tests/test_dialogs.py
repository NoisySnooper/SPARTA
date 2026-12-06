"""Dialogs and pop-ups: singletons, Escape, sizing, About, shortcuts."""

import pytest
import tkinter as tk
from conftest import (gui, kids, make_result, offscreen, open_dialog, quiesce,
                      ROOT, shared_app, toplevels)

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


class mapped(object):
    """Map the shared root OFF-SCREEN for the asserts that need real pixel
    geometry (rule 58: +3200+100, never visible), then put it back."""

    def __init__(self, root, geom="1400x860+3200+100"):
        self.root, self.geom = root, geom

    def __enter__(self):
        self.old = self.root.geometry()
        self.root.geometry(self.geom)
        self.root.deiconify()
        self.root.update_idletasks()
        self.root.update()
        return self.root

    def __exit__(self, *exc):
        self.root.withdraw()
        try:
            self.root.geometry(self.old)
        except tk.TclError:
            pass
        self.root.update_idletasks()
        return False


# ---------------------------------------------------------------------------
# singletons
# ---------------------------------------------------------------------------
def _titled(title):
    return [w for w in ROOT.winfo_children()
            if isinstance(w, tk.Toplevel) and w.winfo_exists()
            and w.title() == title]


def _res(label, pval):
    return make_result(label, pval, n=40, pstr=label.split()[0])


def _load(a, results, dest="d"):
    a._finish_run([dict(r) for r in results], [], dest)


def test_shortcuts_popup_is_a_styled_singleton(a):
    """The F1 list is a themed singleton window, not an OS messagebox, so
    its fixed-width font keeps the key column aligned."""
    import app as A
    if getattr(a, "_shortcuts_win", None) is not None:
        try:
            a._shortcuts_win.destroy()
        except tk.TclError:
            pass
        a._shortcuts_win = None
    a._show_shortcuts_popup()
    win = a._shortcuts_win
    try:
        win.geometry("+3200+100")
        win.update_idletasks()
        a._show_shortcuts_popup()               # a second F1 must not twin
        assert a._shortcuts_win is win
        txt = [w for w in _walk(win, []) if isinstance(w, tk.Text)][0]
        for t in ("h", "s", "b", "i", "m"):
            assert str(txt.tag_cget(t, "font"))
        body = txt.get("1.0", "end-1c")
        assert "KEYBOARD SHORTCUTS" in body
        assert "Ctrl+S" in body and "Esc" in body
        # the table rows are verbatim, so the key column stays aligned
        line = txt.search("Ctrl+S", "1.0")
        assert "m" in txt.tag_names(line), txt.tag_names(line)
        # ...and the closing note is prose, not a table row
        # the note is prose, not a table row
        # the agent noun is SPARTA, never "the tool"
        # The note itself is unchanged in substance and still prose.
        note = txt.search("SPARTA ignores single keys", "1.0")
        assert note, "the closing note is gone"
        assert "b" in txt.tag_names(note), txt.tag_names(note)
        assert win.winfo_toplevel() is win
        assert A.SHORTCUTS_TEXT.splitlines()[0] == "KEYBOARD SHORTCUTS"
    finally:
        win.destroy()
        a._shortcuts_win = None


# ---------------------------------------------------------------- item 9 ---
def test_about_credits(a):
    """Nhan's name, no MIT-by-permission line, and Matthew's repository as
    a second link line."""
    if getattr(a, "_about_win", None) is not None:
        try:
            a._about_win.destroy()
        except tk.TclError:
            pass
        a._about_win = None
    a._about()
    win = a._about_win
    try:
        win.geometry("+3200+100")
        win.update_idletasks()
        txt = [w for w in _walk(win, []) if isinstance(w, tk.Text)][0]
        body = txt.get("1.0", "end-1c")
        assert "Nhan Ta" in body
        assert "Nguyen Quang Ta" not in body
        assert "vendored under the MIT license" not in body
        assert ("https://github.com/matthewrdiamond/"
                "DAC-Absorption-Fringe-Analysis") in body
        assert "https://github.com/NoisySnooper/SPARTA" in body
        assert "lnk" in txt.tag_names(), "the repo lines are not links"
    finally:
        win.destroy()
        a._about_win = None


def test_about_copy_file_matches(a):
    import io
    import os
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
        __file__))), "docs", "guide_content", "ABOUT_COPY.md")
    s = io.open(p, encoding="utf-8").read()
    body = s.split("-->", 1)[-1]
    assert "Nhan Ta" in body
    assert "Nguyen Quang Ta" not in body
    assert "vendored under the MIT license" not in body
    assert "matthewrdiamond/DAC-Absorption-Fringe-Analysis" in body


# ------------------------------------------------------------------ size -
def test_a_dialog_is_never_bigger_than_the_window_it_belongs_to(a):
    """_dialog_size caps on the app window as well as the screen."""
    with mapped(a.root, "1000x700+3200+100"):
        rw, rh = a.root.winfo_width(), a.root.winfo_height()
        w, h = a._dialog_size(126, 97)
        assert w <= max(int(a._em() * 60), int(rw * 0.94)) + 2
        assert h <= max(int(a._em() * 46), int(rh * 0.94)) + 2
        # a dialog asking for less than the window keeps what it asked for
        w2, h2 = a._dialog_size(40, 30)
        assert w2 == a._em() * 40 and h2 == a._em() * 30
    # ... and a deliberately tiny window still gets a usable dialog
    with mapped(a.root, "420x320+3200+100"):
        w, h = a._dialog_size(126, 97)
        assert w >= a._em() * 60 - 2 and h >= a._em() * 46 - 2

    # and the correction only ever shrinks
    with mapped(a.root, "1400x860+3200+100"):
        win = tk.Toplevel(a.root)
        try:
            win.geometry("900x700+3200+100")
            win.minsize(300, 200)
            tk.Frame(win, width=400, height=250).pack()
            a._shrink_to_content(win)
            win.update_idletasks()
            assert win.winfo_width() <= 900 and win.winfo_height() <= 700
            assert win.winfo_width() >= 300 and win.winfo_height() >= 200
        finally:
            win.destroy()
    quiesce(a)


@pytest.mark.parametrize("opener,title", [
    ("_open_smooth_panel", "Smoothing settings (Igor 5-step)"),
    ("_about", "About"),
    ("_open_name_format", "Name format"),
    # no [?] title says 'the math'
    ("_open_interp_info", "Surface interpolation"),
])
def test_second_open_never_spawns_a_twin(a, opener, title):
    with offscreen(a):
        fn = getattr(a, opener)
        fn()
        ROOT.update_idletasks()
        fn()
        ROOT.update_idletasks()
        wins = _titled(title)
        n = len(wins)
        for w in wins:
            try:
                w.grab_release()
            except tk.TclError:
                pass
            w.destroy()
        ROOT.update_idletasks()
        assert n == 1, "%s spawned %d windows" % (opener, n)


# ---------------------------------------------------------------------------
# the [?] box
# ---------------------------------------------------------------------------
def test_interp_info_carries_the_math(a):
    with offscreen(a):
        a._open_interp_info()
        ROOT.update_idletasks()
        win = a._interp_info_win
        texts = []

        def _walk(w):
            for c in w.winfo_children():
                if isinstance(c, tk.Text):
                    texts.append(c)
                _walk(c)
        _walk(win)
        assert texts, "no text body in the [?] window"
        t = texts[0]
        body = t.get("1.0", "end")
        assert "STRAIGHT (LINEAR)" in body
        assert "SMOOTH (MONOTONE CUBIC)" in body
        # The box teaches HOW the two bridges are built, and leaves out
        # the "splines we rejected" section out of it: a guide says what
        # a control does, never why another one is absent.
        assert "STAYED HOME" not in body
        assert "41%" not in body
        assert len(t.image_names()) >= 3 or "z(p)" in body, \
            "typeset formulas or their mono fallback"
        win.destroy()
        ROOT.update_idletasks()


# ---- items 3 / 9: Escape dismisses every dialog ----------------------------
def test_escape_binding_on_every_dialog_that_grew_one(a):
    _load(a, [_res("1.00 GPa", 1.0), _res("2.00 GPa", 2.0)])
    with offscreen(a):
        for opener, args in ((a._about, ()),
                             (a._open_smooth_panel, ()),
                             (a._show_readout_table, (700.0,))):
            w = open_dialog(opener, *args)
            try:
                assert w.bind("<Escape>"), opener.__name__
            finally:
                w.destroy()


def test_escape_binding_on_name_format_and_fix(a, tmp_path):
    """The editor AND its Fix sub-dialog; Escape on the sub-dialog must
    close only the sub-dialog (the bind lives on that Toplevel)."""
    for nm in ("vis_D42_fo90_0p5_s.001", "vis_D42_fo90_0p5_bg.002"):
        (tmp_path / nm).write_text("")
    a.in_var.set(str(tmp_path))
    with offscreen(a):
        d = open_dialog(a._open_name_format)
        try:
            assert d.bind("<Escape>")
            tvs = kids(d, "Treeview")
            fixb = kids(d, "TButton", "Fix selected")
            rows = tvs[0].get_children() if tvs else []
            assert rows and fixb, "preview rows / Fix button missing"
            tvs[0].selection_set(rows[0])
            before = set(str(x) for x in d.winfo_children())
            fixb[0].invoke()
            ROOT.update_idletasks()
            fd = [x for x in d.winfo_children()
                  if str(x) not in before and x.winfo_class() == "Toplevel"]
            assert fd, "Fix sub-dialog did not open"
            assert fd[-1].bind("<Escape>")
            fd[-1].destroy()
            ROOT.update_idletasks()
            assert d.winfo_exists()     # parent survives the sub-dialog
        finally:
            try:
                d.grab_release()
            except tk.TclError:
                pass
            d.destroy()


# ---------------------------------------------------------- fit to content -
def _bar_buttons(win, names):
    return [w for w in _walk(win, [])
            if w.winfo_class() == "TButton"
            and str(w.cget("text")).strip() in names]


def test_trace_colors_opens_whole_and_its_rows_scroll(a):
    """Built to the end with a run loaded: the Clear all / Close bar lies
    inside the window, a short list shows whole and asks for exactly its
    height, and a long list scrolls inside the 90 % screen cap with the
    bar still in view."""
    from conftest import buttons_outside, dead_band, realized, settle
    from tkinter import ttk
    try:
        for n, scrolls in ((3, False), (40, True)):
            _load(a, [_res("%.2f GPa" % (i * 0.5), i * 0.5)
                      for i in range(n)])
            with offscreen(a), realized("1600x1000"):
                a._open_trace_colors()
                win = a._trace_colors_win
                try:
                    settle(win)
                    bar = _bar_buttons(win, ("Clear all", "Close"))
                    assert len(bar) == 2, n
                    wy1 = win.winfo_rooty() + win.winfo_height()
                    for b in bar:
                        assert b.winfo_ismapped(), n
                        assert b.winfo_rooty() + b.winfo_height() <= wy1, n
                    sb = [w for w in _walk(win, [])
                          if isinstance(w, ttk.Scrollbar)]
                    assert any(w.winfo_ismapped() for w in sb) == scrolls, n
                    cap = int(a.root.winfo_screenheight() * 0.9)
                    assert win.winfo_height() <= cap + 2, n
                    if not scrolls:
                        assert abs(dead_band(win)) <= 2
                        assert buttons_outside(win) == []
                finally:
                    win.destroy()
                    a._trace_colors_win = None
    finally:
        _load(a, [])
        quiesce(a)


def test_about_ends_under_its_own_last_line(a):
    """The copy box is as tall as its wrapped lines and the window as tall
    as it asks: no blank band above the buttons, no line cut off."""
    from conftest import buttons_outside, dead_band, realized, settle
    if getattr(a, "_about_win", None) is not None:
        try:
            a._about_win.destroy()
        except tk.TclError:
            pass
        a._about_win = None
    with offscreen(a), realized("1600x1000"):
        a._about()
        win = a._about_win
        try:
            settle(win)
            assert abs(dead_band(win)) <= 2, dead_band(win)
            assert buttons_outside(win) == []
            txt = [w for w in _walk(win, []) if isinstance(w, tk.Text)][0]
            assert txt.yview() == (0.0, 1.0), txt.yview()
            assert txt.get("end-2c", "end-1c").strip(), \
                "the copy ends on a blank line"
        finally:
            win.destroy()
            a._about_win = None
    quiesce(a)


def test_no_dialog_outlived_this_module():
    """Cheap tripwire: the module opens real Toplevels, and a leaked one
    would tax every later relayout in the session."""
    assert toplevels() == []
