"""Decompression (D branch) styling: pattern, widths, markers and bicolor."""

import numpy as np
import pytest
from conftest import gui, quiesce, shared_app
from helpers import _mark_d, _reset_decomp

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()

# ---------------------------------------------------------------------------
# synthetic traces
# ---------------------------------------------------------------------------
WL = np.linspace(400.0, 1000.0, 1200)

NT_NM = 25_000.0                     # 25 um of optical thickness


def _fringed(amp=0.12):
    """A raw counts channel carrying one clean diamond fringe at NT_NM."""
    base = 1000.0 + 200.0 * np.exp(-((WL - 700.0) / 120.0) ** 2)
    return base * (1.0 + amp * np.cos(2 * np.pi * 2 * NT_NM / WL))


def _unfringed(seed=1):
    """A raw counts channel the Fisher gate refuses (checked below)."""
    rs = np.random.RandomState(seed)
    return 1000.0 + 0.5 * WL + rs.normal(0.0, 20.0, WL.size)


def _res(label, pval, fringe=True):
    s = _fringed() if fringe else _unfringed()
    b = _fringed(0.10) if fringe else _unfringed(2)
    d = np.ones_like(WL)
    with np.errstate(divide="ignore", invalid="ignore"):
        a = -np.log10((s - d) / (b - d))
    a[~np.isfinite(a)] = np.nan
    return {"label": label, "dac": "D1", "sample": "S1",
            "pressure_str": label.split()[0], "pressure_val": pval, "rep": 1,
            "branch_tag": None, "wl": WL.copy(), "wn": 1e7 / WL,
            "absorbance": a, "dark_c": d, "bg_c": b, "samp_c": s}


def _series():
    """Two compression traces with a fringe, one decompression trace, and
    one trace the detector will refuse."""
    return [_res("1.00 GPa", 1.0), _res("2.00 GPa", 2.0),
            _res("3.00 GPa", 3.0, fringe=False), _res("4.00 GPa", 4.0)]


def _load(a):
    a._finish_run([dict(r) for r in _series()], [], "v149")


def _lines_by_label(a):
    return {lbl: ln for ln, lbl in a._pick_map.items()}


# ---------------------------------------------------------------------------
# decompression styling
# ---------------------------------------------------------------------------
def test_decomp_vars_are_in_the_registry_and_persist_to_their_own_keys(a):
    reg = a._preset_registry()
    for k in ("line_style", "dash_decomp", "decomp_style", "decomp_dashes",
              "decomp_lw", "decomp_alpha", "decomp_marker", "decomp_msize",
              "thick_S", "thick_B", "thick_miss", "thick_line"):
        assert k in reg, k

    _reset_decomp(a)
    a.decomp_style.set("custom")
    a.decomp_dashes.set("8, 2, 2, 2")
    a.decomp_lw.set("2.5")
    a.decomp_alpha.set("0.4")
    a.decomp_marker.set("square")
    a.decomp_msize.set("6")
    a._persist_decomp()
    st = a.settings
    assert st["decomp_style"] == "custom"
    assert st["decomp_dashes"] == "8, 2, 2, 2"
    assert st["decomp_lw"] == "2.5"
    assert st["decomp_alpha"] == "0.4"
    assert st["decomp_marker"] == "square"
    assert st["decomp_msize"] == "6"
    assert st["decomp_apart"] is True

    snap = {k: v.get() for k, v in reg.items()}
    _reset_decomp(a)
    assert a.decomp_style.get() == "dashed"
    a._apply_preset_data(snap)
    assert a.decomp_style.get() == "custom"
    assert a.decomp_marker.get() == "square"
    assert a.decomp_msize.get() == "6"
    _reset_decomp(a)


def test_custom_pattern_parses_falls_back_and_gates_its_boxes(a):
    _reset_decomp(a)
    assert str(a._decomp_dash_e.cget("state")) == "disabled"
    assert str(a._decomp_msize_e.cget("state")) == "disabled"
    a.decomp_style.set("custom")
    a.decomp_marker.set("circle")
    a._sync_decomp_row()
    assert str(a._decomp_dash_e.cget("state")) == "normal"
    assert str(a._decomp_msize_e.cget("state")) == "normal"

    a.decomp_dashes.set("6, 3")
    assert a._decomp_ls() == (0, (6.0, 3.0))
    a.decomp_dashes.set("8 2 2 2")
    assert a._decomp_ls() == (0, (8.0, 2.0, 2.0, 2.0))
    # an odd count is trimmed to on/off pairs, junk falls back to dashed
    a.decomp_dashes.set("6 3 2")
    assert a._decomp_ls() == (0, (6.0, 3.0))
    for junk in ("", "abc", "4"):
        a.decomp_dashes.set(junk)
        assert a._decomp_ls() == "--", junk
    _reset_decomp(a)


def test_decomp_defaults_and_overrides_reach_the_drawn_line(a):
    """The shipped look is the classic one: solid C,
    dashed D at the compression width, no markers.  Every override then
    lands on the D line and NONE of it touches C."""
    _reset_decomp(a)
    _load(a)
    _mark_d(a, ["4.00 GPa"])
    a.mode.set("overlay")
    a.show_smooth.set(False)
    a.lw.set(1.0)
    a._redraw_now()
    lines = _lines_by_label(a)
    assert lines["1.00 GPa"].get_linestyle() == "-"
    assert lines["4.00 GPa"].get_linestyle() == "--"
    assert lines["4.00 GPa"].get_linewidth() \
        == lines["1.00 GPa"].get_linewidth()
    assert lines["4.00 GPa"].get_marker() in ("None", "", None)

    a.decomp_style.set("dotted")
    a.decomp_lw.set("2.5")
    a.decomp_alpha.set("0.4")
    a.decomp_marker.set("square")
    a.decomp_msize.set("6")
    a._redraw_now()
    lines = _lines_by_label(a)
    d, c = lines["4.00 GPa"], lines["1.00 GPa"]
    assert d.get_linestyle() == ":"
    assert abs(d.get_linewidth() - 2.5) < 1e-9
    assert abs(d.get_alpha() - 0.4) < 1e-9
    assert d.get_marker() == "s"
    assert abs(d.get_markersize() - 6.0) < 1e-9
    assert d.get_markevery() == max(1, WL.size // 24)   # not 1200 markers
    assert c.get_linestyle() == "-"
    assert abs(c.get_linewidth() - 1.0) < 1e-9
    assert c.get_marker() in ("None", "", None)

    # ... and the whole 'style D apart' idea can be switched off
    _reset_decomp(a)
    a.line_style.set("dashdot")
    a.dash_decomp.set(False)
    a._redraw_now()
    lines = _lines_by_label(a)
    assert lines["4.00 GPa"].get_linestyle() == "-."
    assert lines["1.00 GPa"].get_linestyle() == "-."
    _reset_decomp(a)


# ---------------------------------------------------------------------------
# bicolor ("honeybee") D traces
# ---------------------------------------------------------------------------
def test_bicolor_is_two_artists_a_second_ink_and_a_dashed_legend_key(a):
    """'bicolor' draws the D branch as a solid base in the trace's own
    color with an evenly dashed overlay in a second ink. Everything that
    cannot stack two artists still sees the historical dashed."""
    _reset_decomp(a)
    _load(a)
    _mark_d(a, ["4.00 GPa"])
    a.mode.set("overlay")
    a.show_smooth.set(False)
    a.lw.set(1.0)

    assert "bicolor" in list(a._decomp_style_cb.cget("values"))
    assert "decomp_color2" in a._preset_registry()
    assert not a._bicolor_on()
    assert a._decomp_c2_row.winfo_manager() != "pack"

    # there is no 'Advanced' fold: every row of the section is
    # visible, and Second color packs itself after Pattern.
    a.decomp_style.set("bicolor")
    a.decomp_color2.set("auto")
    a._sync_decomp_row()
    a.root.update_idletasks()
    assert a._bicolor_on()
    assert a._decomp_c2_row.winfo_manager() == "pack", \
        "Second color must appear"
    assert a._decomp_ls() == "--", "the no-second-artist fallback"

    a._redraw_now()
    lines = _lines_by_label(a)
    d, c = lines["4.00 GPa"], lines["1.00 GPa"]
    tw = getattr(d, "_sparta_bi", None)
    assert tw is not None, "the D trace must carry its overlay"
    assert getattr(c, "_sparta_bi", None) is None, "C is never striped"
    assert d.get_linestyle() in ("-", "solid")
    on, off = tw._dash_pattern[1][:2]
    assert abs(on - off) < 1e-9, "the two inks share the curve 50/50"
    assert on >= 2.9, "never collapses to a dotted line"
    assert abs(tw.get_linewidth() - d.get_linewidth()) < 1e-9
    assert tw.get_marker() in ("None", "", None), "no doubled markers"
    assert tw.get_color() != d.get_color()

    # dash length follows the line width, and matplotlib's own lw scaling
    # is divided back out so it does not grow as the square of it
    seen = {}
    for w in (0.8, 2.5):
        a.lw.set(w)
        a._redraw_now()
        _t = _lines_by_label(a)["4.00 GPa"]._sparta_bi
        seen[w] = _t._dash_pattern[1][0]
    assert seen[0.8] < seen[2.5] <= 11.0, seen
    a.lw.set(1.0)

    # a named second ink is honored; nonsense falls back rather than blanks
    a.decomp_color2.set("#ff00ff")
    a._redraw_now()
    assert _lines_by_label(a)["4.00 GPa"]._sparta_bi.get_color() == "#ff00ff"
    a.decomp_color2.set("not-a-color")
    a._redraw_now()
    assert _lines_by_label(a)["4.00 GPa"]._sparta_bi.get_color()
    a.decomp_color2.set("auto")

    # the legend key must not lie: hatched box, or the real artist pair
    a.legend_on.set(True)
    a.colorbar_on.set(False)
    a.auto_key.set(False)
    a.legend_swatch.set("color box")
    a._redraw_now()
    hs = list(getattr(a.ax.get_legend(), "_sparta_handles", []) or [])
    assert any(getattr(h, "get_hatch", lambda: None)() for h in hs)
    a.legend_swatch.set("line")
    a._redraw_now()
    hs = list(getattr(a.ax.get_legend(), "_sparta_handles", []) or [])
    assert any(isinstance(h, tuple) for h in hs)
    a.legend_swatch.set("color box")

    # switching away withdraws the row and puts the plain dash back
    a.decomp_style.set("dashed")
    a._sync_decomp_row()
    a.root.update_idletasks()
    assert a._decomp_c2_row.winfo_manager() != "pack"
    a._redraw_now()
    assert getattr(_lines_by_label(a)["4.00 GPa"], "_sparta_bi", None) is None
    _reset_decomp(a)
    quiesce(a)
