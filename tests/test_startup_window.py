"""Start-up through a real root: splash card, first paint, fault log."""

import os
import splash
from conftest import gui, OFF, ROOT, shared_app

USES_APP = True
pytestmark = gui

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _walk(w):
    out = [w]
    for c in w.winfo_children():
        out.extend(_walk(c))
    return out


@gui
def test_splash_card_builds_and_closes(monkeypatch):
    # the shared App first: the first App on the root is what sizes it, so
    # nothing may flush Tk idles before it (see conftest.shared_app)
    shared_app()
    monkeypatch.setattr(splash, "PLACE", OFF)
    before = set(str(w) for w in ROOT.winfo_children())
    sp = splash.Splash("sparta", "v9.9.9", "light", root=ROOT)
    try:
        assert sp.root is ROOT
        assert ROOT.state() == "withdrawn"          # main window waits
        assert sp.win.overrideredirect()
        assert sp.ver.cget("text") == "v9.9.9"
        assert sp.note.cget("text").startswith("Loading")
        texts = [w.cget("text") for w in _walk(sp.win)
                 if w.winfo_class() == "Label"]
        assert "sparta" in texts and "." in texts       # the wordmark
        assert sp.mark.winfo_class() == "Canvas"
        assert len(sp.mark.find_all()) == 3          # two anvils, sample
        assert sp.face in splash.MARK_FACES
        assert sp.win.winfo_geometry().endswith(OFF)
    finally:
        sp.close()
        sp.close()                                   # twice is fine
    assert sp.closed
    assert set(str(w) for w in ROOT.winfo_children()) == before


@gui
def test_after_first_paint_on_a_withdrawn_root_just_runs():
    """The test root is withdrawn: nothing to paint, so fn runs on the
    first poll, never during the layout pass itself."""
    import time
    a = shared_app()
    assert ROOT.state() == "withdrawn"
    seen = []
    a._after_first_paint(lambda: seen.append(1), delay=0)
    ROOT.update_idletasks()             # the layout pass alone is not enough
    assert seen == []
    t_end = time.time() + 3.0
    while not seen and time.time() < t_end:
        ROOT.update()
        time.sleep(0.01)
    assert seen == [1]


# ------------------------------------------------------ handled failures ---
@gui
def test_log_fault_writes_first_occurrence_per_site(tmp_path, monkeypatch):
    a = shared_app()
    log = str(tmp_path / "errors.log")
    monkeypatch.setattr(a, "_error_log_path", log, raising=False)
    monkeypatch.setattr(a, "_fault_sites", set(), raising=False)
    a._log_fault("figure save: open file", OSError("no viewer"))
    a._log_fault("figure save: open file", OSError("again"))
    a._log_fault("notes save", ValueError("bad"))
    text = open(log, encoding="utf-8").read()
    assert text.count("figure save: open file") == 1
    assert "OSError: no viewer" in text and "again" not in text
    assert "handled at notes save: ValueError: bad" in text
    assert "Traceback" not in text


@gui
def test_log_fault_never_raises(monkeypatch):
    a = shared_app()
    monkeypatch.setattr(a, "_error_log_path",
                        os.path.join(HERE, "no", "such", "dir", "x.log"),
                        raising=False)
    monkeypatch.setattr(a, "_fault_sites", set(), raising=False)
    a._log_fault("settings save", OSError("x"))      # must not raise


@gui
def test_preset_load_logs_a_value_that_will_not_set(tmp_path, monkeypatch):
    a = shared_app()
    log = str(tmp_path / "errors.log")
    monkeypatch.setattr(a, "_error_log_path", log, raising=False)
    monkeypatch.setattr(a, "_fault_sites", set(), raising=False)

    class Bad(object):
        def get(self):
            return 0

        def set(self, v):
            raise ValueError("not a number: %r" % (v,))
    monkeypatch.setattr(a, "_preset_registry", lambda: {"zz_bad": Bad()})
    a._apply_preset_data({"zz_bad": "x"})
    assert "handled at preset load: zz_bad: ValueError" in open(
        log, encoding="utf-8").read()
