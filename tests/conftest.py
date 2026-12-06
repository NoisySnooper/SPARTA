"""Shared pytest setup for the SPARTA suite.

Five jobs:

* put the tool directory on sys.path so the tests can import
  engine / fringe_apply / app no matter where pytest is launched from;

* point the app at a throwaway settings file so a test run can never write
  into the live ``.quicklook_settings.json`` (that file holds the user's
  folders and theme);

* point the crash log at a throwaway file for the same reason.  The App's
  ``report_callback_exception`` handler appends every dead
  Tk callback to ``sparta_errors.log`` beside the program, and a suite that
  deliberately raises inside callbacks would otherwise grow that file in
  the repository.  The session fixture below redirects it and then checks
  that nothing wrote one anyway;

* own the ONE off-screen Tk root and the ONE App the whole GUI suite
  shares.  Every extra App tree on the root makes every relayout, theme
  switch and ``update()`` pay again: one theme switch costs ~1.9 s with
  one App and ~17 s with eight;

* keep that App quiet between tests: the after-jobs an App queues for
  itself (the coalesced repaint, the undo snapshot, the rescan poll) are
  cancelled and the shipped defaults restored, so no test pays for the
  previous test's repaint or inherits its state.

A module that uses the shared App sets ``USES_APP = True`` at module level;
that is what arms the reset fixture below.  See ``tests/TESTING_POLICY.md``.
"""
import contextlib
import os
import re
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app                                              # noqa: E402
import formulas as _F                                   # noqa: E402
import smoothing as _S                                  # noqa: E402

_TMP_DIR = tempfile.mkdtemp(prefix="sparta_test_")
app.SETTINGS_PATH = os.path.join(_TMP_DIR, "settings.json")

# The crash log, redirected at IMPORT and not only in the fixture below: the
# module constant is read by App._report_callback_error through a getattr
# fallback, so a handler that fires before any fixture has run still lands in
# the tempdir rather than in the tool folder.
TEST_ERROR_LOG = os.path.join(_TMP_DIR, "sparta_errors.log")
app.ERROR_LOG_PATH = TEST_ERROR_LOG
app.App._error_log_path = TEST_ERROR_LOG       # every instance, later ones too

#: the file the suite must never create.  ``app.TOOL_DIR`` is the program
#: folder, which for a source checkout is the repository root.
REPO_ERROR_LOG = os.path.join(app.TOOL_DIR, "sparta_errors.log")

OFF = "+3200+100"          # the project's off-screen probe position

try:
    import tkinter as tk
except Exception:                                       # no Tk at all
    tk = None

# This Windows Store Python cannot spin up a SECOND Tk interpreter, so there
# is exactly one root for the whole session and it stays withdrawn.  It is
# built on first use, not at import: the fast tier (``-m fast``) imports no
# App module and must never build Tk.
_ROOT = None
_GUI_STATE = None            # None: not tried yet; then True or False
_FAST_ONLY = False           # set by pytest_configure for a fast-only run


def _root():
    """The ONE Tk root, built on first use.  None when Tk cannot start."""
    global _ROOT, _GUI_STATE
    if _GUI_STATE is None:
        if _FAST_ONLY:
            raise RuntimeError("the fast tier must never build Tk")
        try:
            _ROOT = tk._default_root or tk.Tk()
            _ROOT.withdraw()
            _GUI_STATE = True
        except Exception:                               # no display / no Tk
            _ROOT = None
            _GUI_STATE = False
    return _ROOT


def _have_gui():
    _root()
    return bool(_GUI_STATE)


def __getattr__(name):
    """``from conftest import ROOT / HAVE_GUI / gui`` builds the root then."""
    if name == "ROOT":
        return _root()
    if name == "HAVE_GUI":
        return _have_gui()
    if name == "gui":
        return pytest.mark.skipif(not _have_gui(), reason="no Tk display")
    raise AttributeError(name)

_APP = None


# --------------------------------------------------------------- the App ---
def quiesce(a):
    """Cancel the after-jobs an App queues for itself.

    ``_redraw`` coalesces onto ``after_idle`` and ``_redraw_now`` arms a
    450 ms undo snapshot; left alone, the next ``update()`` -- in any test --
    pays for a full replot it never asked for.  The draw path books two
    more for itself: the thinned frame a run of rebuilds paints and the settle
    draw that follows a stand-in frame (``_draft_after`` / ``_settle_after``).
    Both go through the App's own cancel calls, which also clear what kind
    of settle was owed."""
    for attr in ("_redraw_after", "_snap_after", "_recent_fit_after"):
        job = getattr(a, attr, None)
        if job:
            try:
                a.root.after_cancel(job)
            except Exception:
                pass
            setattr(a, attr, None)
    for name in ("_settle_cancel", "_draft_cancel"):
        try:
            getattr(a, name)()
        except Exception:
            pass
    try:
        a._cancel_auto_rescan()
    except Exception:
        pass


class _FakeClipboard(object):
    """An in-memory clipboard, so no test ever reads or writes the user's.

    Installed on tk.Misc, the class every widget inherits the clipboard
    methods from: the root, and a dialog that copies through its own
    Toplevel (the pressure calculator's Copy), land in the same place."""

    def __init__(self):
        self.text = ""

    def install(self):
        fake = self

        def clipboard_clear(_w, **_kw):
            fake.text = ""

        def clipboard_append(_w, string, **_kw):
            fake.text += str(string)

        def clipboard_get(_w, **_kw):
            if not fake.text:
                raise tk.TclError("CLIPBOARD selection doesn't exist or "
                                  "form \"STRING\" not defined")
            return fake.text

        tk.Misc.clipboard_clear = clipboard_clear
        tk.Misc.clipboard_append = clipboard_append
        tk.Misc.clipboard_get = clipboard_get


CLIPBOARD = _FakeClipboard()


def shared_app():
    """THE App.  Built lazily on first use, never rebuilt.

    Lazy on purpose: the FIRST App constructed on the withdrawn root is what
    gives that root its geometry, so nothing may flush Tk idles before it.
    The fake clipboard goes in first, so the App never meets the real one."""
    global _APP
    if _APP is None:
        CLIPBOARD.install()
        _APP = app.App(_root())
        # the first-run welcome card is booked for the first time the root
        # maps, which in a suite is whichever test first realizes it: it
        # would open inside an unrelated test.  test_guide_tour.py sets the
        # key both ways itself when it tests the card.
        _APP.settings["welcome_seen"] = True
        quiesce(_APP)
    return _APP


def close_toplevels():
    """Destroy every dialog still standing, whoever opened it."""
    if _ROOT is None:
        return
    for w in list(_root().winfo_children()):
        if isinstance(w, tk.Toplevel):
            try:
                w.grab_release()
            except Exception:
                pass
            try:
                w.destroy()
            except Exception:
                pass


def reset_app(a):
    """Put the shared App back to its shipped defaults.

    Cheap by construction: it assigns variables and clears dicts, it never
    rebuilds a widget tree, and a variable already at its default is not
    re-set (writing ``theme_mode`` alone costs ~1.9 s)."""
    close_toplevels()
    quiesce(a)
    # the standing figure belongs to the test that drew it: the next test
    # starts with nothing a slider could restyle in place of a rebuild
    for _name in ("_fast_ctx", "_fast_state", "_fast_layer"):
        setattr(a, _name, None)
    # the two formula refreshes at the end of this function rebuild the
    # formula rows and re-run the Y pickers, and the NEXT test's update()
    # pays for the relayout they queue.  A test that never touched the
    # formula list leaves the shipped quantities, an empty pick and an
    # untouched cache, so both calls reproduce what is already on screen.
    # Read BEFORE the preset loop below, which puts active_qty back itself.
    _qty_dirty = (a.quantities != _F.default_quantities()
                  or a._qty_sel.get() != ""
                  or a.active_qty.get() != ""
                  or bool(a._qty_cache)
                  or a._qty_cache_sig is not None
                  or "quantities" in a.settings)
    reg = a._preset_registry()
    for k, want in a._defaults.items():
        v = reg.get(k)
        if v is None:
            continue
        try:
            if v.get() != want:
                v.set(want)
        except Exception:
            pass
    a.results = []
    a.trace_vars.clear()
    a.dvars.clear()
    a._sel_trace = None
    a._last_scan = None
    a._skipped_count = 0
    a.in_var.set("")               # not a preset var: it is workflow state
    a.auto_rescan.set(False)
    a.rescan_interval.set(30)
    # the EXPORT > DATA FILES ticks are settings state, not
    # preset state, so the preset loop above cannot restore them and
    # one test that ticks C/D-tagged would otherwise decide what the
    # next test writes to disk
    for _k, _d in getattr(app, "EXPORT_PRODUCT_DEFAULTS", {}).items():
        _v = getattr(a, "export_products", {}).get(_k)
        try:
            if _v is not None and _v.get() != _d:
                _v.set(_d)
        except Exception:
            pass
    # Crop belongs to one export, not to the next one
    for _v in (a.crop_on, a.crop_min, a.crop_max):
        try:
            _v.set(False if _v is a.crop_on else "")
        except Exception:
            pass
    # the two status lines: cleared AND unpacked, the way _show_status
    # leaves them, so a test that asserts an empty section is not looking
    # at a row the previous test packed
    for _sl in ("_data_status", "_stl_status", "_export_status"):
        try:
            a._show_status(getattr(a, _sl, None), "")
        except Exception:
            pass
    a.quantities = _F.default_quantities()
    # naming profiles are global settings state: a test that commits one
    # would otherwise decide how the NEXT test's folder parses
    for key in ("quantities", "profiles", "active_profile",
                "name_overrides", "export_products"):
        a.settings.pop(key, None)
    a._qty_sel.set("")
    a._label_edited["ylabel"] = False
    a._label_edited["xlabel"] = False
    a._label_edited["zlabel"] = False
    # the remembered 3D series label belongs to the test that typed it
    a._series_label = ("", False)
    a._label_dim = "3d" if a.wf_mode.get() in app.WF_3D else "2d"
    a.smooth_params.clear()
    a.smooth_params.update(_S.DEFAULTS)
    for cache in ("smooth_cache", "notch_cache", "_nt_cache"):
        try:
            getattr(a, cache).clear()
        except Exception:
            pass
    while len(a.sessions) > 1:                 # test_sessions opens tabs
        try:
            a._close_session(len(a.sessions) - 1)
        except Exception:
            break
    if _qty_dirty:
        a._refresh_quantity_rows()
        a._refresh_ydata_values()
    quiesce(a)


# ------------------------------------------------------------- crash log ---
@pytest.fixture(scope="session", autouse=True)
def _no_error_log_in_the_repo():
    """Keep the crash log out of the tool folder, and prove it.

    Two halves.  Going in, the module constant and the App's per-instance
    override both point into the session tempdir, so a test that raises
    inside a Tk callback on purpose writes there.  Coming out, the tool
    folder is checked: a ``sparta_errors.log`` that appeared, or grew,
    during the run is a real escape and the session says so with the file's
    own text, because a silent one would ship in the next zip.
    """
    app.ERROR_LOG_PATH = TEST_ERROR_LOG
    app.App._error_log_path = TEST_ERROR_LOG
    try:
        before = os.path.getsize(REPO_ERROR_LOG)
    except OSError:
        before = None                      # the normal case: no such file
    yield
    try:
        after = os.path.getsize(REPO_ERROR_LOG)
    except OSError:
        return                             # still no such file: nothing wrote
    if before is not None and after == before:
        return                             # it predates this run, untouched
    try:
        with open(REPO_ERROR_LOG, encoding="utf-8", errors="replace") as fh:
            body = fh.read()[-4000:]
    except OSError as exc:                 # unreadable, but it is still there
        body = "<could not read: %r>" % (exc,)
    pytest.fail(
        "the suite wrote %s (%d bytes, was %s). A test raised inside a Tk "
        "callback and the handler's redirect was bypassed. Delete the file "
        "once the cause is fixed.\n%s" % (REPO_ERROR_LOG, after, before, body),
        pytrace=False)


@pytest.fixture(autouse=True)
def _shared_app_reset(request):
    """Hand every test a clean App and leave one behind.

    Only arms for modules that declare ``USES_APP = True``; the pure-module
    files (engine, formulas, fringe core / apply / parity) never touch Tk
    and must not pay for it."""
    yield
    if _APP is not None and getattr(request.module, "USES_APP", False):
        reset_app(_APP)


@pytest.fixture
def fresh_app():
    """Build a SECOND App on the shared root, for the rare test that must
    prove what a NEW launch reads back from settings.

    Its widgets are destroyed at teardown: an extra tree left standing would
    tax every later relayout in the session."""
    if not _have_gui():
        pytest.skip("no Tk display")
    born = []

    def build():
        before = set(str(w) for w in _root().winfo_children())
        a = app.App(_root())
        born.append((a, before))
        return a

    yield build
    for a, before in born:
        quiesce(a)
        for w in list(_root().winfo_children()):
            if str(w) not in before:
                try:
                    w.destroy()
                except Exception:
                    pass


# ------------------------------------------------------------- off-screen ---
@contextlib.contextmanager
def offscreen(a):
    """Park every Toplevel born inside the block off the visible desktop.

    Both kinds are covered: the ones ``_center_on_root`` sizes and the ones
    that size themselves.  A test run must never flash a window at the
    user."""
    orig_tl = tk.Toplevel
    orig_center = app.App._center_on_root

    class _Off(orig_tl):
        def __init__(self, *args, **kw):
            orig_tl.__init__(self, *args, **kw)
            try:
                self.geometry(OFF)
            except tk.TclError:
                pass

    def _center(win, w, h):
        win.geometry("%dx%d%s" % (int(w), int(h), OFF))

    tk.Toplevel = _Off
    a._center_on_root = _center
    try:
        yield
    finally:
        tk.Toplevel = orig_tl
        try:
            del a._center_on_root
        except AttributeError:
            pass
        assert app.App._center_on_root is orig_center


@contextlib.contextmanager
def realized(size="1920x1080"):
    """Give the shared root REAL geometry for the length of the block, at the
    off-screen probe position, then put it back.  Nothing is ever visible:
    +3200+100 is outside the desktop."""
    was = _root().winfo_geometry()
    _root().geometry(size + OFF)
    _root().deiconify()
    for _ in range(3):
        _root().update_idletasks()
        _root().update()
    try:
        yield
    finally:
        _root().withdraw()
        _root().geometry(was)
        _root().update_idletasks()


def open_dialog(fn, *args):
    """Call a dialog opener and return the Toplevel it created."""
    before = set(str(w) for w in _root().winfo_children())
    fn(*args)
    _root().update_idletasks()
    new = [w for w in _root().winfo_children()
           if str(w) not in before and w.winfo_class() == "Toplevel"]
    assert new, "no Toplevel appeared"
    return new[-1]


def toplevels():
    return [w for w in _root().winfo_children() if isinstance(w, tk.Toplevel)]


def settle(win, rounds=12):
    """Let a dialog's fit finish.  `_fit_dialog` measures again once the
    event loop has delivered the re-wrap its resize sends (at most three
    passes, 15 ms apart), so this runs the loop until the size holds.
    The settle is what the fit tests assert on, hence the short sleeps."""
    import time
    last = None
    for _ in range(rounds):
        _root().update_idletasks()
        _root().update()
        time.sleep(0.02)
        cur = (win.winfo_width(), win.winfo_height(), win.winfo_reqheight())
        if cur == last:
            break
        last = cur
    return win


def dead_band(win):
    """Window height minus what it asks for: 0 when the fit is exact."""
    return win.winfo_height() - win.winfo_reqheight()


def buttons_outside(win):
    """Every button of `win` whose box is not wholly inside the window."""
    out = []
    wy0 = win.winfo_rooty()
    wy1 = wy0 + win.winfo_height()
    for w in walk(win):
        if w.winfo_class() not in ("TButton", "Button") \
                or not w.winfo_ismapped():
            continue
        y0 = w.winfo_rooty()
        if y0 < wy0 or y0 + w.winfo_height() > wy1:
            out.append((str(w.cget("text")), y0 - wy0, w.winfo_height(),
                        wy1 - wy0))
    return out


# ---------------------------------------------------------------- walkers ---
def walk(w):
    """Every widget in the tree rooted at w, w first."""
    out = [w]
    for c in w.winfo_children():
        out.extend(walk(c))
    return out


def texts(w):
    got = []
    for x in walk(w):
        try:
            t = x.cget("text")
        except tk.TclError:
            continue
        if isinstance(t, str) and t:
            got.append(t)
    return got


def by_text(top, text):
    for w in walk(top):
        try:
            if w.cget("text") == text:
                return w
        except tk.TclError:
            pass
    return None


def kids(w, cls=None, text=None):
    """Descendants matching a widget class and/or a text prefix."""
    out = []
    for c in walk(w)[1:]:
        try:
            ok = (cls is None or c.winfo_class() == cls)
            if ok and text is not None:
                ok = str(c.cget("text")).startswith(text)
            if ok:
                out.append(c)
        except tk.TclError:
            pass
    return out


def img(w):
    """cget('image') is a 1-tuple on ttk widgets and a string on tk ones."""
    v = w.cget("image")
    if isinstance(v, (tuple, list)):
        v = v[0] if v else ""
    return str(v)


# ----------------------------------------------------------- test records ---
def make_result(label, pval, n=40, dac="D", sample="S", pstr=None, tag=None,
                wl=None, samp=None, bg=None, dark=None, absorb=None):
    """A minimal valid engine-style result dict with real absorbance.

    The one copy every GUI module uses."""
    import numpy as np
    wl = np.linspace(400.0, 1000.0, n) if wl is None else np.asarray(wl, float)
    n = wl.size
    d = np.ones(n) if dark is None else np.asarray(dark, float)
    b = np.full(n, 10.0) if bg is None else np.asarray(bg, float)
    s = np.full(n, 5.0) if samp is None else np.asarray(samp, float)
    if absorb is None:
        absorb = np.linspace(0.1, 1.2, n)
    return {"label": label, "dac": dac, "sample": sample,
            "pressure_str": pstr if pstr is not None else "%gp0" % pval,
            "pressure_val": pval, "rep": 1, "branch_tag": tag,
            "wl": wl, "wn": 1e7 / wl, "absorbance": np.asarray(absorb, float),
            "dark_c": d, "bg_c": b, "samp_c": s}


# ------------------------------------------------------------- the tiers ---
_USES_APP_RE = re.compile(r"^USES_APP\s*=\s*True", re.M)


def _fast_only(config):
    """True when the -m expression can select no gui test."""
    expr = (config.getoption("markexpr", "") or "").strip()
    if not expr:
        return False
    try:
        from _pytest.mark.expression import Expression
        compiled = Expression.compile(expr)
        return not compiled.evaluate(lambda name, **_kw: name == "gui")
    except Exception:
        return expr == "fast"


def pytest_configure(config):
    global _FAST_ONLY
    config.addinivalue_line(
        "markers", "fast: needs no Tk; its module does not set USES_APP")
    config.addinivalue_line(
        "markers", "gui: uses the shared App; its module sets USES_APP = True")
    _FAST_ONLY = _fast_only(config)
    if _FAST_ONLY and tk is not None:
        def _no_tk(*_a, **_kw):
            raise RuntimeError("the fast tier must never build Tk")
        tk.Tk.__init__ = _no_tk


def pytest_ignore_collect(collection_path, config):
    """A fast-only run does not even import an App module."""
    if not _FAST_ONLY or collection_path.suffix != ".py":
        return None
    if not collection_path.name.startswith("test_"):
        return None
    try:
        text = collection_path.read_text(encoding="utf-8")
    except OSError:
        return None
    return True if _USES_APP_RE.search(text) else None


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    """Every test is exactly one of fast / gui, decided by its module."""
    for item in items:
        mod = getattr(item, "module", None)
        if getattr(mod, "USES_APP", False):
            item.add_marker(pytest.mark.gui)
        else:
            item.add_marker(pytest.mark.fast)
