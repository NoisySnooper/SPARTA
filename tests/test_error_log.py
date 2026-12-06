"""Tk callback errors reach the log pane and the crash file, and never recurse."""

import app
import inspect
import numpy as np
import pytest
from conftest import gui, make_result, shared_app
from helpers import _plain_overlay

USES_APP = True
pytestmark = gui

WL = np.linspace(500.0, 900.0, 400)


@pytest.fixture(scope="module")
def a():
    return shared_app()


# ---------------------------------------------------------------------------
# records
# ---------------------------------------------------------------------------
def _res(label, pval, absorb=None):
    """An engine-style record with real counts, or with an absorbance that is
    NaN end to end (a raw-only [S+B] trace)."""
    d = np.ones_like(WL)
    b = 1200.0 + 40.0 * np.sin(WL / 11.0)
    s = 600.0 + 20.0 * np.sin(WL / 9.0)
    if absorb is None:
        with np.errstate(divide="ignore", invalid="ignore"):
            absorb = -np.log10((s - d) / (b - d))
        absorb = np.where(np.isfinite(absorb), absorb, np.nan)
    return make_result(label, pval, wl=WL.copy(), samp=s, bg=b, dark=d,
                       absorb=absorb)


@gui
def test_a_report_that_raises_costs_one_log_line_and_nothing_else(a,
                                                                  monkeypatch):
    """The order is the fix: the plot first, the log line after.  A report is
    not a plot and must never be able to hold one back."""
    a._finish_run([dict(_res("10.00 GPa", 10.0))], [], "r17w2")
    _plain_overlay(a)
    monkeypatch.setitem(a.settings, "fr_suppress_report", False)
    monkeypatch.setattr(a, "_run_busy", lambda: True)

    def boom(quiet=False):
        raise TypeError("must be real number, not NoneType")

    monkeypatch.setattr(a, "_defringe_report", boom)
    drew = []
    real_redraw = a._redraw
    monkeypatch.setattr(a, "_redraw",
                        lambda *x: (drew.append(1), real_redraw(*x))[1])
    a.notch_cache.clear()
    a.log.delete("1.0", "end")

    a.show_notch.set(True)
    a._toggle_notch()

    assert drew, "the repaint never ran"
    txt = a.log.get("1.0", "end")
    assert txt.count("Defringe report failed") == 1
    assert "NoneType" in txt                   # the reason is in the line
    assert a.notch_cache, "the pass itself still filled the cache"

    a.show_notch.set(False)
    a._toggle_notch()


# ===========================================================================
# 3. a Tk callback failure is never silent
# ===========================================================================
@gui
def test_a_dead_tk_callback_lands_in_the_log_and_in_the_error_file(
        a, monkeypatch, tmp_path):
    """The packaged build is a windowed exe with no stderr.  Without this the
    next crash would be invisible."""
    assert "report_callback_exception" in vars(a.root), \
        "App installs no handler on the root"
    a._install_error_handler()             # idempotent; make it THIS App's
    path = tmp_path / "sparta_errors.log"
    monkeypatch.setattr(app, "ERROR_LOG_PATH", str(path))
    monkeypatch.setattr(a, "_error_log_path", str(path), raising=False)
    a.log.delete("1.0", "end")

    def boom():
        raise ValueError("r17 w2 probe")

    a.root.after_idle(boom)
    a.root.update()

    txt = a.log.get("1.0", "end")
    assert "Callback error" in txt
    assert "ValueError" in txt and "r17 w2 probe" in txt
    assert path.is_file(), "nothing was written to the error file"
    disk = path.read_text(encoding="utf-8")
    assert "Traceback" in disk and "r17 w2 probe" in disk

    # the shipped destination is beside the program, not in a temp folder
    assert app.ERROR_LOG_PATH == str(path)     # only while monkeypatched
    src = inspect.getsource(app)
    assert 'ERROR_LOG_PATH = os.path.join(TOOL_DIR, "sparta_errors.log")' in src


@gui
def test_the_error_handler_cannot_recurse(a, monkeypatch, tmp_path):
    """A failure INSIDE the handler must not raise its way back out: _logline
    pumps idles, and an idle callback can raise."""
    a._install_error_handler()
    path = tmp_path / "sparta_errors.log"
    monkeypatch.setattr(a, "_error_log_path", str(path), raising=False)
    monkeypatch.setattr(app, "ERROR_LOG_PATH", str(path))
    calls = []

    def bad_logline(msg):
        calls.append(msg)
        raise RuntimeError("the log pane is gone")

    monkeypatch.setattr(a, "_logline", bad_logline)
    a.root.report_callback_exception(ValueError, ValueError("probe"), None)
    assert calls, "the handler never reached the log"
    assert path.is_file(), "a dead log pane cost the error file"
    assert not getattr(a, "_in_error_handler", False)
