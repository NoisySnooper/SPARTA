"""The pressure calculator dialog."""

import pressure as P
import pytest
from conftest import gui, offscreen, realized, ROOT, shared_app, walk

USES_APP = True
pytestmark = gui

L0 = 694.25


# -------------------------------------------------------------- dialog ---
def _visible_none():
    """No Toplevel may sit on the desktop: hidden, or parked at +3200."""
    import tkinter as tk
    for w in ROOT.winfo_children():
        if isinstance(w, tk.Toplevel) and w.winfo_ismapped():
            assert w.winfo_rootx() >= 3000 or \
                float(w.attributes("-alpha")) == 0.0, w


@gui
def test_dialog_live_result_copy_apply():
    import pressure_dialog as PD
    a = shared_app()
    got = []
    with offscreen(a):
        calc = PD.open_pressure_calculator(
            a, on_apply=lambda p, s, prov: got.append((p, s, prov)))
        ROOT.update_idletasks()
        _visible_none()
        win = calc.win
        assert win.title() == "Pressure calculator"
        # nothing typed: no result, Apply off, no exception
        assert calc.result is None
        assert str(calc.apply_btn.cget("state")) == "disabled"
        calc.v_lambda.set("724.13")
        assert calc.result is not None
        txt = str(calc.result_lbl.cget("text"))
        assert txt.startswith("P = 99.9") and "+/-" in txt and \
            txt.endswith("GPa")
        assert str(calc.apply_btn.cget("state")) == "normal"
        # bad typing never raises, it just blanks the result
        for bad in ("72a", "-", "", "1e999", "0", ",", "nan"):
            calc.v_lambda.set(bad)
            assert calc.result is None, bad
        calc.v_lambda.set("710,5")             # decimal comma accepted
        assert calc.result is not None
        calc.v_temp.set("900")                  # outside Ragan's range
        assert calc.result is None
        assert "outside" in str(calc.warn_lbl.cget("text"))
        calc.v_temp.set("300")
        assert calc.result is not None
        calc.v_temp.set("")
        calc.v_sigma.set("abc")
        assert calc.result is None
        calc.v_sigma.set("0.05")
        # scale switch, and the no-stated-uncertainty note
        calc.v_scale.set(P.scale_label("mao1986_hydro"))
        assert calc.result[2]["scale"] == "mao1986_hydro"
        assert "no coefficient uncertainty" in str(
            calc.warn_lbl.cget("text"))
        calc.v_scale.set(P.scale_label("ruby2020"))
        # above the calibrated range: a note, never a block
        calc.v_lambda.set("%.4f" % P.ruby_wavelength(180.0, L0))
        assert calc.result is not None
        assert "Above the range this scale was calibrated for (150 GPa)." \
            in str(calc.warn_lbl.cget("text"))
        assert str(calc.apply_btn.cget("state")) == "normal"
        calc.v_lambda.set("710,5")
        assert "Above" not in str(calc.warn_lbl.cget("text"))
        # Copy puts the exact result line on the clipboard
        line = calc.copy()
        assert ROOT.clipboard_get() == line == str(
            calc.result_lbl.cget("text"))
        # a second open raises the same window
        assert PD.open_pressure_calculator(a) is calc
        # Apply hands (P, sigma, provenance) to the callback and closes
        p, s, prov = calc.result
        calc.apply()
        assert len(got) == 1
        assert got[0][0] == p and got[0][1] == s
        assert got[0][2]["scale"] == "ruby2020"
        assert got[0][2]["lambda_nm"] == pytest.approx(710.5)
        assert not win.winfo_exists()
        # the next open remembers the fields
        calc2 = PD.open_pressure_calculator(a)
        assert calc2 is not calc and calc2.v_lambda.get() == "710,5"
        # no callback: Apply disabled, and a callback that raises keeps
        # the window open with a message
        assert str(calc2.apply_btn.cget("state")) == "disabled"
        assert calc2.apply() is None

        def boom(*_a):
            raise RuntimeError("no trace selected")
        calc2.on_apply = boom
        calc2.recompute()
        assert calc2.apply() is None
        assert calc2.win.winfo_exists()
        assert "no trace selected" in str(calc2.warn_lbl.cget("text"))
        calc2.close()


@gui
def test_dialog_never_narrower_than_content():
    import pressure_dialog as PD
    a = shared_app()
    with realized():
        with offscreen(a):
            calc = PD.open_pressure_calculator(a)
            try:
                calc.v_lambda.set("705.3")
                calc.v_temp.set("350")
                for _ in range(3):
                    ROOT.update()
                _visible_none()
                w = calc.win
                assert w.winfo_width() > 1
                assert w.winfo_reqwidth() <= w.winfo_width() + 2
                assert w.winfo_reqheight() <= w.winfo_height() + 2
            finally:
                calc.close()


@gui
def test_dialog_follows_theme_switch():
    import pressure_dialog as PD
    a = shared_app()
    was = a.theme_mode.get()
    with offscreen(a):
        calc = PD.open_pressure_calculator(a, on_apply=lambda *x: None)
        calc.v_lambda.set("705")
        try:
            for th in ("dark", "black", "light"):
                a.theme_mode.set(th)
                ROOT.update_idletasks()
                _visible_none()
                uibg = str(a._theme_palette()[0]).lower()
                assert str(calc.result_lbl.cget("bg")).lower() == uibg, th
                assert str(calc.result_lbl.cget("text")).startswith("P = ")
                # labels re-sync with the theme: none left on a stale ground
                labs = [w for w in walk(calc.win)
                        if w.winfo_class() == "Label"]
                assert labs
                for lab in labs:
                    assert str(lab.cget("bg")).lower() == uibg, (th, lab)
        finally:
            calc.close()
            a.theme_mode.set(was)
            ROOT.update_idletasks()


@gui
def test_dialog_apply_label_and_tip():
    """The program names what its callback does; the default text stays."""
    import pressure_dialog as PD
    a = shared_app()
    with offscreen(a):
        calc = PD.open_pressure_calculator(a, on_apply=lambda *x: None)
        try:
            assert str(calc.apply_btn.cget("text")) == PD.APPLY_LABEL
            assert calc.apply_tip == PD.TIP_APPLY
        finally:
            calc.close()
        calc = PD.open_pressure_calculator(
            a, on_apply=lambda *x: None, apply_label="Add to notes",
            apply_tip="Adds one line to the notes.")
        try:
            assert str(calc.apply_btn.cget("text")) == "Add to notes"
            assert calc.apply_tip == "Adds one line to the notes."
        finally:
            calc.close()
