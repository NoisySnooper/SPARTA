"""cli.py: reduce, export and figure, each run in a subprocess.

The subprocesses inherit this process's environment (the hide shim
included), except the one import check for ``reduce``, which drops the
shim because the shim itself imports tkinter. Importing tkinter never maps
a window, and ``reduce`` builds none.
"""
import json
import os
import subprocess
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import conftest                                          # noqa: E402
import engine                                            # noqa: E402

USES_APP = True                 # the byte-identity check uses the shared App

CLI = os.path.join(HERE, "cli.py")
DEMO = os.path.join(HERE, "demo_data")
# both live settings names: v1.5.1 and later, and the pre-1.5.1 file
LIVE_SETTINGS = (os.path.join(HERE, ".sparta_settings.json"),
                 os.path.join(HERE, ".quicklook_settings.json"))
TIMEOUT = 300


def _env(tmp, keep_shim=True):
    env = dict(os.environ)
    env["MPLBACKEND"] = "Agg"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TMP"] = env["TEMP"] = env["TMPDIR"] = str(tmp)
    if not keep_shim:
        env.pop("PYTHONPATH", None)
    return env


def run_cli(args, tmp, keep_shim=True):
    tmp.mkdir(parents=True, exist_ok=True)
    return subprocess.run([sys.executable, "-B", CLI] + list(args),
                          cwd=HERE, env=_env(tmp, keep_shim),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, encoding="utf-8",
                          timeout=TIMEOUT)


def _stat(path):
    try:
        st = os.stat(path)
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def _leftover_temp(tmp):
    return [n for n in os.listdir(str(tmp)) if n.startswith("sparta_cli_")]


@pytest.fixture(scope="module")
def live_before():
    before = [_stat(p) for p in LIVE_SETTINGS]
    yield before
    assert [_stat(p) for p in LIVE_SETTINGS] == before, \
        "a live settings file changed"


# --------------------------------------------------------------- usage ---
def test_help_mentions_desktop_session(tmp_path, live_before):
    p = run_cli(["--help"], tmp_path)
    assert p.returncode == 0
    flat = " ".join(p.stdout.split())
    assert "desktop session" in flat and "reduce" in flat
    for cmd in ("export", "figure"):
        p = run_cli([cmd, "--help"], tmp_path)
        assert p.returncode == 0
        assert "desktop session" in " ".join(p.stdout.split())
    p = run_cli(["reduce", "--help"], tmp_path)
    assert p.returncode == 0
    assert "no display" in " ".join(p.stdout.split()).lower()


@pytest.mark.parametrize("args", [
    [],
    ["bogus"],
    ["reduce"],
    ["export", DEMO],
    ["export", DEMO, "--out", "x", "--crop", "5"],
    ["export", DEMO, "--out", "x", "--columns", "nope"],
    ["figure", DEMO, "--out", "x.jpg"],
    ["figure", DEMO, "--out", "x.png", "--size", "7by5"],
    ["figure", DEMO, "--out", "x.png", "--dpi", "0"],
])
def test_usage_errors_exit_2(tmp_path, args):
    p = run_cli(args, tmp_path)
    assert p.returncode == 2, (p.stdout, p.stderr)
    assert "error" in p.stderr


@pytest.mark.parametrize("cmd", [
    ["reduce"], ["export", "--out", "o"], ["figure", "--out", "o.png"]])
def test_missing_folder_exit_1_one_line(tmp_path, cmd):
    missing = str(tmp_path / "no_such_folder")
    p = run_cli([cmd[0], missing] + cmd[1:], tmp_path)
    assert p.returncode == 1
    lines = [ln for ln in p.stderr.splitlines() if ln.strip()
             and not ln.startswith("[hide]")]
    assert len(lines) == 1 and "not a folder" in lines[0]


# -------------------------------------------------------------- reduce ---
def test_reduce_writes_csvs_and_summary(tmp_path, live_before):
    out = tmp_path / "red"
    p = run_cli(["reduce", DEMO, "--out", str(out)], tmp_path)
    assert p.returncode == 0, p.stderr
    lines = p.stdout.splitlines()
    assert lines[0].startswith("Reduced 5 traces from ")
    assert "1 file skipped" in lines[0]
    assert any("README.txt" in ln for ln in lines[1:])
    got = sorted(n for n in os.listdir(str(out))
                 if n.endswith("_absorbance.csv"))
    assert len(got) == 5
    # same bytes as engine.run itself
    ref = tmp_path / "ref"
    engine.run(DEMO, str(ref), log=lambda m: None)
    for n in got:
        assert (out / n).read_bytes() == (ref / n).read_bytes()


def test_reduce_imports_no_tkinter_or_matplotlib(tmp_path):
    out = tmp_path / "red2"
    code = ("import sys; sys.path.insert(0, %r); import cli; "
            "rc = cli.main(['reduce', %r, '--out', %r]); "
            "bad = sorted(m for m in sys.modules if m.split('.')[0] in "
            "('tkinter', '_tkinter', 'matplotlib')); "
            "print('BAD=' + ','.join(bad)); sys.exit(rc)"
            % (HERE, DEMO, str(out)))
    p = subprocess.run([sys.executable, "-B", "-c", code], cwd=HERE,
                       env=_env(tmp_path, keep_shim=False),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, timeout=TIMEOUT)
    assert p.returncode == 0, p.stderr
    bad = [ln for ln in p.stdout.splitlines() if ln.startswith("BAD=")][0]
    assert bad == "BAD=", bad


def test_reduce_empty_folder_fails(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    p = run_cli(["reduce", str(empty), "--out", str(tmp_path / "o")],
                tmp_path)
    assert p.returncode == 1
    assert "no spectra" in p.stderr


# -------------------------------------------------------------- export ---
def test_export_matches_program_writer(tmp_path, live_before):
    out = tmp_path / "exp"
    p = run_cli(["export", DEMO, "--out", str(out),
                 "--columns", "defringed,smoothed", "--crop", "900,500"],
                tmp_path)
    assert p.returncode == 0, p.stderr
    assert p.stdout.startswith("Exported 5 CSV(s) from 5 trace(s) with ")
    assert _leftover_temp(tmp_path) == []
    assert (out / "_export.provenance.json").is_file()
    got = sorted(n for n in os.listdir(str(out)) if n.endswith(".csv"))
    assert len(got) == 5

    # the program's own writer, same records, same options
    a = conftest.shared_app()
    results, _sk = engine.run(DEMO, str(tmp_path / "red"),
                              log=lambda m: None)
    results.sort(key=lambda r: r["pressure_val"])
    ref = tmp_path / "ref"
    res = a._write_final_csvs(results, str(ref),
                              columns=["defringed", "smoothed"],
                              crop_nm=(900.0, 500.0), cd_names=False)
    want = sorted(os.path.basename(x) for x in res["paths"])
    assert got == want
    for n in got:
        assert (out / n).read_bytes() == (ref / n).read_bytes(), n
    hdr = (out / got[0]).read_text(encoding="utf-8").splitlines()[0]
    assert "Absorbance_notch" in hdr and "Absorbance_smoothed" in hdr
    wl = np.loadtxt(str(out / got[0]), delimiter=",", skiprows=1,
                    usecols=0)
    assert wl.min() >= 500.0 and wl.max() <= 900.0


def test_export_processed_folder_base_columns(tmp_path):
    red = tmp_path / "red"
    engine.run(DEMO, str(red), log=lambda m: None)
    out = tmp_path / "exp"
    p = run_cli(["export", str(red), "--out", str(out),
                 "--columns", "absorbance"], tmp_path)
    assert p.returncode == 0, p.stderr
    for n in os.listdir(str(red)):
        if n.endswith("_absorbance.csv"):
            hdr = (out / n).read_text(encoding="utf-8").splitlines()[0]
            assert hdr.split(",") == list(engine.ABSORBANCE_BASE_COLUMNS)


# -------------------------------------------------------------- figure ---
@pytest.mark.parametrize("ext,magic,minsize", [
    ("png", b"\x89PNG", 10000),
    ("pdf", b"%PDF", 5000),
    ("svg", b"<?xml", 20000),
])
def test_figure_formats(tmp_path, live_before, ext, magic, minsize):
    out = tmp_path / ("fig." + ext)
    p = run_cli(["figure", DEMO, "--out", str(out), "--size", "6x4",
                 "--dpi", "100"], tmp_path)
    assert p.returncode == 0, p.stderr
    data = out.read_bytes()
    assert data.startswith(magic)
    assert len(data) > minsize
    if ext == "svg":
        assert b"<path" in data
    if ext == "png":
        w = int.from_bytes(data[16:20], "big")
        h = int.from_bytes(data[20:24], "big")
        # 6x4 in at 100 dpi, trimmed by the tight bounding box
        assert 450 <= w <= 620 and 300 <= h <= 420, (w, h)
    assert _leftover_temp(tmp_path) == []


def test_figure_with_preset(tmp_path):
    preset = tmp_path / "p.json"
    preset.write_text(json.dumps({"wf_mode": "2D stacked",
                                  "grid_on": True}), encoding="utf-8")
    plain = tmp_path / "plain.png"
    styled = tmp_path / "styled.png"
    p1 = run_cli(["figure", DEMO, "--out", str(plain), "--dpi", "60"],
                 tmp_path)
    p2 = run_cli(["figure", DEMO, "--out", str(styled), "--dpi", "60",
                  "--preset", str(preset)], tmp_path)
    assert p1.returncode == 0 and p2.returncode == 0, p2.stderr
    assert plain.read_bytes() != styled.read_bytes()


def test_figure_bad_preset_fails(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    p = run_cli(["figure", DEMO, "--out", str(tmp_path / "f.png"),
                 "--preset", str(bad)], tmp_path)
    assert p.returncode == 1
    errs = [ln for ln in p.stderr.splitlines()
            if ln.startswith("cli.py: error:")]
    assert len(errs) == 1 and "preset" in errs[0]
    assert not (tmp_path / "f.png").exists()
    assert _leftover_temp(tmp_path) == []
