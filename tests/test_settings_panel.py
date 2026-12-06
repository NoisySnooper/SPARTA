"""The Settings dropdown and settings-backed switches."""

import app
import contextlib
import json
import pytest
from conftest import by_text, gui, ROOT, shared_app, walk

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


@contextlib.contextmanager
def ghost():
    """Build every Toplevel of the block fully transparent.

    ``conftest.offscreen`` parks a window at +3200+100, but the Settings
    panel sets its own position under the gear and clamps that to the
    monitor, so parking it is not enough. Alpha 0 is.
    """
    import tkinter as tk
    orig = tk.Toplevel

    class _Ghost(orig):
        def __init__(self, *args, **kw):
            orig.__init__(self, *args, **kw)
            try:
                self.attributes("-alpha", 0.0)
            except tk.TclError:
                pass

    tk.Toplevel = _Ghost
    try:
        yield
    finally:
        tk.Toplevel = orig


# ---------------------------------------------------------------------------
# the top bar's Settings dropdown
# ---------------------------------------------------------------------------
def test_settings_dropdown_holds_the_controls_that_left_the_bar(a):
    assert a._settings_gear_btn.winfo_exists()
    assert not a._settings_menu_open()
    with ghost():
        a._toggle_settings_menu()
        ROOT.update_idletasks()
        assert a._settings_menu_open()
        win = a._settings_win
        try:
            for label in ("Settings", "Font", "Text size", "Helper tips",
                          "Performance mode", "Tutorial", "About"):
                assert by_text(win, label) is not None, label
            # the widgets are the app's own, on the app's own variables
            assert a._app_font_cb.cget("textvariable") == str(a.app_font)
            assert a._ui_size_cb.cget("textvariable") == str(a._ui_size_pick)
            switches = [w for w in walk(win)
                        if w.winfo_class() == "TCheckbutton"]
            held = {str(w.cget("variable")) for w in switches}
            assert str(a.tooltips_on) in held
            assert str(a.app_perf_mode) in held
        finally:
            a._toggle_settings_menu()
    ROOT.update_idletasks()
    assert not a._settings_menu_open()
    # and the moved controls left no widget behind on the bar
    assert not a._ui_size_cb.winfo_exists()


def test_the_defringe_switch_is_the_apps_own_variable(a):
    fw = a._fringe
    fw.build()
    assert fw._df_cb.winfo_exists()
    assert str(fw._df_cb.cget("variable")) == str(a.show_notch)
    assert fw._df_cb.cget("text") == "Defringe (df)"


def test_graphics_rich_becomes_best_in_settings_and_in_a_preset(a):
    assert app.App.GFX_ORDER[-1] == "best"
    assert "rich" not in app.App.GFX_ORDER
    assert app.App.GFX_RENAMED == {"rich": "best"}
    keep = dict(a.settings)
    try:
        a.settings["wf3d_graphics"] = "rich"
        a.settings["presets"] = {"MyOld3D": {"wf3d_graphics": "rich"},
                                 "Fine": {"wf3d_graphics": "high"}}
        a._migrate_settings()
        assert a.settings["wf3d_graphics"] == "best"
        assert a.settings["presets"]["MyOld3D"]["wf3d_graphics"] == "best"
        assert a.settings["presets"]["Fine"]["wf3d_graphics"] == "high"
        assert any("best" in line for line in a._gfx_migrated)
    finally:
        a.settings.clear()
        a.settings.update(keep)


def test_app_perf_mode_persists_in_settings_not_presets(a):
    old = bool(a.app_perf_mode.get())
    try:
        a.app_perf_mode.set(True)
        a._toggle_app_perf_mode()
        assert a.settings["app_perf_mode"] is True
        assert json.load(open(app.SETTINGS_PATH))["app_perf_mode"] is True
        a.app_perf_mode.set(False)
        a._toggle_app_perf_mode()
        assert json.load(open(app.SETTINGS_PATH))["app_perf_mode"] is False
        # app state, not a figure preset - and NOT the 3D renderer's own
        # "perf_mode" var, which keeps its registry slot
        assert "app_perf_mode" not in a._preset_registry()
        assert a._preset_registry()["perf_mode"] is a.perf_mode
        assert a.perf_mode is not a.app_perf_mode
    finally:
        a.app_perf_mode.set(old)
        a._toggle_app_perf_mode()


def test_reference_lines_rename_and_settings_migration(a):
    keys = [r["key"] for r in a._collapsibles]
    assert "Reference lines" in keys
    assert "Reference guides" not in keys
    old = a.settings
    try:
        a.settings = {"collapsed": {"Reference guides": True, "Axis": False},
                      "fig_preset_default": "wide (10 x 4 in)"}
        a._migrate_settings()
        assert a.settings["collapsed"] == {"Reference lines": True,
                                           "Axis": False}
        assert a.settings["fig_preset_default"] == "Wide (10 x 4 in)"
    finally:
        a.settings = old


def test_app_text_size_moved_into_the_settings_panel(a):
    """The size box lives in the gear's panel, not on the bar.

    The VARIABLE is still born with the rest of the chrome, so everything
    that reads it works before the panel is ever opened; the widget is
    built with the panel. The tests above cover the panel itself."""
    assert a._ui_size_pick.get() in (["auto"]
                                     + [str(i) for i in range(3, 16)])
    assert not hasattr(a, "_ui_size_cb") or not a._ui_size_cb.winfo_exists()
    assert a._settings_gear_btn.master is a.nuke_btn.master    # the top bar
    assert a._settings_gear_btn.master.master is ROOT
    old_size, old_auto = a._body_size, a._ui_font_auto
    try:
        a._ui_size_pick.set("9")
        a._on_ui_size_pick()
        a._apply_ui_size()
        assert a._body_size == 9 and a._ui_font_auto is False
        assert a.settings["ui_font_size"] == 9
        a._ui_size_pick.set("auto")
        a._on_ui_size_pick()
        a._apply_ui_size()
        assert a._ui_font_auto is True
        assert a.settings["ui_font_size"] == "auto"
        assert a._ui_size_pick.get() == "auto"
    finally:
        a._ui_font_auto = old_auto
        a._ui_size_var.set(old_size)
        a._apply_ui_size()
