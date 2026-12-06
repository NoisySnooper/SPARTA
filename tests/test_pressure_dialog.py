"""The pressure calculator dialog."""

import pressure as P
import pytest
from conftest import gui, offscreen, realized, ROOT, shared_app, walk

USES_APP = True
pytestmark = gui

L0 = 694.25


@pytest.fixture(autouse=True)
def _forget_fields():
    """What one test typed must not reach the next test's calculator."""
    yield
    shared_app()._pressure_last = None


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


# -------------------------------------------------------------- gauges ---
def _txt(w):
    return str(w.cget("text"))


@gui
def test_gauge_switch_rows_units_and_scales():
    import pressure_dialog as PD
    a = shared_app()
    a._pressure_last = None
    with offscreen(a):
        calc = PD.open_pressure_calculator(a, on_apply=lambda *x: None)
        try:
            assert calc.gauge() == "ruby" and calc.ruby_rows_shown()
            assert _txt(calc.row_labels["lambda"]) == "R1 wavelength"
            assert _txt(calc.row_labels["lambda0"]) == "Zero-pressure R1"
            assert calc.v_tref.get() == "298"
            assert calc.v_tmethod.get() == "Ragan et al. 1992"
            assert _txt(calc.detail_lbl) == "Type the R1 wavelength."
            want = {
                "smyag": ("Line wavelength", "Zero-pressure line", "nm",
                          "617.77", "0.03", "line wavelength"),
                "smborate": ("Line wavelength", "Zero-pressure line", "nm",
                             "685.51", "0.03", "line wavelength"),
                "diamond_edge": ("Raman edge", "Zero-pressure edge", "cm-1",
                                 "1334", "1", "Raman edge position"),
                "diamond_raman": ("Raman peak", "Zero-pressure peak",
                                  "cm-1", "1333", "1",
                                  "Raman peak position"),
            }
            h_ruby = None
            for g, (m, z, u, x0, sg, hint) in want.items():
                ROOT.update_idletasks()
                if g == "smyag":
                    h_ruby = calc.scale_row.master.winfo_reqheight()
                calc.set_gauge(g)
                ROOT.update_idletasks()
                assert calc.gauge() == g
                assert not calc.ruby_rows_shown()
                assert not calc.temp_box.winfo_manager()
                assert not calc.tref_box.winfo_manager()
                assert _txt(calc.row_labels["lambda"]) == m
                assert _txt(calc.row_labels["lambda0"]) == z
                for k in ("lambda", "sigma", "lambda0"):
                    assert _txt(calc.unit_labels[k]) == u
                assert calc.v_lambda0.get() == x0
                assert calc.v_sigma.get() == sg
                assert calc.v_lambda.get() == ""
                assert _txt(calc.detail_lbl) == "Type the %s." % hint
                assert _txt(calc.warn_lbl) == ""
                labs = [P.gauge_scale_label(g, k) for k in P.gauge_scales(g)]
                assert list(calc.scale_box.cget("values")) == labs
                assert calc.v_scale.get() == labs[0]
            # the card lost the T correction row's height
            assert calc.scale_row.master.winfo_reqheight() < h_ruby
            calc.set_gauge("ruby")
            ROOT.update_idletasks()
            assert calc.ruby_rows_shown() and calc.temp_box.winfo_manager()
            # T correction sits right above Scale again
            kids = [w for w in calc.scale_row.master.pack_slaves()]
            assert kids.index(calc.tmethod_row) + 1 == \
                kids.index(calc.scale_row)
            assert list(calc.scale_box.cget("values")) == \
                [P.scale_label(k) for k in P.scale_keys()]
        finally:
            calc.close()


@gui
def test_each_gauge_computes():
    import pressure_dialog as PD
    a = shared_app()
    a._pressure_last = None
    with offscreen(a):
        calc = PD.open_pressure_calculator(a, on_apply=lambda *x: None)
        try:
            for g in P.gauge_keys():
                calc.set_gauge(g)
                x = P.gauge_position(g, 25.0)
                calc.v_lambda.set("%.4f" % x)
                assert calc.result is not None, g
                p, s, prov = calc.result
                assert prov["gauge"] == g
                assert p == pytest.approx(25.0, abs=0.01)
                assert _txt(calc.result_lbl) == PD.format_result(p, s)
                assert _txt(calc.detail_lbl).startswith(prov["scale_label"])
                part = "position" if g.startswith("diamond") else "wavelength"
                if g != "ruby":
                    assert ("the error bar is the %s part only" % part) in \
                        _txt(calc.warn_lbl)
                # a second scale where the gauge has one
                if len(P.gauge_scales(g)) > 1:
                    k = P.gauge_scales(g)[1]
                    calc.v_scale.set(P.gauge_scale_label(g, k))
                    assert calc.result[2]["scale"] == k
            # validation names follow the row labels
            calc.set_gauge("diamond_edge")
            calc.v_lambda0.set("abc")
            assert calc.result is None
            assert "Zero-pressure edge is not a number" in \
                _txt(calc.warn_lbl)
            calc.v_lambda0.set("1334")
            # no real root on the diamond Raman scale: a message, no raise
            calc.set_gauge("diamond_raman")
            calc.v_lambda.set("1960")
            assert calc.result is None
            assert "beyond the top of this scale" in _txt(calc.warn_lbl)
        finally:
            calc.close()


@gui
def test_per_gauge_memory_and_last():
    import pressure_dialog as PD
    a = shared_app()
    a._pressure_last = None
    got = []
    with offscreen(a):
        calc = PD.open_pressure_calculator(
            a, on_apply=lambda p, s, prov: got.append(prov))
        calc.v_lambda.set("701.5")
        calc.v_temp.set("320")
        calc.set_gauge("smyag")
        calc.v_lambda.set("622.4")
        calc.v_sigma.set("0.08")
        calc.set_gauge("diamond_edge")
        calc.v_lambda.set("1450")
        calc.set_gauge("ruby")
        assert calc.v_lambda.get() == "701.5" and calc.v_temp.get() == "320"
        calc.set_gauge("smyag")
        assert calc.v_lambda.get() == "622.4"
        assert calc.v_sigma.get() == "0.08"
        # Apply hands a provenance with the right gauge
        calc.apply()
        assert got[-1]["gauge"] == "smyag"
        assert got[-1]["position"] == pytest.approx(622.4)
        last = a._pressure_last
        assert last["gauge"] == "smyag"
        assert last["fields"]["ruby"]["pos"] == "701.5"
        assert last["fields"]["diamond_edge"]["pos"] == "1450"
        # the next open comes back on the same gauge with every field
        calc = PD.open_pressure_calculator(a)
        try:
            assert calc.gauge() == "smyag"
            assert calc.v_lambda.get() == "622.4"
            assert not calc.ruby_rows_shown()
            calc.set_gauge("diamond_edge")
            assert calc.v_lambda.get() == "1450"
            assert calc.result[2]["gauge"] == "diamond_edge"
        finally:
            calc.close()


@gui
def test_old_format_last_loads_as_ruby():
    import pressure_dialog as PD
    a = shared_app()
    a._pressure_last = {"lambda": "708.2", "sigma": "0.04",
                        "lambda0": "694.30", "temp": "250",
                        "scale": "dewaele2008"}
    with offscreen(a):
        calc = PD.open_pressure_calculator(a)
        try:
            assert calc.gauge() == "ruby"
            assert calc.v_lambda.get() == "708.2"
            assert calc.v_sigma.get() == "0.04"
            assert calc.v_lambda0.get() == "694.30"
            assert calc.v_temp.get() == "250"
            assert calc.v_tref.get() == "298"
            assert calc.v_scale.get() == P.scale_label("dewaele2008")
            assert calc.result is not None
            assert calc.result[2]["temperature_K"] == 250.0
            # the other gauges start from their defaults
            calc.set_gauge("smborate")
            assert calc.v_lambda.get() == "" and \
                calc.v_lambda0.get() == "685.51"
        finally:
            calc.close()
    a._pressure_last = None


@gui
def test_gsecars_choice_changes_result_and_detail():
    import pressure_dialog as PD
    a = shared_app()
    a._pressure_last = None
    with offscreen(a):
        calc = PD.open_pressure_calculator(a, on_apply=lambda *x: None)
        try:
            calc.v_scale.set(P.scale_label("dewaele2008"))
            calc.v_lambda.set("712.0")
            calc.v_temp.set("350")
            p_ragan = calc.result[0]
            assert "Ragan et al. 1992" in _txt(calc.detail_lbl)
            calc.v_tmethod.set(P.temp_method_label("gsecars"))
            p_gs = calc.result[0]
            assert p_gs != p_ragan
            assert calc.result[2]["temp_method"] == "gsecars"
            assert "Rekhi et al. 1999: A and zero-pressure line corrected " \
                "for +52 K" in _txt(calc.detail_lbl)
            # the zero-pressure temperature feeds the correction
            calc.v_tref.set("320")
            assert "+30 K" in _txt(calc.detail_lbl)
            assert calc.result[0] != p_gs
            # Ruby2020 above 298 K: a plain message, no result
            calc.v_scale.set(P.scale_label("ruby2020"))
            assert calc.result is None
            assert "Dewaele or Mao" in _txt(calc.warn_lbl)
            # below 298 K with a T ref other than 298: the note
            calc.v_temp.set("150")
            assert calc.result is not None
            assert "low-temperature shift" in _txt(calc.detail_lbl)
            assert "GSECARS polynomial" in _txt(calc.detail_lbl)
            assert "Below 298 K this correction takes the zero-pressure " \
                "line as a 298 K value." in _txt(calc.warn_lbl)
            calc.v_tref.set("298")
            assert "Below 298 K" not in _txt(calc.warn_lbl)
            # Ragan with a zero shift says nothing about a shift
            calc.v_tmethod.set(P.temp_method_label("ragan1992"))
            calc.v_temp.set("298")
            assert "shift" not in _txt(calc.detail_lbl)
            # a bad zero-pressure temperature is named
            calc.v_tref.set("x")
            assert calc.result is None
            assert "Zero-pressure temperature is not a number" in \
                _txt(calc.warn_lbl)
        finally:
            calc.close()
    a._pressure_last = None


@gui
def test_tab_order_follows_rows():
    import pressure_dialog as PD
    a = shared_app()
    a._pressure_last = None
    with realized(), offscreen(a):
        calc = PD.open_pressure_calculator(a)
        try:
            for _ in range(3):
                ROOT.update()
            order = [calc.gauge_box, calc.entries["lambda"],
                     calc.entries["temp"], calc.entries["sigma"],
                     calc.entries["lambda0"], calc.entries["tref"],
                     calc.tmethod_box, calc.scale_box]
            w = order[0]
            for want in order[1:]:
                w = w.tk_focusNext()
                assert str(w) == str(want)
        finally:
            calc.close()
