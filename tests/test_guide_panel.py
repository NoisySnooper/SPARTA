"""The in-app Guide panel: renderer, tags, size controls and My notes."""

import app
import pytest
import tkinter as tk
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


# ---------------------------------------------------------------- item 3 ---
def test_guide_box_follows_both_size_controls(a):
    """Both the app text size and the Guide box's own Size spinbox must
    move every tag; the prose must not be frozen to the app font."""
    import tkinter.font as tkfont
    tags = ("h", "s", "b", "i", "m")

    def sizes():
        a.root.update_idletasks()
        return dict((t, tkfont.Font(root=a.root,
                                    font=a.ref.tag_cget(t, "font")
                                    ).actual("size")) for t in tags)

    old_app, old_gear = a._body_size, a.guide_font_size.get()
    try:
        a.guide_font_size.set(9)
        a._apply_guide_font()
        a._ui_size_var.set(8)
        a._apply_ui_size()
        small = sizes()
        a._ui_size_var.set(14)
        a._apply_ui_size()
        big = sizes()
        for t in tags:
            assert big[t] > small[t], "tag %r ignores the app text size" % t

        a._ui_size_var.set(9)
        a._apply_ui_size()
        base = sizes()
        a.guide_font_size.set(16)
        a._apply_guide_font()
        zoomed = sizes()
        for t in tags:
            assert zoomed[t] > base[t], "tag %r ignores the Guide gear" % t
        # the gear is a zoom: at its factory setting the prose IS the app
        # text size
        assert a._guide_zoom() == 16 - a.GUIDE_SIZE_BASE
    finally:
        a.guide_font_size.set(old_gear)
        a._apply_guide_font()
        a._ui_size_var.set(old_app)
        a._apply_ui_size()
        quiesce(a)


# ---------------------------------------------------------------- item 8 ---
@pytest.mark.parametrize("opener,attr", [
    ("_open_interp_info", "_interp_info_win"),
    ("_open_smooth_panel", "_smooth_win"),
    ("_open_name_format", "_nf_win"),
])
def test_every_guide_box_is_styled(a, opener, attr):
    """One renderer, one tag set: bold ALL-CAPS heading in the signal
    accent, a sub-heading, body prose, an aside and mono verbatim -- on
    every guide surface app.py owns."""
    if getattr(a, attr, None) is not None:
        try:
            getattr(a, attr).destroy()
        except tk.TclError:
            pass
        setattr(a, attr, None)
    getattr(a, opener)()
    win = getattr(a, attr)
    try:
        win.geometry("+3200+100")
        try:
            win.grab_release()
        except tk.TclError:
            pass
        win.update_idletasks()
        texts = [w for w in _walk(win, []) if isinstance(w, tk.Text)]
        assert texts, "no guide text box"
        txt = texts[0]
        for t in ("h", "s", "b", "i", "m"):
            assert str(txt.tag_cget(t, "font")), \
                "%s: tag %r has no font" % (attr, t)
        assert str(txt.tag_cget("h", "foreground")) == a._signal_fg()
        assert str(txt.tag_cget("m", "foreground")) == a._code_fg()
    finally:
        win.destroy()
        setattr(a, attr, None)


def test_guide_panel_uses_the_same_renderer(a):
    for t in ("h", "s", "b", "i", "m"):
        assert str(a.ref.tag_cget(t, "font"))
    assert str(a.ref.tag_cget("h", "foreground")) == a._signal_fg()


def test_my_notes_is_the_first_launch_guide_view(a):
    """The box is a scratchpad first and a manual second, so a settings file
    with no ref_view opens on My notes; the last pick is still remembered.

    Asserted on the source, because the default is read once while the App
    is being built and this suite builds exactly one (TESTING_POLICY 1)."""
    src = open(app.__file__, encoding="utf-8").read()
    assert 'self.settings.get("ref_view", "My notes")' in src
    assert 'self.settings.get("ref_view", "Quick start")' not in src
    a.ref_kind.set("My notes")
    assert a.settings["ref_view"] == "My notes"      # the pick is remembered
    a.ref_kind.set("Quick start")
    assert a.settings["ref_view"] == "Quick start"


# ---------------------------------------------------------------------------
# guide box styling
# ---------------------------------------------------------------------------
def test_guide_segments_and_tags(a):
    segs = a._ref_segments("Quick start")
    tags = {t for t, _x in segs}
    assert "h" in tags, "headings classified"
    assert tags & {"b", "i"}, "prose classified"
    assert a.ref.tag_cget("h", "foreground"), "heading carries the accent"
    assert "bold" in str(a.ref.tag_cget("h", "font")).lower() or \
        str(a.ref.tag_cget("h", "font")), "heading font set"
    # fallback classifier on a raw block
    fb = a._guide_fallback_segments(
        "SOME HEADING\n\nplain prose line\njoins up\n\n      x = 1\n")
    kinds = [k for k, _t in fb]
    assert kinds[0] == "h" and "m" in kinds and "b" in kinds


def test_my_notes_stays_editable(a):
    prev = a.ref_kind.get()
    a.ref_kind.set("My notes")
    ROOT.update_idletasks()
    assert str(a.ref.cget("state")) == "normal"
    a.ref_kind.set(prev if prev and prev != "My notes" else "Quick start")
    ROOT.update_idletasks()
    assert str(a.ref.cget("state")) == "disabled"
