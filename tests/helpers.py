"""Helpers shared by several test modules."""

import fringe_panel
import numpy as np


def _flat(n=1400, lo=500.0, hi=900.0, seed=7):
    """Counts with no fringe in them: a lamp envelope and a little noise."""
    wl = np.linspace(lo, hi, n)
    base = 1000.0 * (1.0 + 0.30 * (wl - lo) / (hi - lo))
    rng = np.random.RandomState(seed)
    return wl, base * (1.0 + 0.002 * rng.randn(n))


def _body(a, title):
    return [r for r in a._collapsibles if r["key"] == title][0]["body"]


def _folder(a, fw, path, recs, label=None):
    """Make `recs` the working set as though the folder had been loaded."""
    a.results = []
    fw._local = {"folder": str(path), "recs": list(recs), "app_sig": ()}
    fw._dk_cache = {}
    fw._dk_sig = None
    fw._label = label if label is not None else recs[0]["label"]
    fw._invalidate_json_cache()


class _Ev:
    """A matplotlib-shaped mouse event, only the fields the handlers read."""

    def __init__(self, **kw):
        self.button = 1
        self.inaxes = None
        self.xdata = None
        self.ydata = None
        self.x = 0
        self.y = 0
        self.guiEvent = None
        self.__dict__.update(kw)


def _plain_overlay(a):
    a.mode.set("overlay")
    a.wf_mode.set("off")
    a.ydata.set("absorbance")
    a.show_smooth.set(False)
    a.df_compare.set(False)


def _quiet(fw):
    """Drop any armed drag and the debounced redraw a test left behind."""
    fw._drag = None
    if fw._after is not None:
        try:
            fw.app.root.after_cancel(fw._after)
        except Exception:
            pass
        fw._after = None


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _one_fringe(nt_um, amp=0.08, n=2400, lo=560.0, hi=860.0):
    """Counts carrying a single strong fringe of optical path `nt_um`."""
    wl = np.linspace(lo, hi, n)
    base = 1000.0 * (1.0 + 0.30 * (wl - lo) / (hi - lo))
    return wl, base * (1.0 + amp * np.cos(4.0 * np.pi * nt_um * 1000.0 / wl))


def _panel_source():
    return open(fringe_panel.__file__.replace(".pyc", ".py"),
                encoding="utf-8").read()


def _inside(box, w):
    while w is not None:
        if w is box:
            return True
        w = getattr(w, "master", None)
    return False


def _reset_decomp(a):
    a.dash_decomp.set(True)
    a.decomp_style.set("dashed")
    a.decomp_dashes.set("6, 3")
    a.decomp_lw.set("")
    a.decomp_alpha.set("1")
    a.decomp_marker.set("none")
    a.decomp_msize.set("4")
    a.line_style.set("solid")
    a._sync_decomp_row()


def _mark_d(a, labels):
    for lbl, v in a.dvars.items():
        v.set(lbl in labels)
