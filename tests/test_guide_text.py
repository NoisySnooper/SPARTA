"""Guide and help text that needs no window: shipped markdown, info strings, tour coverage."""

import app
import fringe_panel
import guide_tour
import os
import pytest
import ui_prefs

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

GUIDE = os.path.join(HERE, "docs", "guide_content")


def _guide_path():
    return os.path.join(os.path.dirname(os.path.abspath(
        fringe_panel.__file__)), "docs", "guide_content",
        fringe_panel.GUIDE_FILE)


# ---------------------------------------------------------------------------
# item 4 - guides say what and how, never why-we-rejected
# ---------------------------------------------------------------------------
def test_interp_info_keeps_the_maths_and_drops_the_justification():
    src = open(app.__file__, encoding="utf-8").read()
    assert "STAYED HOME" not in src
    assert "talked themselves" not in src
    # the two formulas the box exists to teach are still there
    assert "STRAIGHT (LINEAR)" in src
    assert "SMOOTH (MONOTONE CUBIC)" in src


@pytest.mark.parametrize("name,gone", [
    ("20_plot_tab.md", "Only these two are offered on purpose"),
    ("23_data_tab_formulas.md", "were retuned on the June 2026"),
])
def test_guide_md_justification_removed(name, gone):
    body = open(os.path.join(GUIDE, name), encoding="utf-8").read()
    assert gone not in body


def test_guide_md_kept_the_how_to_text():
    body = open(os.path.join(GUIDE, "20_plot_tab.md"), encoding="utf-8").read()
    # no [?] title says 'the math'; the pointer to the box is what must survive.
    # the paragraph may be re-wrapped, so the sentence is matched over
    # collapsed whitespace: the pointer is the fact, the line break is not.
    assert "The [?] beside it opens the formulas." in " ".join(body.split())
    body = open(os.path.join(GUIDE, "23_data_tab_formulas.md"),
                encoding="utf-8").read()
    # both sentences may span a line break.  They are matched over collapsed whitespace: the words
    # and their order are the fact, the line break is not.
    _flat = " ".join(body.split())
    assert "Steps 1, 2, 3 and 5 are the Igor values verbatim." in _flat
    assert "Steps 1, 2, 3 and 5 have Enable boxes." in _flat


# ---------------------------------------------------------------------------
# the guided tour covers the round
# ---------------------------------------------------------------------------
def test_the_tour_teaches_the_settings_defringe_and_3d_steps():
    import guide_tour
    keys = [s.key for s in guide_tour.TOUR_STEPS]
    for key in ("settings", "settings_rows", "fringe_df", "fringe_detect",
                "surface3d_look"):
        assert key in keys, key
    assert "advanced" not in keys
    assert not hasattr(guide_tour, "open_adv")
    assert guide_tour.SETTINGS_STEPS == frozenset(("settings",
                                                   "settings_rows"))
    # ui_prefs carries no section tier table
    assert not hasattr(ui_prefs, "SECTION_TIERS")


def test_the_guide_carries_both_paragraphs():
    """Two claims, each where its reader meets it.

    The guide leaves out the textbook half of the index-ordering
    sentence from the guide (rule 4: no explanation of what a scientist
    already knows) and kept the operational half.  The mechanism sentence
    is unchanged in the Stack card's own Info text, which is where the
    reader who is looking at the stems reads it, so BOTH ends are pinned
    here rather than one phrase in one file.
    """
    body = open(_guide_path(), encoding="utf-8").read()
    flat = " ".join(body.split())
    assert "bin" in body
    assert "resolvable" in body
    # the operational claim: which pairs invert, when, and what holds still
    assert "12, 13, 24 and 34 invert" in flat
    assert "n*t positions hold" in flat
    # the mechanism, verbatim, on the card it belongs to
    info = " ".join(
        e[1] for e in fringe_panel.INFO_CONTENT["Stack"]
        if len(e) > 1 and isinstance(e[1], str))
    assert "INDEX ORDERING" in info
    assert "higher or a lower refractive index" in " ".join(info.split())


def test_the_guide_keeps_its_72_column_wrap():
    lines = open(_guide_path(), encoding="utf-8").read().splitlines()
    assert max(len(ln) for ln in lines) <= 72


def test_the_guide_adds_no_all_caps_heading():
    """The new text rides in the sections that already exist; an ALL-CAPS
    line at column 0 would make a section head the tour does not know."""
    heads = [ln for ln in open(_guide_path(), encoding="utf-8")
             .read().splitlines()
             if ln and not ln.startswith(" ") and ln == ln.upper()]
    assert "FFT RESOLUTION" not in heads
    assert "INDEX ORDERING" not in heads


# ---------------------------------------------------------------------------
# the side guide
# ---------------------------------------------------------------------------
def test_guide_text_tags_the_shipped_markdown_the_way_the_pane_renders_it():
    """Pure: no App.  The pane and the Guide / notes dropdown read the SAME
    file, so this also proves they cannot drift apart."""
    lines = fringe_panel.guide_text()
    assert len(lines) > 20
    tags = {t for t, _s in lines}
    # h = section head, s = sub-head, b/i = paragraph, m = verbatim, gap
    assert tags <= {"h", "s", "b", "i", "m", "gap"}, tags
    assert {"h", "s", "m"} <= tags, tags

    heads = [s for t, s in lines if t == "h"]
    assert heads[0] == "FRINGE WORKBENCH"
    for h in heads:
        assert h == h.upper() and h.strip() == h, h
    # the workbench's own sections (Matthew's grouping), spelled as the
    # _group titles the honesty gate checks -- the guide is an index, so a
    # paraphrase is a bug
    for sec in ("STACK", "SESSION", "PRESSURE POINT", "FFT REMOVAL",
                "REFRACTIVE INDEX FROM INTENSITY", "PANELS"):
        assert "FRINGE > " + sec in heads, sec
    assert all(s.strip() for _t, s in lines if _t != "gap")

    mono = [s for t, s in lines if t == "m"]
    assert mono and all(s.startswith("      ") for s in mono), \
        "a verbatim line keeps the file's own indent"

    para = [s for t, s in lines if t in ("b", "i")]
    assert sum(len(s) for s in para) > 2000, \
        "the pane carries the whole view, not a stub"
    # paragraphs are re-flowed, so the file's 72-column hard breaks are gone
    assert max(len(s) for s in para) > 120


def test_every_gated_guide_view_is_live_and_readable():
    """A view the dropdown offers must have real text behind it, and a
    gated one must name sections -- the two halves of 'the guide is the
    index you can look a control up in'."""
    import os

    man = guide_tour.load_manifest()
    assert man is not None, "docs/guide_content/manifest.json must ship"
    views = guide_tour.guide_views(app.REF_VIEWS)
    assert len(views) >= 10
    for name, text in views.items():
        assert text and text.strip(), name
    for e in man.get("views", []):
        assert e.get("gate") in ("exempt", "section_headings"), e
        if not e.get("file"):
            continue
        if guide_tour._view_is_live(e):
            text = guide_tour._read_text(
                os.path.join(guide_tour.GUIDE_DIR, e["file"]))
            assert text and len(text) > 200, e["file"]
