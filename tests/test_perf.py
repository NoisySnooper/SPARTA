"""
Draw-path performance: the fast frames and what keeps them honest.

A full redraw clears the figure and rebuilds every artist. Three things
avoid that, and each has a rule that must hold:

* A run of changes is shown through STAND-IN frames (a restyled artist
  over a kept picture, or curves thinned to the pixel columns they cover).
  Rule: every stand-in is followed by the real draw, and no artist is ever
  left holding thinned data, so the settled figure and every saved file
  come from the full data through the unchanged full path.

* ``plotfast.plan_redraw`` decides between a stand-in and the full
  rebuild. Rule: any doubt is a full rebuild.

* The loc="best" legend search goes through
  ``plotfast.best_legend_offset``. Rule: it returns the position
  matplotlib returns, exactly, or it declines.

The pure parts (decimation, the planner, the legend search, the blit
layer) are tested on bare matplotlib figures with no Tk. The App parts run
against the suite's ONE shared App (tests/conftest.py).
"""

import numpy as np
import pytest


from conftest import (ROOT, gui, make_result, offscreen, quiesce,
                      shared_app)

USES_APP = True


# =================================================================== App ===
@pytest.fixture(scope="module")
def a():
    return shared_app()


@pytest.fixture
def held(monkeypatch):
    """Stand-ins stay stand-ins for the length of a test: the settle draw
    is booked far away and every step after the first counts as part of a
    run, however busy the machine is."""
    import app
    monkeypatch.setattr(app.App, "SETTLE_MS", 600000)
    monkeypatch.setattr(app.App, "BURST_S", 600.0)


def _spectra(n_traces=6, n=3000, seed=2):
    rng = np.random.RandomState(seed)
    wl = np.linspace(400.0, 1000.0, n)
    out = []
    for i in range(n_traces):
        ab = (np.abs(np.sin(wl / (35.0 + 7 * i))) * (0.5 + 0.3 * i)
              + 0.03 * rng.randn(n))
        out.append(make_result("t%02d" % i, float(i), wl=wl, absorb=ab))
    return out


def _load(a, **kw):
    a._finish_run(_spectra(**kw), [], "dest")
    quiesce(a)
    a.mode.set("overlay")
    a.legend_on.set(True)
    quiesce(a)
    a._redraw_now()
    _turn(a)                       # the paint that rebuild asked for
    quiesce(a)
    a._step_at = None              # and no run of steps is under way


def _turn(a):
    """One turn of the loop: what a user's click gets before the next."""
    a.root.update_idletasks()
    a.root.update()


def _look(line):
    tw = getattr(line, "_sparta_bi", None)
    return (round(float(line.get_linewidth()), 9), line.get_alpha(),
            str(line.get_linestyle()), line.get_zorder(),
            None if tw is None else (round(float(tw.get_linewidth()), 9),
                                     tw.get_alpha(),
                                     str(tw._unscaled_dash_pattern)))


def _trace_looks(a):
    """How every trace artist of the standing overlay is styled."""
    return [(_look(line), None if raw is None else _look(raw))
            for _r, line, raw, _sm, _bi, _sel in a._fast_ctx["tracks"]]


def _screen(a):
    return np.array(a.canvas.buffer_rgba())


@gui
def test_one_change_is_drawn_in_full_as_it_always_was(a):
    """No stand-in for a single click: the rebuild and the full-quality
    paint, nothing thinned, nothing owed afterwards."""
    _load(a)
    drafts = getattr(a, "_draft_frames", 0)
    a.grid_on.set(True)
    a._redraw()
    _turn(a)
    assert not a._last_plan.fast and "grid_on" in a._last_plan.reason
    assert getattr(a, "_draft_frames", 0) == drafts
    assert a._settle_kind is None and not a._settle_after
    shown = _screen(a)
    a.canvas.draw()
    assert np.array_equal(shown, _screen(a))


@gui
def test_line_width_drag_restyles_in_place_then_rebuilds(a, held):
    _load(a)
    lines = list(a.ax.lines)
    frames = getattr(a, "_fast_frames", 0)
    for v in (1.4, 1.8, 2.2):
        a.lw.set(v)
        a._redraw()
        _turn(a)
        assert a._last_plan.fast and a._last_plan.keys == ("lw",)
    assert getattr(a, "_fast_frames", 0) == frames + 3
    assert list(a.ax.lines) == lines                # nothing was rebuilt
    assert all(abs(ln.get_linewidth() - 2.2) < 1e-9 for ln in lines)
    assert a._settle_kind == "rebuild" and a._settle_after
    stand_in = _trace_looks(a)
    a._settle_now()                                 # the hand stops
    assert a._settle_kind is None
    assert list(a.ax.lines) != lines                # the real rebuild ran
    assert _trace_looks(a) == stand_in              # and agrees


@gui
@pytest.mark.parametrize("smooth, bicolor, select", [
    (False, False, False), (True, False, False), (False, True, True),
    (True, True, True)])
def test_restyled_traces_equal_rebuilt_ones(a, smooth, bicolor, select):
    """_fast_apply_lines mirrors _draw_overlay: the same width, opacity
    and dash for every kind of trace (plain, smoothed with its faded raw
    curve, bicolor decompression, selected)."""
    _load(a)
    labels = [r["label"] for r in a.results]
    a.show_smooth.set(smooth)
    if bicolor:
        a.dash_decomp.set(True)
        a.decomp_style.set("bicolor")
        for lbl in labels[::2]:
            a.dvars[lbl].set(True)
    a._sel_trace = labels[1] if select else None
    quiesce(a)
    a._redraw_now()
    quiesce(a)
    assert a._fast_ctx and a._fast_ctx["ok"]
    assert bool(a._fast_ctx["raw"]) == smooth
    a.lw.set(2.35)
    a.raw_opacity.set(0.55)
    a._fast_apply_lines()
    restyled = _trace_looks(a)
    a._redraw_now()
    quiesce(a)
    assert _trace_looks(a) == restyled


@gui
def test_legend_frame_drag_restyles_the_standing_legend(a, held):
    _load(a)
    leg = a.ax.get_legend()
    assert leg is not None
    a.legend_alpha.set(0.35)
    a._redraw()
    _turn(a)
    assert a._last_plan.fast and a._last_plan.keys == ("legend_alpha",)
    assert a.ax.get_legend() is leg
    assert abs(leg.get_frame().get_facecolor()[3] - 0.35) < 1e-9
    face = leg.get_frame().get_facecolor()
    a._settle_now()
    assert a.ax.get_legend() is not leg
    assert a.ax.get_legend().get_frame().get_facecolor() == face


@gui
def test_what_a_stand_in_cannot_follow_is_rebuilt(a, held):
    """Doubt is a rebuild: a structural control, two groups at once, raw
    curves that would have to appear, a selection."""
    _load(a)

    def ask(**changes):
        for k, v in changes.items():
            getattr(a, k).set(v)
        lines = list(a.ax.lines)
        a._redraw()
        _turn(a)
        assert not a._last_plan.fast
        assert list(a.ax.lines) != lines            # rebuilt, not restyled
        assert a._settle_kind != "rebuild"          # and nothing is owed
        quiesce(a)
        return a._last_plan.reason

    assert "grid_on" in ask(grid_on=True)
    assert "legend_alpha, lw" in ask(lw=1.7, legend_alpha=0.5)
    a.show_smooth.set(True)
    a.raw_opacity.set(0.0)
    quiesce(a)
    a._redraw_now()
    quiesce(a)
    assert "raw_opacity" in ask(raw_opacity=0.4)    # they would appear
    assert "raw_opacity" in ask(raw_opacity=0.0)    # they would vanish
    a._sel_trace = a.results[0]["label"]
    assert "_sel" in ask()


@gui
def test_an_inset_or_a_second_axis_means_no_stand_in(a):
    """An inset repeats every trace at its own width: the kept picture
    would show the old one. Such a figure is never armed."""
    _load(a)
    assert a._fast_ctx and a._fast_ctx["ok"]
    a.inset_on.set(True)
    a.inset_x1.set("500")
    a.inset_x2.set("600")
    quiesce(a)
    a._redraw_now()
    quiesce(a)
    assert a.ax.child_axes and a._fast_ctx is None
    a.mode.set("inspect")
    quiesce(a)
    a._redraw_now()
    quiesce(a)
    assert a._fast_ctx is None


@gui
def test_a_run_of_rebuilds_is_painted_thin_and_settles_in_full(a, held):
    """The second step of a run shows thinned curves; the artists hold
    the full data the whole time; the settle paint is the full picture."""
    _load(a)
    drafts = getattr(a, "_draft_frames", 0)
    for v in (1.1, 1.4, 1.7):
        a.spine_lw.set(v)
        a._redraw()
        _turn(a)
        assert not a._last_plan.fast
        assert all(len(ln.get_xdata()) == 3000 for ln in a.ax.lines
                   if len(ln.get_xdata()) > 100)
    assert getattr(a, "_draft_frames", 0) == drafts + 2   # steps 2 and 3
    assert a._settle_kind == "paint"
    thin = _screen(a)
    a._settle_now()
    _turn(a)
    settled = _screen(a)
    a.canvas.draw()
    assert np.array_equal(settled, _screen(a))      # the full picture
    assert not np.array_equal(thin, settled)        # and it was a stand-in


@gui
def test_a_rebuild_owed_is_not_downgraded_to_a_repaint(a, held):
    _load(a)
    a.lw.set(1.9)
    a._redraw()
    _turn(a)
    assert a._settle_kind == "rebuild"
    a._settle_arm("paint")                          # a thinned frame arrives
    assert a._settle_kind == "rebuild"
    quiesce(a)
    assert a._settle_kind is None and not a._settle_after


@gui
def test_save_never_meets_a_stand_in(a, held, tmp_path, monkeypatch):
    """A save right after a slider step runs the owed rebuild first: the
    figure it renders is a rebuilt one holding the full data."""
    import app
    _load(a)
    out = tmp_path / "plot.png"
    monkeypatch.setattr(app.filedialog, "asksaveasfilename",
                        lambda *x, **k: str(out))
    monkeypatch.setattr(app.os, "startfile", lambda *x, **k: None,
                        raising=False)

    def no_box(*x, **k):
        raise AssertionError("the save failed: %r" % (x,))
    monkeypatch.setattr(app.messagebox, "showerror", no_box)
    a.exp_open.set(False)
    for nm in ("exp_also_png", "exp_also_pdf", "exp_also_svg",
               "exp_also_tif", "exp_gray"):
        getattr(a, nm).set(False)
    a.lw.set(2.4)
    a._redraw()
    _turn(a)
    assert a._settle_kind == "rebuild"
    lines = list(a.ax.lines)
    seen = []
    real = a.fig.savefig

    def spy(*args, **kw):
        seen.append((a._settle_kind, list(a.ax.lines) != lines,
                     min(len(ln.get_xdata()) for ln in a.ax.lines)))
        return real(*args, **kw)
    monkeypatch.setattr(a.fig, "savefig", spy)
    with offscreen(a):
        a._save_plot()
    quiesce(a)
    assert seen and seen[0] == (None, True, 3000)
    assert out.exists()
    # the flush is the one both exports share
    a.lw.set(1.3)
    a._redraw()
    _turn(a)
    assert a._settle_kind == "rebuild"
    a._settle_flush()
    assert a._settle_kind is None
    assert all(abs(t[1].get_linewidth() - 1.3) < 1e-9
               for t in a._fast_ctx["tracks"])


@gui
def test_legend_sits_where_matplotlib_puts_it(a, monkeypatch):
    """The App's legend lands in the same place with the fast search on
    or off, so a saved figure is laid out as it always was."""
    import app
    _load(a)
    a.legend_loc.set("best")

    def box():
        quiesce(a)
        a._redraw_now()
        quiesce(a)
        a.canvas.draw()
        return a.ax.get_legend().get_window_extent(
            a.canvas.get_renderer()).bounds

    box()                                           # let the layout settle
    fast = box()
    monkeypatch.setattr(app.App, "FAST_LEGEND_BEST", False)
    stock = box()
    # (a rebuild repeats its layout to about 1e-5 px, not to the last bit)
    assert np.allclose(fast, stock, rtol=0, atol=1e-3)


@gui
def test_zoom_box_is_painted_over_the_kept_picture(a):
    from matplotlib.backend_bases import MouseEvent
    _load(a)
    a.canvas.draw()
    before = _screen(a)
    serial = a._draw_serial
    bb = a.ax.bbox
    x0, y0 = int(bb.x0 + 0.3 * bb.width), int(bb.y0 + 0.3 * bb.height)
    a._on_press(MouseEvent("button_press_event", a.canvas, x0, y0, button=1))
    for i in range(1, 6):
        a._on_motion(MouseEvent("motion_notify_event", a.canvas,
                                x0 + 15 * i, y0 + 12 * i, button=1))
    dz = a._dragz
    assert dz["rect"] is not None and dz["rect"].get_animated()
    assert dz["layer"] is not None
    assert a._draw_serial == serial                 # no full draw per move
    assert not np.array_equal(before, _screen(a))   # the box is on screen
    # let go where it does not count: the picture goes back as it was
    a._on_release(MouseEvent("button_release_event", a.canvas, x0 + 2,
                             y0 + 2, button=1))
    assert np.array_equal(before, _screen(a))
    assert dz["rect"] not in a.ax.patches
    quiesce(a)


class _Resize(object):
    """The canvas resize rule on a clock the test moves by hand."""

    def __init__(self, a, monkeypatch):
        import types
        self.a, self.ns = a, types.SimpleNamespace
        self.now = 1000.0
        self.calls = []
        monkeypatch.setattr(a.canvas, "resize", lambda evt: self.calls.append(
            (evt.width, evt.height)))
        monkeypatch.setattr(a, "_cfg_clock", lambda: self.now)
        self.drop_timer()
        a._cfg_evt = None
        a._cfg_last = None
        a._cfg_sized = True
        del a._cfg_gaps[:]

    def drop_timer(self):
        if self.a._cfg_after is not None:
            ROOT.after_cancel(self.a._cfg_after)
            self.a._cfg_after = None

    def window(self, at):
        self.now = at
        self.a._window_configure()

    def canvas(self, at, w, h):
        self.now = at
        self.a._canvas_configure(self.ns(width=w, height=h))

    def tick(self, at):
        """The timer coming due at `at` (the real one is taken over)."""
        self.now = at
        self.drop_timer()
        self.a._canvas_resize_tick()


@gui
def test_resize_repaints_once_when_the_drag_pauses(a, monkeypatch):
    """A storm of Configures books ONE timer and repaints nothing; the
    figure is repainted once, for the last size, when they stop."""
    r = _Resize(a, monkeypatch)
    try:
        r.canvas(1000.000, 500, 400)
        first = a._cfg_after
        assert first is not None                # one timer is running
        r.canvas(1000.010, 510, 405)
        r.canvas(1000.020, 520, 410)
        assert a._cfg_after == first            # and only one
        r.tick(1000.090)                        # due, but 70 ms after the last
        assert r.calls == [] and a._cfg_after is not None
        r.canvas(1000.100, 530, 415)            # the drag goes on
        r.tick(1000.150)
        assert r.calls == []
        r.tick(1000.191)                        # 91 ms of quiet
        assert r.calls == [(530, 415)]
        assert a._cfg_after is None and a._cfg_evt is None
        r.tick(1000.400)
        assert r.calls == [(530, 415)]          # nothing left to do
    finally:
        r.drop_timer()
        a._cfg_evt = None


@gui
def test_resize_waits_out_the_steps_of_a_slow_window_drag(a, monkeypatch):
    """One step of a window drag takes Tk far longer than the least quiet
    time. The quiet time follows the drag (1.5 x the longest of its last
    few steps, a step being the time from the last Configure to the next
    one of the window; never over RESIZE_MAX_MS), so the figure is not
    painted in the middle of every step. A pause of RESIZE_MAX_MS starts
    over with the short quiet time, and the first sizing of the figure
    never waits longer than that."""
    assert (a.RESIZE_SETTLE_MS, a.RESIZE_STEP_FACTOR,
            a.RESIZE_MAX_MS) == (90, 1.5, 600)
    r = _Resize(a, monkeypatch)
    lo = a.RESIZE_SETTLE_MS / 1000.0
    try:
        # step 1: nothing is known yet, the short quiet time applies
        r.window(1000.000)
        r.window(1000.000)                      # the window reports twice
        r.canvas(1000.050, 600, 500)
        r.tick(1000.050 + lo + 0.001)
        assert r.calls == [(600, 500)]
        # steps 2..5 come 0.30 s apart. A step is the 0.25 s from the
        # canvas Configure to the next window Configure: 0.375 s of quiet
        t = 1000.300
        for i in range(4):
            r.window(t)
            r.window(t)
            r.canvas(t + 0.050, 610 + 10 * i, 500)
            r.tick(t + 0.050 + lo + 0.001)      # the short timer comes due
            r.tick(t + 0.290)                   # ... and again, late in the step
            assert r.calls == [(600, 500)], i   # no paint inside the drag
            t += 0.300
        last = t - 0.300 + 0.050                # the last canvas Configure
        r.tick(last + 0.370)
        assert r.calls == [(600, 500)]          # 0.375 s is not over yet
        r.tick(last + 0.377)
        assert r.calls == [(600, 500), (640, 500)]
        # a new gesture after a long pause: the short quiet time again
        r.window(last + 5.0)
        r.canvas(last + 5.05, 700, 500)
        r.tick(last + 5.05 + lo + 0.001)
        assert r.calls[-1] == (700, 500)
        # the quiet time is capped, however slow the steps are
        t = last + 6.0
        for i in range(3):
            r.window(t)
            r.canvas(t + 0.05, 710 + i, 500)
            t += 0.55
        n = len(r.calls)
        r.tick(t - 0.50 + a.RESIZE_MAX_MS / 1000.0 - 0.01)
        assert len(r.calls) == n
        r.tick(t - 0.50 + a.RESIZE_MAX_MS / 1000.0 + 0.002)
        assert r.calls[-1] == (712, 500)
        # a sash drag sends no window Configure: slow steps or not, the
        # short quiet time stays
        t += 5.0
        r.canvas(t, 720, 500)
        r.canvas(t + 0.30, 721, 500)
        r.canvas(t + 0.60 - 0.01, 722, 500)
        r.tick(t + 0.59 + lo + 0.001)
        assert r.calls[-1] == (722, 500)
        # the first sizing of the figure does not wait for a slow start
        a._cfg_sized = False
        t += 5.0
        r.window(t)
        r.window(t + 0.30)
        r.canvas(t + 0.35, 730, 500)
        r.tick(t + 0.35 + lo + 0.001)
        assert r.calls[-1] == (730, 500) and a._cfg_sized
    finally:
        r.drop_timer()
        a._cfg_evt = None
        a._cfg_last = None
        del a._cfg_gaps[:]


class _Settled(_Resize):
    """The resize rule on a hand-moved clock, with the real canvas resize:
    the figure really changes size and really rebuilds. Counts the
    rebuilds a settled resize asks for and puts the size back after."""

    def __init__(self, a, monkeypatch):
        import types
        self.a, self.ns = a, types.SimpleNamespace
        self.now = 1000.0
        monkeypatch.setattr(a, "_cfg_clock", lambda: self.now)
        self.drop_timer()
        a._cfg_evt = None
        a._cfg_last = None
        a._cfg_sized = True
        del a._cfg_gaps[:]
        self.rebuilds = 0
        real = a._resize_rebuild

        def counted():
            self.rebuilds += 1
            real()
        monkeypatch.setattr(a, "_resize_rebuild", counted)
        self.home = a._figure_px()

    def settle_at(self, w, h):
        self.now += 5.0                  # a new gesture
        self.canvas(self.now, w, h)
        self.tick(self.now + 1.0)
        _turn(self.a)                    # the one paint resize queued

    def restore(self):
        self.drop_timer()
        self.settle_at(*self.home)
        self.a._cfg_evt = None
        self.a._cfg_last = None
        del self.a._cfg_gaps[:]


@gui
def test_settled_shrink_shows_what_a_direct_rebuild_shows(a, monkeypatch):
    """The margins tight_layout gave the old size are not reused at the
    new one: after the resize settles, the canvas holds exactly the
    picture a rebuild at that size draws, and the x label is inside the
    figure."""
    _load(a)
    r = _Settled(a, monkeypatch)
    try:
        w, h = r.home
        r.settle_at(w - 160, h - 140)
        assert a._figure_px() == (w - 160, h - 140)
        assert r.rebuilds == 1
        shown = _screen(a).copy()
        renderer = a.canvas.get_renderer()
        bb = a.ax.xaxis.label.get_window_extent(renderer)
        assert 0 <= bb.y0 and bb.y1 <= h - 140
        assert 0 <= bb.x0 and bb.x1 <= w - 160
        a._redraw_now()
        a.canvas.draw()
        assert np.array_equal(shown, _screen(a))
    finally:
        r.restore()
        quiesce(a)


@gui
def test_a_burst_of_configures_rebuilds_once(a, monkeypatch):
    """A drag sends a storm of Configures; the figure is rebuilt once, for
    the last size, when it settles, and not at all while it lasts."""
    _load(a)
    r = _Settled(a, monkeypatch)
    try:
        w, h = r.home
        t = r.now + 5.0
        for i in range(12):
            r.canvas(t + 0.01 * i, w - 10 * i, h - 5 * i)
            if i % 4 == 3:
                r.tick(t + 0.01 * i + 0.02)    # due too early: not quiet
        assert r.rebuilds == 0
        r.tick(t + 0.11 + a.RESIZE_SETTLE_MS / 1000.0 + 0.002)
        assert r.rebuilds == 1
        assert a._figure_px() == (w - 110, h - 55)
        assert a._layout_px == (w - 110, h - 55)
        r.tick(t + 2.0)
        assert r.rebuilds == 1                 # nothing left to do
    finally:
        r.restore()
        quiesce(a)


@gui
def test_a_figure_that_looks_the_same_at_any_size_is_only_repainted(
        a, monkeypatch):
    """The empty state at launch is text placed in axes fractions: the
    first sizing of the figure repaints it and builds nothing."""
    _load(a)
    monkeypatch.setattr(a, "results", [])
    a._redraw_now()
    assert a._layout_px is None
    r = _Settled(a, monkeypatch)
    try:
        w, h = r.home
        r.settle_at(w - 120, h - 90)
        assert a._figure_px() == (w - 120, h - 90)
        assert r.rebuilds == 0
    finally:
        r.restore()
        monkeypatch.undo()
        quiesce(a)
        a._redraw_now()


@gui
def test_the_window_reports_its_own_configure_only(a):
    """The window signal hangs on a bind tag of its own: a plain bind on
    the toplevel would be called for every widget inside it."""
    top = a.root.winfo_toplevel()
    assert "SpartaWindowResize" in top.bindtags()
    assert top.bind_class("SpartaWindowResize", "<Configure>")
    assert "SpartaWindowResize" not in a.canvas.get_tk_widget().bindtags()


@gui
def test_theme_styles_and_guide_tags_are_written_only_when_they_differ(
        a, monkeypatch):
    """A ttk style write or a Text tag write costs a pass over the whole
    window even when it changes nothing. The second identical call must
    write nothing at all; a clobbered value must still be healed."""
    from tkinter import ttk
    a._pin_field_styles()
    writes = []
    conf, smap = ttk.Style.configure, ttk.Style.map

    def c(self, style, query_opt=None, **kw):
        if kw:
            writes.append(("configure", style, sorted(kw)))
        return conf(self, style, query_opt, **kw)

    def m(self, style, query_opt=None, **kw):
        if kw:
            writes.append(("map", style, sorted(kw)))
        return smap(self, style, query_opt, **kw)
    monkeypatch.setattr(ttk.Style, "configure", c)
    monkeypatch.setattr(ttk.Style, "map", m)
    a._pin_field_styles()
    assert writes == []
    # the heal still heals
    st = ttk.Style()
    fg = str(a._theme_palette()[1])
    conf(st, "TEntry", foreground="#123456")
    smap(st, "TEntry", foreground=[("disabled", "#654321")])
    a._pin_field_styles()
    assert ("configure", "TEntry", ["foreground"]) in writes
    assert ("map", "TEntry", ["foreground"]) in writes
    assert str(st.lookup("TEntry", "foreground")) == fg

    txt = getattr(a, "ref", None)
    if txt is None:
        return
    a._retint_ref()
    tags = []
    real = txt.tag_configure
    monkeypatch.setattr(txt, "tag_configure", lambda name, cnf=None, **kw: (
        tags.append((name, sorted(kw))), real(name, cnf, **kw))[1])
    a._retint_ref()
    assert tags == []
    real("h", foreground="#010203")                 # someone else's write
    a._retint_ref()
    assert tags == [("h", ["foreground"])]
    assert str(txt.tag_cget("h", "foreground")) == str(a._signal_fg())
