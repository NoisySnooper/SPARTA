"""Workbench state per dataset: stems, caches, folder dates and legacy payloads."""

import fringe_panel
import numpy as np
import pytest
from conftest import gui, make_result, shared_app
from helpers import _folder

USES_APP = True
pytestmark = gui


@pytest.fixture(scope="module")
def a():
    return shared_app()


@pytest.fixture
def fw(a):
    """The workbench with a clean slate, put back afterwards."""
    w = a._fringe
    w.build()
    keep = (dict(w._chan), dict(w._trace), dict(w._disk), dict(w._inputs),
            dict(w._inputs_extra), dict(w._live_inputs), list(w._series),
            w._label, w._local, list(a.results), w.fitmode_v.get(),
            {k: v.get() for k, v in (("ns", w.ns_v), ("t", w.t_v),
                                     ("d1", w.d1_v), ("d2", w.d2_v))})
    for d in (w._chan, w._trace, w._disk, w._inputs, w._inputs_extra,
              w._live_inputs, w._cache, w._fits, w._msv_cache, w._seed_said):
        d.clear()
    w._series = []
    w._dk_cache = {}
    w._dk_sig = None
    w._invalidate_json_cache()
    yield w
    for d, src in ((w._chan, keep[0]), (w._trace, keep[1]),
                   (w._disk, keep[2]), (w._inputs, keep[3]),
                   (w._inputs_extra, keep[4]), (w._live_inputs, keep[5])):
        d.clear()
        d.update(src)
    w._series = keep[6]
    w._label = keep[7]
    w._local = keep[8]
    a.results = keep[9]
    w.fitmode_v.set(keep[10])
    w._dk_cache = {}
    w._dk_sig = None
    w._invalidate_json_cache()
    w._suspend = True
    try:
        for k, var in (("ns", w.ns_v), ("t", w.t_v), ("d1", w.d1_v),
                       ("d2", w.d2_v)):
            var.set(keep[11][k])
    finally:
        w._suspend = False


# ---------------------------------------------------------------------------
# a Session-loaded folder, without touching the disk
# ---------------------------------------------------------------------------
def _rec(label, stem, pval, branch="C"):
    """One workbench record, shaped like _read_folder's output."""
    r = make_result(label, pval)
    wl = np.linspace(500.0, 900.0, 64)
    r.update({"label": label, "stem": stem, "path": stem + ".csv",
              "wl": wl, "bg_c": np.full(wl.size, 10.0),
              "samp_c": np.full(wl.size, 5.0),
              "pressure_val": pval, "branch": branch,
              "pressure_str": ("%g" % pval).replace(".", "p")})
    return r


# ---------------------------------------------------------------------------
# 1. identity: the file stem, not the display label
# ---------------------------------------------------------------------------
def test_dataset_key_is_the_stem(a, fw, tmp_path):
    recs = [_rec("20 GPa", "y03_ch29_20p0", 20.0)]
    _folder(a, fw, tmp_path, recs)
    assert fw._dkey() == "stem:y03_ch29_20p0"
    assert fw._stem_from_key(fw._dkey()) == "y03_ch29_20p0"


def test_two_series_do_not_share_a_pressure_label(a, fw, tmp_path):
    """The bug B found: two folders, both with a 20 GPa point, one state."""
    one = tmp_path / "seriesA"
    two = tmp_path / "seriesB"
    one.mkdir()
    two.mkdir()
    _folder(a, fw, one, [_rec("20 GPa", "a_20p0", 20.0)])
    fw._ch("Sample")["user_centers"] = [12.5]
    key_a = fw._dkey()

    _folder(a, fw, two, [_rec("20 GPa", "b_20p0", 20.0)])
    key_b = fw._dkey()
    assert key_a != key_b
    assert fw._ch("Sample")["user_centers"] == []
    assert fw._chan[(key_a, "Sample")]["user_centers"] == [12.5]


def test_folder_switch_clears_the_working_set(a, fw, tmp_path):
    one = tmp_path / "one"
    two = tmp_path / "two"
    one.mkdir()
    two.mkdir()
    _folder(a, fw, one, [_rec("5 GPa", "a_5p0", 5.0)])
    fw._ch("Sample")["user_centers"] = [9.0]
    fw._commit()
    assert fw._disk and fw._inputs
    fw._clear_series_state()
    assert fw._chan == {} and fw._trace == {}
    assert fw._disk == {} and fw._inputs == {}
    assert fw._fits == {} and fw._fit_history == []


def test_notch_override_rows_use_the_stem(a, fw, tmp_path):
    _folder(a, fw, tmp_path, [_rec("20 GPa", "y03_20p0", 20.0)])
    ch = fw._ch("Sample")
    ch["default_centers"] = [11.0]
    ch["widths"] = {11.0: 2.5}
    rows = [r for r in fw.notch_override_rows() if r[0] == "y03_20p0"]
    assert rows and rows[0][1] == "Sample"
    assert rows[0][2] == pytest.approx(11.0)


def test_a_legacy_session_payload_is_adopted_when_its_record_arrives(a, fw,
                                                                     tmp_path):
    """A pre-stem payload keys traces by label; the stem is only knowable
    once the record exists, so the row waits (his key migration note)."""
    fw._disk_legacy = {"20 GPa": {"chan": {"Sample":
                                           {"user_centers": [13.0],
                                            "removed": [], "unticked": [],
                                            "user_fundamental": None,
                                            "widths": {}}},
                                  "roles": {}, "solved": None}}
    fw._adopt_legacy_disk()
    assert fw._disk_legacy, "no record yet: the row stays put"
    _folder(a, fw, tmp_path, [_rec("20 GPa", "y03_20p0", 20.0)])
    fw._adopt_legacy_disk()
    assert fw._disk_legacy == {}
    assert fw._disk["stem:y03_20p0"]["chan"]["Sample"]["user_centers"] \
        == [13.0]
    fw._disk_legacy = {}


# ---------------------------------------------------------------------------
# 6. a redraw request keeps the compute cache
# ---------------------------------------------------------------------------
def test_invalidate_keeps_the_compute_cache(a, fw, tmp_path, monkeypatch):
    _folder(a, fw, tmp_path, [_rec("20 GPa", "y03_20p0", 20.0)])
    calls = []
    real = fringe_panel.compute_channel_fit

    def counted(*args, **kw):
        calls.append(kw.get("label"))
        return real(*args, **kw)
    monkeypatch.setattr(fringe_panel, "compute_channel_fit", counted)

    fw._compute("Sample")
    n1 = len(calls)
    assert n1 == 1
    fw._compute("Sample")
    assert len(calls) == n1, "the same signature is served from the cache"
    # the stub mirrors the real signature: `_invalidate` forwards keep_view
    # (a low-pass drag and its release ask for a redraw that leaves the
    # panels' limits alone), and a stub that swallowed it would hide the day
    # the caller and the callee stop agreeing
    monkeypatch.setattr(fw, "_request_redraw",
                        lambda now=False, keep_view=False: None)
    fw._invalidate()
    fw._compute("Sample")
    assert len(calls) == n1, "a redraw request does not empty the cache"


def test_a_changed_signature_recomputes(a, fw, tmp_path, monkeypatch):
    _folder(a, fw, tmp_path, [_rec("20 GPa", "y03_20p0", 20.0)])
    calls = []
    real = fringe_panel.compute_channel_fit

    def counted(*args, **kw):
        calls.append(kw.get("label"))
        return real(*args, **kw)
    monkeypatch.setattr(fringe_panel, "compute_channel_fit", counted)
    fw._compute("Sample")
    fw._ch("Sample")["user_centers"] = [15.0]
    fw._compute("Sample")
    assert len(calls) == 2


def test_the_cache_stays_bounded(a, fw, tmp_path):
    for i in range(80):
        fw._cache[("stem:x%d" % i, "Sample", i)] = {"i": i}
    _folder(a, fw, tmp_path, [_rec("20 GPa", "y03_20p0", 20.0)])
    fw._compute("Sample")
    assert len(fw._cache) <= 64 + 1


# ---------------------------------------------------------------------------
# 7. the notch list cannot re-enter itself
# ---------------------------------------------------------------------------
def test_a_width_commit_is_ignored_mid_rebuild(a, fw, tmp_path):
    """Destroying the focused Entry emits <FocusOut>, which commits a width,
    which asks for the redraw that rebuilds the list."""
    import tkinter as tk
    _folder(a, fw, tmp_path, [_rec("20 GPa", "y03_20p0", 20.0)])
    ch = fw._ch("Sample")
    ch["default_centers"] = [11.0]
    var = tk.StringVar(value="4.0")
    fw._rebuilding = True
    try:
        fw._set_width("Sample", 11.0, var)
        assert 11.0 not in ch["widths"]
    finally:
        fw._rebuilding = False
    fw._set_width("Sample", 11.0, var)
    assert ch["widths"][11.0] == pytest.approx(4.0)


# ---------------------------------------------------------------------------
# 8. the fine window follows the acquisition date
# ---------------------------------------------------------------------------
def test_the_fine_window_follows_the_folder_date(a, fw, tmp_path):
    old = tmp_path / "Y03_ch29_Jun2025_ProcessedCSV"
    new = tmp_path / "Y03_ch29_Nov2025_ProcessedCSV"
    old.mkdir()
    new.mkdir()
    rec = _rec("20 GPa", "y03_20p0", 20.0)
    _folder(a, fw, old, [rec])
    assert fw._dataset_year_month(rec) == (2025, 6)
    lo_old = fw._cfg_for(rec).fine_wn_lo
    _folder(a, fw, new, [rec])
    assert fw._dataset_year_month(rec) == (2025, 11)
    lo_new = fw._cfg_for(rec).fine_wn_lo
    assert lo_new != lo_old, "Nov 2025 on: the 11200 cm^-1 band"


def test_no_date_keeps_the_legacy_window(a, fw, tmp_path):
    plain = tmp_path / "spectra"
    plain.mkdir()
    rec = _rec("20 GPa", "y03_20p0", 20.0)
    _folder(a, fw, plain, [rec])
    assert fw._dataset_year_month(rec) is None
    cfg = fw._cfg_for(rec)
    assert cfg.fine_wn_lo == fringe_panel.FringeConfig().fine_wn_lo
