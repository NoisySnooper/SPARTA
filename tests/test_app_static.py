"""Facts about app.py that need no window: shipped defaults, helpers and source scans."""

import app


def test_the_marked_traces_draw_above_the_sheet():
    # mplot3d leaves a Line3D out of its collection depth sort, so the
    # lines are pinned above every polygon of the surface.
    assert app.App.WF3D_RIDGE_Z == 100
    src = app.App._surface_marked_ridges.__doc__ or ""
    assert "WF3D_RIDGE_Z" in src
    import inspect
    body = inspect.getsource(app.App._surface_marked_ridges)
    assert "set_zorder(self.WF3D_RIDGE_Z)" in body


# ===========================================================================
# 1. the formatting helpers -- nothing assumes a number
# ===========================================================================
def test_a_missing_number_never_reaches_a_percent_f():
    """The one broken line, as a unit.  `"%.1f" % None` is a TypeError; every
    reader goes through these two instead."""
    assert app.App._num_or_dash(None) == "-"
    assert app.App._num_or_dash(None, "%.3f") == "-"
    assert app.App._num_or_dash(12.34) == "12.3"
    assert app.App._num_or_dash(12.34, "%.3f") == "12.340"
    assert app.App._num_or_dash(1e-7, "%.1e") == "1.0e-07"
    assert app.App._num_or_dash("not a number") == "-"
    # a cleaned channel with a fringe behind it, and one without
    assert app.App._nt_tag(12.34) == "n*t=12.3um"
    assert app.App._nt_tag(None) == "low-pass only"


def test_dyslexic_font_resolved_on_this_machine():
    # fonts/ ships OpenDyslexic; the fallback is Comic Sans MS - either
    # way the face must be a real family name, never empty
    assert app.DYS_FONT in ("OpenDyslexic", "Comic Sans MS")


def test_qa_default_strip_holds_the_shipped_items():
    assert app.App.QA_DEFAULT == ("wf", "sm", "df", "lw", "cmap",
                                  "theme_bg", "yaxis", "xaxis")
    known = {k for k, _l, _d in app.App.QA_ITEMS}
    assert set(app.App.QA_DEFAULT) <= known


def test_the_four_blocking_calls_wear_the_cue():
    import inspect
    src = inspect.getsource(app.App)
    for site in ("Loading the run", "Writing the data files",
                 "Saving the figure", "Switching the theme"):
        assert src.count('_busy_cue("%s' % site) == 1, site


# ---------------------------------------------------------- follow-ups a-f
def test_export_note_names_the_columns_card():
    assert app.EXPORT_SYNC_NOTE.startswith("The Columns ticks")
    assert "Analysis columns are for this export only" in \
        app.EXPORT_SYNC_NOTE
