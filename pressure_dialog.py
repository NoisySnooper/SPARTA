"""Ruby pressure calculator dialog.

``open_pressure_calculator(app, on_apply=None)`` opens a small modal window
in the Export-dialog design language: two cards (Ruby R1 line, Result), a
button bar that claims its strip first, the app's own labels, cards,
brand button and tooltips, so the window follows the light, dark and black
themes like every other dialog.

Every typed field is checked as the user types. A bad field never raises:
the result line goes blank, the field is marked invalid and one warning
line says what is wrong. The Apply button hands
``(pressure_GPa, sigma_GPa, provenance_dict)`` to ``on_apply``, the
callback the program supplies, and carries the label the program gives
it for what that callback does (SPARTA passes "Add to notes"; without
one it reads ``APPLY_LABEL``). The dialog itself never changes a trace
or writes a file.

All the physics lives in ``pressure.py``.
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
TIP_TEMP = ("Sample temperature in K (15 to 600 K). The thermal shift of "
            "R1 (Ragan et al. 1992) is removed from the measured line "
            "before the pressure scale is applied, assuming the thermal "
            "shift does not depend on pressure. Leave blank when the "
            "zero-pressure line was measured at the sample's temperature.")
TIP_SCALE = ("The published ruby scale. Ruby2020 (Shen et al. 2020) is the "
             "current recommendation.")
TIP_RESULT = "Pressure and its 1-sigma uncertainty."
TIP_COPY = "Copy the result line to the clipboard (Alt+C)."
TIP_APPLY = ("Use this pressure for a trace. The program asks which trace "
             "(Alt+A or Enter).")
TIP_CLOSE = "Close the calculator (Esc)."
#: The Apply button's default text; the program may pass its own.
APPLY_LABEL = "Apply to trace…"


def _mod(app):
    """The module the App class lives in (app.py, whatever it was run as)."""
    return sys.modules.get(type(app).__module__)


def _const(app, name, default):
    return getattr(_mod(app), name, default)


def _tip(app, widget, text):
    cls = _const(app, "Tooltip", None)
    if cls is not None:
        try:
            cls(widget, text)
        except Exception:
            pass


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


class PressureCalculator(object):
    """State and widgets of one open calculator window."""

    def __init__(self, app, on_apply=None, apply_label=None, apply_tip=None):
        self.app = app
        self.on_apply = on_apply
        self.apply_label = apply_label or APPLY_LABEL
        self.apply_tip = apply_tip or TIP_APPLY
        self.result = None          # (P, sigma, prov) or None
        last = getattr(app, "_pressure_last", None) or {}
        self.v_lambda = tk.StringVar(value=last.get("lambda", ""))
        self.v_sigma = tk.StringVar(value=last.get("sigma", "0.03"))
        self.v_lambda0 = tk.StringVar(
            value=last.get("lambda0", "%.2f" % _P.DEFAULT_LAMBDA0_NM))
        self.v_temp = tk.StringVar(value=last.get("temp", ""))
        self._labels = [_P.scale_label(k) for k in _P.scale_keys()]
        self._keys = list(_P.scale_keys())
        want = last.get("scale", _P.DEFAULT_SCALE)
        if want not in self._keys:
            want = _P.DEFAULT_SCALE
        self.v_scale = tk.StringVar(
            value=self._labels[self._keys.index(want)])
        self._build()
        for v in (self.v_lambda, self.v_sigma, self.v_lambda0,
                  self.v_temp, self.v_scale):
            v.trace_add("write", self._on_change)
        self.recompute()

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
        main = ttk.Frame(win, padding=(12, 10))
        main.pack(side="top", fill="both", expand=True)

        # ---- Ruby R1 line
        card = a._card(main, grow="x")
        card.pack(fill="x", pady=PAD_ROW)
        card.set_title(a._lf_header(card, "Ruby R1 line"))
        body = card.body
        lw = 16
        self.entries = {}

        def row(label, var, unit, tip, key, width=10):
            r = ttk.Frame(body)
            r.pack(fill="x", pady=PAD_ROW)
            lab = a._lbl(r, text=label, width=lw)
            lab.pack(side="left")
            e = ttk.Entry(r, textvariable=var, width=width)
            e.pack(side="left", padx=(PAD_X_TIGHT, 0))
            if unit:
                a._lbl(r, text=unit).pack(side="left",
                                          padx=(PAD_X_TIGHT, 0))
            _tip(a, e, tip)
            _tip(a, lab, tip)
            self.entries[key] = e
            return r

        row("R1 wavelength", self.v_lambda, "nm", TIP_LAMBDA, "lambda")
        row("Uncertainty (1σ)", self.v_sigma, "nm", TIP_SIGMA, "sigma")
        row("Zero-pressure R1", self.v_lambda0, "nm", TIP_LAMBDA0, "lambda0")
        row("Temperature", self.v_temp, "K (optional)", TIP_TEMP, "temp")
        r = ttk.Frame(body)
        r.pack(fill="x", pady=PAD_ROW)
        lab = a._lbl(r, text="Scale", width=lw)
        lab.pack(side="left")
        self.scale_box = ttk.Combobox(r, textvariable=self.v_scale,
                                      values=self._labels, state="readonly",
                                      width=30)
        self.scale_box.pack(side="left", padx=(PAD_X_TIGHT, 0), fill="x",
                            expand=True)
        _tip(a, self.scale_box, TIP_SCALE)
        _tip(a, lab, TIP_SCALE)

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

    # ------------------------------------------------------- compute ---
    def _scale_key(self):
        lab = self.v_scale.get()
        if lab in self._labels:
            return self._keys[self._labels.index(lab)]
        return _P.DEFAULT_SCALE

    def _mark(self, key, bad):
        e = self.entries.get(key)
        if e is None:
            return
        try:
            e.state(["invalid"] if bad else ["!invalid"])
        except tk.TclError:
            pass

    def _on_change(self, *_):
        try:
            self.recompute()
        except Exception:
            # typing must never raise into Tk, whatever slipped through
            self.result = None

    def recompute(self):
        """Re-evaluate from the fields. Returns the result tuple or None."""
        errs = {}
        lam, errs["lambda"] = _parse(self.v_lambda.get(), "R1 wavelength",
                                     positive=True)
        sig, errs["sigma"] = _parse(self.v_sigma.get(), "Uncertainty",
                                    required=False)
        lam0, errs["lambda0"] = _parse(self.v_lambda0.get(),
                                       "Zero-pressure R1", positive=True)
        temp, errs["temp"] = _parse(self.v_temp.get(), "Temperature",
                                    required=False, positive=True)
        for k, msg in errs.items():
            # an empty wavelength is "not yet typed", not an error mark
            self._mark(k, bool(msg) and str(
                {"lambda": self.v_lambda, "sigma": self.v_sigma,
                 "lambda0": self.v_lambda0,
                 "temp": self.v_temp}[k].get()).strip() != "")
        msgs = [m for m in (errs["lambda"], errs["lambda0"], errs["sigma"],
                            errs["temp"]) if m]
        self.result = None
        if not msgs:
            try:
                self.result = _P.pressure_from_r1(
                    lam, sig or 0.0, lam0, self._scale_key(),
                    temperature_K=temp)
            except ValueError as exc:
                msgs.append(str(exc))
                if temp is not None and "temperature" in str(exc):
                    self._mark("temp", True)
        self._show(msgs)
        return self.result

    def _show(self, msgs):
        a = self.app
        if self.result is None:
            self.result_lbl.configure(text="P = --")
            self.detail_lbl.configure(text="Type the R1 wavelength.")
            warn = "; ".join(msgs)
            if warn and warn != "R1 wavelength is empty":
                warn = warn[0].upper() + warn[1:] + "."
            else:
                warn = ""
        else:
            p, s, prov = self.result
            self.result_lbl.configure(text=format_result(p, s))
            bits = [prov["scale_label"]]
            if prov["temperature_shift_nm"] is not None:
                bits.append("thermal shift %+.3f nm removed (Ragan et al. "
                            "1992, T ref %g K)" % (prov["temperature_shift_nm"],
                                                   prov["t_ref_K"]))
            self.detail_lbl.configure(text=", ".join(bits) + ".")
            notes = []
            if prov.get("above_calibrated_range"):
                notes.append("Above the range this scale was calibrated "
                             "for (%g GPa)." % prov["p_max_GPa"])
            if not prov["scale_sigma_included"]:
                notes.append("This scale states no coefficient uncertainty: "
                             "the error bar is the wavelength part only.")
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
            self.app._pressure_last = {
                "lambda": self.v_lambda.get(), "sigma": self.v_sigma.get(),
                "lambda0": self.v_lambda0.get(), "temp": self.v_temp.get(),
                "scale": self._scale_key()}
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
