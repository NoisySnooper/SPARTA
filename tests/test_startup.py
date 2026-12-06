"""Start-up: the splash card, the welcome card after the first
paint, the handled-failure log line, and the program's name in its text.

The card is built on the shared, withdrawn test root and parked off screen
(splash.PLACE); it is never revealed here.
"""
import ast
import io
import os
import tokenize

import pytest

import app
import splash


HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------- splash ---
def test_splash_imports_only_tkinter():
    tree = ast.parse(_src("splash.py"))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            mods.add((node.module or "").split(".")[0])
    assert mods == {"tkinter"}


def test_no_splash_on_import_or_from_cli():
    assert app._SPLASH is None                 # `import app` shows nothing
    assert "splash" not in _src("cli.py")
    src = _src("app.py")
    # shown BEFORE the heavy imports
    assert src.index("_SPLASH = _splash_start()") < src.index(
        "import matplotlib\n")
    assert "main(_SPLASH)" in src


EXE = r"C:\SPARTA\SPARTA.exe"
PY = r"C:\Python38\python.exe"


@pytest.mark.parametrize("name,argv,mods,exe,env,want", [
    # python app.py
    ("__main__", ["app.py"], {}, PY, {}, True),
    ("__main__", ["app.py", "--selftest"], {}, PY, {}, False),
    ("__main__", None, {}, PY, {}, True),
    # the packaged launcher: SPARTA.exe -> launch.py -> import app
    ("app", None, {"launch": 1}, EXE, {}, True),
    ("app", None, {"launch": 1}, r"D:\x\sparta.EXE", {}, True),
    ("app", None, {"launch": 1}, EXE, {"DACQL_SELFTEST": "1"}, False),
    ("app", None, {"launch": 1}, EXE, {"DACQL_SELFTEST": "0"}, True),
    # a launcher module, but not the packaged interpreter
    ("app", ["x"], {"launch": 1}, PY, {}, False),
    # the packaged interpreter without the launcher
    ("app", None, {}, EXE, {}, False),
    # plain import, tests (pytest), cli.py
    ("app", ["pytest"], {"pytest": 1}, PY, {}, False),
    ("app", ["cli.py", "export"], {"cli": 1}, PY, {}, False),
    ("app", None, {}, None, None, False),
])
def test_splash_wanted(name, argv, mods, exe, env, want):
    assert app._splash_wanted(name, argv, mods, exe, env) is want


def test_main_without_argument_takes_the_module_card(monkeypatch):
    """launch.py calls app.main() with no argument: the card made at
    import must be the one revealed and closed after the first paint."""
    log = []

    class Root(object):
        def mainloop(self):
            log.append("mainloop")

    class Card(object):
        root = Root()

        def reveal(self):
            log.append("reveal")

        def close(self):
            log.append("close")

    class StubApp(object):
        def __init__(self, root):
            log.append(("App", root is Card.root))

        def _after_first_paint(self, fn, delay=100):
            log.append(("after_first_paint", delay))
            fn()

    monkeypatch.setattr(app, "_SPLASH", Card())
    monkeypatch.setattr(app, "App", StubApp)
    monkeypatch.setattr(app, "_enable_dpi_awareness", lambda: None)
    app.main()
    assert log == [("App", True), "reveal", ("after_first_paint", 0),
                   "close", "mainloop"]
    assert app._SPLASH is None                 # taken, not reused


def test_palette_for_themes():
    assert splash.palette_for("light") is splash.PALETTES["light"]
    assert splash.palette_for("rose") is splash.PALETTES["light"]
    assert splash.palette_for("black") is splash.PALETTES["black"]
    assert splash.palette_for("dark") is splash.PALETTES["dark"]
    assert splash.palette_for("synthwave") is splash.PALETTES["dark"]
    assert splash.palette_for(None) is splash.PALETTES["dark"]


def test_pick_face_falls_back():
    assert splash.pick_face(splash.MARK_FACES,
                            ["Arial", "jost semibold"]) == "Jost SemiBold"
    assert splash.pick_face(splash.MARK_FACES, ["Jost"]) == "Jost"
    assert splash.pick_face(splash.MARK_FACES, []) == "Segoe UI"


def test_show_returns_none_when_tk_fails(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no display")
    monkeypatch.setattr(splash.tk, "Tk", boom)
    assert splash.show("SPARTA", "v0", "light") is None


# -------------------------------------------------- welcome after paint ---
def test_welcome_is_booked_after_first_paint():
    src = _src("app.py")
    assert "root.after(400, lambda: guide_tour.maybe_show_welcome" not in src
    assert ("self._after_first_paint(lambda: "
            "guide_tour.maybe_show_welcome(self))") in src


class _FakeRoot(object):
    """A shown (not withdrawn) root that is not mapped yet."""

    def __init__(self):
        self.mapped = False
        self.jobs = []
        self.binds = []
        self.flushed = 0

    def state(self):
        return "normal"

    def winfo_ismapped(self):
        return self.mapped

    def winfo_width(self):
        return 1400 if self.mapped else 1

    def update_idletasks(self):
        self.flushed += 1

    def bind(self, seq, fn, add=None):
        self.binds.append((seq, fn))

    def after(self, ms, fn):
        self.jobs.append((ms, fn))

    def run(self, ms):
        for j in list(self.jobs):
            if j[0] == ms:
                self.jobs.remove(j)
                j[1]()
                return True
        return False


def test_after_first_paint_waits_for_the_map_and_never_forces_layout():
    class Host(object):
        canvas = None                   # no canvas: the root stands in
    h = Host()
    r = h.root = _FakeRoot()
    seen = []
    app.App._after_first_paint(h, lambda: seen.append(1), delay=100)
    assert [s for s, _ in r.binds] == ["<Map>"]
    assert sorted(ms for ms, _ in r.jobs) == [30, 10000]
    r.run(30)                           # one check: not mapped, not withdrawn
    assert seen == [] and not any(ms == 100 for ms, _ in r.jobs)
    r.mapped = True
    r.binds[0][1](None)                 # the <Map> event
    assert r.run(100) and seen == [1]   # fn runs `delay` later
    r.run(10000)                        # the give-up timer is a no-op
    assert seen == [1] and not r.jobs
    assert r.flushed == 0               # the layout was never forced


# ---------------------------------------------------------------- wording ---
def test_no_the_tool_in_user_text():
    """Strings the user reads say SPARTA or the program, not 'the tool'.
    Docstrings and comments are not user text."""
    src = _src("app.py")
    bad = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type != tokenize.STRING:
            continue
        s = tok.string
        if s.lstrip("rbuRBU").startswith(('"""', "'''")):
            continue
        if "the tool " in s or "The tool " in s:
            bad.append((tok.start[0], s[:60]))
    assert not bad, bad
