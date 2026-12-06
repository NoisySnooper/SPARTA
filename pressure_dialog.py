"""Pressure calculator dialog.

``open_pressure_calculator(app, on_apply=None)`` opens a small modal window
in the Export-dialog design language: two cards (Measurement, Result), a
button bar that claims its strip first, the app's own labels, cards,
brand button and tooltips, so the window follows the light, dark and black
themes like every other dialog.

The Gauge box picks ruby R1, Sm:YAG, Sm:SrB4O7, the diamond anvil Raman
edge or the Raman peak of a diamond in the chamber. Row labels, units and
the scale list follow the gauge; the temperature fields and the T
correction row show for ruby only. What was typed for each gauge is kept
for the session, so switching away and back loses nothing.

Every typed field is checked as the user types. A bad field never raises:
the result line goes blank, the field is marked invalid and one warning
line says what is wrong. The Apply button hands
``(pressure_GPa, sigma_GPa, provenance_dict)`` to ``on_apply``, the
callback the program supplies, and carries the label the program gives
it for what that callback does (SPARTA passes "Add to notes"; without
one it reads ``APPLY_LABEL``). The dialog itself never changes a trace
or writes a file.

All the physics lives in ``pressure.py``.

Nhan Ta / Lee Lab
"""

import sys
import tkinter as tk
from tkinter import ttk

import pressure as _P

TITLE = "Pressure calculator"

TIP_LAMBDA = ("The measured ruby R1 peak, in nm. Air or vacuum, as long as "
              "the zero-pressure line is the same kind.")
TIP_SIGMA = ("1-sigma uncertainty of the R1 peak position, in nm. Leave "
             "blank or 0 to ignore it. Ruby2020's two coefficient "
             "uncertainties are added as independent 1-sigma values; for "
             "the other scales, which state none, the error bar covers "
             "the wavelength term only.")
TIP_LAMBDA0 = ("The R1 peak of the same ruby at ambient pressure, in nm. "
               "694.25 is a typical value; your own ruby is better.")
TIP_TEMP = ("Sample temperature in K. Leave blank when the zero-pressure "
            "line was measured at the sample's temperature. T correction "
            "picks the method. Ragan et al. 1992 (15 to 600 K) removes the "
            "thermal shift of R1 from the measured line, assuming the "
            "shift does not depend on pressure. Rekhi et al. 1999, as the "
            "GSECARS calculator applies it, corrects A and the "
            "zero-pressure line above 298 K (Dewaele and Mao scales only) "
            "and shifts the measured line below 298 K.")
TIP_TREF = ("Temperature at which the zero-pressure line was measured, in "
            "K (298 by default). Used only when a sample temperature is "
            "typed. Below 298 K the GSECARS method takes the zero-pressure "
            "line as a 298 K value and does not use this field.")
TIP_TMETHOD = ("How a sample temperature is corrected for. Ragan et al. "
               "1992 moves the measured line by the thermal shift of R1 "
               "and works with every scale. Rekhi et al. 1999 (GSECARS) "
               "corrects A and the zero-pressure line above 298 K, for the "
               "Dewaele and Mao scales; below 298 K it adds a fixed or "
               "polynomial shift to the measured line.")
TIP_SCALE = ("The published ruby scale. Ruby2020 (Shen et al. 2020) is the "
             "current recommendation.")
TIP_GAUGE = ("What you measured: a fluorescence line (ruby, Sm:YAG, "
             "Sm:SrB4O7) or a diamond Raman signal. Each gauge keeps its "
             "own fields while the window is open.")
TIP_RESULT = "Pressure and its 1-sigma uncertainty."
TIP_COPY = "Copy the result line to the clipboard (Alt+C)."
TIP_APPLY = ("Use this pressure for a trace. The program asks which trace "
             "(Alt+A or Enter).")
TIP_CLOSE = "Close the calculator (Esc)."
#: The Apply button's default text; the program may pass its own.
APPLY_LABEL = "Apply to trace…"

#: Per-gauge tooltips: measured row, zero-pressure row, scale.
GAUGE_TIPS = {
    "ruby": (TIP_LAMBDA, TIP_LAMBDA0, TIP_SCALE),
    "smyag": (
        "The measured Sm:YAG line, in nm. Sm:YAG needs no temperature "
        "correction up to at least 800 K. Y1 and Y2 are different lines: "
        "the zero-pressure value must be the same line.",
        "The same Sm:YAG line at ambient pressure, in nm. 617.77 is a "
        "typical value; your own sample is better.",
        "The published Sm:YAG scale. Trots et al. 2013 has one equation "
        "for the Y1 line and one for Y2; Hess and Schiferl 1992 is for "
        "Y1."),
    "smborate": (
        "The measured Sm:SrB4O7 line, in nm (near 685.5 nm at ambient "
        "pressure).",
        "The same Sm:SrB4O7 line at ambient pressure, in nm. 685.51 is a "
        "typical value; your own sample is better.",
        "The published Sm:SrB4O7 scale. Jing et al. 2013 was calibrated "
        "under non-hydrostatic conditions."),
    "diamond_edge": (
        "The high-frequency edge of the anvil's Raman band, in cm-1: the "
        "minimum of the derivative of the Raman signal. Measure at the "
        "culet centre. Not meant for pressure gradients; no temperature "
        "correction is known.",
        "The edge at ambient pressure, in cm-1. 1334 is a typical value.",
        "Akahama and Kawamura 2006, calibrated to 310 GPa."),
    "diamond_raman": (
        "The Raman peak of a diamond inside the sample chamber, not the "
        "anvil, in cm-1.",
        "The same diamond's Raman peak at ambient pressure, in cm-1. 1333 "
        "is a typical value.",
        "Dubrovinskaia et al. 2010, calibrated to 270 GPa."),
}

#: What the empty-state hint asks for, per gauge.
GAUGE_HINTS = {
    "ruby": "R1 wavelength",
    "smyag": "line wavelength",
    "smborate": "line wavelength",
    "diamond_edge": "Raman edge position",
    "diamond_raman": "Raman peak position",
}

# the per-gauge fields the dialog keeps for the session
_FIELDS = ("pos", "sigma", "pos0", "temp", "tref", "tmethod", "scale")


def _mod(app):
    """The module the App class lives in (app.py, whatever it was run as)."""
    return sys.modules.get(type(app).__module__)


def _const(app, name, default):
    return getattr(_mod(app), name, default)


def _tip(app, widget, text):
    """Attach a tooltip; returns it (or None) so its text can change."""
    cls = _const(app, "Tooltip", None)
    if cls is not None:
        try:
            return cls(widget, text)
        except Exception:
            pass
    return None


def _parse(text, name, required=True, positive=False, allow_neg=False):
    """(value, error). Empty optional fields give (None, None)."""
    t = str(text).strip().replace(",", ".")
    if not t:
        return (None, ("%s is empty" % name) if required else None)
    try:
        v = float(t)
    except ValueError:
        return None, "%s is not a number" % name
    if v != v or v in (float("inf"), float("-inf")):
        return None, "%s is not a number" % name
    if positive and v <= 0:
        return None, "%s must be above 0" % name
    if not allow_neg and v < 0:
        return None, "%s cannot be negative" % name
    return v, None


def format_result(p, sigma):
    """The one result string: 'P = x.xx +/- y.yy GPa'."""
    return "P = %.2f +/- %.2f GPa" % (p, sigma)


def _default_fields(gauge):
    g = _P.GAUGES[gauge]
    nm = g["unit"] == "nm"
    return {"pos": "",
            "sigma": "0.03" if nm else "1",
            "pos0": ("%.2f" % g["position0"]) if nm
            else ("%g" % g["position0"]),
            "temp": "", "tref": "298",
            "tmethod": _P.DEFAULT_TEMP_METHOD,
            "scale": _P.gauge_default_scale(gauge)}


def _load_memory(last):
    """(gauge, {gauge: fields}) from app._pressure_last, old format too."""
    mem = dict((g, _default_fields(g)) for g in _P.gauge_keys())
    gauge = _P.DEFAULT_GAUGE
    if not isinstance(last, dict):
        return gauge, mem
    if isinstance(last.get("fields"), dict):
        for g, f in last["fields"].items():
            if g in mem and isinstance(f, dict):
                for k in _FIELDS:
                    if k in f and f[k] is not None:
                        mem[g][k] = str(f[k])
        if last.get("gauge") in mem:
            gauge = last["gauge"]
    else:
        # the ruby-only format: lambda, sigma, lambda0, temp, scale
        for old, new in (("lambda", "pos"), ("sigma", "sigma"),
                         ("lambda0", "pos0"), ("temp", "temp"),
                         ("scale", "scale")):
            if last.get(old) is not None:
                mem["ruby"][new] = str(last[old])
    for g in mem:
        if mem[g]["scale"] not in _P.gauge_scales(g):
            mem[g]["scale"] = _P.gauge_default_scale(g)
        if mem[g]["tmethod"] not in _P.temp_method_keys():
            mem[g]["tmethod"] = _P.DEFAULT_TEMP_METHOD
    return gauge, mem


class PressureCalculator(object):
    """State and widgets of one open calculator window."""

    def __init__(self, app, on_apply=None, apply_label=None, apply_tip=None):
        self.app = app
        self.on_apply = on_apply
        self.apply_label = apply_label or APPLY_LABEL
        self.apply_tip = apply_tip or TIP_APPLY
        self.result = None          # (P, sigma, prov) or None
        self._loading = False
        self._gauge, self._mem = _load_memory(
            getattr(app, "_pressure_last", None))
        self._gauge_labels = [_P.gauge_label(g) for g in _P.gauge_keys()]
        self._tm_keys = _P.temp_method_keys()
        self._tm_labels = [_P.temp_method_label(k) for k in self._tm_keys]
        f = self._mem[self._gauge]
        self.v_gauge = tk.StringVar(value=_P.gauge_label(self._gauge))
        self.v_lambda = tk.StringVar(value=f["pos"])
        self.v_sigma = tk.StringVar(value=f["sigma"])
        self.v_lambda0 = tk.StringVar(value=f["pos0"])
        self.v_temp = tk.StringVar(value=f["temp"])
        self.v_tref = tk.StringVar(value=f["tref"])
        self.v_tmethod = tk.StringVar(
            value=_P.temp_method_label(f["tmethod"]))
        self._set_scale_list(self._gauge)
        self.v_scale = tk.StringVar(
            value=self._labels[self._keys.index(f["scale"])])
        self._build()
        self._apply_gauge()
        for v in (self.v_lambda, self.v_sigma, self.v_lambda0,
                  self.v_temp, self.v_tref, self.v_tmethod, self.v_scale):
            v.trace_add("write", self._on_change)
        self.v_gauge.trace_add("write", self._on_gauge)
        self.recompute()

    def _set_scale_list(self, gauge):
        self._keys = _P.gauge_scales(gauge)
        self._labels = [_P.gauge_scale_label(gauge, k) for k in self._keys]

    # ---------------------------------------------------------- build ---
    def _build(self):
        a = self.app
        PAD_ROW = _const(a, "PAD_ROW", (4, 1))
        PAD_X = _const(a, "PAD_X", 6)
        PAD_X_TIGHT = _const(a, "PAD_X_TIGHT", 2)
        PAD_TIGHT = _const(a, "PAD_TIGHT", (0, 1))
        MUTED = _const(a, "MUTED", None)
        VALUE = _const(a, "VALUE", None)
        WARN = _const(a, "WARN", None)
        self._pad_row = PAD_ROW

        win = tk.Toplevel(a.root)
        self.win = win
        win.title(TITLE)
        win.transient(a.root)
        w, h = a._dialog_size(52, 40)
        self._w = w
        a._center_on_root(win, w, h)
        a._apply_titlebar(win)
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)

        # the button bar claims its strip first, so a short window squeezes
        # the cards and never clips a button (Export dialog, rule 14)
        bar = ttk.Frame(win, padding=(10, 8))
        bar.pack(side="bottom", fill="x")
        # 4 px plus the first card's PAD_ROW is the 8 px dialog top; no
        # bottom padding, so the bar's own 8 px is the one gap above it
        main = ttk.Frame(win, padding=(12, 4, 12, 0))
        main.pack(side="top", fill="both", expand=True)

        # ---- Measurement. Widgets are created in visual order, so Tab
        # follows the rows.
        card = a._card(main, grow="x")
        card.pack(fill="x", pady=PAD_ROW)
        card.set_title(a._lf_header(card, "Measurement"))
        body = card.body
        lw = 18
        self.entries = {}
        self.row_labels = {}
        self.unit_labels = {}
        self._tips = {}

        def new_row():
            r = ttk.Frame(body)
            r.pack(fill="x", pady=PAD_ROW)
            return r

        def label(r, text, key, tip):
            lab = a._lbl(r, text=text, width=lw)
            lab.pack(side="left")
            self.row_labels[key] = lab
            self._tips[key + "_lbl"] = _tip(a, lab, tip)
            return lab

        def entry(r, var, key, tip, width=10):
            e = ttk.Entry(r, textvariable=var, width=width)
            e.pack(side="left", padx=(PAD_X_TIGHT, 0))
            self.entries[key] = e
            self._tips[key] = _tip(a, e, tip)
            return e

        def unit(r, key, text):
            u = a._lbl(r, text=text, width=5)
            u.pack(side="left", padx=(PAD_X_TIGHT, 0))
            self.unit_labels[key] = u
            return u

        def at_temp(r, var, key, tip):
            # ruby only: "at [T] K" closing the row
            box = ttk.Frame(r)
            at = a._lbl(box, text="at")
            at.pack(side="left", padx=(PAD_X, 0))
            _tip(a, at, tip)
            entry(box, var, key, tip, width=6)
            a._lbl(box, text="K").pack(side="left", padx=(PAD_X_TIGHT, 0))
            box.pack(side="left")
            return box

        r = new_row()
        label(r, "Gauge", "gauge", TIP_GAUGE)
        self.gauge_box = ttk.Combobox(r, textvariable=self.v_gauge,
                                      values=self._gauge_labels,
                                      state="readonly", width=30)
        self.gauge_box.pack(side="left", padx=(PAD_X_TIGHT, 0), fill="x",
                            expand=True)
        _tip(a, self.gauge_box, TIP_GAUGE)

        r = new_row()
        label(r, "R1 wavelength", "lambda", TIP_LAMBDA)
        entry(r, self.v_lambda, "lambda", TIP_LAMBDA)
        unit(r, "lambda", "nm")
        self.temp_box = at_temp(r, self.v_temp, "temp", TIP_TEMP)

        r = new_row()
        label(r, "Uncertainty (1σ)", "sigma", TIP_SIGMA)
        entry(r, self.v_sigma, "sigma", TIP_SIGMA)
        unit(r, "sigma", "nm")

        r = new_row()
        label(r, "Zero-pressure R1", "lambda0", TIP_LAMBDA0)
        entry(r, self.v_lambda0, "lambda0", TIP_LAMBDA0)
        unit(r, "lambda0", "nm")
        self.tref_box = at_temp(r, self.v_tref, "tref", TIP_TREF)

        r = new_row()
        self.tmethod_row = r
        label(r, "T correction", "tmethod", TIP_TMETHOD)
        self.tmethod_box = ttk.Combobox(r, textvariable=self.v_tmethod,
                                        values=self._tm_labels,
                                        state="readonly", width=30)
        self.tmethod_box.pack(side="left", padx=(PAD_X_TIGHT, 0), fill="x",
                              expand=True)
        _tip(a, self.tmethod_box, TIP_TMETHOD)

        r = new_row()
        self.scale_row = r
        label(r, "Scale", "scale", TIP_SCALE)
        self.scale_box = ttk.Combobox(r, textvariable=self.v_scale,
                                      values=self._labels, state="readonly",
                                      width=30)
        self.scale_box.pack(side="left", padx=(PAD_X_TIGHT, 0), fill="x",
                            expand=True)
        self._tips["scale"] = _tip(a, self.scale_box, TIP_SCALE)

        # ---- Result
        res = a._card(main, grow="x")
        res.pack(fill="x", pady=PAD_ROW)
        res.set_title(a._lf_header(res, "Result"))
        rb = res.body
        self.result_lbl = a._lbl(rb, text="", foreground=VALUE,
                                 font=a._F(3, "bold"))
        self.result_lbl.pack(anchor="w", pady=PAD_ROW)
        _tip(a, self.result_lbl, TIP_RESULT)
        self.detail_lbl = a._lbl(rb, text="", foreground=MUTED,
                                 justify="left")
        self.detail_lbl.pack(fill="x", anchor="w", pady=PAD_TIGHT)
        self.warn_lbl = a._lbl(rb, text="", foreground=WARN, justify="left")
        self.warn_lbl._status_pack = {"fill": "x", "anchor": "w",
                                      "pady": PAD_TIGHT}
        try:
            wrap0 = int(a._em() * 36)
        except Exception:
            wrap0 = 300
        for lab in (self.detail_lbl, self.warn_lbl):
            # a start wrap so a long line cannot set the window's width;
            # after that the line re-wraps to whatever its row is given
            lab.configure(wraplength=wrap0)
            lab.bind("<Configure>", self._wrap)

        # ---- buttons
        self.close_btn = ttk.Button(bar, text="Close", command=self.close)
        self.close_btn.pack(side="right")
        _tip(a, self.close_btn, TIP_CLOSE)
        self.apply_btn = a._brand_button(bar, self.apply_label, self.apply)
        self.apply_btn.pack(side="left")
        _tip(a, self.apply_btn, self.apply_tip)
        self.copy_btn = ttk.Button(bar, text="Copy", command=self.copy,
                                   underline=0)
        self.copy_btn.pack(side="left", padx=(PAD_X, 0))
        _tip(a, self.copy_btn, TIP_COPY)
        if self.on_apply is None:
            self.apply_btn.configure(state="disabled")

        win.bind("<Alt-c>", lambda e: self.copy())
        win.bind("<Alt-C>", lambda e: self.copy())
        win.bind("<Alt-a>", lambda e: self.apply())
        win.bind("<Alt-A>", lambda e: self.apply())
        win.bind("<Return>", lambda e: self.apply())
        win.bind("<KP_Enter>", lambda e: self.apply())
        try:
            a._iconize_buttons(win)
        except Exception:
            pass
        win.resizable(True, False)
        self.fit()
        try:
            self.entries["lambda"].focus_set()
        except tk.TclError:
            pass

    def _set_tip(self, key, text):
        t = self._tips.get(key)
        if t is not None:
            try:
                t.text = text
            except Exception:
                pass

    def _apply_gauge(self):
        """Row labels, units, tooltips, scale list and the ruby-only rows
        for the current gauge."""
        g = _P.GAUGES[self._gauge]
        ruby = self._gauge == "ruby"
        unit = g["unit"]
        tip_pos, tip_pos0, tip_scale = GAUGE_TIPS[self._gauge]
        if ruby:
            tip_sig = TIP_SIGMA
        else:
            tip_sig = ("1-sigma uncertainty of the measured position, in "
                       "%s. Leave blank or 0 to ignore it. These scales "
                       "state no coefficient uncertainty, so the error bar "
                       "covers the position term only." % unit)
        for key, text in (("lambda", g["measured"]),
                          ("lambda0", g["zero"])):
            self.row_labels[key].configure(text=text)
        for key in ("lambda", "sigma", "lambda0"):
            self.unit_labels[key].configure(text=unit)
        for key, tip in (("lambda", tip_pos), ("lambda0", tip_pos0),
                         ("sigma", tip_sig), ("scale", tip_scale)):
            self._set_tip(key, tip)
            self._set_tip(key + "_lbl", tip)
        self.scale_box.configure(values=self._labels)
        try:
            shown = bool(self.tmethod_row.winfo_manager())
            if ruby and not shown:
                self.temp_box.pack(side="left")
                self.tref_box.pack(side="left")
                self.tmethod_row.pack(fill="x", pady=self._pad_row,
                                      before=self.scale_row)
            elif not ruby and shown:
                self.temp_box.pack_forget()
                self.tref_box.pack_forget()
                self.tmethod_row.pack_forget()
        except tk.TclError:
            pass

    def ruby_rows_shown(self):
        """True when the temperature fields and T correction row show."""
        try:
            return bool(self.tmethod_row.winfo_manager())
        except tk.TclError:
            return False

    def _wrap(self, e):
        want = max(80, int(e.width) - 2)
        try:
            if int(str(e.widget.cget("wraplength")) or 0) != want:
                e.widget.configure(wraplength=want)
        except (tk.TclError, ValueError):
            pass

    def fit(self):
        """The idiom's width, the height the content asks for."""
        try:
            self.win.update_idletasks()
            w = self.win.winfo_width()
            if w <= 1:
                w = self._w
            try:
                cap = int(self.app.root.winfo_screenheight() * 0.9)
                capw = int(self.app.root.winfo_screenwidth() * 0.9)
            except tk.TclError:
                cap = capw = 10 ** 5
            # never narrower than the content asks for (a large text size
            # widens the rows past the idiom's guess)
            w = min(max(w, self.win.winfo_reqwidth()), capw)
            h = max(200, min(self.win.winfo_reqheight(), cap))
            if (abs(h - self.win.winfo_height()) > 2
                    or abs(w - self.win.winfo_width()) > 2):
                self.app._center_on_root(self.win, w, h)
        except tk.TclError:
            pass

    # ------------------------------------------------------- gauges ---
    def gauge(self):
        """The current gauge key."""
        return self._gauge

    def _store(self):
        """Copy the fields into the current gauge's memory."""
        self._mem[self._gauge] = {
            "pos": self.v_lambda.get(), "sigma": self.v_sigma.get(),
            "pos0": self.v_lambda0.get(), "temp": self.v_temp.get(),
            "tref": self.v_tref.get(), "tmethod": self._tm_key(),
            "scale": self._scale_key()}

    def set_gauge(self, gauge):
        """Switch gauge (key), keeping what was typed for each."""
        self.v_gauge.set(_P.gauge_label(gauge))

    def _on_gauge(self, *_):
        lab = self.v_gauge.get()
        if lab not in self._gauge_labels:
            return
        new = _P.gauge_keys()[self._gauge_labels.index(lab)]
        if new == self._gauge:
            return
        self._store()
        self._gauge = new
        f = self._mem[new]
        self._set_scale_list(new)
        self._loading = True
        try:
            self.v_lambda.set(f["pos"])
            self.v_sigma.set(f["sigma"])
            self.v_lambda0.set(f["pos0"])
            self.v_temp.set(f["temp"])
            self.v_tref.set(f["tref"])
            self.v_tmethod.set(_P.temp_method_label(f["tmethod"]))
            self.v_scale.set(self._labels[self._keys.index(f["scale"])])
        finally:
            self._loading = False
        self._apply_gauge()
        self._on_change()

    # ------------------------------------------------------- compute ---
    def _scale_key(self):
        lab = self.v_scale.get()
        if lab in self._labels:
            return self._keys[self._labels.index(lab)]
        return self._keys[0]

    def _tm_key(self):
        lab = self.v_tmethod.get()
        if lab in self._tm_labels:
            return self._tm_keys[self._tm_labels.index(lab)]
        return _P.DEFAULT_TEMP_METHOD

    def _mark(self, key, bad):
        e = self.entries.get(key)
        if e is None:
            return
        try:
            e.state(["invalid"] if bad else ["!invalid"])
        except tk.TclError:
            pass

    def _on_change(self, *_):
        if self._loading:
            return
        try:
            self.recompute()
        except Exception:
            # typing must never raise into Tk, whatever slipped through
            self.result = None

    def recompute(self):
        """Re-evaluate from the fields. Returns the result tuple or None."""
        g = _P.GAUGES[self._gauge]
        ruby = self._gauge == "ruby"
        errs = {}
        lam, errs["lambda"] = _parse(self.v_lambda.get(), g["measured"],
                                     positive=True)
        sig, errs["sigma"] = _parse(self.v_sigma.get(), "Uncertainty",
                                    required=False)
        lam0, errs["lambda0"] = _parse(self.v_lambda0.get(), g["zero"],
                                       positive=True)
        temp = tref = None
        if ruby:
            temp, errs["temp"] = _parse(self.v_temp.get(), "Temperature",
                                        required=False, positive=True)
            tref, errs["tref"] = _parse(self.v_tref.get(),
                                        "Zero-pressure temperature",
                                        required=False, positive=True)
        else:
            errs["temp"] = errs["tref"] = None
        vars_ = {"lambda": self.v_lambda, "sigma": self.v_sigma,
                 "lambda0": self.v_lambda0, "temp": self.v_temp,
                 "tref": self.v_tref}
        for k, msg in errs.items():
            # an empty measured field is "not yet typed", not an error mark
            self._mark(k, bool(msg) and str(vars_[k].get()).strip() != "")
        msgs = [m for m in (errs["lambda"], errs["lambda0"], errs["sigma"],
                            errs["temp"], errs["tref"]) if m]
        self.result = None
        if not msgs:
            try:
                if ruby:
                    self.result = _P.pressure_from_gauge(
                        "ruby", lam, sig or 0.0, lam0, self._scale_key(),
                        temperature_K=temp,
                        t_ref_K=(tref if temp is not None else None),
                        temp_method=self._tm_key())
                else:
                    self.result = _P.pressure_from_gauge(
                        self._gauge, lam, sig or 0.0, lam0,
                        self._scale_key())
            except ValueError as exc:
                msgs.append(str(exc))
                if temp is not None and "temperature" in str(exc):
                    self._mark("temp", True)
        self._show(msgs)
        return self.result

    def _detail_bits(self, prov):
        bits = [prov["scale_label"]]
        if prov.get("gauge", "ruby") != "ruby" \
                or prov.get("temperature_K") is None:
            return bits
        shift = prov.get("temperature_shift_nm")
        if prov.get("temp_method") == "gsecars":
            br = prov.get("gsecars_branch")
            if br == "rekhi":
                dT = prov["temperature_K"] - prov["t_ref_K"]
                if dT != 0:
                    bits.append("Rekhi et al. 1999: A and zero-pressure "
                                "line corrected for %+g K" % dT)
            elif shift is not None:
                how = ("GSECARS polynomial" if br == "poly"
                       else "GSECARS, 80 K and below")
                bits.append("low-temperature shift %+.3f nm added to the "
                            "measured line (%s)" % (-shift, how))
        elif shift is not None and shift != 0.0:
            bits.append("thermal shift %+.3f nm removed (Ragan et al. "
                        "1992, T ref %g K)" % (shift, prov["t_ref_K"]))
        return bits

    def _show(self, msgs):
        a = self.app
        g = _P.GAUGES[self._gauge]
        if self.result is None:
            self.result_lbl.configure(text="P = --")
            self.detail_lbl.configure(
                text="Type the %s." % GAUGE_HINTS[self._gauge])
            warn = "; ".join(msgs)
            if warn and warn != "%s is empty" % g["measured"]:
                warn = warn[0].upper() + warn[1:] + "."
            else:
                warn = ""
        else:
            p, s, prov = self.result
            self.result_lbl.configure(text=format_result(p, s))
            self.detail_lbl.configure(
                text=", ".join(self._detail_bits(prov)) + ".")
            notes = []
            if prov.get("above_calibrated_range"):
                notes.append("Above the range this scale was calibrated "
                             "for (%g GPa)." % prov["p_max_GPa"])
            if prov.get("t_ref_ignored"):
                notes.append("Below 298 K this correction takes the "
                             "zero-pressure line as a 298 K value.")
            part = "wavelength" if g["unit"] == "nm" else "position"
            if not prov["scale_sigma_included"]:
                if (prov.get("temp_method") == "gsecars"
                        and prov.get("temperature_K") is not None
                        and _P.SCALES.get(prov["scale"], {}).get(
                            "sigma_A") is not None):
                    notes.append("With the GSECARS correction the scale "
                                 "uncertainty is not carried: the error "
                                 "bar is the %s part only." % part)
                else:
                    notes.append("This scale states no coefficient "
                                 "uncertainty: the error bar is the %s "
                                 "part only." % part)
            warn = " ".join(notes)
        try:
            a._show_status(self.warn_lbl, warn)
        except Exception:
            pass
        ok = self.result is not None and self.on_apply is not None
        for b, on in ((self.apply_btn, ok),
                      (self.copy_btn, self.result is not None)):
            try:
                b.configure(state=("normal" if on else "disabled"))
            except tk.TclError:
                pass
        self.fit()

    # ------------------------------------------------------- actions ---
    def _remember(self):
        try:
            self._store()
            self.app._pressure_last = {
                "gauge": self._gauge,
                "fields": dict((g, dict(f)) for g, f in self._mem.items())}
        except Exception:
            pass

    def copy(self):
        if self.result is None:
            return None
        txt = format_result(self.result[0], self.result[1])
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(txt)
        except tk.TclError:
            return None
        try:
            base = str(self.detail_lbl.cget("text"))
            if not base.endswith("Copied."):
                self.detail_lbl.configure(text=base + " Copied.")
        except tk.TclError:
            pass
        return txt

    def apply(self):
        """Hand the result to the program's callback, then close."""
        if self.result is None or self.on_apply is None:
            return None
        p, s, prov = self.result
        self._remember()
        try:
            out = self.on_apply(p, s, dict(prov))
        except Exception as exc:
            try:
                self.app._show_status(self.warn_lbl,
                                      "Could not apply: %s" % exc)
                self.fit()
            except Exception:
                pass
            return None
        if out is not False:     # the callback may keep the window open
            self.close()
        return (p, s, prov)

    def close(self):
        self._remember()
        try:
            self.win.grab_release()
        except tk.TclError:
            pass
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if getattr(self.app, "_pressure_calc", None) is self:
            self.app._pressure_calc = None


def open_pressure_calculator(app, on_apply=None, apply_label=None,
                             apply_tip=None):
    """Open (or raise) the calculator. Returns the PressureCalculator.

    ``on_apply(pressure_GPa, sigma_GPa, provenance_dict)`` is called by
    the Apply button; return False from it to keep the window open.
    Without a callback the Apply button stays disabled. ``apply_label``
    and ``apply_tip`` replace the button's text (default ``APPLY_LABEL``,
    "Apply to trace…") and tooltip, so the button can say what the
    program's callback does."""
    cur = getattr(app, "_pressure_calc", None)
    if cur is not None:
        try:
            if cur.win.winfo_exists():
                if on_apply is not None:
                    cur.on_apply = on_apply
                    cur.recompute()
                cur.win.deiconify()
                cur.win.lift()
                return cur
        except tk.TclError:
            pass
    calc = PressureCalculator(app, on_apply, apply_label=apply_label,
                              apply_tip=apply_tip)
    app._pressure_calc = calc
    try:
        calc.win.grab_set()
    except tk.TclError:
        pass
    return calc
