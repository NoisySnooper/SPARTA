"""The name format editor: chips, aliases, widths and the preview cap."""

import app
import contextlib
import engine
import json
import os
import pytest
import tkinter as tk
from conftest import (by_text, gui, kids, offscreen, open_dialog, ROOT,
                      shared_app, walk)

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


def _make_files(folder, names):
    for nm in names:
        open(os.path.join(str(folder), nm), "w").close()
    return str(folder)

_BEAMLINE_NAMES = ["vis_Y04_Arch29_12p5_bg_C.001",
                   "vis_Y04_Arch29_12p5_s_C.001",
                   "vis_Y04_Arch29_12p5_d_C.001"]


@contextlib.contextmanager
def _namefmt(a, folder, save_as=True):
    """Open the Name-format dialog off-screen on folder; save_as leaves the
    builtin profile, which is what makes the chip row appear."""
    a.in_var.set(folder)
    with offscreen(a):
        before = set(str(w) for w in ROOT.winfo_children())
        a._open_name_format()
        ROOT.update()
        d = [w for w in ROOT.winfo_children()
             if str(w) not in before and w.winfo_class() == "Toplevel"][-1]
        if save_as:
            by_text(d, "Save as…").invoke()
            ROOT.update()
        try:
            yield d
        finally:
            for step in (d.grab_release,
                         lambda: d.winfo_exists() and d.destroy()):
                try:
                    step()
                except Exception:
                    pass
            ROOT.update()
    a.in_var.set("")


def _matched_text(d):
    """The dialog's 'matched N / M files' status line."""
    out = ""
    for w in walk(d):
        try:
            t = w.cget("text")
        except Exception:
            continue
        if isinstance(t, str) and t.startswith("matched "):
            out = t
    return out


def _chip_values(d):
    for w in walk(d):
        if w.winfo_class() == "TCombobox" and "dac" in (w.cget("values") or ()):
            return list(w.cget("values")), int(w.cget("width"))
    return [], -1


# ---- the Name-format dialog follows the experiment Variable -------
def test_name_format_chips_display_map_round_trip(a, tmp_path):
    """The chip dropdowns SHOW the experiment variable's name wherever they
    show 'pressure' by default, but the stored order stays canonical and a
    profile saved under Temperature is byte-identical to one saved under
    Pressure."""
    for nm in ("vis_D42_fo90_0p5_s_c.001", "vis_D42_fo90_0p5_bg_c.002"):
        (tmp_path / nm).write_text("")
    a.in_var.set(str(tmp_path))
    orig_ask = app.simpledialog.askstring
    app.simpledialog.askstring = lambda *_a, **_k: "chipmap"

    def _shot(choice):
        a.xvar_choice.set(choice)
        with offscreen(a):
            d = open_dialog(a._open_name_format)
            try:
                # "Save as..." turns the built-in into an editable profile,
                # which is what builds the chip strip
                kids(d, "TButton", "Save as")[0].invoke()
                ROOT.update_idletasks()
                tv = kids(d, "Treeview")[0]
                heads = [tv.heading(c, "text") for c in tv.cget("columns")]
                chips = [w for w in kids(d, "TCombobox")
                         if "dac" in (w.cget("values") or ())]
                shown = [w.get() for w in chips]
                values = list(chips[0].cget("values"))
                labs = [w.cget("text") for w in kids(d, "Label")
                        if str(w.cget("text")).endswith(" decimal")]
                prof = [p for p in a._profiles()
                        if p.get("name") == "chipmap"][-1]
                blob = json.dumps(prof, sort_keys=True)
                order = list(prof.get("order", []))
            finally:
                try:
                    d.grab_release()
                except tk.TclError:
                    pass
                d.destroy()
                ROOT.update_idletasks()
                pl = a._profiles()
                pl[:] = [p for p in pl if p.get("name") != "chipmap"]
        return heads, shown, values, labs, blob, order

    try:
        p_heads, p_shown, p_vals, p_labs, p_blob, p_order = \
            _shot("Pressure (GPa)")
        t_heads, t_shown, t_vals, t_labs, t_blob, t_order = \
            _shot("Temperature (K)")
    finally:
        app.simpledialog.askstring = orig_ask
        a.xvar_choice.set("Pressure (GPa)")
        a.in_var.set("")

    canonical = ["dac", "sample", "pressure", "role", "branch", "rep"]
    # what is SHOWN follows the variable ...
    assert p_shown == canonical
    assert t_shown == ["dac", "sample", "temperature", "role", "branch", "rep"]
    assert "temperature" in t_vals and "pressure" not in t_vals
    assert (p_heads[3], t_heads[3]) == ("Pressure", "Temperature")
    assert p_labs == ["Pressure decimal"]
    assert t_labs == ["Temperature decimal"]
    # ... and everything STORED stays canonical
    assert p_order == canonical
    assert t_order == canonical
    assert p_blob == t_blob


# ------------------------------------------------------------------- names --
@gui
def test_variable_named_like_a_field_does_not_brick_the_dialog(
        a, tmp_path, monkeypatch):
    """A Variable called Sample / DAC / Branch / Rep / Role / Ignore aliased
    the pressure chip onto a REAL field name: the dropdown grew a duplicate
    option, _fcanon stored the user's 'sample' chip as 'pressure', the real
    field vanished from the order and validate_profile then refused 'Use
    this profile' with "'sample' missing from token order". The alias is
    dropped when it would shadow a field, so nothing aliases and nothing
    is blocked."""
    errs = []
    monkeypatch.setattr(app.simpledialog, "askstring", lambda *x, **k: "V")
    monkeypatch.setattr(app.messagebox, "showerror",
                        lambda *x, **k: errs.append(x))
    monkeypatch.setattr(app.messagebox, "showinfo", lambda *x, **k: None)
    folder = _make_files(tmp_path, _BEAMLINE_NAMES)
    a.xvar_choice.set(app.XVAR_CUSTOM)
    a.xvar_unit.set("u")
    for vname in ("Sample", "dac", "Branch", "REP", "Role", "ignore"):
        a.xvar_name.set(vname)
        with _namefmt(a, folder) as d:
            vals, _w = _chip_values(d)
            assert vals == list(engine.FIELD_CHOICES), vname  # no alias
            assert len(vals) == len(set(vals)), vname
            by_text(d, "Use this profile").invoke()
            ROOT.update()
            assert errs == [], vname            # committed, not refused
            assert not d.winfo_exists(), vname  # ... and the dialog closed
        assert "pressure" in a._active_profile().get("order", [])


@gui
def test_a_harmless_variable_name_still_aliases(a, tmp_path,
                                                          monkeypatch):
    """The display alias is the point of the feature: only COLLIDING names
    fall back to the canonical label."""
    monkeypatch.setattr(app.simpledialog, "askstring", lambda *x, **k: "V")
    monkeypatch.setattr(app.messagebox, "showinfo", lambda *x, **k: None)
    a.xvar_choice.set("Temperature (K)")
    with _namefmt(a, _make_files(tmp_path, _BEAMLINE_NAMES)) as d:
        vals, _w = _chip_values(d)
        assert vals == ["dac", "sample", "temperature", "role", "branch",
                        "rep", "ignore"]


@gui
def test_chip_width_is_capped(a, tmp_path, monkeypatch):
    """_FIELD_W followed the Variable name, so a 120-character name gave
    EVERY chip combobox width=120 and blew the dialog layout."""
    monkeypatch.setattr(app.simpledialog, "askstring", lambda *x, **k: "V")
    monkeypatch.setattr(app.messagebox, "showinfo", lambda *x, **k: None)
    a.xvar_choice.set(app.XVAR_CUSTOM)
    a.xvar_name.set("V" * 120)
    with _namefmt(a, _make_files(tmp_path, _BEAMLINE_NAMES)) as d:
        vals, width = _chip_values(d)
        assert vals and width == 24


# ------------------------------------------------------------------- cap ---
@gui
def test_preview_cap_is_disclosed(a, tmp_path, monkeypatch):
    """The preview parses at most 500 files, and 'matched N / 500' looked
    like the whole folder.  A small folder must say nothing extra."""
    monkeypatch.setattr(app.messagebox, "showinfo", lambda *x, **k: None)
    big = tmp_path / "big"
    big.mkdir()
    n = app.NAMEFMT_PREVIEW_CAP + 20
    _make_files(big, ["vis_Y04_Arch29_%dp5_s_C.001" % i for i in range(n)])
    with _namefmt(a, str(big), save_as=False) as d:
        lbl = _matched_text(d)
    assert lbl.startswith("matched ")
    assert "/ %d files" % app.NAMEFMT_PREVIEW_CAP in lbl
    assert "first %d of %d" % (app.NAMEFMT_PREVIEW_CAP, n) in lbl

    small = tmp_path / "small"
    small.mkdir()
    with _namefmt(a, _make_files(small, _BEAMLINE_NAMES), save_as=False) as d:
        assert _matched_text(d) == "matched 3 / 3 files"
