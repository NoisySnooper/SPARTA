"""The thermocouple converter dialog."""

import pytest

import thermocouple as TC
from conftest import (CLIPBOARD, ROOT, gui, offscreen, quiesce, realized,
                      shared_app)

USES_APP = True
pytestmark = gui


@pytest.fixture(autouse=True)
def _forget_fields():
    """What one test typed must not reach the next test's converter."""
    yield
    a = shared_app()
    a._thermo_last = None
    a._pressure_last = None


def _visible_none():
    """No Toplevel may sit on the desktop: hidden, or parked at +3200."""
    import tkinter as tk
    for w in ROOT.winfo_children():
        if isinstance(w, tk.Toplevel) and w.winfo_ismapped():
            assert w.winfo_rootx() >= 3000 or \
                float(w.attributes("-alpha")) == 0.0, w


def test_live_result_notes_copy_and_memory():
    import thermocouple_dialog as TD
    a = shared_app()
    with offscreen(a):
        conv = TD.open_thermocouple_converter(a)
        ROOT.update_idletasks()
        _visible_none()
        try:
            assert conv.win.title() == "Thermocouple converter"
            assert TD.open_thermocouple_converter(a) is conv   # one window
            assert [str(x) for x in conv.type_box.cget("values")] == [
                "Type S (Pt-10% Rh / Pt)", "Type R (Pt-13% Rh / Pt)",
                "Type B (Pt-30% Rh / Pt-6% Rh)"]
            # nothing typed: no result, buttons off, no warning
            assert conv.result is None
            assert str(conv.result_lbl.cget("text")) == "T = --"
            assert str(conv.warn_lbl.cget("text")) == ""
            for b in (conv.use_btn, conv.copy_btn):
                assert str(b.cget("state")) == "disabled"
            conv.v_emf.set("9.587")
            r = conv.result
            assert r is not None and abs(r["T_C"] - 1000.0) < 0.2
            txt = str(conv.result_lbl.cget("text"))
            assert txt == TD.format_result(r)
            # the fit error is not the measurement's: it is on the
            # detail line, with its unit, not on the result line
            assert txt == "T = 1000.0 C = 1273.1 K", txt
            det = str(conv.detail_lbl.cget("text"))
            assert "9.5870 measured" in det and "1.874 to 11.95 mV" in det
            assert det.endswith("polynomial fit error +/- 0.01 C."), det
            for b in (conv.use_btn, conv.copy_btn):
                assert str(b.cget("state")) == "normal"
            # a cold junction moves the result by its own voltage
            conv.v_cj.set("25")
            want = TC.convert("S", 9.587, 25.0)
            assert abs(conv.result["T_C"] - want["T_C"]) < 1e-9
            # the type follows the box
            conv.v_type.set(TC.type_label("R"))
            assert conv.result["type"] == "R"
            # notes: cold junction above 250 C, type B low, out of range
            conv.v_cj.set("300")
            assert "250" in str(conv.warn_lbl.cget("text"))
            conv.v_cj.set("0")
            conv.v_type.set(TC.type_label("B"))
            conv.v_emf.set("0.1")
            assert "outside" in str(conv.warn_lbl.cget("text"))
            conv.v_emf.set("-0.05")
            assert "above about 90" in str(conv.warn_lbl.cget("text"))
            conv.v_emf.set("4.834")
            assert str(conv.warn_lbl.cget("text")) == ""
            # bad typing blanks the result and never raises
            for bad in ("4.8x", "-", "1e999", "nan", ",", ""):
                conv.v_emf.set(bad)
                assert conv.result is None, bad
                assert str(conv.result_lbl.cget("text")) == "T = --", bad
                assert str(conv.use_btn.cget("state")) == "disabled", bad
            assert "not a number" in str(conv.warn_lbl.cget("text")) or \
                str(conv.warn_lbl.cget("text")) == ""
            conv.v_emf.set("4,834")                   # decimal comma
            assert conv.result is not None
            conv.v_cj.set("abc")
            assert conv.result is None
            assert "Cold junction is not a number" in \
                str(conv.warn_lbl.cget("text"))
            conv.v_cj.set("")                          # empty: 0 C
            assert conv.result is not None
            assert conv.result["cold_junction_C"] == 0.0
            # Copy goes to the stub clipboard
            CLIPBOARD.text = ""
            got = conv.copy()
            assert got == TD.format_result(conv.result)
            assert "+/-" not in got
            assert CLIPBOARD.text == got
            assert str(conv.detail_lbl.cget("text")).endswith("Copied.")
            conv.win.event_generate("<Escape>")
        finally:
            conv.close()
    assert a._thermo_conv is None
    # the typed values come back for the session
    assert a._thermo_last == {"type": "B", "cj": "", "emf": "4,834"}
    with offscreen(a):
        conv = TD.open_thermocouple_converter(a)
        try:
            assert conv.type_key() == "B"
            assert conv.v_emf.get() == "4,834"
            assert conv.result is not None
        finally:
            conv.close()


def test_use_in_pressure_fills_the_ruby_temperature():
    import thermocouple_dialog as TD
    a = shared_app()
    # the calculator last showed another gauge: the button brings ruby
    a._pressure_last = {"gauge": "smyag", "fields": {}}
    with offscreen(a):
        conv = TD.open_thermocouple_converter(a)
        win = conv.win
        conv.v_type.set(TC.type_label("S"))
        conv.v_cj.set("0")
        conv.v_emf.set("0.646")                 # about 100 C
        t_k = conv.result["T_K"]
        calc = conv.use_in_pressure()
    try:
        assert not win.winfo_exists()
        assert a._thermo_conv is None
        assert calc is not None and a._pressure_calc is calc
        assert calc.gauge() == "ruby"
        assert calc.ruby_rows_shown()
        assert calc.v_temp.get() == "%.1f" % t_k
    finally:
        calc.close()


def test_dialog_fits_its_content_at_default_and_largest_text():
    """8 px top, one 8 px gap above the bar, the height the content asks
    for and every button inside the window, at the default text size and
    the largest the program offers, with and without a note showing."""
    import thermocouple_dialog as TD
    from conftest import buttons_outside, dead_band, settle
    a = shared_app()
    old = a._body_size
    try:
        with offscreen(a), realized("1600x1000"):
            for size in (old, 15):
                if size != a._body_size:
                    a._ui_size_var.set(size)
                    a._apply_ui_size()
                conv = TD.open_thermocouple_converter(a)
                win = conv.win
                try:
                    for typ, emf in (("S", ""), ("S", "9.587"),
                                     ("B", "0.1")):
                        conv.v_type.set(TC.type_label(typ))
                        conv.v_emf.set(emf)
                        settle(win)
                        assert buttons_outside(win) == [], (size, emf)
                        assert abs(dead_band(win)) <= 2, \
                            (size, emf, dead_band(win))
                        # the first card starts 8 px under the client top
                        card = conv.type_box
                        while card.master is not None and \
                                card.master.master is not win:
                            card = card.master
                        top = card.winfo_rooty() - win.winfo_rooty()
                        assert abs(top - 8) <= 1, (size, top)
                finally:
                    conv.close()
    finally:
        if a._body_size != old:
            a._ui_size_var.set(old)
            a._apply_ui_size()
        quiesce(a)
