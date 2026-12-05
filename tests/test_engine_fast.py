"""v1.5.1 engine: the fast CSV writer, retake records, and the tolerant loader.

1. ``write_absorbance_csv`` builds the cell strings column-wise and joins
   them instead of type-checking every cell.  The file format is frozen
   (``load_processed_folder`` and older versions of the program read it), so
   the proof is byte parity against ``_reference_writer`` below: a private
   copy of the pre-1.5.1 writer, kept here on purpose so the comparison
   never depends on the code under test.
2. ``process_group`` still returns the latest retake as the record and now
   also attaches every retake (``rep_abs``, ``rep_ids``).
3. ``load_processed_folder`` reads files with columns it does not know.

Pure module: no App, no Tk.
"""
import csv
import os
import shutil

import numpy as np
import pytest

import engine

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(os.path.dirname(HERE), "demo_data")
BASE = list(engine.ABSORBANCE_BASE_COLUMNS)


# ---------------------------------------------------------------------------
# The pre-1.5.1 writer, verbatim in behavior. Do not "improve" this copy.
# ---------------------------------------------------------------------------
def _reference_writer(result, out_dir, extra=None, branch=None):
    dac, sample, pstr = result["dac"], result["sample"], result["pressure_str"]
    stem = "%s_%s_%s" % (dac, sample, pstr)
    tag = branch or result.get("branch_tag")
    if tag:
        stem += "_" + str(tag)
    path = os.path.join(out_dir, stem + "_absorbance.csv")
    header = list(BASE)
    cols = [result["wl"], result["wn"], result["absorbance"],
            result["dark_c"], result["bg_c"], result["samp_c"]]
    n = len(result["wl"])
    for name, arr in (extra or ()):
        arr = np.asarray(arr, float)
        if arr.shape != (n,):
            raise ValueError("extra column %r has %s values, the trace has %d"
                             % (name, "x".join(str(d) for d in arr.shape), n))
        header.append(name)
        cols.append(arr)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        for row in zip(*cols):
            w.writerow(["" if (isinstance(v, (float, np.floating))
                               and np.isnan(v)) else v
                        for v in row])
    return path


def _both(rec, tmp_path, **kw):
    """Write rec with the new and the reference writer; return both bytes
    and the two file names."""
    a, b = tmp_path / "new", tmp_path / "ref"
    a.mkdir(exist_ok=True)
    b.mkdir(exist_ok=True)
    pa = engine.write_absorbance_csv(rec, str(a), **kw)
    pb = _reference_writer(rec, str(b), **kw)
    with open(pa, "rb") as fa, open(pb, "rb") as fb:
        return fa.read(), fb.read(), os.path.basename(pa), os.path.basename(pb)


def _rec(n=9, **over):
    wl = np.linspace(400.0, 800.0, n)
    r = {"label": "X s 1.00 GPa", "dac": "X", "sample": "s",
         "pressure_str": "1p0", "pressure_val": 1.0, "rep": 1,
         "branch_tag": None, "wl": wl,
         "wn": np.where(wl > 0, 1.0e7 / wl, np.nan),
         "absorbance": np.sin(wl / 37.0), "dark_c": np.full(n, 100.0),
         "bg_c": wl * 3.0, "samp_c": wl * 2.0 + 0.1}
    r.update(over)
    return r


# ---------------------------------------------------------------------------
# 1. byte parity
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def demo_records(tmp_path_factory):
    assert os.path.isdir(DEMO), "bundled demo_data is missing"
    out = tmp_path_factory.mktemp("demo_out")
    res, _sk = engine.run(DEMO, str(out), log=lambda s: None)
    assert res, "demo_data produced no records"
    return res


def test_demo_records_byte_identical(demo_records, tmp_path):
    """Every real record from the bundled demo run, plain, with a forced
    branch letter and with extras: same name, same bytes."""
    for i, r in enumerate(demo_records):
        n = len(r["wl"])
        holes = np.where(np.arange(n) % 7 == 0, np.nan, r["absorbance"])
        for j, kw in enumerate((
                {}, {"branch": "C"}, {"branch": "D"},
                {"extra": [("Absorbance_notch", r["absorbance"] * 0.5),
                           ("Sample_notch", holes),
                           ("Fe [wt%]", np.arange(n))]})):
            d = tmp_path / ("r%d_%d" % (i, j))
            d.mkdir()
            got, want, na, nb = _both(r, d, **kw)
            assert na == nb
            assert got == want, "bytes differ for %s %r" % (r["label"], kw)


def test_run_output_matches_reference_writer(demo_records, tmp_path):
    """engine.run's own files equal the reference writer's for the same
    records (the path the app and older versions read)."""
    out = tmp_path / "run"
    ref = tmp_path / "ref"
    ref.mkdir()
    res, _sk = engine.run(DEMO, str(out), log=lambda s: None)
    for r in res:
        p = _reference_writer(r, str(ref))
        with open(p, "rb") as fh:
            want = fh.read()
        with open(str(out / os.path.basename(p)), "rb") as fh:
            assert fh.read() == want


EDGE = np.array([np.nan, np.inf, -np.inf, -0.0, 0.0, 1e-300, 1e300,
                 5e-324, 1.7976931348623157e308, 1e16, 123456789012345.0,
                 0.1, -2.5, 3.0, 1.0 / 3.0, 400.123456789012])


@pytest.mark.parametrize("tag,branch", [(None, None), ("C", None),
                                        ("D", None), (None, "C"),
                                        ("C", "D")])
def test_edge_values_byte_identical(tmp_path, tag, branch):
    """NaN is a blank cell; inf, -0.0, subnormals, huge values and exact
    integers print as the csv module printed them."""
    n = EDGE.size
    rec = _rec(n=n, absorbance=EDGE.copy(), dark_c=EDGE[::-1].copy(),
               bg_c=np.full(n, np.nan), branch_tag=tag)
    rec["wn"] = EDGE.copy()
    ints = np.arange(n, dtype=np.int64) - 3
    extra = [("ints", ints), ("edge", EDGE), ("blank", np.full(n, np.nan)),
             ("big, quoted \"name\"", EDGE * -1.0)]
    for kw in ({"branch": branch}, {"branch": branch, "extra": extra}):
        got, want, na, nb = _both(rec, tmp_path, **kw)
        assert na == nb and got == want


def test_other_column_types_byte_identical(tmp_path):
    """Base columns that are not float64 arrays (int arrays, float32,
    Python lists with None-free values) still match the old bytes."""
    n = 6
    cases = [
        {"dark_c": np.arange(n, dtype=np.int64)},
        {"dark_c": np.arange(n, dtype=np.int32)},
        {"bg_c": np.linspace(1, 2, n).astype(np.float32)},
        {"samp_c": [1.5, float("nan"), 3, 4.25, float("inf"), -0.0]},
        {"absorbance": np.array([0.1, np.nan, 2, 3, 4, 5], dtype=object)},
    ]
    for i, over in enumerate(cases):
        d = tmp_path / ("c%d" % i)
        d.mkdir()
        got, want, _a, _b = _both(_rec(n=n, **over), d)
        assert got == want, over


def test_short_base_column_and_empty_trace(tmp_path):
    """zip() stopped at the shortest base column; so does the new writer.
    A zero-point trace writes just the header."""
    r = _rec(n=8)
    r["samp_c"] = r["samp_c"][:5]
    got, want, _a, _b = _both(r, tmp_path)
    assert got == want
    e = tmp_path / "empty"
    e.mkdir()
    z = _rec(n=0)
    got, want, _a, _b = _both(z, e)
    assert got == want and got.count(b"\r\n") == 1


def test_extra_length_mismatch_still_raises(tmp_path):
    r = _rec(n=5)
    with pytest.raises(ValueError):
        engine.write_absorbance_csv(r, str(tmp_path),
                                    extra=[("Short", np.zeros(4))])


# ---------------------------------------------------------------------------
# 2. retakes
# ---------------------------------------------------------------------------
def _spec(path, wl, counts):
    with open(str(path), "w", newline="") as f:
        for w, c in zip(wl, counts):
            f.write("%r,%r\n" % (float(w), float(c)))


def _retake_folder(tmp_path, n_reps, short_rep=None):
    """dark 100, background 1000, sample rep k = 1000 - 100*k (so each
    retake has a distinct absorbance). One shared dark and background."""
    wl = np.arange(400.0, 420.0, 1.0)
    _spec(tmp_path / "vis_D_ol_1p0", wl, np.full(wl.size, 100.0))
    _spec(tmp_path / "vis_D_ol_1p0_bg", wl, np.full(wl.size, 1000.0))
    for k in range(1, n_reps + 1):
        name = "vis_D_ol_1p0_s" + ("" if k == 1 else "_%d" % k)
        w = wl
        if k == short_rep:
            w = np.arange(400.5, 415.5, 1.0)   # offset, shorter grid
        _spec(tmp_path / name, w, np.full(w.size, 1000.0 - 100.0 * k))
    return wl


def _expected_a(k):
    return -np.log10((1000.0 - 100.0 * k - 100.0) / 900.0)


def test_retakes_attached_and_latest_record_unchanged(tmp_path):
    wl = _retake_folder(tmp_path, 3)
    out = tmp_path / "out"
    res, _sk = engine.run(str(tmp_path), str(out), log=lambda s: None)
    assert len(res) == 1
    r = res[0]
    # existing keys: same values, same order, latest retake as before
    assert list(r)[:13] == ["label", "dac", "sample", "pressure_str",
                            "pressure_val", "rep", "branch_tag", "wl", "wn",
                            "absorbance", "dark_c", "bg_c", "samp_c"]
    assert list(r)[13:] == ["rep_abs", "rep_ids"]
    assert r["rep"] == 3 and "[latest retake r3]" in r["label"]
    assert np.allclose(r["absorbance"], _expected_a(3))
    assert np.array_equal(r["wl"], wl)
    # retakes
    assert r["rep_ids"] == [1, 2, 3]
    assert all(type(i) is int for i in r["rep_ids"])
    ra = r["rep_abs"]
    assert ra.shape == (3, wl.size) and ra.dtype == np.float64
    for row, k in zip(ra, (1, 2, 3)):
        assert np.allclose(row, _expected_a(k))
    assert np.array_equal(ra[-1], r["absorbance"])
    # the CSV is still the six base columns
    files = os.listdir(str(out))
    assert files == ["D_ol_1p0_absorbance.csv"]
    with open(str(out / files[0]), newline="", encoding="utf-8") as fh:
        assert next(csv.reader(fh)) == BASE


def test_single_take_has_one_row(tmp_path):
    _retake_folder(tmp_path, 1)
    res, _sk = engine.run(str(tmp_path), str(tmp_path / "o"),
                          log=lambda s: None)
    r = res[0]
    assert r["rep_ids"] == [1] and r["rep_abs"].shape == (1, r["wl"].size)
    assert np.array_equal(r["rep_abs"][0], r["absorbance"])


def test_many_retakes_are_float32(tmp_path):
    _retake_folder(tmp_path, 6)
    res, _sk = engine.run(str(tmp_path), str(tmp_path / "o"),
                          log=lambda s: None)
    r = res[0]
    assert r["rep_ids"] == [1, 2, 3, 4, 5, 6]
    assert r["rep_abs"].dtype == np.float32 and r["rep_abs"].shape[0] == 6
    assert r["absorbance"].dtype == np.float64        # record unchanged
    assert np.allclose(r["rep_abs"][-1], r["absorbance"], rtol=1e-6)


def test_retake_on_another_grid_is_resampled(tmp_path):
    wl = _retake_folder(tmp_path, 3, short_rep=2)
    res, _sk = engine.run(str(tmp_path), str(tmp_path / "o"),
                          log=lambda s: None)
    r = res[0]
    row = r["rep_abs"][1]
    assert row.shape == wl.shape
    inside = (wl >= 400.5) & (wl <= 414.5)
    assert np.isnan(row[~inside]).all()
    # the dark/background pairing for rep 2 sits on the main grid, the
    # sample on the offset one: resampled values are finite inside
    assert np.isfinite(row[inside]).any()


def test_partial_group_gets_nan_rows(tmp_path):
    wl = np.arange(400.0, 410.0, 1.0)
    _spec(tmp_path / "vis_D_g_0_bg", wl, np.full(wl.size, 900.0))
    _spec(tmp_path / "vis_D_g_0_bg_2", wl, np.full(wl.size, 800.0))
    res, _sk = engine.run(str(tmp_path), str(tmp_path / "o"),
                          log=lambda s: None)
    r = res[0]
    assert r["rep_ids"] == [1, 2] and r["rep_abs"].shape == (2, wl.size)
    assert np.isnan(r["rep_abs"]).all()


def test_retakes_do_not_add_log_lines(tmp_path):
    """Only the latest retake logs, as before."""
    _retake_folder(tmp_path, 3)
    lines = []
    engine.run(str(tmp_path), str(tmp_path / "o"), log=lines.append)
    assert sum(1 for s in lines if s.lstrip().startswith("OK")) == 1
    assert not any("rep1" in s or "rep2" in s for s in lines)


# ---------------------------------------------------------------------------
# 3. the loader
# ---------------------------------------------------------------------------
F1_COLS = ["Absorbance_mean", "Absorbance_sd", "N_repeats", "Valid",
           "Absorbance_minus_ref", "Absorbance_over_ref"]


def test_loader_ignores_v151_and_unknown_columns(tmp_path):
    r = _rec(n=7)
    n = 7
    decoy = r["absorbance"] + 9.0
    extra = [(c, decoy) for c in F1_COLS] + [("Mystery Ł col", decoy)]
    engine.write_absorbance_csv(r, str(tmp_path), extra=extra)
    # a text column the program never wrote, and a column before the base
    p = tmp_path / "X_s_2p0_absorbance.csv"
    with open(str(p), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Note"] + BASE + ["Valid"])
        for i in range(n):
            w.writerow(["hello, world", r["wl"][i], r["wn"][i],
                        r["absorbance"][i], 1, 2, 3, "True"])
    got = {g["pressure_str"]: g for g in engine.load_processed_folder(
        str(tmp_path))}
    assert set(got) == {"1p0", "2p0"}
    for g in got.values():
        assert np.allclose(g["wl"], r["wl"])
        assert np.allclose(g["absorbance"], r["absorbance"])
    assert np.allclose(got["1p0"]["bg_c"], r["bg_c"])
    assert np.allclose(got["2p0"]["samp_c"], 3.0)


def test_loader_reads_bom_and_old_six_column_files(tmp_path):
    r = _rec(n=5)
    p = _reference_writer(r, str(tmp_path))
    with open(p, "rb") as fh:
        body = fh.read()
    bom = tmp_path / "X_s_3p0_absorbance.csv"
    bom.write_bytes(b"\xef\xbb\xbf" + body)
    got = {g["pressure_str"]: g for g in engine.load_processed_folder(
        str(tmp_path))}
    assert set(got) == {"1p0", "3p0"}
    for g in got.values():
        assert np.allclose(g["absorbance"], r["absorbance"])
        assert "rep_abs" not in g                  # loader schema unchanged


def test_writer_loader_round_trip_on_demo(demo_records, tmp_path):
    for r in demo_records:
        engine.write_absorbance_csv(
            r, str(tmp_path),
            extra=[(c, r["absorbance"]) for c in F1_COLS])
    back = engine.load_processed_folder(str(tmp_path))
    assert len(back) == len(demo_records)
    by = {(b["pressure_str"], b["branch_tag"]): b for b in back}
    for r in demo_records:
        b = by[(r["pressure_str"], r["branch_tag"])]
        assert np.array_equal(b["wl"], r["wl"])
        assert np.array_equal(np.isnan(b["absorbance"]),
                              np.isnan(r["absorbance"]))
        ok = np.isfinite(r["absorbance"])
        assert np.array_equal(b["absorbance"][ok], r["absorbance"][ok])


def test_int_columns_are_whole_numbers(tmp_path):
    """int_columns names extras written as 1, 0, 3 instead of 1.0, 0.0,
    3.0; every other column keeps its bytes."""
    r = _rec(n=6)
    flag = np.array([1, 0, 1, 1, 0, 1], dtype=float)
    cnt = np.array([3, 3, 2, 3, 0, 3])
    mean = r["absorbance"] + 0.5
    extra = [("Absorbance_mean", mean), ("N_repeats", cnt),
             ("Valid [x]", flag)]
    p = engine.write_absorbance_csv(r, str(tmp_path), extra=extra,
                                    int_columns=["N_repeats", "Valid [x]"])
    with open(p, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    assert rows[0][-3:] == ["Absorbance_mean", "N_repeats", "Valid [x]"]
    assert [x[-2] for x in rows[1:]] == ["3", "3", "2", "3", "0", "3"]
    assert [x[-1] for x in rows[1:]] == ["1", "0", "1", "1", "0", "1"]
    # the rest is exactly what the writer gives without int_columns
    ref = tmp_path / "ref"
    ref.mkdir()
    q = engine.write_absorbance_csv(r, str(ref), extra=extra)
    with open(q, newline="", encoding="utf-8") as fh:
        old = list(csv.reader(fh))
    assert [x[:-2] for x in rows] == [x[:-2] for x in old]
    assert [x[-1] for x in old[1:]][:2] == ["1.0", "0.0"]
    # a missing value stays a blank cell
    flag2 = flag.copy()
    flag2[2] = np.nan
    p2 = engine.write_absorbance_csv(r, str(tmp_path / "ref"),
                                     extra=[("Valid [x]", flag2)],
                                     int_columns=["Valid [x]"])
    with open(p2, newline="", encoding="utf-8") as fh:
        got = [x[-1] for x in list(csv.reader(fh))[1:]]
    assert got == ["1", "0", "", "1", "0", "1"]
