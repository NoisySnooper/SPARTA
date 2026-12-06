"""R21 G2: one quick start text, three places, and the guide-code texts.

guide_tour.QUICK_START is the single source for the in-app Quick start
view, docs/QUICKSTART.pdf and the README's Quick start section.
quickstart_pdf_build.py writes the last two; these tests fail the moment
any of the three drifts from the text, and pin the register and length
budget of the texts guide_tour.py owns (QUICK_START, PANEL_GUIDE, the
welcome card and the tour).

Pure: no App, no Tk root.  Rebuild with `python quickstart_pdf_build.py`.
"""
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import guide_tour                                            # noqa: E402
import quickstart_pdf_build as qb                            # noqa: E402

EM_DASH = "—"
PDF = os.path.join(ROOT, "docs", "QUICKSTART.pdf")
README = os.path.join(ROOT, "README.md")


# ---------------------------------------------------------------------------
# the three places agree
# ---------------------------------------------------------------------------
def test_the_readme_section_is_generated_from_the_text():
    with open(README, "r", encoding="utf-8") as f:
        text = f.read()
    assert qb.readme_section(text) == qb.readme_block(), \
        "README Quick start drifted: run python quickstart_pdf_build.py"


def test_the_pdf_was_built_from_the_text():
    assert qb.pdf_fingerprint(PDF) == qb.fingerprint(), \
        "QUICKSTART.pdf drifted: run python quickstart_pdf_build.py"


def test_the_pdf_is_one_or_two_pages_and_carries_every_step():
    fitz = pytest.importorskip("fitz")
    doc = fitz.open(PDF)
    assert 1 <= doc.page_count <= 2
    words = " ".join(" ".join(p.get_text() for p in doc).split())
    _title, items = qb.parse()
    for kind, payload in items:
        if kind == "step":
            n, s = payload
            # the opening words of every step, as typeset
            assert " ".join(s.split()[:6]) in words, n


def test_the_in_app_quick_start_view_is_the_text():
    segs = {}
    views = guide_tour.guide_views({"Quick start": "an old copy"},
                                   segments=segs)
    assert list(views)[0] == "Quick start"
    assert views["Quick start"] == guide_tour.reflow_guide(
        guide_tour.QUICK_START)
    assert segs["Quick start"] == guide_tour.guide_segments(
        guide_tour.QUICK_START)
    # and with no content tree at all
    bare = guide_tour.guide_views({}, base_dir=os.path.join(ROOT, "nope"))
    assert bare["Quick start"] == views["Quick start"]


def test_the_panel_guide_view_is_the_module_text():
    views = guide_tour.guide_views({"Panel guide": "an old copy"})
    assert views["Panel guide"] == guide_tour.PANEL_GUIDE


def test_the_quick_start_has_six_numbered_steps():
    title, items = qb.parse()
    assert title == "QUICK START"
    steps = [p[0] for k, p in items if k == "step"]
    assert steps == [1, 2, 3, 4, 5, 6]
    assert any(k == "formula" for k, _p in items)


def test_markdown_keeps_placeholders_out_of_html():
    assert qb._md_inline("to <output>/<inputname>_absorbance/.") == \
        "to `<output>/<inputname>_absorbance/`."
    assert qb._md_inline("Plot tab > Plot mode") == "Plot tab > Plot mode"


# ---------------------------------------------------------------------------
# register and length of the texts guide_tour.py owns
# ---------------------------------------------------------------------------
def _texts():
    out = {"QUICK_START": guide_tour.QUICK_START,
           "PANEL_GUIDE": guide_tour.PANEL_GUIDE,
           "WELCOME_BODY": guide_tour.WELCOME_BODY}
    for s in guide_tour.TOUR_STEPS:
        out["step " + s.key] = s.body
    return out


def test_no_em_dash_and_no_tool_in_the_owned_texts():
    for name, text in _texts().items():
        assert EM_DASH not in text, name
        assert not re.search(r"\bthe tool\b", text, re.I), name


def test_the_view_texts_keep_the_72_column_contract():
    for name in ("QUICK_START", "PANEL_GUIDE"):
        for line in getattr(guide_tour, name).split("\n"):
            assert len(line) <= 72, (name, line)


def test_the_word_budget_holds():
    words = lambda t: len(t.split())
    # R21 baselines: tour 3,841, PANEL_GUIDE 4,288, welcome 78 words
    assert sum(words(s.body) for s in guide_tour.TOUR_STEPS) <= 1920
    assert words(guide_tour.PANEL_GUIDE) <= 2144
    assert words(guide_tour.WELCOME_BODY) <= 50
    assert words(guide_tour.QUICK_START) <= 300


def test_panel_guide_keeps_the_pins_app_tests_read():
    """app.py can point PANEL_GUIDE at this text: these are the strings
    tests/test_qol.py and tests/test_r17_w2.py pin in app.PANEL_GUIDE."""
    pg = guide_tour.PANEL_GUIDE
    flat = " ".join(pg.split())
    assert "PLOT > PLOT MODE\n" in pg
    block = pg.split("PLOT > PLOT MODE\n", 1)[1].split("\n\n", 1)[0]
    assert "Auto rescan" in block
    assert "EXPORT > DATA FILES\n" in pg
    tr = pg.split("DATA > TRACES\n", 1)[1].split("\n\n", 1)[0]
    assert "EXPORT >" in " ".join(tr.split())
    assert "C/D tag in file name" in flat
    assert "C/D-tagged CSV" not in pg
    assert "Branch tags:" in pg
    assert "stay raw whatever the df" in flat
    assert "DATA > FORMULAS" in pg


def test_panel_guide_headings_are_gate_shaped():
    """Every ALL-CAPS line past the title names TAB > SECTION or one of
    the three outside areas.  Whether the section exists is the App-side
    gate in tests/test_guide_tour.py."""
    for ln in guide_tour.PANEL_GUIDE.splitlines()[1:]:
        if ln[:1].isalpha() and ln == ln.upper():
            assert " > " in ln, ln


# ---------------------------------------------------------------------------
# G3b: the guide files name what v1.5.1 added, and the manifest holds
# ---------------------------------------------------------------------------
GUIDE = os.path.join(ROOT, "docs", "guide_content")


def _guide(name):
    with open(os.path.join(GUIDE, name), "r", encoding="utf-8") as f:
        return f.read()


def _all_guide_text():
    names = sorted(n for n in os.listdir(GUIDE) if n[:1].isdigit()
                   and n.endswith(".md"))
    return [(n, _guide(n)) for n in names] + [
        ("PANEL_GUIDE", guide_tour.PANEL_GUIDE)]


def test_the_shortcut_table_lists_the_tool_windows():
    rows = [ln.split() for ln in _guide("50_shortcuts.md").splitlines()]
    keys = set(r[0] for r in rows if r)
    assert {"Ctrl+B", "Ctrl+P"} <= keys


def test_the_repeat_spread_label_matches_the_program():
    import app
    label = app.SPREAD_LABEL
    for name, text in _all_guide_text():
        assert "+/- 1 SD" not in text, name
    assert label in _guide("23_data_tab_formulas.md")
    assert label in _guide("41_recipes_analysis.md")
    assert label in guide_tour.PANEL_GUIDE


def test_the_guide_names_the_new_labels():
    import app
    flat = " ".join(t for _n, t in _all_guide_text())
    for s in (app.PRESSURE_APPLY_LABEL, "Include notes file",
              "SPARTA_notes.txt", ".sparta_settings.json", "Simple view",
              "in Full view", "Copy list", "--no-notes"):
        assert s in flat, s
    for _val, txt in app.NOTES_SCOPES:
        assert txt in flat, txt


def test_the_manifest_is_valid_and_matches_the_files():
    man = guide_tour.load_manifest()
    assert man is not None
    views = man["views"]
    names = [v["view"] for v in views]
    assert man["dropdown_order"] == names
    gated_text = ""
    for v in views:
        if v.get("file"):
            text = _guide(v["file"])
            assert text.splitlines()[0] == v["title_line"], v["file"]
            if v["gate"] == "section_headings":
                gated_text += text + "\n"
    gate = man["honesty_gate"]
    assert set(gate["files_carrying_gated_headings"]) == set(
        v["file"] for v in views
        if v.get("file") and v["gate"] == "section_headings")
    lines = set(gated_text.splitlines())
    for h in gate["gated_headings_used"]:
        assert h in lines, h
    for ln in lines:
        if ln[:1].isalpha() and ln == ln.upper() and " > " in ln:
            assert ln in gate["gated_headings_used"], ln
