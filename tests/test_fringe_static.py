"""Fringe workbench facts that need no window: defaults, models, source contracts."""

import app
import fringe_optics
import fringe_panel
import fringe_popout
import make_demo_data as mk
import pytest

HIS_N_DIAMOND = 2.4030

HIS_P_GPA = 3.71

# His observed numbers on Y03_ch29 at 3.71 GPa.
HIS_SAMPLE_UM = 63.333

HIS_MEDIUM_UM = 54.893

HIS_T_S = 45.744

OURS_BEFORE_SAMPLE_UM = 63.612          # the raw peak bin, before the snap


def test_workbench_is_still_lazy_until_something_asks():
    """The startup win: _init_fringe builds the view switch and nothing
    else, and only _wake_fringe_tab / activate() / load_state() pay."""
    import inspect
    src = inspect.getsource(app.App._init_fringe)
    assert "build_view_switch" in src
    assert "self._fringe.build()" not in src
    wake = inspect.getsource(app.App._wake_fringe_tab)
    assert '!= "Fringe"' in wake
    assert "_heal_tab_scroll" in wake
    assert "_on_tab_changed" in inspect.getsource(app.App).replace("\n", "")
    assert "_wake_fringe_tab" in inspect.getsource(app.App._on_tab_changed)


def test_his_defaults_verbatim():
    d = fringe_panel.SETTINGS_DEFAULTS
    assert d["fr_medium"] == "Other"
    assert d["fr_medium_n"] == 1.2
    assert d["fr_n_sample"] == 1.50
    assert (d["fr_d1_um"], d["fr_t_um"], d["fr_d2_um"]) == (0.0, 20.0, 0.0)
    assert d["fr_lp_cutoff_um"] == 15.0


# ---------------------------------------------------------------------------
# B3: the pop-out fills the screen
# ---------------------------------------------------------------------------
def test_the_popout_can_fill_the_screen():
    assert callable(getattr(fringe_popout.MatthewWindow,
                            "toggle_fullscreen", None))
    tips = fringe_popout.TIPS
    assert "F11" in tips["full_on"]
    assert "F11" in tips["full_off"] and "Escape" in tips["full_off"]


# ---------------------------------------------------------------------------
# the status lines
# ---------------------------------------------------------------------------
def test_the_status_line_tells_the_outcomes_apart():
    """refined-to vs already-on-peak vs kept-after-a-failed-fit vs the
    physical-order snap -- one phrase each, and none of them is the old
    catch-all "every glyph kept its position"."""
    out = {"sample": (20.41, "fit"), "sampledia": (30.60, "fit"),
           "mediumdia": (40.60, "peak")}
    before = {"sample": 18.0, "sampledia": 30.60, "mediumdia": 40.60}
    line = fringe_panel.FringeWorkbench._fit_report(out, before)
    assert "Sample refined to 20.41 um" in line
    assert "Sample diamonds already on the peak at 30.60 um" in line
    assert "Medium diamond kept at the nearest peak 40.60 um (fit failed)" \
        in line

    snap = fringe_panel.FringeWorkbench._fit_report(
        {"sample": (25.0, "order")}, {"sample": 40.6})
    assert "onto the sample diamond at 25.00 um" in snap

    assert fringe_panel.FringeWorkbench._fit_report({}, {}) == \
        "every glyph held its position"


def test_bright_yellow_is_not_faint_but_pale_yellow_is():
    """Yellow is its own branch, so Okabe-Ito's #F0E442 survives."""
    assert not fringe_panel._is_faint("#F0E442")
    assert fringe_panel._is_faint("#FFFDE0")


# ===========================================================================
# 1. the shipped anvil model
# ===========================================================================
def test_the_shipped_anvil_model_reproduces_his_n_diamond():
    """His load recomputes n (anvils) from the single-oscillator model with
    the Eremets pressure shift.  In SPARTA that model is keyed 'eremets';
    'oscillator' is the same oscillator held at ambient, and it cannot
    reproduce his number at pressure."""
    assert fringe_panel.SETTINGS_DEFAULTS["fr_diamond_model"] == "eremets"
    at_p = float(fringe_optics.n_diamond(700.0, model="eremets",
                                         pressure_gpa=HIS_P_GPA))
    assert at_p == pytest.approx(HIS_N_DIAMOND, abs=5e-5)
    ambient = float(fringe_optics.n_diamond(700.0, model="oscillator",
                                            pressure_gpa=HIS_P_GPA))
    assert ambient != pytest.approx(HIS_N_DIAMOND, abs=5e-4)


def test_a_settings_file_that_carries_the_model_keeps_it():
    """The defaults are DEFAULTS: app.py folds them in with setdefault, so a
    reader who picked Constant keeps Constant across the upgrade."""
    settings = {"fr_diamond_model": "constant"}
    for k, v in fringe_panel.SETTINGS_DEFAULTS.items():
        settings.setdefault(k, v)
    assert settings["fr_diamond_model"] == "constant"
    assert settings["fr_n_layer2"] == 1.0


def test_the_layer2_index_has_a_shipped_default():
    assert fringe_panel.SETTINGS_DEFAULTS["fr_n_layer2"] == 1.0
    assert fringe_panel.IDX_STEP == 0.1


# ===========================================================================
# 8. View > Refractive index models  (his _show_model_info)
# ===========================================================================
def test_the_model_tabs_name_materials_the_docs_carry():
    """The window is built from fringe_materials.MODEL_DOCS, so a tab can
    never describe a model the code does not have."""
    import fringe_materials
    keys = [k for k, _label in fringe_panel.MODEL_DOC_TABS]
    assert keys == ["diamond", "Ar", "ArChen", "ArChenD"]
    for key in keys:
        assert key in fringe_materials.MODEL_DOCS
        body = fringe_materials.format_model_doc(key, full=True)
        assert body and "References" in body


# ===========================================================================
# 10. the pop-out
# ===========================================================================
def test_the_artist_registry_has_one_definition():
    """Every repaint resets the SAME set of keys.  If the pop-out reset only
    three of them, a gesture on that path reached for a key that was not
    there (`guides`, in `_draw_roles`)."""
    blank = fringe_panel.FringeWorkbench._blank_artists()
    assert set(blank) == {"roles", "lp", "lpshade", "lptext", "hover",
                          "guides", "removed"}
    assert all(v == {} for v in blank.values())
    names = fringe_popout.MatthewWindow._paint.__code__.co_names
    assert "_blank_artists" in names
    assert "_seed_roles" in names and "_stack_params" in names


def test_the_popout_cutoff_box_takes_his_range_from_one_place():
    """Fix 13: the spinbox and the drag clamp share LP_MIN_UM / LP_MAX_UM,
    so a dragged edge can never leave a value the box cannot hold."""
    assert (fringe_panel.LP_MIN_UM, fringe_panel.LP_MAX_UM) == (1.0, 200.0)
    names = fringe_popout.MatthewWindow._card_removal.__code__.co_names
    assert "LP_MIN_UM" in names and "LP_MAX_UM" in names
    consts = fringe_popout.MatthewWindow._card_removal.__code__.co_consts
    assert 400.0 not in [c for c in consts if isinstance(c, float)]


def test_the_popout_index_rows_are_the_same_boxes_as_the_tab():
    """One set of variables, two windows: the pop-out builds spinboxes over
    wb.nd_v / wb.nl2_v / wb.ns_v and registers its Layer 2 row with the
    workbench's own gate."""
    names = fringe_popout.MatthewWindow._card_indices.__code__.co_names
    for want in ("nd_v", "nl2_v", "ns_v", "medium_n_v", "IDX_STEP",
                 "_l2_row"):
        assert want in names, want
    assert "nl2" in fringe_popout.TIPS


def test_the_popout_seals_its_layer2_row():
    names = fringe_popout.MatthewWindow._build_body.__code__.co_names
    assert "_seal_l2_rows" in names


def test_the_popout_view_menu_offers_the_model_window():
    names = fringe_popout.MatthewWindow._build_menubar.__code__.co_names
    assert "_open_models" in names


# ===========================================================================
# session_<stamp>.json, and a loader that reads either shape
# ===========================================================================
def test_the_session_file_is_named_as_his_is():
    assert fringe_panel.SESSION_STAMP == "session_%s.json"


def test_the_as_recorded_toggle_ships_on():
    assert fringe_panel.C_SETTINGS_DEFAULTS["fr_res_recorded"] is True


def test_his_cold_start_numbers_are_recorded():
    """The observed pair, kept here so a future change that moves them is
    visible in the diff."""
    assert HIS_SAMPLE_UM == 63.333 and HIS_MEDIUM_UM == 54.893
    assert HIS_T_S == 45.744
    assert OURS_BEFORE_SAMPLE_UM == 63.612


# ===========================================================================
# the four wavelength reference lines
# ===========================================================================
def test_the_reference_wavelengths_are_his():
    assert [w for w, _c in fringe_panel.REF_WL_NM] == [580, 640, 766, 905]


# ===========================================================================
# the overlay colourway
# ===========================================================================
def test_the_overlay_colourway_defaults_to_his():
    assert fringe_panel.C_SETTINGS_DEFAULTS["fr_res_cmap"] == "tab10"
    assert fringe_panel.C_SETTINGS_DEFAULTS["fr_res_skip_faint"] is False


# ===========================================================================
# his spinbox top
# ===========================================================================
def test_the_thickness_boxes_stop_where_his_do():
    assert fringe_panel.THICK_MAX_UM == 100000.0


# ===========================================================================
# the series anchor carries his `curve`
# ===========================================================================
def test_the_recorded_curve_key_is_his():
    assert fringe_panel.RES_RECORDED == "__recorded__"


# ---------------------------------------------------------------------------
# Demo series: three-role solvability (pure, no GUI)
# ---------------------------------------------------------------------------
def test_demo_cell_paths_solve_clamp_free_to_ground_truth():
    for _tok, pval, branch in mk.POINTS:
        c = mk.cell_paths(pval, branch)
        sol = fringe_optics.solve_paths(c["A"], c["C"], c["iii"],
                                        c["n_ar"], c["n_ar"])
        assert sol is not None and not sol["warns"], (pval, sol)
        assert abs(sol["n_s"] - mk.N_SAMPLE) < 1e-9
        assert abs(sol["t_s"] - c["t"]) < 1e-9
        assert abs(sol["L"] - c["L"]) < 1e-9
        # the roles keep the order the Shared fit guarantees
        assert c["A"] < c["C"] and c["iii"] < c["C"]
