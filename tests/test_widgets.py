"""House widgets: step and mapped comboboxes, round buttons, keyboard bindings, typed-value clamping."""

import app
import pytest
import smoothing
import tkinter as tk
from tkinter import ttk
from conftest import (by_text, gui, make_result, offscreen, quiesce, ROOT,
                      shared_app, walk)

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


# --------------------------------------------------------------- helpers ---
def _res(dac, sample, pstr, pval):
    return make_result("%s %s %.2f GPa" % (dac, sample, pval), pval, n=12,
                       dac=dac, sample=sample, pstr=pstr)


# ---------------------------------------------------------------------------
# arrows
# ---------------------------------------------------------------------------
def test_step_combo_steps_wraps_and_skips_dividers(a):
    # plain combo: the Waterfall mode row
    a.wf_mode.set("off")
    wfcb = None

    def _walk(w):
        nonlocal wfcb
        for c in w.winfo_children():
            if (isinstance(c, ttk.Combobox)
                    and str(c.cget("textvariable")) == str(a.wf_mode)):
                wfcb = wfcb or c
            _walk(c)
    _walk(ROOT)
    assert wfcb is not None
    a._step_combo(wfcb, 1)
    assert a.wf_mode.get() == "2D stacked"
    a._step_combo(wfcb, -2)          # -1 twice would redraw twice
    a._step_combo(wfcb, 1)
    a.wf_mode.set("off")
    a._step_combo(wfcb, -1)
    assert a.wf_mode.get() == wfcb.cget("values")[-1], "the list wraps"
    a.wf_mode.set("off")
    quiesce(a)

    # divider rows: a throwaway combo shaped like the theme dropdown
    v = tk.StringVar(value="A")
    cb = ttk.Combobox(ROOT, textvariable=v, state="readonly",
                      values=["A", "B", "─" * 12, "C"])
    try:
        a._step_combo(cb, 1)
        a._step_combo(cb, 1)
        assert v.get() == "C", "the divider is never landed on"
        a._step_combo(cb, 1)
        assert v.get() == "A"
    finally:
        cb.destroy()


def test_mapped_combo_arrow_syncs_canonical_var(a):
    a.wf3d_look.set("Walls + traces")
    ROOT.update_idletasks()
    lkc = None

    def _walk(w):
        nonlocal lkc
        for c in w.winfo_children():
            if isinstance(c, ttk.Combobox):
                vals = [str(x) for x in c.cget("values")]
                if vals[:2] == ["walls + traces", "walls only"]:
                    lkc = lkc or c
            _walk(c)
    _walk(ROOT)
    assert lkc is not None
    a._step_combo(lkc, 1)
    assert a.wf3d_look.get() == "Walls only", \
        "display step must reach the canonical var through to_code"
    a.wf3d_look.set("Walls + traces")
    quiesce(a)


def test_arrow_registry_complete_and_stamped(a):
    pairs = a._combo_arrow_btns
    # 42 rows x (prev, next). Every combo with spare room on its line
    # takes a pair; a call that reaches an unpacked combo registers
    # nothing, which is why the count is not the call-site count.
    # the count includes the App-font picker, Shades, the direct labels'
    # Backing, the 3D Printing shape picker and the Mark color picker.
    assert len(pairs) == 84, len(pairs)
    for b, glyph in pairs:
        assert glyph in ("chev_l", "chev_r")
        im = b.cget("image")
        if isinstance(im, (tuple, list)):
            im = im[0] if im else ""
        assert str(im), "arrow without a drawn glyph"


# ---- round-3: primaries are drawn buttons that match a real ttk.Button ----
def test_round_buttons_match_ttk_keep_the_option_api_and_take_the_keyboard(a):
    """The accent primaries are RoundButtons whose requested height equals a
    stock ttk.Button's (+-1 px), NUKE excepted - it keeps its fixed 13 pt;
    every call site that later .config()s one keeps working; and Space /
    Return activate them from a private bindtag a Tooltip cannot wipe."""
    ROOT.update_idletasks()
    ref = app.ttk.Button(ROOT, text="Reference")
    ROOT.update_idletasks()
    th = ref.winfo_reqheight()
    ref.destroy()
    assert th > 8
    for name in ("run_btn", "profile_btn", "_data_btn"):
        b = getattr(a, name)
        assert isinstance(b, app.RoundButton), name
        assert abs(b.winfo_reqheight() - th) <= 1, \
            "%s: %d vs ttk %d" % (name, b.winfo_reqheight(), th)
    assert isinstance(a.nuke_btn, app.RoundButton)
    assert a.nuke_btn._o["radius"] == a.run_btn._o["radius"]

    b = a.run_btn
    old = b["text"]
    b.config(text="Cancel", command=a._cancel_run)
    assert b["text"] == "Cancel"
    b.config(text="Run", command=a._run, state="normal")
    assert b["text"] == "Run" and b["state"] == "normal"
    b.config(state="disabled")
    assert b["state"] == "disabled"
    b.config(state="normal")
    a._update_profile_btn()
    assert a.profile_btn["text"].strip().startswith("Name format:")
    a._update_data_btn()
    assert a._data_btn["text"].strip() in ("Data table", "Hide data")
    assert b["bg"] == a._brand()["ac1"]          # per-theme triad, still
    assert b["text"] == old

    assert str(b.cget("takefocus")) == "1"
    assert app.RoundButton.TAG in b.bindtags()
    bound = set(b.bind_class(app.RoundButton.TAG))
    for seq in ("<Key-space>", "<Key-Return>", "<Enter>", "<Leave>",
                "<Button-1>", "<ButtonRelease-1>", "<FocusIn>"):
        assert seq in bound, seq
    hits = []
    oldcmd = b["command"]
    try:
        b.config(command=lambda: hits.append(1))
        assert b._ev_key(None) == "break"
        b.config(state="disabled")
        b._ev_key(None)
        assert hits == [1]                      # disabled swallows the key
    finally:
        b.config(state="normal", command=oldcmd)


def test_control_shift_tab_survives_a_tk_without_iso_keysyms(a):
    """Tk 8.6.9 (what Python 3.8.10 ships) rejects <Control-ISO_Left_Tab>,
    which must not abort App.__init__ before the window appears."""
    real = a.root.bind
    seen = []

    def fake(seq=None, *args, **kw):
        if seq == "<Control-ISO_Left_Tab>":
            seen.append(seq)
            raise tk.TclError('bad event type or keysym "ISO_Left_Tab"')
        return real(seq, *args, **kw)

    a.root.bind = fake
    try:
        a._bind_shortcuts()                  # must not raise
    finally:
        del a.root.bind
    assert seen == ["<Control-ISO_Left_Tab>"]


# ---- a readonly combobox always reads from its FIRST character -------------
def test_no_combobox_can_be_left_showing_its_value_scrolled(a):
    """"ressure (GPa)" is the bug this locks out.

    ttk leaves the entry view wherever the caret ended up, and a value
    written after build -- a preset, a session load, a relabel -- can land
    while the box is still narrow.  Two things put it back: class bindings
    on the events that move the view, and the `_pin_field_styles` self-heal
    walk, which already has every combobox in hand.
    """
    for ev in ("<<ComboboxSelected>>", "<FocusOut>", "<Map>"):
        assert a.root.bind_class("TCombobox", ev), ev

    combos = [w for w in walk(a.root) if w.winfo_class() == "TCombobox"]
    assert len(combos) > 20, len(combos)
    ro = [c for c in combos if "readonly" in str(c.cget("state"))]
    assert len(ro) > 20, "the panel is combobox-driven (DESIGN_RULES #26)"

    # scroll a handful off char 0 the way ttk's caret would, then heal
    victims = ro[:8]
    for c in victims:
        c.xview(6)
    ROOT.update_idletasks()
    a._pin_field_styles()
    ROOT.update_idletasks()
    for c in victims:
        assert c.xview()[0] == 0.0, (str(c), c.get(), c.xview())

    # and the shared helper does it for one widget, event or not
    c = victims[0]
    c.xview(6)
    ROOT.update_idletasks()
    a._combo_home(c)
    ROOT.update_idletasks()          # deferred to idle on purpose
    assert c.xview()[0] == 0.0, (c.get(), c.xview())

    # nothing in the live tree is left scrolled
    bad = [(str(c), c.get()) for c in combos if c.xview()[0] != 0.0]
    assert not bad, bad


@gui
def test_smoothing_dialog_clamps_the_point_counts(a):
    """'Window (pts)' is free text with a per-keystroke live preview; an
    absurd value must be clamped on parse rather than reaching the
    filters."""
    a._finish_run([_res("Y04", "Arch29", "12p5", 12.5)], [], "dest")
    with offscreen(a):
        before = set(str(w) for w in ROOT.winfo_children())
        a._open_smooth_panel()
        ROOT.update()
        win = [w for w in ROOT.winfo_children()
               if str(w) not in before and w.winfo_class() == "Toplevel"][-1]
        try:
            by_text(win, "Live preview").invoke()  # live trace on
            ent = None
            for w in walk(win):
                if w.winfo_class() == "TEntry":
                    v = w.cget("textvariable")
                    if v and str(win.getvar(v)) == str(
                            smoothing.DEFAULTS["density_win"]):
                        ent = w
                        break
            assert ent is not None
            ent.delete(0, "end")
            for ch in "999999999":                  # one live redraw per key
                ent.insert("end", ch)
                ROOT.update()
            assert a.smooth_params["density_win"] == app.SMOOTH_INT_BOUNDS[
                "density_win"][1]
        finally:
            by_text(win, "Cancel").invoke()
            ROOT.update()


# ---------------------------------------------------------------------------
# typed values in the Ticks group
# ---------------------------------------------------------------------------
def _fire(widget, sequence):
    """Run a widget's own binding for `sequence` without giving it the
    keyboard focus (a key event only reaches the focus window)."""
    import re
    script = widget.bind(sequence)
    assert script, sequence
    script = re.sub(r"%(.)", lambda m: str(widget) if m.group(1) == "W"
                    else "0", script)
    widget.tk.eval(script)


def test_typed_tick_label_font_and_rotation_redraw_on_return(a):
    """The two spinboxes of the Ticks group redraw from a typed value on
    Return and on leaving the box, not only from their arrows."""
    a._finish_run([_res("D", "S", "1.00", 1.0), _res("D", "S", "2.00", 2.0)],
                  [], "ticks")
    fs, rot = a._tick_spins
    for sb in (fs, rot):
        assert sb.bind("<Return>") and sb.bind("<FocusOut>")
    keep = (a.tick_fs.get(), a.xtick_rot.get(), a.mode.get(),
            a.wf_mode.get())
    try:
        a.mode.set("overlay")
        a.wf_mode.set("off")
        quiesce(a)
        a._redraw_now()
        quiesce(a)

        def size():
            return a.ax.xaxis.get_major_ticks()[0].label1.get_fontsize()
        before = size()
        fs.delete(0, "end")
        fs.insert(0, "17")
        assert a.tick_fs.get() == 17 and size() == before   # typed only
        _fire(fs, "<Return>")
        ROOT.update()
        quiesce(a)
        a._settle_now()
        assert size() == 17
        rot.delete(0, "end")
        rot.insert(0, "30")
        _fire(rot, "<FocusOut>")
        ROOT.update()
        quiesce(a)
        a._settle_now()
        assert a.ax.xaxis.get_major_ticks()[0].label1.get_rotation() == 30
    finally:
        a.tick_fs.set(keep[0])
        a.xtick_rot.set(keep[1])
        a.mode.set(keep[2])
        a.wf_mode.set(keep[3])
        quiesce(a)
