"""Thermocouple converter dialog.

``open_thermocouple_converter(app)`` opens a small modal window in the
Pressure calculator's design language: two cards (Thermocouple, Result), a
button bar that claims its strip first, the app's own labels, cards, brand
button and tooltips, so the window follows the light, dark and black
themes like every other dialog.

The Thermocouple card takes the type (S, R or B), the cold-junction
temperature and the measured voltage. Every field is checked as the user
types; a bad field never raises: the result line goes blank, the field is
marked invalid and one warning line says what is wrong. "Use in Pressure
calculator" closes this window and opens the Pressure calculator on the
ruby gauge with the sample temperature set to the result in K, as the
GSECARS page fills its ruby temperature from its thermocouple result.

What was typed is kept on the app for the session (``app._thermo_last``).
All the math lives in ``thermocouple.py``.

Nhan Ta / Lee Lab, Dec 2026.
"""

import sys
import tkinter as tk
from tkinter import ttk

import thermocouple as _T

TITLE = "Thermocouple converter"

TIP_TYPE = ("The thermocouple type. S, R and B are the platinum types used "
            "in resistive and laser-heated cells. Type B only works above "
            "about 90 C.")
TIP_CJ = ("Temperature of the cold (reference) junction, in C: where the "
          "thermocouple wires meet the copper leads, usually room "
          "temperature. The correction is valid up to 250 C; type B is "
          "almost insensitive to it.")
TIP_EMF = ("The voltage the meter reads, in mV. Values are exact with the "
           "cold junction at 0 C; any other cold junction adds its own "
           "voltage first.")
TIP_RESULT = ("Temperature in C and K. The line below gives the fit "
              "error of the NIST polynomial used, not the uncertainty of "
              "the measurement.")
TIP_USE = ("Close this window and open the Pressure calculator on the ruby "
           "gauge with this temperature (in K) as the sample temperature.")
TIP_COPY = "Copy the result line to the clipboard (Alt+C)."
TIP_CLOSE = "Close the converter (Esc)."
USE_LABEL = "Use in Pressure calculator"


def _mod(app):
    """The module the App class lives in (app.py, whatever it was run as)."""
    return sys.modules.get(type(app).__module__)


def _const(app, name, default):
    return getattr(_mod(app), name, default)


def _tip(app, widget, text):
    cls = _const(app, "Tooltip", None)
    if cls is not None:
        try:
            return cls(widget, text)
        except Exception:
            pass
    return None


def _parse(text, name, required=True):
    """(value, error). An empty optional field gives (None, None)."""
    t = str(text).strip().replace(",", ".")
    if not t:
        return (None, ("%s is empty" % name) if required else None)
    try:
        v = float(t)
    except ValueError:
        return None, "%s is not a number" % name
    if v != v or v in (float("inf"), float("-inf")):
        return None, "%s is not a number" % name
    return v, None


def format_result(res):
    """The one result string: 'T = 1234.5 C = 1507.7 K'."""
    return "T = %.1f C = %.1f K" % (res["T_C"], res["T_K"])


def _load_memory(last):
    """(type key, cold junction text, voltage text)."""
    key, cj, emf = _T.TYPES[0], "0", ""
    if isinstance(last, dict):
        if last.get("type") in _T.TYPES:
            key = last["type"]
        if last.get("cj") is not None:
            cj = str(last["cj"])
        if last.get("emf") is not None:
            emf = str(last["emf"])
    return key, cj, emf


class ThermocoupleConverter(object):
    """State and widgets of one open converter window."""

    def __init__(self, app):
        self.app = app
        self.result = None          # thermocouple.convert dict, or None
        key, cj, emf = _load_memory(getattr(app, "_thermo_last", None))
        self._labels = [_T.type_label(k) for k in _T.TYPES]
        self.v_type = tk.StringVar(value=_T.type_label(key))
        self.v_cj = tk.StringVar(value=cj)
        self.v_emf = tk.StringVar(value=emf)
        self._fitted = False
        self._build()
        for v in (self.v_type, self.v_cj, self.v_emf):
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
        w, h = a._dialog_size(46, 30)
        self._w = w
        a._center_on_root(win, w, h)
        a._apply_titlebar(win)
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)

        # the button bar claims its strip first, so a short window squeezes
        # the cards and never clips a button
        bar = ttk.Frame(win, padding=(10, 8))
        bar.pack(side="bottom", fill="x")
        # 4 px plus the first card's PAD_ROW is the 8 px dialog top; no
        # bottom padding, so the bar's own 8 px is the one gap above it
        main = ttk.Frame(win, padding=(12, 4, 12, 0))
        main.pack(side="top", fill="both", expand=True)

        # ---- Thermocouple. Widgets are created in visual order, so Tab
        # follows the rows.
        card = a._card(main, grow="x")
        card.pack(fill="x", pady=PAD_ROW)
        card.set_title(a._lf_header(card, "Thermocouple"))
        body = card.body
        lw = 14
        self.entries = {}

        def new_row():
            r = ttk.Frame(body)
            r.pack(fill="x", pady=PAD_ROW)
            return r

        def label(r, text, tip):
            lab = a._lbl(r, text=text, width=lw)
            lab.pack(side="left")
            _tip(a, lab, tip)
            return lab

        def entry(r, var, key, tip, unit):
            e = ttk.Entry(r, textvariable=var, width=10)
            e.pack(side="left", padx=(PAD_X_TIGHT, 0))
            self.entries[key] = e
            _tip(a, e, tip)
            a._lbl(r, text=unit, width=4).pack(side="left",
                                                padx=(PAD_X_TIGHT, 0))
            return e

        r = new_row()
        label(r, "Type", TIP_TYPE)
        self.type_box = ttk.Combobox(r, textvariable=self.v_type,
                                     values=self._labels, state="readonly",
                                     width=30)
        self.type_box.pack(side="left", padx=(PAD_X_TIGHT, 0), fill="x",
                           expand=True)
        _tip(a, self.type_box, TIP_TYPE)

        r = new_row()
        label(r, "Cold junction", TIP_CJ)
        entry(r, self.v_cj, "cj", TIP_CJ, "C")

        r = new_row()
        label(r, "Voltage", TIP_EMF)
        entry(r, self.v_emf, "emf", TIP_EMF, "mV")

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
            wrap0 = int(a._em() * 32)
        except Exception:
            wrap0 = 280
        for lab in (self.detail_lbl, self.warn_lbl):
            # a start wrap so a long line cannot set the window's width;
            # after that the line re-wraps to whatever its row is given
            lab.configure(wraplength=wrap0)
            lab.bind("<Configure>", self._wrap)

        # ---- buttons
        self.close_btn = ttk.Button(bar, text="Close", command=self.close)
        self.close_btn.pack(side="right")
        _tip(a, self.close_btn, TIP_CLOSE)
        self.copy_btn = ttk.Button(bar, text="Copy", command=self.copy,
                                   underline=0)
        self.copy_btn.pack(side="right", padx=(0, PAD_X))
        _tip(a, self.copy_btn, TIP_COPY)
        self.use_btn = a._brand_button(bar, USE_LABEL, self.use_in_pressure)
        self.use_btn.pack(side="left")
        _tip(a, self.use_btn, TIP_USE)

        win.bind("<Alt-c>", lambda e: self.copy())
        win.bind("<Alt-C>", lambda e: self.copy())
        try:
            a._iconize_buttons(win)
        except Exception:
            pass
        win.resizable(True, False)
        self.fit()
        try:
            self.entries["emf"].focus_set()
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
        """The idiom's width (wider if the content asks), the height the
        content asks for, through the app's _fit_dialog."""
        try:
            self.win.update_idletasks()
            pad = max(0, self._w - self.win.winfo_reqwidth())
            self.app._fit_dialog(self.win, pad_w=pad, keep_pos=self._fitted)
            self._fitted = True
        except (tk.TclError, AttributeError):
            pass

    # ------------------------------------------------------- compute ---
    def type_key(self):
        lab = self.v_type.get()
        if lab in self._labels:
            return _T.TYPES[self._labels.index(lab)]
        return _T.TYPES[0]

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
        """Re-evaluate from the fields. Returns the result dict or None."""
        emf, e_emf = _parse(self.v_emf.get(), "Voltage")
        cj, e_cj = _parse(self.v_cj.get(), "Cold junction", required=False)
        self._mark("emf", bool(e_emf) and self.v_emf.get().strip() != "")
        self._mark("cj", bool(e_cj))
        msgs = [m for m in (e_emf, e_cj) if m]
        self.result = None
        if not msgs:
            try:
                self.result = _T.convert(self.type_key(), emf,
                                         cj if cj is not None else 0.0)
            except ValueError as exc:
                msgs.append(str(exc))
        self._show(msgs)
        return self.result

    def _show(self, msgs):
        a = self.app
        r = self.result
        if r is None:
            self.result_lbl.configure(text="T = --")
            self.detail_lbl.configure(text="Type the thermocouple voltage.")
            warn = "; ".join(msgs)
            if warn and warn != "Voltage is empty":
                warn = warn[0].upper() + warn[1:] + "."
            else:
                warn = ""
        else:
            self.result_lbl.configure(text=format_result(r))
            self.detail_lbl.configure(
                text="Total %.4f mV (%.4f measured %s %.4f cold junction), "
                     "type %s range %s, polynomial fit error +/- %g C."
                     % (r["emf_total_mV"], r["emf_measured_mV"],
                        "-" if r["emf_cold_junction_mV"] < 0 else "+",
                        abs(r["emf_cold_junction_mV"]), r["type"],
                        r["range"], r["err_C"]))
            warn = " ".join(r["notes"])
        try:
            a._show_status(self.warn_lbl, warn)
        except Exception:
            pass
        on = "normal" if r is not None else "disabled"
        for b in (self.use_btn, self.copy_btn):
            try:
                b.configure(state=on)
            except tk.TclError:
                pass
        self.fit()

    # ------------------------------------------------------- actions ---
    def _remember(self):
        try:
            self.app._thermo_last = {"type": self.type_key(),
                                     "cj": self.v_cj.get(),
                                     "emf": self.v_emf.get()}
        except Exception:
            pass

    def copy(self):
        if self.result is None:
            return None
        txt = format_result(self.result)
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

    def use_in_pressure(self):
        """Close, then open the Pressure calculator on ruby with the
        sample temperature set to T in K. Returns the calculator."""
        if self.result is None:
            return None
        t_k = "%.1f" % self.result["T_K"]
        self.close()
        opener = getattr(self.app, "_open_pressure_calc", None)
        if opener is None:
            return None
        calc = opener()
        if calc is None:
            return None
        try:
            calc.set_gauge("ruby")
            calc.v_temp.set(t_k)
        except Exception:
            pass
        return calc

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
        if getattr(self.app, "_thermo_conv", None) is self:
            self.app._thermo_conv = None


def open_thermocouple_converter(app):
    """Open (or raise) the converter. Returns the ThermocoupleConverter."""
    cur = getattr(app, "_thermo_conv", None)
    if cur is not None:
        try:
            if cur.win.winfo_exists():
                cur.win.deiconify()
                cur.win.lift()
                return cur
        except tk.TclError:
            pass
    conv = ThermocoupleConverter(app)
    app._thermo_conv = conv
    try:
        conv.win.grab_set()
    except tk.TclError:
        pass
    return conv
