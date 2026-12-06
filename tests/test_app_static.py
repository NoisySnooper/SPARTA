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


# ------------------------------------------------------------ pad pairs ---
def test_no_pad_pair_is_nested_inside_another_pair():
    """PAD_ROW, PAD_GROUP, PAD_TIGHT and their kin are already (above,
    below) pairs.  Put one inside another tuple, `pady=(PAD_ROW, 0)`, and
    Tk raises "bad pad value" in the middle of building the window, which
    then opens half-built.  Every module of the program is scanned; an
    element of a pair is fine (`pady=(PAD_ROW[0], 0)`)."""
    import ast
    import glob
    import os
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = [p for p in glob.glob(os.path.join(here, "*.py"))
             if not p.endswith("_dev.py")]
    pairs = set()
    trees = {}
    for p in files:
        with open(p, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), p)
        trees[p] = tree
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(
                    node.value, ast.Tuple) and len(node.value.elts) == 2:
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id.startswith("PAD_"):
                        pairs.add(t.id)
    assert {"PAD_ROW", "PAD_GROUP", "PAD_TIGHT"} <= pairs, pairs

    def _name(n):
        if isinstance(n, ast.Name):
            return n.id
        if isinstance(n, ast.Attribute):      # fringe_panel.PAD_ROW
            return n.attr
        return None
    bad = []
    for p, tree in trees.items():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for kw in node.keywords:
                if kw.arg not in ("pady", "padx", "ipady", "ipadx"):
                    continue
                if not isinstance(kw.value, (ast.Tuple, ast.List)):
                    continue
                for el in kw.value.elts:
                    if _name(el) in pairs:
                        bad.append("%s:%d %s=(%s, ...)" % (
                            os.path.basename(p), node.lineno, kw.arg,
                            _name(el)))
    assert not bad, bad
