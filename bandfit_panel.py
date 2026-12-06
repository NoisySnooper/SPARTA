"""
bandfit_panel.py  --  the "Band fit" window.

`open_bandfit(app)` opens one non-modal tool window over the main window
(or raises the one already open).  It reads the loaded traces from
`app.results`, honors which traces are ticked, and paints itself with the
app's own cards, labels, fonts and theme hooks, the way `fringe_popout.py`
does, so it reads as part of SPARTA in every theme.

The numbers come from `bandfit.py`.  Fits are made on a wavenumber axis
(cm-1); the plot and the typed window limits may be shown in nm or cm-1.

    left    Trace (picker, ticked only, data source), Window (limits typed
            or dragged on the plot), Model (bands, shape, baseline, optional
            centers), Fit / Fit all traces, Result (message and quality)
    right   the fit over the data with each band and the baseline, the
            residual strip under it; or Parameter vs pressure; the results
            table under the plot
    bottom  Save table..., Close

Keys: Return fits, Ctrl+Return fits every trace, Page Up / Page Down step
the trace, Escape closes.

Fit all traces runs one trace per Tk idle step, so the main window keeps
answering while a long series is fitted, and the button turns into Stop.

Nhan Ta / Lee Lab, Dec 2026.
"""

import math
import sys
import tkinter as tk
from tkinter import filedialog, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import (FigureCanvasTkAgg,
                                               NavigationToolbar2Tk)
from matplotlib.figure import Figure

import bandfit

WIN_ATTR = "_bandfit_win"        # the Toplevel, on the app (singleton)
VIEW_ATTR = "_bandfit_view"      # this module's window object, on the app

WIN_W_EM, WIN_H_EM = 168, 104
MAX_BANDS = 8

SHAPE_MAP = {"gaussian": "Gaussian", "lorentzian": "Lorentzian",
             "pvoigt": "Pseudo-Voigt"}
BASE_MAP = {"none": "None", "constant": "Constant", "linear": "Linear",
            "quadratic": "Quadratic"}
DATA_MAP = {"raw": "Absorbance", "shown": "As plotted (defringe)",
            "smooth": "Smoothed"}
UNIT_MAP = {"nm": "nm", "cm-1": "cm-1"}
PARAM_MAP = {"center": "Center", "fwhm": "FWHM", "area": "Area",
             "height": "Height"}
VIEW_FIT, VIEW_SERIES = "fit", "series"

# band colours, by page brightness (light page, dark page)
BAND_COLS = (("#E4581C", "#B98A0E", "#2a8a4a", "#8E44AD", "#C2185B",
              "#00838F", "#6D4C41", "#546E7A"),
             ("#FF8149", "#F2BE3A", "#5FC27E", "#B388FF", "#F06292",
              "#4DD0E1", "#BCAAA4", "#90A4AE"))
FIT_COL = ("#1D3EC0", "#6C86FF")

TIPS = {
    "trace": "The trace to fit. Page Up and Page Down step through them.",
    "prev": "Previous trace.",
    "next": "Next trace.",
    "ticked": "List only the traces ticked in the main window. Fit all "
              "traces then fits only those.",
    "data": "What is fitted: the raw absorbance, the curve as plotted "
            "(defringed when Defringe is on), or the smoothed curve.",
    "unit": "The unit of the plot and of the typed limits and centers. "
            "The fit itself always runs in cm-1.",
    "lo": "Lower edge of the fit window. Drag across the plot to set both "
          "edges.",
    "hi": "Upper edge of the fit window. Drag across the plot to set both "
          "edges.",
    "whole": "Set the window to the whole trace.",
    "nbands": "How many bands to fit inside the window.",
    "shape": "The band shape, used for every band. Pseudo-Voigt fits a "
             "Lorentzian fraction per band.",
    "base": "The baseline under the bands: none, constant, linear or "
            "quadratic.",
    "centers": "Optional starting centers, comma separated, in the plot "
               "unit. Blank finds the bands automatically.",
    "fit": "Fit this trace. Return does the same.",
    "fitall": "Fit every trace in pressure order, each seeded from the "
              "one before. Ctrl+Return does the same.",
    "view_fit": "Show the fit over the data, with the residuals under it.",
    "view_series": "Show a band parameter against pressure for every "
                   "fitted trace.",
    "param": "The parameter plotted against pressure.",
    "table": "One row per band per fitted trace, with 1-sigma "
             "uncertainties. Click a row to show that trace.",
    "redchi": "Reduced chi-square: the misfit measured against the noise "
              "of the data. Near 1 means the model describes the data to "
              "within the noise. Much larger means a missing band, or the "
              "wrong baseline or shape. It is not meaningful on smoothed "
              "data, because smoothing correlates the noise.",
    "save": "Write the table to a CSV file.",
    "close": "Close this window. Escape does the same.",
}


#: The plot toolbar's buttons. Back, Forward and Subplots are left out:
#: the two history arrows drew as broken light squares on the dark and
#: black themes, and the window lays out its own margins.
TOOLBAR_KEEP = ("Home", "Pan", "Zoom", "Save")


class _Toolbar(NavigationToolbar2Tk):
    toolitems = tuple(t for t in NavigationToolbar2Tk.toolitems
                      if t[0] in TOOLBAR_KEEP)


def open_bandfit(app):
    """Open the Band fit window for `app`, or raise the one already open.
    Returns the Toplevel."""
    raise_existing = getattr(app, "_raise_existing", None)
    if callable(raise_existing):
        win = raise_existing(WIN_ATTR)
        if win is not None:
            return win
    else:
        win = getattr(app, WIN_ATTR, None)
        try:
            if win is not None and win.winfo_exists():
                win.deiconify()
                win.lift()
                return win
        except tk.TclError:
            pass
    return BandFitWindow(app).open()


def _appmod(app):
    return sys.modules.get(type(app).__module__)


def _fmt_pm(v, e):
    """'12000.3 ± 1.6': the value to the precision its error allows."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return ""
    if not np.isfinite(v):
        return ""
    try:
        e = float(e)
    except (TypeError, ValueError):
        e = float("nan")
    if not (np.isfinite(e) and e > 0):
        return "%.5g" % v
    d = int(min(6, max(0, 1 - math.floor(math.log10(e)))))
    return "%.*f ± %.*f" % (d, v, d, e)


def _luma(col):
    from matplotlib.colors import to_rgb
    try:
        r, g, b = to_rgb(col)
    except ValueError:
        return 1.0
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


class BandFitWindow(object):
    """The Band fit window.  One per app."""

    def __init__(self, app):
        self.app = app
        self.win = None
        self.fits = {}              # label -> (record, fit result)
        self.fig = None
        self.canvas = None
        self.tkcanvas = None
        self.toolbar = None
        self.ax = None
        self.axr = None
        self._span = None
        self._traces = []           # (var, trace id) on app variables
        self._theme_job = None
        self._resize_job = None
        self._sash_set = False
        self._vsash_set = False
        self.inner = None
        self.pw = None
        self.vp = None
        self._series_job = None
        self._series_gen = None
        self._series_n = 0
        self._series_done = 0
        self._xlim_keep = None      # (label, unit, xlim) of the last fit view
        self._labels = []
        self.tree = None
        self.status = None
        self.quality = None

    # ==================================================================
    # small app helpers, each guarded so a bare harness still works
    # ==================================================================
    def _const(self, name, default=None):
        return getattr(_appmod(self.app), name, default)

    def _tip(self, widget, key):
        T = self._const("Tooltip")
        if T is not None:
            try:
                T(widget, TIPS.get(key, key))
            except Exception:
                pass

    def _lbl(self, parent, text="", **kw):
        fn = getattr(self.app, "_lbl", None)
        if callable(fn):
            return fn(parent, text=text, **kw)
        kw.pop("foreground", None)
        return ttk.Label(parent, text=text, **kw)

    def _card(self, parent, title):
        a = self.app
        c = a._card(parent, grow="x")
        c.pack(fill="x", pady=(2, 7))
        c.set_title(a._lf_header(c, title))
        return c.body

    def _row(self, parent, pady=None):
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=self._const("PAD_ROW", (4, 1))
               if pady is None else pady)
        return f

    def _combo(self, parent, var, mapping, command=None, width=14):
        fn = getattr(self.app, "_mapped_combo", None)
        if callable(fn):
            return fn(parent, var, mapping, command=command, width=width)
        cb = ttk.Combobox(parent, textvariable=var, values=list(mapping),
                          state="readonly", width=width)
        if command:
            cb.bind("<<ComboboxSelected>>", lambda e: command())
        return cb

    def _page(self):
        """(face, ink) of the plot page, the main figure's own choice."""
        try:
            return self.app._mpl_colors()
        except Exception:
            return ("white", "#1c2530")

    def _muted(self):
        try:
            return self.app._muted_fg()
        except Exception:
            return "#888888"

    def _xvar_label(self):
        return str(getattr(self.app, "_xvar_label", "") or "Pressure (GPa)")

    def _relabel(self, s):
        fn = getattr(self.app, "_relabel", None)
        if callable(fn):
            try:
                return fn(s)
            except Exception:
                pass
        return s

    # ==================================================================
    # open / close
    # ==================================================================
    def open(self):
        a = self.app
        win = tk.Toplevel(a.root)
        win.title("Band fit")
        try:
            win.transient(a.root)
        except tk.TclError:
            pass
        self.win = win
        setattr(a, WIN_ATTR, win)
        setattr(a, VIEW_ATTR, self)
        try:
            w, h = a._dialog_size(WIN_W_EM, WIN_H_EM)
        except Exception:
            w, h = 1100, 720
        try:
            a._center_on_root(win, w, h)
        except Exception:
            win.geometry("%dx%d" % (w, h))
        try:
            a._apply_titlebar(win)
        except Exception:
            pass
        try:
            win.resizable(True, True)
        except tk.TclError:
            pass
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Destroy>", self._on_destroy, add="+")
        self._make_vars()
        self._build()
        self._bind_keys()
        self._follow_theme()
        self._refresh_traces()
        self._whole_trace(redraw=False)
        try:
            a._iconize_buttons(win)
        except Exception:
            pass
        self._retheme()
        return win

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self.win:
            return
        self._cleanup()

    def close(self):
        win = self.win
        self._cleanup()
        if win is not None:
            try:
                win.destroy()
            except tk.TclError:
                pass

    def _cleanup(self):
        if self.win is None:
            return
        self.win = None
        self._stop_series()
        for var, tid in self._traces:
            try:
                var.trace_remove("write", tid)
            except (tk.TclError, ValueError):
                pass
        self._traces = []
        for attr in ("_theme_job", "_resize_job"):
            job = getattr(self, attr, None)
            setattr(self, attr, None)
            if job is not None:
                try:
                    self.app.root.after_cancel(job)
                except (tk.TclError, ValueError):
                    pass
        if self._span is not None:
            try:
                self._span.disconnect_events()
            except Exception:
                pass
            self._span = None
        a = self.app
        if getattr(a, VIEW_ATTR, None) is self:
            setattr(a, VIEW_ATTR, None)
            setattr(a, WIN_ATTR, None)

    # ==================================================================
    # state
    # ==================================================================
    def _make_vars(self):
        a, win = self.app, self.win
        unit = "nm"
        try:
            if a.xunit.get() == "wn":
                unit = "cm-1"
        except Exception:
            pass
        self.trace_v = tk.StringVar(win, "")
        self.ticked_v = tk.BooleanVar(win, True)
        self.data_v = tk.StringVar(win, "raw")
        self.unit_v = tk.StringVar(win, unit)
        self.lo_v = tk.StringVar(win, "")
        self.hi_v = tk.StringVar(win, "")
        self.nb_v = tk.StringVar(win, "1")
        self.shape_v = tk.StringVar(win, "gaussian")
        self.base_v = tk.StringVar(win, "linear")
        self.centers_v = tk.StringVar(win, "")
        self.view_v = tk.StringVar(win, VIEW_FIT)
        self.param_v = tk.StringVar(win, "center")
        self._unit_seen = unit

    def _scope(self):
        """The records the window works on, in the app's order."""
        a = self.app
        recs = list(getattr(a, "results", None) or [])
        if self.ticked_v.get():
            tv = getattr(a, "trace_vars", {}) or {}
            ticked = []
            for r in recs:
                v = tv.get(r.get("label"))
                try:
                    if v is None or v.get():
                        ticked.append(r)
                except tk.TclError:
                    ticked.append(r)
            if ticked:
                recs = ticked
        return recs

    def _refresh_traces(self):
        # a new Run replaces the records: fits of traces that are gone
        # would describe data no longer loaded, so they leave the table
        live = set(id(r) for r in (getattr(self.app, "results", None) or []))
        stale = [k for k, (rec, _res) in self.fits.items()
                 if id(rec) not in live]
        for k in stale:
            del self.fits[k]
        if stale and self.tree is not None:
            self._refresh_table()
        recs = bandfit.pressure_order(self._scope())
        self._labels = [r.get("label", "") for r in recs]
        self._by_label = dict((r.get("label", ""), r) for r in recs)
        try:
            self.trace_cb.configure(values=[self._relabel(s)
                                            for s in self._labels])
        except (AttributeError, tk.TclError):
            pass
        cur = self.trace_v.get()
        if cur not in self._by_label:
            self.trace_v.set(self._labels[0] if self._labels else "")
        self._sync_trace_combo()

    def _sync_trace_combo(self):
        try:
            self.trace_disp.set(self._relabel(self.trace_v.get()))
        except AttributeError:
            pass

    def _record(self):
        lab = self.trace_v.get()
        rec = getattr(self, "_by_label", {}).get(lab)
        if rec is None:
            for r in getattr(self.app, "results", None) or []:
                if r.get("label") == lab:
                    return r
        return rec

    def _yfunc(self):
        mode = self.data_v.get()
        a = self.app
        if mode == "shown" and callable(getattr(a, "_abs", None)):
            def f(r):
                try:
                    return a._abs(r)
                except Exception:
                    return r["absorbance"]
            return f
        if mode == "smooth" and callable(getattr(a, "_smoothed", None)):
            def g(r):
                try:
                    return a._smoothed(r)
                except Exception:
                    return r["absorbance"]
            return g
        return None

    # ---- units ---------------------------------------------------------
    def _to_disp(self, x_cm):
        if self.unit_v.get() == "nm":
            return bandfit.cm1_to_nm(x_cm)
        return np.asarray(x_cm, float)

    def _from_disp(self, v):
        if self.unit_v.get() == "nm":
            return bandfit.nm_to_cm1(v)
        return float(v)

    def _fmt_disp(self, v):
        return ("%.1f" if self.unit_v.get() == "nm" else "%.0f") % v

    def _unit_label(self):
        return ("Wavelength (nm)" if self.unit_v.get() == "nm"
                else "Wavenumber (cm$^{-1}$)")

    def _on_unit(self):
        """Carry the typed limits and centers over into the new unit."""
        old, new = self._unit_seen, self.unit_v.get()
        if old == new:
            return
        self._unit_seen = new

        def conv(s):
            try:
                v = float(s)
            except ValueError:
                return s
            if v <= 0:
                return s
            return ("%.1f" if new == "nm" else "%.0f") % (1e7 / v)
        lo, hi = conv(self.lo_v.get()), conv(self.hi_v.get())
        try:
            if float(lo) > float(hi):
                lo, hi = hi, lo
        except ValueError:
            pass
        self.lo_v.set(lo)
        self.hi_v.set(hi)
        cs = [c for c in self.centers_v.get().replace(";", ",").replace(
            " ", ",").split(",") if c.strip()]
        self.centers_v.set(", ".join(conv(c) for c in cs))
        self._unit_lbl_a.configure(text=new)
        self._unit_lbl_b.configure(text=new)
        self._xlim_keep = None
        self.redraw()

    # ---- the inputs, validated ----------------------------------------
    def _window_cm1(self):
        try:
            lo = float(self.lo_v.get())
            hi = float(self.hi_v.get())
        except ValueError:
            raise ValueError("Type both window limits as numbers.")
        if lo == hi:
            raise ValueError("The window limits are equal: widen the "
                             "window.")
        if self.unit_v.get() == "nm" and (lo <= 0 or hi <= 0):
            raise ValueError("Wavelength limits must be positive.")
        a, b = self._from_disp(lo), self._from_disp(hi)
        return (min(a, b), max(a, b))

    def _n_bands(self):
        try:
            n = int(float(self.nb_v.get()))
        except ValueError:
            raise ValueError("The band count must be a whole number.")
        if not 1 <= n <= MAX_BANDS:
            raise ValueError("Use between 1 and %d bands." % MAX_BANDS)
        return n

    def _centers_cm1(self, n):
        txt = self.centers_v.get().replace(";", ",").replace(" ", ",")
        parts = [p for p in txt.split(",") if p.strip()]
        if not parts:
            return None
        try:
            vals = [float(p) for p in parts]
        except ValueError:
            raise ValueError("Centers must be numbers separated by commas.")
        if len(vals) > n:
            raise ValueError("%d centers typed for %d bands." % (len(vals),
                                                                 n))
        if self.unit_v.get() == "nm" and any(v <= 0 for v in vals):
            raise ValueError("Wavelength centers must be positive.")
        return [self._from_disp(v) for v in vals]

    def _settings(self):
        n = self._n_bands()
        return dict(window=self._window_cm1(), n_bands=n,
                    shape=self.shape_v.get(), baseline=self.base_v.get(),
                    centers=self._centers_cm1(n),
                    # smoothing correlates the noise: redchi means nothing
                    check_redchi=self.data_v.get() != "smooth")

    # ==================================================================
    # the build
    # ==================================================================
    def _build(self):
        a, win = self.app, self.win
        PX = self._const("PAD_X", 6)
        # rule 14: the button bar claims its strip first
        bar = ttk.Frame(win, padding=(10, 6))
        bar.pack(side="bottom", fill="x")
        close = ttk.Button(bar, text="Close", command=self.close)
        close.pack(side="right")
        self._tip(close, "close")
        save = ttk.Button(bar, text="Save table...", command=self.save_table)
        save.pack(side="right", padx=(0, PX))
        self._tip(save, "save")
        self.save_btn = save

        pw = ttk.Panedwindow(win, orient="horizontal")
        pw.pack(side="top", fill="both", expand=True)
        self.pw = pw
        left = ttk.Frame(pw)
        right = ttk.Frame(pw)
        pw.add(left, weight=0)
        pw.add(right, weight=1)
        host = getattr(a, "_scroll_host", None)
        if callable(host):
            hostf, inner = host(left)
            hostf.pack(fill="both", expand=True)
        else:
            inner = ttk.Frame(left)
            inner.pack(fill="both", expand=True)
        col = ttk.Frame(inner, padding=(10, 8))
        col.pack(fill="both", expand=True)
        self.inner = inner
        self._card_trace(col)
        self._card_window(col)
        self._card_model(col)
        self._card_actions(col)
        self._card_result(col)
        self._build_right(right)
        # a weight-0 pane has no width until it is mapped: the sash is set
        # once the window is realized, and again while the cards settle,
        # until the reader drags it (fringe_popout's _init_sash)
        pw.bind("<Configure>", lambda e: self._init_sash(), add="+")
        pw.bind("<ButtonRelease-1>", self._freeze_sash, add="+")
        for ms in (60, 220, 500, 900):
            try:
                self.app.root.after(ms, self._init_sash)
            except tk.TclError:
                pass

    def _freeze_sash(self, _e=None):
        self._sash_set = True

    def _init_sash(self):
        if self.win is None:
            return
        try:
            em = self.app._em()
        except Exception:
            em = 7
        try:
            if not self._sash_set and self.pw.winfo_width() >= em * 40:
                want = self.inner.winfo_reqwidth() + int(em * 3)
                want = min(want, int(self.pw.winfo_width() * 0.36))
                if self.pw.sashpos(0) < want:
                    self.pw.sashpos(0, want)
            h = self.vp.winfo_height()
            if not self._vsash_set and h >= em * 30:
                self.vp.sashpos(0, int(h * 0.68))
                self._vsash_set = True
        except (AttributeError, tk.TclError):
            pass

    def _card_trace(self, parent):
        PXT = self._const("PAD_X_TIGHT", 2)
        PX = self._const("PAD_X", 6)
        b = self._card(parent, "Trace")
        r = self._row(b)
        pv = ttk.Button(r, text="◀", width=2,
                        command=lambda: self.step_trace(-1))
        pv.pack(side="left")
        nx = ttk.Button(r, text="▶", width=2,
                        command=lambda: self.step_trace(1))
        nx.pack(side="right")
        # the combobox shows the relabelled names; trace_v keeps the raw one
        self.trace_disp = tk.StringVar(self.win, "")
        cb = ttk.Combobox(r, textvariable=self.trace_disp, state="readonly",
                          width=18, postcommand=self._refresh_traces)
        cb.pack(side="left", fill="x", expand=True, padx=(PXT, PXT))
        cb.bind("<<ComboboxSelected>>", self._on_trace_pick)
        self.trace_cb = cb
        self._tip(cb, "trace")
        self._tip(pv, "prev")
        self._tip(nx, "next")
        r = self._row(b)
        ck = ttk.Checkbutton(r, text="Ticked traces only",
                             variable=self.ticked_v,
                             command=self._refresh_traces_redraw)
        ck.pack(side="left")
        self._tip(ck, "ticked")
        r = self._row(b)
        self._lbl(r, "Data", width=9).pack(side="left")
        dc = self._combo(r, self.data_v, DATA_MAP,
                         command=self.redraw, width=16)
        dc.pack(side="left", fill="x", expand=True, padx=(PX, 0))
        self._tip(dc, "data")

    def _card_window(self, parent):
        PX = self._const("PAD_X", 6)
        PXT = self._const("PAD_X_TIGHT", 2)
        b = self._card(parent, "Window")
        r = self._row(b)
        self._lbl(r, "Unit", width=9).pack(side="left")
        uc = self._combo(r, self.unit_v, UNIT_MAP, command=self._on_unit,
                         width=7)
        uc.pack(side="left", padx=(PX, 0))
        self._tip(uc, "unit")
        wb = ttk.Button(r, text="Whole trace", command=self._whole_trace)
        wb.pack(side="right")
        self._tip(wb, "whole")
        r = self._row(b)
        self._lbl(r, "From", width=9).pack(side="left")
        lo = ttk.Entry(r, textvariable=self.lo_v, width=9)
        lo.pack(side="left", padx=(PX, 0))
        self._unit_lbl_a = self._lbl(r, self.unit_v.get())
        self._unit_lbl_a.pack(side="left", padx=(PXT, PX))
        self._lbl(r, "to").pack(side="left")
        hi = ttk.Entry(r, textvariable=self.hi_v, width=9)
        hi.pack(side="left", padx=(PX, 0))
        self._unit_lbl_b = self._lbl(r, self.unit_v.get())
        self._unit_lbl_b.pack(side="left", padx=(PXT, 0))
        for e in (lo, hi):
            e.bind("<FocusOut>", lambda _e: self.redraw(), add="+")
        self._tip(lo, "lo")
        self._tip(hi, "hi")
        self.lo_entry, self.hi_entry = lo, hi
        hint = self._lbl(b, "Drag across the plot to set the window.",
                         foreground=self._const("MUTED"))
        hint.pack(fill="x", pady=self._const("PAD_TIGHT", (0, 1)))

    def _card_model(self, parent):
        PX = self._const("PAD_X", 6)
        b = self._card(parent, "Model")
        r = self._row(b)
        self._lbl(r, "Bands", width=9).pack(side="left")
        sp = ttk.Spinbox(r, textvariable=self.nb_v, from_=1, to=MAX_BANDS,
                         increment=1, width=4, state="readonly")
        sp.pack(side="left", padx=(PX, 0))
        self._tip(sp, "nbands")
        self.nb_spin = sp
        r = self._row(b)
        self._lbl(r, "Shape", width=9).pack(side="left")
        sc = self._combo(r, self.shape_v, SHAPE_MAP, width=14)
        sc.pack(side="left", fill="x", expand=True, padx=(PX, 0))
        self._tip(sc, "shape")
        r = self._row(b)
        self._lbl(r, "Baseline", width=9).pack(side="left")
        bc = self._combo(r, self.base_v, BASE_MAP, width=14)
        bc.pack(side="left", fill="x", expand=True, padx=(PX, 0))
        self._tip(bc, "base")
        r = self._row(b)
        self._lbl(r, "Centers", width=9).pack(side="left")
        ce = ttk.Entry(r, textvariable=self.centers_v, width=16)
        ce.pack(side="left", fill="x", expand=True, padx=(PX, 0))
        self._tip(ce, "centers")
        self.centers_entry = ce
        hint = self._lbl(b, "Optional. Blank finds the bands itself.",
                         foreground=self._const("MUTED"))
        hint.pack(fill="x", pady=self._const("PAD_TIGHT", (0, 1)))

    def _card_actions(self, parent):
        PX = self._const("PAD_X", 6)
        r = self._row(parent, (4, 8))
        bb = getattr(self.app, "_brand_button", None)
        if callable(bb):
            fit = bb(r, "Fit", self.fit_current)
        else:
            fit = ttk.Button(r, text="Fit", command=self.fit_current)
        fit.pack(side="left")
        self._tip(fit, "fit")
        self.fit_btn = fit
        fa = ttk.Button(r, text="Fit all traces", command=self._fit_all_btn)
        fa.pack(side="left", padx=(PX, 0))
        self._tip(fa, "fitall")
        self.fitall_btn = fa

    def _card_result(self, parent):
        b = self._card(parent, "Result")
        st = self._lbl(b, "Pick a window and press Fit.",
                       foreground=self._const("STATE"), justify="left")
        st.pack(fill="x", pady=self._const("PAD_ROW", (4, 1)))
        self.status = st
        self._status_role = self._const("STATE")
        q = self._lbl(b, "", foreground=self._const("MUTED"),
                      justify="left", font=self._mono())
        q.pack(fill="x", pady=self._const("PAD_TIGHT", (0, 1)))
        self.quality = q
        self._tip(q, "redchi")
        for lab in (st, q):
            lab.bind("<Configure>", self._wrap, add="+")

    def _mono(self):
        try:
            return self.app._F(0, mono=True)
        except Exception:
            return None

    @staticmethod
    def _wrap(e):
        want = max(80, int(e.width) - 2)
        try:
            if int(str(e.widget.cget("wraplength")) or 0) != want:
                e.widget.configure(wraplength=want)
        except (tk.TclError, ValueError):
            pass

    def _build_right(self, parent):
        PX = self._const("PAD_X", 6)
        top = ttk.Frame(parent, padding=(6, 6, 6, 2))
        top.pack(side="top", fill="x")
        rf = ttk.Radiobutton(top, text="Fit", value=VIEW_FIT,
                             variable=self.view_v, command=self.redraw)
        rf.pack(side="left")
        rs = ttk.Radiobutton(top, text="Parameter vs pressure",
                             value=VIEW_SERIES, variable=self.view_v,
                             command=self.redraw)
        rs.pack(side="left", padx=(PX * 2, 0))
        self._tip(rf, "view_fit")
        self._tip(rs, "view_series")
        self.view_series_rb = rs
        pc = self._combo(top, self.param_v, PARAM_MAP, command=self.redraw,
                         width=9)
        pc.pack(side="left", padx=(PX, 0))
        self._tip(pc, "param")
        self.param_cb = pc

        vp = ttk.Panedwindow(parent, orient="vertical")
        vp.pack(side="top", fill="both", expand=True)
        vp.bind("<ButtonRelease-1>",
                lambda e: setattr(self, "_vsash_set", True), add="+")
        self.vp = vp
        plot = ttk.Frame(vp)
        table = ttk.Frame(vp, padding=(6, 4, 6, 4))
        vp.add(plot, weight=3)
        vp.add(table, weight=1)
        self._build_plot(plot)
        self._build_table(table)

    def _build_plot(self, parent):
        face, _ink = self._page()
        self.fig = Figure(figsize=(7.5, 5.0), dpi=100, facecolor=face)
        self.canvas = FigureCanvasTkAgg(self.fig, master=parent)
        self.tkcanvas = self.canvas.get_tk_widget()
        bar = ttk.Frame(parent)
        bar.pack(side="bottom", fill="x")
        try:
            self.toolbar = _Toolbar(self.canvas, bar)
            self.toolbar.update()
        except Exception:
            self.toolbar = None
        self.tkcanvas.pack(side="top", fill="both", expand=True)
        try:
            self.tkcanvas.configure(highlightthickness=0)
        except tk.TclError:
            pass
        # the margins are worked out for one canvas size: lay them out
        # again once a resize pauses
        self.tkcanvas.bind("<Configure>", self._on_canvas_resize, add="+")
        self._new_axes()

    def _on_canvas_resize(self, _e=None):
        job, self._resize_job = self._resize_job, None
        if job is not None:
            try:
                self.app.root.after_cancel(job)
            except (tk.TclError, ValueError):
                pass
        try:
            self._resize_job = self.app.root.after(150, self._relayout)
        except tk.TclError:
            pass

    def _relayout(self):
        self._resize_job = None
        if self.win is None or self.fig is None:
            return
        self._tight()
        try:
            self.canvas.draw_idle()
        except Exception:
            pass

    def _tight(self):
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.fig.tight_layout(pad=0.6, h_pad=0.2)
        except Exception:
            pass

    def _build_table(self, parent):
        cols = ("trace", "p", "band", "center", "center_nm", "fwhm",
                "height", "area", "fit")
        heads = {"trace": "Trace", "p": self._xvar_label(), "band": "Band",
                 "center": "Center (cm-1)", "center_nm": "Center (nm)",
                 "fwhm": "FWHM (cm-1)", "height": "Height",
                 "area": "Area (cm-1)", "fit": "Fit"}
        em = 7
        try:
            em = self.app._em()
        except Exception:
            pass
        widths = {"trace": 24, "p": 10, "band": 5, "center": 15,
                  "center_nm": 13, "fwhm": 14, "height": 14, "area": 14,
                  "fit": 7}
        tv = ttk.Treeview(parent, columns=cols, show="headings", height=6,
                          selectmode="browse")
        for c in cols:
            tv.heading(c, text=heads[c])
            tv.column(c, width=int(widths[c] * em), minwidth=3 * em,
                      stretch=(c == "trace"),
                      anchor=("w" if c == "trace" else "e"))
        sb = ttk.Scrollbar(parent, command=tv.yview)
        xb = ttk.Scrollbar(parent, orient="horizontal", command=tv.xview)
        tv.configure(yscrollcommand=sb.set, xscrollcommand=xb.set)
        tv.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        xb.grid(row=1, column=0, sticky="ew")
        parent.rowconfigure(0, weight=1)
        parent.columnconfigure(0, weight=1)
        tv.bind("<<TreeviewSelect>>", self._on_row_pick)
        self._tip(tv, "table")
        self.tree = tv
        self._tint_tree_tags()

    def _tint_tree_tags(self):
        if self.tree is None:
            return
        try:
            warn = self.app._semantic_fg(self._const("SEM_WARN", "#c99a2e"))
        except Exception:
            warn = "#c99a2e"
        try:
            self.tree.tag_configure("bad", foreground=warn)
        except tk.TclError:
            pass

    def _bind_keys(self):
        w = self.win
        w.bind("<Escape>", lambda e: self.close())
        w.bind("<Return>", self._key_fit)
        w.bind("<KP_Enter>", self._key_fit)
        w.bind("<Control-Return>", lambda e: (self._fit_all_btn(), "break")[1])
        w.bind("<Prior>", lambda e: (self.step_trace(-1), "break")[1])
        w.bind("<Next>", lambda e: (self.step_trace(1), "break")[1])

    def _key_fit(self, e=None):
        # Return on a button presses that button; everywhere else it fits
        if isinstance(getattr(e, "widget", None), (ttk.Button, tk.Button)):
            return None
        self.fit_current()
        return "break"

    # ==================================================================
    # theme
    # ==================================================================
    def _follow_theme(self):
        a = self.app
        for name in ("theme_mode", "plot_theme_bg", "dark_mode"):
            var = getattr(a, name, None)
            if var is None:
                continue
            try:
                tid = var.trace_add("write", self._theme_soon)
                self._traces.append((var, tid))
            except (AttributeError, tk.TclError):
                pass

    def _theme_soon(self, *_a):
        """The app's own switch runs on the same write; repaint after it."""
        if self.win is None or self._theme_job is not None:
            return
        try:
            self._theme_job = self.app.root.after_idle(self._retheme_now)
        except tk.TclError:
            self._theme_job = None

    def _retheme_now(self):
        self._theme_job = None
        self._retheme()

    def _retheme(self):
        """Repaint what sv_ttk and the app's own walk do not reach."""
        if self.win is None:
            return
        a = self.app
        try:
            uibg, fg = a._theme_palette()[:2]
        except Exception:
            uibg, fg = "#f1eee6", "#201b16"
        try:
            a._apply_titlebar(self.win)
        except Exception:
            pass
        try:
            self.tkcanvas.configure(background=uibg)
        except (AttributeError, tk.TclError):
            pass
        tb = self.toolbar
        if tb is not None:
            self._retint_tree(tb, uibg, fg)
            setter = getattr(tb, "_set_image_for_button", None)
            if callable(setter):
                for w in tb.winfo_children():
                    if getattr(w, "_image_file", None) is None:
                        continue
                    try:
                        setter(w)
                    except Exception:
                        pass
        self._tint_tree_tags()
        self._paint_status()
        self.redraw()

    def _retint_tree(self, widget, bg, fg):
        try:
            widget.configure(background=bg)
        except tk.TclError:
            pass
        try:
            if isinstance(widget, (tk.Label, tk.Button, tk.Checkbutton)):
                widget.configure(foreground=fg, activebackground=bg,
                                 activeforeground=fg, highlightbackground=bg)
        except tk.TclError:
            pass
        try:
            for child in widget.winfo_children():
                self._retint_tree(child, bg, fg)
        except tk.TclError:
            pass

    # ==================================================================
    # status
    # ==================================================================
    def _say(self, text, role=None, quality=""):
        self._status_text = text
        self._status_role = role if role is not None else self._const(
            "STATE")
        try:
            self.status.configure(text=text)
            self.quality.configure(text=quality)
        except (AttributeError, tk.TclError):
            pass
        self._paint_status()

    def _paint_status(self):
        try:
            col = self.app._role_fg(self._status_role, None)
        except Exception:
            col = None
        if col:
            try:
                self.status.configure(fg=col)
            except (AttributeError, tk.TclError):
                pass

    def _warn_role(self):
        return self._const("WARN")

    def _show_result(self, res, label=None):
        if res is None:
            self._say("Not fitted yet. Press Fit.")
            return
        q = ""
        if res.get("ok"):
            q = "Reduced chi-square %.3g" % res["redchi"]
            if self.data_v.get() == "smooth":
                q += "\n(not meaningful on smoothed data)"
            elif res.get("weighting") == "unit":
                q += "\n(no noise estimate: unit weights)"
            noise = res.get("noise_sigma", float("nan"))
            q += "\nR² %.4f   RMS %.3g" % (res["r2"], res["rms"])
            if noise is not None and np.isfinite(noise):
                q += "   noise %.3g" % noise
            q += "\npoints %d" % res["npts"]
        msg = res["message"]
        if label:
            msg = "%s\n%s" % (self._relabel(label), msg)
        self._say(msg, None if res.get("converged") else self._warn_role(),
                  q)

    # ==================================================================
    # actions
    # ==================================================================
    def _on_trace_pick(self, _e=None):
        disp = self.trace_disp.get()
        for lab in self._labels:
            if self._relabel(lab) == disp:
                self.trace_v.set(lab)
                break
        self._after_trace_change()

    def _after_trace_change(self):
        self._sync_trace_combo()
        got = self.fits.get(self.trace_v.get())
        self._show_result(got[1] if got else None)
        self._select_rows_of(self.trace_v.get())
        if self.view_v.get() != VIEW_FIT:
            self.view_v.set(VIEW_FIT)
        self.redraw()

    def _refresh_traces_redraw(self):
        self._refresh_traces()
        self.redraw()

    def step_trace(self, d):
        self._refresh_traces()
        if not self._labels:
            return
        cur = self.trace_v.get()
        i = self._labels.index(cur) if cur in self._labels else 0
        i = max(0, min(len(self._labels) - 1, i + d))
        self.trace_v.set(self._labels[i])
        self._after_trace_change()

    def _whole_trace(self, redraw=True):
        rec = self._record()
        if rec is None:
            return
        x, y = bandfit.record_xy(rec, None)
        ok = np.isfinite(x) & np.isfinite(y) & (x > 0)
        if not ok.any():
            return
        xd = self._to_disp(x[ok])
        self.lo_v.set(self._fmt_disp(float(np.nanmin(xd))))
        self.hi_v.set(self._fmt_disp(float(np.nanmax(xd))))
        if redraw:
            self.redraw()

    def set_window(self, lo, hi, unit=None):
        """Set the fit window (in `unit`, default the window's own)."""
        if unit is not None and unit != self.unit_v.get():
            self.unit_v.set(unit)
            self._on_unit()
        lo, hi = sorted((float(lo), float(hi)))
        self.lo_v.set(self._fmt_disp(lo))
        self.hi_v.set(self._fmt_disp(hi))
        self.redraw()

    def fit_current(self):
        """Fit the picked trace with the current settings.  Returns the fit
        result, or None when there was nothing to fit."""
        if self._series_gen is not None:
            return None
        self._refresh_traces()
        rec = self._record()
        if rec is None:
            self._say("There are no traces to fit. Run a folder first.",
                      self._warn_role())
            return None
        try:
            kw = self._settings()
        except ValueError as exc:
            self._say(str(exc), self._warn_role())
            return None
        x, y = bandfit.record_xy(rec, self._yfunc())
        try:
            res = bandfit.fit_bands(x, y, **kw)
        except Exception as exc:
            self._say("The fit failed: %s" % (exc,), self._warn_role())
            return None
        self.fits[rec.get("label", "")] = (rec, res)
        self._show_result(res)
        self._refresh_table()
        self._select_rows_of(rec.get("label", ""))
        if self.view_v.get() != VIEW_FIT:
            self.view_v.set(VIEW_FIT)
        self.redraw()
        return res

    def _fit_all_btn(self):
        if self._series_gen is not None:
            self._stop_series()
            self._say("Stopped after %d of %d traces."
                      % (self._series_done, self._series_n))
            self._refresh_table()
            self.redraw()
            return
        self.fit_all()

    def fit_all(self, sync=False):
        """Fit every trace in scope in pressure order.  Steps one trace per
        idle turn unless `sync`, so the main window stays live.  Returns
        the number of traces queued."""
        if self._series_gen is not None:
            return 0
        self._refresh_traces()
        recs = self._scope()
        if not recs:
            self._say("There are no traces to fit. Run a folder first.",
                      self._warn_role())
            return 0
        try:
            kw = self._settings()
        except ValueError as exc:
            self._say(str(exc), self._warn_role())
            return 0
        seed = self.fits.get(self.trace_v.get())
        init = None
        if seed is not None:
            r0 = seed[1]
            if (r0.get("converged") and r0["n_bands"] == kw["n_bands"]
                    and r0["shape"] == kw["shape"]):
                init = r0
        self._series_gen = bandfit.iter_series(
            recs, kw["window"], kw["n_bands"], kw["shape"], kw["baseline"],
            centers=kw["centers"], init=init, yfunc=self._yfunc(),
            check_redchi=kw["check_redchi"])
        self._series_n = len(recs)
        self._series_done = 0
        try:
            self.fitall_btn.configure(text="Stop")
        except (AttributeError, tk.TclError):
            pass
        self._say("Fitting %d traces..." % self._series_n)
        if sync:
            while self._series_gen is not None:
                self._series_step(schedule=False)
        else:
            self._series_job = self.app.root.after(1, self._series_step)
        return self._series_n

    def _series_step(self, schedule=True):
        self._series_job = None
        gen = self._series_gen
        if gen is None or self.win is None:
            return
        try:
            rec, res = next(gen)
        except StopIteration:
            self._finish_series()
            return
        except Exception as exc:
            self._stop_series()
            self._say("Fit all traces stopped: %s" % (exc,),
                      self._warn_role())
            return
        self.fits[rec.get("label", "")] = (rec, res)
        self._series_done += 1
        self._say("Fitting %d of %d traces..." % (self._series_done,
                                                  self._series_n))
        if schedule:
            try:
                self._series_job = self.app.root.after(1, self._series_step)
            except tk.TclError:
                self._stop_series()

    def _stop_series(self):
        job, self._series_job = self._series_job, None
        if job is not None:
            try:
                self.app.root.after_cancel(job)
            except (tk.TclError, ValueError):
                pass
        self._series_gen = None
        try:
            self.fitall_btn.configure(text="Fit all traces")
        except (AttributeError, tk.TclError):
            pass

    def _finish_series(self):
        n = self._series_done
        self._stop_series()
        bad = [lab for lab, (_r, res) in self.fits.items()
               if not res.get("converged")]
        if bad:
            self._say("Fitted %d traces. %d need a look (marked in the "
                      "table): %s" % (n, len(bad), ", ".join(
                          self._relabel(b) for b in bad[:4])
                          + (" ..." if len(bad) > 4 else "")),
                      self._warn_role())
        else:
            self._say("Fitted %d traces. Every fit converged." % n)
        self._refresh_table()
        self.view_v.set(VIEW_SERIES)
        self.redraw()

    # ==================================================================
    # the table
    # ==================================================================
    def rows(self):
        """Every fitted band as a `bandfit.ROW_COLUMNS` row, pressure order."""
        out = []
        recs = bandfit.pressure_order([rec for rec, _res
                                       in self.fits.values()])
        for rec in recs:
            res = self.fits[rec.get("label", "")][1]
            out.extend(bandfit.rows_for(rec, res))
        return out

    def _refresh_table(self):
        tv = self.tree
        if tv is None:
            return
        try:
            tv.delete(*tv.get_children())
        except tk.TclError:
            return
        self._row_label = {}
        for i, r in enumerate(self.rows()):
            p = r["pressure"]
            vals = (self._relabel(r["label"]),
                    "" if not np.isfinite(p) else "%g" % p,
                    r["band"],
                    _fmt_pm(r["center_cm1"], r["center_cm1_err"]),
                    _fmt_pm(r["center_nm"], r["center_nm_err"]),
                    _fmt_pm(r["fwhm_cm1"], r["fwhm_cm1_err"]),
                    _fmt_pm(r["height"], r["height_err"]),
                    _fmt_pm(r["area"], r["area_err"]),
                    "ok" if r["converged"] else "check")
            tags = () if r["converged"] else ("bad",)
            tv.insert("", "end", iid="r%d" % i, values=vals, tags=tags)
            self._row_label["r%d" % i] = r["label"]

    def _select_rows_of(self, label):
        tv = self.tree
        if tv is None:
            return
        rl = getattr(self, "_row_label", {})
        for iid in tv.get_children():
            if rl.get(iid) == label:
                try:
                    self._picking = True
                    tv.selection_set(iid)
                    tv.see(iid)
                finally:
                    self._picking = False
                return

    def _on_row_pick(self, _e=None):
        if getattr(self, "_picking", False):
            return
        sel = self.tree.selection()
        if not sel:
            return
        lab = getattr(self, "_row_label", {}).get(sel[0])
        if lab is None or lab == self.trace_v.get() and \
                self.view_v.get() == VIEW_FIT:
            return
        if lab not in getattr(self, "_by_label", {}):
            rec = self.fits.get(lab, (None, None))[0]
            if rec is not None:
                self._by_label[lab] = rec
        self.trace_v.set(lab)
        self._after_trace_change()

    def save_table(self, path=None):
        """Write the table to CSV.  Asks for a file when `path` is None.
        Returns the path written, or None."""
        rows = self.rows()
        if not rows:
            self._say("Nothing to save yet. Fit a trace first.",
                      self._warn_role())
            return None
        if path is None:
            try:
                path = filedialog.asksaveasfilename(
                    parent=self.win, title="Save band fit table",
                    defaultextension=".csv",
                    initialfile="band_fit.csv",
                    filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            except tk.TclError:
                path = None
        if not path:
            return None
        try:
            n = bandfit.write_bandfit_csv(rows, path)
        except (OSError, ValueError) as exc:
            self._say("Could not write the table: %s" % (exc,),
                      self._warn_role())
            return None
        self._say("Saved %d rows to %s" % (n, path))
        return path

    # ==================================================================
    # the plot
    # ==================================================================
    def _new_axes(self):
        fig = self.fig
        fig.clear()
        # no hspace here: a gridspec that sets one is "not compatible with
        # tight_layout", which then silently keeps the default margins
        gs = fig.add_gridspec(2, 1, height_ratios=[3.2, 1.0])
        self.ax = fig.add_subplot(gs[0])
        self.axr = fig.add_subplot(gs[1], sharex=self.ax)

    def _style_axes(self, face, ink):
        self.fig.set_facecolor(face)
        for ax in (self.ax, self.axr):
            ax.set_facecolor(face)
            for sp in ax.spines.values():
                sp.set_color(ink)
            ax.tick_params(which="both", colors=ink, labelsize=8)
            ax.xaxis.label.set_color(ink)
            ax.yaxis.label.set_color(ink)
            ax.title.set_color(ink)

    def _cols(self, face):
        dark = _luma(face) < 0.5
        return (BAND_COLS[1 if dark else 0], FIT_COL[1 if dark else 0])

    def redraw(self):
        """Repaint the plot from the current view and state."""
        if self.win is None or self.fig is None:
            return
        keep = None
        prev = self._xlim_keep
        if (self.view_v.get() == VIEW_FIT and self.ax is not None
                and prev is not None and prev[0] == self.trace_v.get()
                and prev[1] == self.unit_v.get()):
            # a zoom made with the toolbar survives a refit of the same trace
            try:
                now = tuple(self.ax.get_xlim())
                if not np.allclose(now, prev[2]):
                    keep = now
            except Exception:
                keep = None
        if self._span is not None:
            try:
                self._span.disconnect_events()
            except Exception:
                pass
            self._span = None
        self._new_axes()
        face, ink = self._page()
        self._style_axes(face, ink)
        try:
            if self.view_v.get() == VIEW_SERIES:
                self._draw_series(face, ink)
            else:
                self._draw_fit(face, ink, keep)
        except Exception as exc:          # never leave a dead window
            self.ax.text(0.5, 0.5, "Could not draw: %s" % (exc,),
                         transform=self.ax.transAxes, ha="center",
                         va="center", color=ink, fontsize=9)
        try:
            self.param_cb.configure(
                state=("readonly" if self.view_v.get() == VIEW_SERIES
                       else "disabled"))
        except (AttributeError, tk.TclError):
            pass
        self._tight()
        try:
            self.canvas.draw_idle()
        except Exception:
            pass

    def _draw_fit(self, face, ink, keep=None):
        ax, axr = self.ax, self.axr
        muted = self._muted()
        bcols, fcol = self._cols(face)
        rec = self._record()
        if rec is None:
            ax.text(0.5, 0.5, "No traces loaded. Run a folder, then fit.",
                    transform=ax.transAxes, ha="center", va="center",
                    color=ink, fontsize=10)
            axr.set_axis_off()
            return
        x, y = bandfit.record_xy(rec, self._yfunc())
        ok = np.isfinite(x) & np.isfinite(y) & (x > 0)
        xd = self._to_disp(x[ok])
        ax.plot(xd, y[ok], color=ink, lw=0.9, alpha=0.55, label="data")
        try:
            lo, hi = self._window_cm1()
            dlo, dhi = sorted(self._to_disp(np.array([lo, hi])))
            ax.axvspan(dlo, dhi, color=fcol, alpha=0.07, lw=0)
            axr.axvspan(dlo, dhi, color=fcol, alpha=0.07, lw=0)
        except ValueError:
            pass
        got = self.fits.get(rec.get("label", ""))
        res = got[1] if got else None
        if res is not None and res.get("ok"):
            xs = res["x"]
            total, comps, base = bandfit.evaluate(res, xs)
            xds = self._to_disp(xs)
            if res["baseline"] != "none":
                ax.plot(xds, base, color=muted, lw=1.0, ls=":",
                        label="baseline")
            for i, cmp_ in enumerate(comps):
                col = bcols[i % len(bcols)]
                ax.fill_between(xds, base, base + cmp_, color=col,
                                alpha=0.13, lw=0)
                ax.plot(xds, base + cmp_, color=col, lw=1.1, ls="--",
                        label="band %d" % (i + 1))
            ax.plot(xds, total, color=fcol, lw=1.6, label="fit")
            axr.plot(xds, res["resid"], color=muted, lw=0.6)
            axr.axhline(0.0, color=fcol, lw=0.9)
            if not res.get("converged"):
                ax.text(0.01, 0.98, "fit not trustworthy: see Result",
                        transform=ax.transAxes, ha="left", va="top",
                        fontsize=8, color=self._warn_col())
        else:
            axr.text(0.5, 0.5, "residuals appear after a fit",
                     transform=axr.transAxes, ha="center", va="center",
                     color=muted, fontsize=8)
        ax.set_title(self._relabel(rec.get("label", "")), fontsize=9,
                     color=ink)
        ax.set_ylabel("Absorbance", fontsize=9)
        axr.set_ylabel("Residual", fontsize=9)
        axr.set_xlabel(self._unit_label(), fontsize=9)
        ax.tick_params(labelbottom=False)
        leg = ax.legend(fontsize=8, loc="best", frameon=False)
        for t in leg.get_texts():
            t.set_color(ink)
        auto = tuple(ax.get_xlim())
        if keep is not None:
            ax.set_xlim(keep)
        self._xlim_keep = (self.trace_v.get(), self.unit_v.get(), auto)
        self._make_span(fcol)

    def _warn_col(self):
        try:
            return self.app._semantic_fg(self._const("SEM_WARN", "#c99a2e"))
        except Exception:
            return "#c99a2e"

    def _make_span(self, col):
        try:
            from matplotlib.widgets import SpanSelector
        except Exception:
            return
        try:
            self._span = SpanSelector(self.ax, self._on_span, "horizontal",
                                      useblit=True, minspan=0,
                                      props=dict(alpha=0.18, facecolor=col))
        except TypeError:                 # older matplotlib
            try:
                self._span = SpanSelector(self.ax, self._on_span,
                                          "horizontal", useblit=True,
                                          rectprops=dict(alpha=0.18,
                                                         facecolor=col))
            except Exception:
                self._span = None
        except Exception:
            self._span = None

    def _on_span(self, vmin, vmax):
        if self.win is None:
            return
        lo, hi = sorted((float(vmin), float(vmax)))
        x0, x1 = self.ax.get_xlim()
        if hi - lo < 0.005 * abs(x1 - x0):
            return                         # a click, not a drag
        if self.unit_v.get() == "nm" and lo <= 0:
            return
        self.lo_v.set(self._fmt_disp(lo))
        self.hi_v.set(self._fmt_disp(hi))
        try:
            self.app.root.after_idle(self.redraw)
        except tk.TclError:
            pass

    def _draw_series(self, face, ink):
        ax, axr = self.ax, self.axr
        muted = self._muted()
        bcols, fcol = self._cols(face)
        rows = self.rows()
        key = self.param_v.get()
        nm = self.unit_v.get() == "nm"
        col_of = {"center": ("center_nm" if nm else "center_cm1"),
                  "fwhm": "fwhm_cm1", "area": "area", "height": "height"}
        ylab = {"center": "Center (nm)" if nm else "Center (cm$^{-1}$)",
                "fwhm": "FWHM (cm$^{-1}$)",
                "area": "Area (absorbance cm$^{-1}$)",
                "height": "Height (absorbance)"}[key]
        rows = [r for r in rows if np.isfinite(r["pressure"])]
        if not rows:
            ax.text(0.5, 0.5, "Fit traces to see their parameters against "
                    "pressure.\n'Fit all traces' fits the whole series.",
                    transform=ax.transAxes, ha="center", va="center",
                    color=ink, fontsize=10)
            axr.set_axis_off()
            return
        c = col_of[key]
        nb = max(r["band"] for r in rows)
        for b in range(1, nb + 1):
            sel = [r for r in rows if r["band"] == b and np.isfinite(r[c])]
            if not sel:
                continue
            col = bcols[(b - 1) % len(bcols)]
            p = np.array([r["pressure"] for r in sel])
            v = np.array([r[c] for r in sel])
            e = np.array([r[c + "_err"] for r in sel], float)
            e = np.where(np.isfinite(e), e, 0.0)
            good = np.array([r["converged"] for r in sel], bool)
            ax.errorbar(p, v, yerr=e, color=col, lw=1.0, marker="o", ms=4,
                        capsize=2, label="band %d" % b)
            if (~good).any():
                ax.plot(p[~good], v[~good], ls="none", marker="o", ms=9,
                        mfc="none", mec=self._warn_col(), mew=1.2)
        # fit quality strip: one point per trace
        seen = {}
        for r in rows:
            seen.setdefault(r["label"], (r["pressure"], r["redchi"],
                                         r["converged"]))
        pq = np.array([v[0] for v in seen.values()])
        rq = np.array([v[1] for v in seen.values()], float)
        okq = np.isfinite(rq) & (rq > 0)
        if okq.any():
            axr.plot(pq[okq], rq[okq], ls="none", marker="s", ms=3,
                     color=muted)
            # 1 is "described to within the noise": the line to read against
            axr.axhline(1.0, color=fcol, lw=0.8, ls=":")
            if rq[okq].max() > 20.0 * rq[okq].min():
                axr.set_yscale("log")
        ax.set_ylabel(ylab, fontsize=9)
        axr.set_ylabel("Red. chi-sq.", fontsize=9)
        axr.set_xlabel(self._xvar_label(), fontsize=9)
        ax.tick_params(labelbottom=False)
        ax.set_title("%s against %s" % (PARAM_MAP[key],
                                        self._xvar_label().split(" (")[0]
                                        .lower()), fontsize=9, color=ink)
        leg = ax.legend(fontsize=8, loc="best", frameon=False)
        for t in leg.get_texts():
            t.set_color(ink)
