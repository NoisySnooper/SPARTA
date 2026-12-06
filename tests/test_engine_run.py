"""
End-to-end engine.run tests on synthetic CSVs (no real beamline data needed).

Locks the behavior of single-stitch (no .seq) files, 0 / assumed-0 GPa,
partial-channel loading with [B only] / [S+D] tags, and the mixed-branch
sort (same pressure with branch None and 'C' must not crash), plus the
audit regressions.  The provenance / sha1 schema is a frozen contract
and is asserted field by field.
"""
import numpy as np

import engine
import csv
import fringe_apply
import os
import pytest
from conftest import make_result
from helpers import _flat


def _spec(path, counts, n=11, wl0=400.0):
    """Write a 2-column wavelength,counts spectrum the reader accepts."""
    with open(str(path), "w", newline="") as f:
        for i in range(n):
            f.write("%.1f,%.1f\n" % (wl0 + i, counts))


def _run(tmp_path):
    out = tmp_path / "out"
    if not out.exists():
        out.mkdir()
    return engine.run(str(tmp_path), str(out), log=lambda s: None)


def test_full_group_single_stitch_and_a_junk_file(tmp_path):
    """A complete dark/background/sample trio with no .seq suffix gives one
    finite point, and an unparsable neighbour is skipped, not fatal."""
    # dark=100, background=1000, sample=600 -> A finite and positive
    _spec(tmp_path / "vis_D_oliv_0p1", 100.0)
    _spec(tmp_path / "vis_D_oliv_0p1_bg", 1000.0)
    _spec(tmp_path / "vis_D_oliv_0p1_s", 600.0)
    with open(str(tmp_path / "notes.txt"), "w") as f:
        f.write("just my notes, not a spectrum\n")
    results, skipped = _run(tmp_path)
    oliv = [r for r in results if r["sample"] == "oliv"]
    assert len(oliv) == 1
    assert np.isfinite(oliv[0]["absorbance"]).any()
    assert any("notes" in s["raw"] for s in skipped)


def test_partial_channels_are_raw_and_tagged(tmp_path):
    """Background-only, sample+dark, and a group with no pressure field:
    each loads, carries its tag, and has no absorbance."""
    _spec(tmp_path / "vis_D_glass_0_bg", 900.0)
    _spec(tmp_path / "vis_D_quartz_1p0_s", 600.0)
    _spec(tmp_path / "vis_D_quartz_1p0", 100.0)
    _spec(tmp_path / "vis_D_ice_bg", 800.0)          # no pressure -> 0 GPa
    results, skipped = _run(tmp_path)
    assert skipped == []              # a clean folder skips nothing
    by = {}
    for r in results:
        by.setdefault(r["sample"], []).append(r)

    assert len(by["glass"]) == 1
    assert "[B only]" in by["glass"][0]["label"]
    assert not np.isfinite(by["glass"][0]["absorbance"]).any()

    assert len(by["quartz"]) == 1
    assert "[S+D]" in by["quartz"][0]["label"]
    assert not np.isfinite(by["quartz"][0]["absorbance"]).any()

    assert len(by["ice"]) == 1 and by["ice"][0]["pressure_val"] == 0.0


def test_mixed_branch_does_not_crash(tmp_path):
    # same (dac, sample, pressure) with branch None and branch 'C':
    # the pre-fix code raised TypeError sorting None against 'C'.
    _spec(tmp_path / "vis_M_x_2p0", 100.0)      # dark, branch None
    _spec(tmp_path / "vis_M_x_2p0_C", 100.0)    # dark, branch C
    results, _skipped = _run(tmp_path)          # must not raise
    assert len([r for r in results if r["sample"] == "x"]) >= 2


def test_provenance_and_sha1(tmp_path):
    """file_sha1 is stable and write_provenance round-trips as JSON."""
    import hashlib
    import json
    f = tmp_path / "x.csv"
    f.write_text("Wavelength_nm,Absorbance\n400,0.1\n", encoding="utf-8")
    got = engine.file_sha1(str(f))
    want = hashlib.sha1(f.read_bytes()).hexdigest()
    assert got == want and len(got) == 40

    side = tmp_path / "x.csv.provenance.json"
    payload = {"tool": "t", "version": "v1.4.0-dev", "kind": "smoothed_csv",
               "params": {"n_csv": 1}, "files": [{"name": "x.csv", "sha1": got}]}
    engine.write_provenance(str(side), payload)
    back = json.loads(side.read_text(encoding="utf-8"))
    assert back == payload


# ---- audit regression tests -----------------------------------------------

def test_non_finite_pressure_rejected():
    """nan / inf pressure tokens must be skipped, not stored (they poison
    the pressure sort, labels, and settings JSON)."""
    for tok in ("inf", "nan", "infinity"):
        r = engine.parse_segment_filename("vis_d1_gh_%s_s.001" % tok)
        assert r.get("skip"), "%s should skip, got %r" % (tok, r)
    ok = engine.parse_segment_filename("vis_d1_gh_12p5_s.001")
    assert not ok.get("skip") and abs(ok["pressure_val"] - 12.5) < 1e-9


def test_read_spectrum_tolerates_bom_and_bad_bytes(tmp_path):
    """A UTF-8 BOM must not drop the first point, and an undefined byte
    must not raise (one odd file must not abort the whole run)."""
    p = tmp_path / "seg.001"
    p.write_bytes(b"\xef\xbb\xbf400.0,1000\n500.0,2000\n\x81junk\n600.0,3000\n")
    wl, cts = engine.read_spectrum(str(p))
    assert len(wl) == 3 and abs(wl[0] - 400.0) < 1e-9  # BOM row kept
    assert abs(cts[-1] - 3000.0) < 1e-9                # bad byte skipped


def test_guess_bare_integer_pressure_labels_correctly():
    """Integer-GPa naming (vis_<dac>_<sample>_<P>_<role>) must match; pressure must not steal the dac column."""
    names = ["vis_5_OlA_10_s.001", "vis_5_OlA_10_bg.001",
             "vis_5_OlA_20_s.001", "vis_5_OlA_20_bg.001"]
    prof, n = engine.guess_profile(names)
    assert n == len(names)
    assert prof["order"][:3] == ["dac", "sample", "pressure"]
    rec = engine.parse_with_profile("vis_5_OlA_10_s.001", prof)
    assert rec["dac"] == "5" and abs(rec["pressure_val"] - 10.0) < 1e-9


def test_channels_aligned_by_wavelength_not_index(tmp_path):
    """A short/truncated segment in ONE channel must not shift every
    downstream point of the absorbance (it did when channels were paired
    by array index)."""
    def seg(name, wls, cts):
        p = tmp_path / name
        p.write_text("".join("%f,%f\n" % (w, c) for w, c in zip(wls, cts)))
        return str(p)

    # 3 segments x 40 pts. Sample=Background=wavelength, Dark=0 -> A == 0.
    def grid(k):
        return np.arange(400 + k * 40, 400 + (k + 1) * 40, 1.0)

    meas = {"sample": {1: {}}, "background": {1: {}}, "dark": {1: {}}}
    for k in range(3):
        wl = grid(k)
        meas["sample"][1][k + 1] = seg("s_%d" % k, wl, wl)
        # background segment 1 (k==1) is one point short -> old code misaligned
        bwl = wl[:-1] if k == 1 else wl
        meas["background"][1][k + 1] = seg("b_%d" % k, bwl, bwl)
        meas["dark"][1][k + 1] = seg("d_%d" % k, wl, np.zeros_like(wl))

    res = engine.process_group(("Y1", "smp", "0", None),
                               {"meas": meas, "pressure_val": 0.0})
    assert len(res) == 1
    a = np.asarray(res[0]["absorbance"], float)
    fin = a[np.isfinite(a)]
    assert fin.size > 50
    assert np.nanmax(np.abs(fin)) < 1e-6, \
        "misaligned: max |A| = %g" % np.nanmax(np.abs(fin))


# The synthetic fringe of tests/test_defringe_pipeline.py, the fixture the
# pipeline tests are written against, so the numbers here mean the same thing.
NT_UM = 30.0


GATE = dict(halfwidth_um=3.0, nt_min_nm=8000.0, nt_max_nm=300000.0)


BASE = ["Wavelength_nm", "Wavenumber_cm-1", "Absorbance", "Dark",
        "Background", "Sample"]


NOTCH = ["Absorbance_notch", "Background_notch", "Sample_notch"]


def _fringed(nt_um=NT_UM, amp=0.06, n=1400, lo=500.0, hi=900.0):
    """Counts with ONE clean interference fringe of optical path n*t."""
    wl = np.linspace(lo, hi, n)
    base = 1000.0 * (1.0 + 0.30 * (wl - lo) / (hi - lo))
    return wl, base * (1.0 + amp * np.cos(4.0 * np.pi * nt_um * 1000.0 / wl))


def _rec(dac="X", sample="oliv", pstr="20p0", tag=None, nan=False):
    """A small engine-style record; `nan` puts holes in two columns."""
    r = make_result("20 GPa", 20.0, n=12, dac=dac, sample=sample, pstr=pstr,
                    tag=tag)
    if nan:
        r["absorbance"][3] = np.nan
        r["bg_c"][5] = np.nan
        r["wn"][0] = np.nan
    return r


def _golden(result, path):
    """The plain writer, by hand: six columns, blank cell for NaN."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(BASE)
        for row in zip(result["wl"], result["wn"], result["absorbance"],
                       result["dark_c"], result["bg_c"], result["samp_c"]):
            w.writerow(["" if (isinstance(v, float) and np.isnan(v)) else v
                        for v in row])
    return path


def _read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    return rows[0], rows[1:]


# ===========================================================================
# 1. the writer's frozen half
# ===========================================================================
def test_the_default_call_is_byte_identical_to_the_old_writer(tmp_path):
    """extra=None, branch=None: the same bytes, NaN holes included.

    Every reader of this tool's output -- the viewer, Matthew's scripts, the
    provenance sha -- was written against those bytes."""
    r = _rec(nan=True)
    new = engine.write_absorbance_csv(r, str(tmp_path))
    old = _golden(r, str(tmp_path / "golden.csv"))
    assert os.path.basename(new) == "X_oliv_20p0_absorbance.csv"
    with open(new, "rb") as fh:
        got = fh.read()
    with open(old, "rb") as fh:
        want = fh.read()
    assert got == want


def test_extras_are_appended_after_the_six_and_blanks_stay_blank(tmp_path):
    """Header order is base-then-extras, in the caller's order, and a NaN in
    an extra is a blank cell like everywhere else."""
    r = _rec()
    n = r["wl"].size
    smooth = np.linspace(0.0, 1.0, n)
    holes = np.full(n, np.nan)
    holes[2] = 4.5
    path = engine.write_absorbance_csv(
        r, str(tmp_path), extra=[("Absorbance_notch", smooth),
                                 ("Sample_notch", holes),
                                 ("Fe [wt%]", smooth * 2.0)])
    head, rows = _read(path)
    assert head == BASE + ["Absorbance_notch", "Sample_notch", "Fe [wt%]"]
    i_h = head.index("Sample_notch")
    assert [row[i_h] for row in rows] == ["", "", "4.5"] + [""] * (n - 3)
    got = np.array([float(row[head.index("Absorbance_notch")])
                    for row in rows])
    assert np.allclose(got, smooth)
    # A column that does not line up with the trace is a caller bug, not a
    # file with a short column in it.
    with pytest.raises(ValueError):
        engine.write_absorbance_csv(r, str(tmp_path),
                                    extra=[("Short", smooth[:-1])])


def test_branch_forces_the_letter_without_touching_the_record(tmp_path):
    """The tick puts _C (or _D) on every name; the record still reports what
    the raw file names said."""
    plain, marked = _rec(), _rec(tag="C")
    names = {}
    for key, rec, br in (("c", plain, "C"), ("d", plain, "D"),
                         ("raw", marked, None), ("flip", marked, "D")):
        names[key] = os.path.basename(
            engine.write_absorbance_csv(rec, str(tmp_path), branch=br))
    assert names["c"] == "X_oliv_20p0_C_absorbance.csv"
    assert names["d"] == "X_oliv_20p0_D_absorbance.csv"
    assert names["raw"] == "X_oliv_20p0_C_absorbance.csv"    # today's rule
    assert names["flip"] == "X_oliv_20p0_D_absorbance.csv"   # forced wins
    assert plain["branch_tag"] is None and marked["branch_tag"] == "C"
    # one letter, never two: the stem is dac/sample/pressure plus at most one
    assert names["flip"].count("_D") == 1


# ===========================================================================
# 2. the reader
# ===========================================================================
def test_the_loader_ignores_the_extras_and_reads_a_forced_letter(tmp_path):
    """Columns are found by name, so a merged file loads as its base six."""
    r = _rec()
    n = r["wl"].size
    decoy = r["absorbance"] + 5.0        # if a lookup slipped, this shows
    engine.write_absorbance_csv(
        r, str(tmp_path), extra=[("Absorbance_notch", decoy),
                                 ("Background_notch", np.full(n, np.nan)),
                                 ("Sample_notch", decoy)])
    engine.write_absorbance_csv(_rec(pstr="30p0"), str(tmp_path), branch="D",
                                extra=[("Absorbance_notch", decoy)])
    # a legacy standalone notch file beside it
    _golden(r, str(tmp_path / "X_oliv_20p0_absorbance_notch.csv"))

    got = engine.load_processed_folder(str(tmp_path))
    assert len(got) == 2
    by_p = {g["pressure_str"]: g for g in got}
    assert set(by_p) == {"20p0", "30p0"}
    assert by_p["20p0"]["branch_tag"] is None
    assert by_p["30p0"]["branch_tag"] == "D"
    assert by_p["30p0"]["sample"] == "oliv" and by_p["30p0"]["dac"] == "X"
    assert np.allclose(by_p["20p0"]["absorbance"], r["absorbance"])
    assert np.allclose(by_p["20p0"]["bg_c"], r["bg_c"])


# ===========================================================================
# 3. the notch columns
# ===========================================================================
def test_one_clean_channel_still_fills_the_absorbance_column():
    """Background flat, Sample fringed: one channel cleans, and the merged
    Absorbance_notch is a complete trace all the same."""
    wl, samp = _fringed()
    _wl, bg = _flat()
    r = make_result("20 GPa", 20.0, wl=wl, samp=samp, bg=bg,
                    dark=np.ones(wl.size))
    cols = fringe_apply.notch_columns(r, **GATE)

    assert set(cols) == set(NOTCH) | {"applied_bg", "applied_s", "nt_bg_um",
                                      "nt_s_um", "p_bg", "p_s"}
    assert cols["applied_bg"] is False and cols["applied_s"] is True
    assert cols["nt_bg_um"] is None
    assert cols["nt_s_um"] == pytest.approx(NT_UM, rel=0.05)
    assert cols["p_s"] < 1e-4                       # the fringe is confident
    assert cols["p_s"] < cols["p_bg"] <= 1.0        # the flat channel is not

    assert np.isnan(cols["Background_notch"]).all()          # blank column
    assert np.isfinite(cols["Sample_notch"]).all()
    straight = np.log10((bg - 1.0) / (samp - 1.0))
    assert np.isfinite(straight).all()
    assert np.isfinite(cols["Absorbance_notch"]).all()       # always filled
    assert not np.allclose(cols["Absorbance_notch"], straight)
