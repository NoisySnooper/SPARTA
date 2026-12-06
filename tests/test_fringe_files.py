"""Workbench files: the notch file, notch order, series snapshots and anchors."""

import csv
import fringe_materials
import fringe_panel
import json
import numpy as np
import os
import pytest
from conftest import gui, make_result, shared_app
from helpers import _one_fringe

USES_APP = True
pytestmark = gui

# His observed numbers on Y03_ch29 at 3.71 GPa.
HIS_SAMPLE_UM = 63.333

HIS_MEDIUM_UM = 54.893

HIS_P_GPA = 3.71


def _two_peak_rec(label="3.71 GPa", pval=HIS_P_GPA,
                  s_um=HIS_SAMPLE_UM, b_um=HIS_MEDIUM_UM):
    """His 3.71 GPa point in miniature: one fringe per channel."""
    wl, samp = _one_fringe(s_um)
    _wl, bg = _one_fringe(b_um)
    return make_result(label, pval, wl=wl, samp=samp, bg=bg,
                       dark=np.full(wl.size, 5.0))


def _load(a, fw, recs, label=None):
    """Make `recs` the loaded series, without touching the disk."""
    a.results = list(recs)
    fw._local = None
    fw._dk_cache = {}
    fw._dk_sig = None
    fw._cache.clear()
    fw._label = label if label is not None else recs[0]["label"]


def _plain_stack(fw, pressure=None):
    """His shipped stack: a manual medium at 1.2, no Layer 2, unlocked."""
    fw._suspend = True
    try:
        fw.medium_v.set(fringe_materials.MEDIUM_MANUAL)
        fw.medium_n_v.set("1.2")
        fw.layer2_on_v.set(False)
        fw.lock_v.set(False)
        fw.ns_v.set("1.5")
        fw.t_v.set("20")
        fw.d1_v.set("0")
        fw.d2_v.set("0")
        fw.dp_v.set("" if pressure is None else "%g" % pressure)
    finally:
        fw._suspend = False
    fw._sync_medium_row()


@pytest.fixture(scope="module")
def a():
    return shared_app()


@pytest.fixture
def fw(a):
    """The workbench on a clean slate, with every box put back after.

    The Stack is ONE set of controls shared by the whole series, so a value
    this file writes would otherwise decide the next test's solve.
    """
    w = a._fringe
    w.build()
    keep_dicts = (dict(w._chan), dict(w._trace), dict(w._disk),
                  dict(w._inputs), dict(w._live_inputs))
    keep = (w._label, w._local, list(a.results), list(w._series))
    vars_ = {"ns": w.ns_v, "t": w.t_v, "d1": w.d1_v, "d2": w.d2_v,
             "nmed": w.medium_n_v, "med": w.medium_v, "l2": w.layer2_v,
             "dia": w.diamond_v, "dp": w.dp_v, "hw": w.hw_v,
             "total": w.total_v, "wlmin": w.wlmin_v, "wlmax": w.wlmax_v}
    keep_v = {k: v.get() for k, v in vars_.items()}
    keep_b = {"l2on": bool(w.layer2_on_v.get()),
              "lock": bool(w.lock_v.get()),
              "tiers": bool(w.tiers_v.get())}
    keep_lp = {c: (bool(w.lp_on_v[c].get()), w.lp_v[c].get())
               for c in fringe_panel.CHANNELS}
    keep_anchor = dict(w._res_anchor)
    for d in (w._chan, w._trace, w._disk, w._inputs, w._live_inputs,
              w._cache):
        d.clear()
    w._series = []
    w._dk_cache = {}
    w._dk_sig = None
    w._seed_said.clear()
    a.notch_cache.clear()
    yield w
    w._drag = None
    if w._after is not None:
        try:
            w.app.root.after_cancel(w._after)
        except Exception:
            pass
        w._after = None
    for d, src in zip((w._chan, w._trace, w._disk, w._inputs,
                       w._live_inputs), keep_dicts):
        d.clear()
        d.update(src)
    w._label, w._local, a.results, w._series = (keep[0], keep[1],
                                                keep[2], list(keep[3]))
    w._res_anchor = keep_anchor
    w._suspend = True
    try:
        for k, v in vars_.items():
            v.set(keep_v[k])
        w.layer2_on_v.set(keep_b["l2on"])
        w.lock_v.set(keep_b["lock"])
        w.tiers_v.set(keep_b["tiers"])
        for c, (on, cut) in keep_lp.items():
            w.lp_on_v[c].set(on)
            w.lp_v[c].set(cut)
    finally:
        w._suspend = False
    w._cache.clear()
    w._dk_cache = {}
    w._dk_sig = None
    a.notch_cache.clear()


# ===========================================================================
# notch_overrides.csv is merged, not overwritten
# ===========================================================================
@gui
def test_the_notch_file_keeps_rows_for_spectra_this_session_never_opened(
        a, fw, tmp_path):
    """His _export_notches drops only the rows whose stem it is writing."""
    rec = _two_peak_rec()
    _load(a, fw, [rec])
    # An engine record carries no "stem" key: the panel builds the
    # batch pipeline's own {dac}_{sample}_{pressure} from the record
    # (fringe_panel 11318-11322), and THAT is what the writer files
    # these rows under.  Only a session-loaded record has a "stem".
    stem = fw._stem_of(rec["label"])
    ch = fw._ch("Sample")
    ch["default_centers"] = [55.21]
    ch["exact"] = {55.21: 55210.19722197445}
    ch["widths"] = {55.21: 3.0}

    path = str(tmp_path / fringe_panel.NOTCH_FILE)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("stem,channel,nt_um,is_fundamental,halfwidth_um\n")
        f.write("SOMEONE_ELSE,Sample,12.3400,1,3.00\n")
        f.write("%s,Sample,99.0000,0,3.00\n" % stem)

    out = fw.export_notch_overrides(path=path)
    assert out == path
    with open(path, encoding="utf-8", newline="") as f:
        rows = [r for r in csv.reader(f) if r]
    head, body = rows[0], rows[1:]
    assert head[0] == "stem" and head[-1] == "halfwidth_um"
    stems = [r[0] for r in body]
    assert "SOMEONE_ELSE" in stems              # a foreign row survives
    assert stems.count(stem) >= 1
    mine = [r for r in body if r[0] == stem]
    assert "99.0000" not in [r[2] for r in mine]   # the old row was replaced
    assert float(mine[0][2]) == pytest.approx(55.21, abs=1e-4)


@gui
def test_the_merge_helper_keeps_a_header_the_file_already_had(a, fw,
                                                              tmp_path):
    path = str(tmp_path / "notch_overrides.csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("stem,channel,nt_um,is_fundamental,halfwidth_um\n")
        f.write("A,Sample,10.0000,1,3.00\n")
        f.write("B,Background,20.0000,0,3.00\n")
    head, kept = fw._notch_file_merge(path, set(["B"]))
    assert head[0] == "stem"
    assert [r[0] for r in kept] == ["A"]


@gui
def test_the_writer_needs_no_dialog(a, fw):
    """His path is fixed: the writer takes the series folder itself."""
    src = open(fringe_panel.__file__.replace(".pyc", ".py"),
               encoding="utf-8").read()
    body = src.split("def export_notch_overrides")[1].split("\n    def ")[0]
    assert "asksaveasfilename" not in body
    assert "NOTCH_FILE" in body


@gui
def test_a_saved_point_snapshot_opens_and_re_applies(a, fw, tmp_path):
    """His _load_session: the snapshot's numbers land back in the boxes, and
    a spectrum it names that is not loaded leaves the inputs applying to the
    point on screen."""
    rec = _two_peak_rec()
    _load(a, fw, [rec])
    _plain_stack(fw, pressure=HIS_P_GPA)
    fw._request_redraw(now=True)          # the cold align runs once, here
    fw.t_v.set("33.5")
    snap = fw._input_snapshot()
    snap["measured_path"] = os.path.join(
        str(tmp_path), fw._stem_of(rec["label"]) + ".csv")
    path = str(tmp_path / "session_20260904_120000.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snap, f)

    fw.t_v.set("11.0")
    assert fw.load_session_file(path=path) == 1
    assert float(fw.t_v.get()) == pytest.approx(33.5)


@gui
def test_a_series_file_picked_by_name_is_read_as_a_series(a, fw, tmp_path):
    """One entry, both shapes: a payload with points goes down the series
    path rather than the snapshot one."""
    path = str(tmp_path / "series_continuity.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "series_label": "T", "points": {},
                   "inputs": {}}, f)
    assert fw.load_session_file(path=path) == 0     # no points to read
    assert fw._series_path == path


@gui
def test_load_series_accepts_a_named_file(a, fw, tmp_path):
    path = str(tmp_path / "series_continuity.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "series_label": "T",
                   "points": {"stem:x": {"label": "1 GPa", "pressure": 1.0,
                                         "stem": "x"}},
                   "inputs": {}}, f)
    assert fw.load_series(path=path) == 1
    assert any(p.get("stem") == "x" for p in fw._series)


# ===========================================================================
# Reset & drop point clears the notch config
# ===========================================================================
@gui
def test_reset_clears_the_notches_on_both_channels(a, fw):
    """His 11291-11295.  A reset that leaves hand-picked centres behind is
    not the shipped state, and the main plot would still apply them."""
    _load(a, fw, [_two_peak_rec()])
    _plain_stack(fw, pressure=HIS_P_GPA)
    for chan in fringe_panel.CHANNELS:
        ch = fw._ch(chan)
        ch["user_centers"] = [12.34]
        ch["unticked"] = set([12.34])
        ch["removed"] = set([9.9])
        ch["widths"] = {12.34: 2.5}
        ch["exact"] = {12.34: 12340.0}
        ch["user_fundamental"] = 12.34

    fw._reset_and_drop_point()

    for chan in fringe_panel.CHANNELS:
        ch = fw._ch(chan)
        assert ch["user_centers"] == []
        assert ch["unticked"] == set()
        assert ch["removed"] == set()
        assert 12.34 not in ch["widths"]
        assert 12.34 not in ch["exact"]
        assert ch["user_fundamental"] is None


# ===========================================================================
# insertion order in, ascending out
# ===========================================================================
@gui
def test_active_centers_keep_their_insertion_order(a, fw):
    """His order: the detected defaults as detected, then the hand-picked
    ones as picked.  The fundamental is not hoisted."""
    _load(a, fw, [_two_peak_rec()])
    ch = fw._ch("Sample")
    ch["default_centers"] = [20.0, 40.0]
    ch["user_centers"] = [10.0]
    ch["user_fundamental"] = 40.0
    assert fw._active_centers("Sample") == [20.0, 40.0, 10.0]


@gui
def test_the_export_sorts_ascending(a, fw):
    """His writer sorts on the way out, whatever order they were picked."""
    rec = _two_peak_rec()
    _load(a, fw, [rec])
    ch = fw._ch("Sample")
    ch["default_centers"] = [20.0, 40.0]
    ch["user_centers"] = [10.0]
    ch["user_fundamental"] = 40.0
    ch["exact"] = {20.0: 20000.0, 40.0: 40000.0, 10.0: 10000.0}
    rows = [r for r in fw.notch_override_rows() if r[1] == "Sample"]
    assert [r[2] for r in rows] == sorted(r[2] for r in rows)
    assert [r[2] for r in rows][:3] == [10.0, 20.0, 40.0]
    assert [r[3] for r in rows] == [0, 0, 1]      # the flag still travels


@gui
def test_an_anchor_written_by_his_program_round_trips(a, fw):
    """Both shapes read; his fourth field is handed straight back."""
    fw._apply_eos_state({"anchors": [
        {"panel": "t_s", "eos": "Ar (Dewaele)", "dk": "stem:x",
         "curve": "Ar"},
        {"panel": "L", "eos": "Ar (Dewaele)", "dk": "stem:y"}]})
    assert fw._res_anchor[("t_s", "Ar (Dewaele)")] == "stem:x"
    assert fw._res_anchor_curve[("t_s", "Ar (Dewaele)")] == "Ar"
    assert fw._res_anchor_curve[("L", "Ar (Dewaele)")] == \
        fringe_panel.RES_RECORDED
    payload = fw._series_payload()
    got = dict(((r["panel"], r["eos"]), r.get("curve"))
               for r in payload["eos"]["anchors"])
    assert got[("t_s", "Ar (Dewaele)")] == "Ar"
    assert got[("L", "Ar (Dewaele)")] == fringe_panel.RES_RECORDED
