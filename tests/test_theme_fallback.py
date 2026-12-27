"""The built-in look: what SPARTA draws when sv_ttk cannot load.

The 16-theme sweep runs through the pure `fallback_look` helper with the
shared App's own palette data (no theme switch). The live part flips the
shared App onto the fallback for three themes, checks that the applied
ttk styles are exactly the helper's, that the reason is logged once, and
puts the sv_ttk look back for every later test."""

import app
import pytest
import tkinter as tk
from tkinter import ttk
from conftest import gui, offscreen, realized, shared_app

USES_APP = True
pytestmark = gui

# clam's stock greys: none may show on the built-in look's tab strip
CLAM_GREYS = {"#dcdad5", "#cfcdc8", "#bab5ab", "#9e9a91", "#eeebe7"}


@pytest.fixture(scope="module")
def a():
    return shared_app()


class _Key:
    """Stands in for theme_mode so a palette can be read without a switch."""

    def __init__(self, key):
        self.key = key

    def get(self):
        return self.key


def _look_for(a, key):
    keep = a.theme_mode
    a.theme_mode = _Key(key)
    try:
        uibg, fg, fld, _pb, _pf = a._theme_palette()
        return app.fallback_look(uibg, fg, fld, a._brand(),
                                 key == "highcontrast"), a._brand()
    finally:
        a.theme_mode = keep


CR = app._wcag


def test_every_theme_meets_the_floors(a):
    bad = []
    for key in app.THEME_LABELS:
        c, br = _look_for(a, key)
        bg, fg = c["bg"], c["fg"]
        checks = {
            # buttons
            "border on panel": CR(c["border"], bg) >= 3.0,
            "face off the panel": CR(c["face"], bg) >= 1.10,
            "text on face": CR(c["text"], c["face"]) >= 4.5,
            "text on hover": CR(c["text_hover"], c["hover"]) >= 4.5,
            "text on pressed": CR(c["text_pressed"], c["pressed"]) >= 4.5,
            "hover distinct": CR(c["hover"], c["face"]) >= 1.10,
            "pressed distinct": CR(c["pressed"], c["hover"]) >= 1.10,
            "disabled text": CR(c["dis_text"], c["dis_face"]) >= 3.0,
            "accent face is ac1": c["acc"] == br["ac1"].lower(),
            "accent text": CR(c["acc_text"], c["acc"]) >= 4.5,
            "accent hover text": CR(c["acc_text_hover"],
                                    c["acc_hover"]) >= 4.5,
            "accent pressed text": CR(c["acc_text_pressed"],
                                      c["acc_pressed"]) >= 4.5,
            "accent border on panel": CR(c["acc_border"], bg) >= 3.0,
            # tabs
            "tab ground is the panel": c["tab_bg"] == bg,
            "tab text": CR(c["tab_text"], bg) >= 4.5,
            "selected tab is ac3": c["tab_sel_text"] == br["ac3"].lower(),
            "selected tab boxed": (c["tab_sel_bg"] != bg
                                   and CR(c["tab_sel_border"], bg) >= 3.0),
            "no clam grey on tabs": not ({c["tab_bg"], c["tab_hover"],
                                          c["tab_sel_bg"]} & CLAM_GREYS),
            # fields
            "field border on panel": CR(c["fld_border"], bg) >= 3.0,
            "field text": CR(c["fld_text"], c["field"]) >= 4.5,
            "arrow on field": CR(c["arrow"], c["field"]) >= 4.5,
            "arrow on hover": CR(c["arrow"], c["arrow_hover"]) >= 4.5,
            "field focus ring": CR(c["fld_focus"], bg) >= 3.0,
            # check boxes / radios
            "indicator border": CR(c["ind_border"], bg) >= 3.0,
            "indicator mark": CR(c["ind_mark"], c["ind_on"]) >= 4.5,
            # scroll bars
            "thumb on trough": CR(c["thumb"], c["trough"]) >= 3.0,
            "scroll arrows": CR(c["thumb_arrow"], c["thumb"]) >= 4.5,
        }
        if key == "highcontrast":
            checks.update({
                "hc borders are fg": (c["border"] == fg
                                      and c["fld_border"] == fg
                                      and c["hair"] == fg),
                "hc never dims text": c["dis_text"] == fg,
            })
        bad += ["%s: %s" % (key, k) for k, ok in checks.items() if not ok]
    assert not bad, bad


def _flat(v):
    """A ttk value as one string, whether Tk hands back a list or not."""
    if isinstance(v, (tuple, list)):
        return " ".join(str(x) for x in v)
    return str(v)


def _styles_match(a, st):
    """Every configure value and state map the helper asks for is the one
    Tk now holds."""
    diffs = []
    for name, opts, maps in app.fallback_styles(a._fallback_look()):
        for k, v in opts.items():
            want = (" ".join(str(x) for x in v)
                    if isinstance(v, (tuple, list)) else str(v))
            got = a.root.tk.call("ttk::style", "configure", name, "-" + k)
            got = (" ".join(str(x) for x in got)
                   if isinstance(got, (tuple, list)) else str(got))
            if got.lower() != want.lower():
                diffs.append((name, k, got, want))
        for k, spec in maps.items():
            want = [(" ".join(s) if isinstance(s, tuple) else str(s),
                     str(v).lower()) for s, v in spec]
            got = []
            for item in st.map(name, k):
                *states, v = item
                got.append((" ".join(str(s) for s in states),
                            str(v).lower()))
            if got != want:
                diffs.append((name, "map " + k, got, want))
    return diffs


def test_live_fallback_matches_the_helper_and_reverts(a, monkeypatch,
                                                      tmp_path):
    st = ttk.Style()
    keep_theme = a.theme_mode.get()
    sv_theme = str(st.theme_use())
    assert sv_theme.startswith("sun-valley")
    sv_before = {(s, k): _flat(st.lookup(s, k)) for s, k in (
        ("TButton", "background"), ("TButton", "foreground"),
        ("TNotebook.Tab", "padding"), ("TNotebook", "background"),
        ("TEntry", "fieldbackground"))}
    err = tmp_path / "errors.log"
    log_owner = a if "_error_log_path" in a.__dict__ else app.App

    def point_logs():
        monkeypatch.setattr(app, "ERROR_LOG_PATH", str(err))
        monkeypatch.setattr(log_owner, "_error_log_path", str(err))
    point_logs()
    a._look_noted = False
    a.__dict__.setdefault("_fault_sites", set()).discard("theme library")
    log0 = a.log.get("1.0", "end-1c").count("Theme library not loaded")

    def boom(*_a, **_k):
        raise RuntimeError("no sprites")
    try:
        # 1: set_theme itself fails -> built-in look, reason logged
        monkeypatch.setattr(app.sv_ttk, "set_theme", boom)
        a.theme_mode.set("dark" if keep_theme != "dark" else "light")
        monkeypatch.undo()
        point_logs()
        # 2: the library is missing -> still the built-in look, no new line
        monkeypatch.setattr(app, "_HAVE_SVTTK", False)
        for key in ("dark", "highcontrast", "light"):
            if a.theme_mode.get() != key:
                a.theme_mode.set(key)
            else:
                a._toggle_dark()
            a.root.update_idletasks()
            assert str(st.theme_use()) == "clam"
            assert a._look_fallback is True
            diffs = _styles_match(a, st)
            assert not diffs, (key, diffs[:6])
            uibg = a._theme_palette()[0]
            for state in ((), ("selected",), ("active",)):
                tb = str(st.lookup("TNotebook.Tab", "background", state))
                assert tb.lower() not in CLAM_GREYS, (key, state, tb)
            assert str(st.lookup("TNotebook.Tab", "background")) == uibg
            assert str(st.lookup("TNotebook", "background")) == uibg
        text = a.log.get("1.0", "end-1c")
        lines = [ln for ln in text.splitlines()
                 if "Theme library not loaded" in ln]
        assert text.count("Theme library not loaded") == log0 + 1
        assert lines[-1] == ("Theme library not loaded (RuntimeError: no "
                             "sprites): using the built-in look.")
        assert "\u2014" not in lines[-1]
        assert err.read_text(encoding="utf-8").count(
            "handled at theme library") == 1
    finally:
        monkeypatch.undo()
        app._HAVE_SVTTK = True
        if a.theme_mode.get() != keep_theme:
            a.theme_mode.set(keep_theme)
        else:
            a._toggle_dark()
        a.root.update_idletasks()
        a._look_noted = False
        a.__dict__.get("_fault_sites", set()).discard("theme library")
    assert str(st.theme_use()) == sv_theme
    assert a._look_fallback is False
    sv_after = {(s, k): _flat(st.lookup(s, k)) for s, k in (
        ("TButton", "background"), ("TButton", "foreground"),
        ("TNotebook.Tab", "padding"), ("TNotebook", "background"),
        ("TEntry", "fieldbackground"))}
    assert sv_after == sv_before


def _spans(nb, y=12):
    """{tab index: width ttk gave it}, by hit-testing the strip."""
    out = {}
    for x in range(nb.winfo_width()):
        try:
            i = nb.index("@%d,%d" % (x, y))
        except tk.TclError:
            continue
        lo, hi = out.get(int(i), (x, x))
        out[int(i)] = (min(lo, x), max(hi, x))
    return {i: hi - lo + 1 for i, (lo, hi) in out.items()}


def test_fallback_tabs_get_their_natural_width(a, monkeypatch):
    """ttk squeezes a tab strip that asks for more than the notebook has,
    and a squeezed tab cuts the end off its label. The natural width of
    every tab is measured on a wide twin notebook with the same style and
    the same tabs; the live strip must give each tab at least that."""
    keep_theme = a.theme_mode.get()
    monkeypatch.setattr(app, "_HAVE_SVTTK", False)
    try:
        with realized():
            if keep_theme != "light":
                a.theme_mode.set("light")
            else:
                a._toggle_dark()
            a.root.update()
            a._tabfit_applied = None
            a._fit_tab_padding()
            a.root.update()
            assert str(ttk.Style().theme_use()) == "clam"
            nb = a.rnotebook
            live = _spans(nb)
            with offscreen(a):
                top = tk.Toplevel(a.root)
                top.geometry("2400x120")
                twin = ttk.Notebook(top)
                twin.pack(fill="both", expand=True)
                for t in nb.tabs():
                    twin.add(ttk.Frame(twin), text=nb.tab(t, "text"),
                             image=nb.tab(t, "image"),
                             compound=nb.tab(t, "compound"))
                twin.select(nb.index("current"))
                top.update()
                natural = _spans(twin)
                top.destroy()
        assert len(live) == len(natural) == len(nb.tabs())
        room = nb.winfo_width() - 8           # tabmargins 4 + 4
        assert sum(natural.values()) <= room, (natural, room)
        short = {i: (live[i], natural[i]) for i in natural
                 if live[i] < natural[i]}
        assert not short, short
    finally:
        monkeypatch.undo()
        app._HAVE_SVTTK = True
        if a.theme_mode.get() != keep_theme:
            a.theme_mode.set(keep_theme)
        else:
            a._toggle_dark()
        a.root.update_idletasks()
        a._look_noted = False
        a.__dict__.get("_fault_sites", set()).discard("theme library")
    assert str(ttk.Style().theme_use()).startswith("sun-valley")
    assert a._look_fallback is False
