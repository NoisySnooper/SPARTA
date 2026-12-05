"""Spectral operations for SPARTA plots (pure numpy, no GUI).

Small, vectorized helpers that the plot code calls on reduced result
records (the dicts built by ``engine.process_group``):

  * ``reference_transform``  difference or ratio against a reference trace
  * ``validity_mask``        per-wavelength trust mask with reason codes
  * ``mask_runs``            contiguous spans of a mask, for shading
  * ``repeat_stats``         mean, sample SD and count over retakes
  * ``heatmap_grid``         pressure by x grid ready for ``pcolormesh``

Every function accepts wavelength grids in either direction and treats NaN
as "no data". Nothing here imports Tk or matplotlib.
"""
import numpy as np

__all__ = ["reference_transform", "dark_noise", "validity_mask",
           "mask_runs", "repeat_stats", "heatmap_grid", "unit_x",
           "REASON_OK", "REASON_NONFINITE", "REASON_WEAK_REF",
           "REASON_NOISE_FLOOR", "REASON_SATURATED", "REASON_NAMES",
           "EV_NM"]

EV_NM = 1239.84193          # E[eV] = EV_NM / wavelength[nm] (same as app.py)

# validity reason codes (uint8). Order of the tuple = code value.
REASON_OK = 0
REASON_NONFINITE = 1
REASON_WEAK_REF = 2
REASON_NOISE_FLOOR = 3
REASON_SATURATED = 4
REASON_NAMES = ("ok", "non-finite", "weak reference", "noise floor",
                "saturated")

_MAD_TO_SIGMA = 1.4826      # sigma = 1.4826 * MAD for Gaussian noise


def _f(x):
    """Float ndarray view (no copy when already float64)."""
    return np.asarray(x, dtype=float)


# ---------------------------------------------------------------- reference
def reference_transform(wl, a, wl_ref, a_ref, kind="difference", eps=1e-6):
    """Compare a trace with a reference trace, point by point.

    Definition, with A(wl) the trace and R(wl) the reference linearly
    interpolated onto the trace's wavelengths ``wl``:

      * ``kind="difference"``: out = A - R           (same units as A)
      * ``kind="ratio"``:      out = A / R           (dimensionless),
        NaN wherever |R| < ``eps`` (default 1e-6), so a reference that
        crosses zero gives gaps, not spikes or infinities.

    Interpolation: the reference is sorted by wavelength first, so either
    grid may run ascending or descending. Points of ``wl`` outside
    [min(wl_ref), max(wl_ref)] get NaN (no extrapolation). A NaN in the
    reference (or a non-finite reference wavelength) is not bridged: any
    ``wl`` point that falls in an interval touching a NaN reference value
    gets NaN. When ``wl_ref`` equals ``wl`` element for element the
    interpolation is skipped and the reference is used as is.

    NaN in A propagates to the output. Returns a new float array with the
    shape of ``a``. Raises ValueError for an unknown ``kind`` or when
    ``wl``/``a`` or ``wl_ref``/``a_ref`` differ in length.

    Cost: one ``np.interp`` plus one elementwise op, about 0.1 ms for a
    5,360-point trace (no interpolation when the grids match).
    """
    if kind not in ("difference", "ratio"):
        raise ValueError("kind must be 'difference' or 'ratio', got %r"
                         % (kind,))
    wl = _f(wl); a = _f(a); wl_ref = _f(wl_ref); a_ref = _f(a_ref)
    if wl.shape != a.shape:
        raise ValueError("wl and a differ in shape")
    if wl_ref.shape != a_ref.shape:
        raise ValueError("wl_ref and a_ref differ in shape")
    if wl_ref.shape == wl.shape and np.array_equal(wl_ref, wl):
        r = a_ref
    else:
        ok = np.isfinite(wl_ref)
        xr = wl_ref[ok]; yr = a_ref[ok]
        if xr.size == 0:
            r = np.full(wl.shape, np.nan)
        else:
            if xr.size > 1 and not np.all(xr[1:] >= xr[:-1]):
                o = np.argsort(xr, kind="mergesort")
                xr = xr[o]; yr = yr[o]
            r = np.interp(wl, xr, yr, left=np.nan, right=np.nan)
            r[~np.isfinite(wl)] = np.nan
    with np.errstate(divide="ignore", invalid="ignore"):
        if kind == "difference":
            return a - r
        out = a / r
    out[~(np.abs(r) >= eps)] = np.nan       # also catches NaN in r
    return out


# ---------------------------------------------------------------- validity
def dark_noise(dark):
    """Robust per-point noise estimate (counts) of a dark spectrum.

    sigma = 1.4826 * median(|d[i+1] - d[i]|) / sqrt(2), taken over the
    finite first differences of the dark counts ``d``. Differencing removes
    slow structure (dark slope, fixed pattern that varies slowly), the
    median ignores hot pixels and spikes, 1.4826 converts a median absolute
    value to a Gaussian sigma, and sqrt(2) undoes the variance doubling of
    a difference. If that median is exactly 0 (heavily quantized, mostly
    flat dark), the standard deviation of the differences / sqrt(2) is
    used instead. Returns NaN when fewer than 3 finite dark points exist,
    and may return 0.0 for a perfectly constant dark.
    """
    d = _f(dark).ravel()
    d = d[np.isfinite(d)]
    if d.size < 3:
        return float("nan")
    dd = np.abs(np.diff(d))
    s = _MAD_TO_SIGMA * float(np.median(dd)) / np.sqrt(2.0)
    if s == 0.0:
        s = float(np.std(dd)) / np.sqrt(2.0)
    return s


def validity_mask(record, ref_frac=0.01, n_sigma=3.0, sat_ceiling=4.0):
    """Per-wavelength mask of where a record's absorbance can be trusted.

    Uses the record keys ``absorbance``, ``samp_c`` (S), ``bg_c`` (B) and
    ``dark_c`` (D), all on the record's ``wl`` grid, with
    A = -log10[(S - D) / (B - D)] as in ``engine.process_group``.
    A point is valid (True) unless one of these holds; the reason code
    array names the first test that failed, in this order of precedence:

      2 ``REASON_WEAK_REF``    reference light too weak:
                               (B - D) < ``ref_frac`` * max(B - D), the max
                               taken over finite points (default 1%). If
                               that max is not positive, every point with a
                               finite B - D is weak.
      3 ``REASON_NOISE_FLOOR`` sample at the dark noise floor:
                               (S - D) <= ``n_sigma`` * sigma_dark, with
                               sigma_dark = ``dark_noise(D)`` (default
                               n_sigma = 3). Skipped when sigma_dark is NaN.
      4 ``REASON_SATURATED``   A >= ``sat_ceiling`` (default 4.0, the same
                               ceiling ``engine.health_flags`` uses for its
                               "likely saturated or blocked beam" warning).
                               Pass ``sat_ceiling=None`` to disable.
      1 ``REASON_NONFINITE``   A is NaN or infinite for any other cause
                               (missing channel, S - D <= 0, unequal grids).
      0 ``REASON_OK``          valid.

    The physical causes are listed before "non-finite" because they usually
    explain why A is NaN (for example B - D <= 0 is reported as a weak
    reference). Comparisons with NaN count as "test not failed", so a
    record without raw channels is marked non-finite only where A is NaN.
    Negative absorbance is not masked (``health_flags`` treats it as a
    trace-level warning, not a per-point defect).

    Returns ``(mask, reason)``: a bool array and a uint8 array, both with
    the length of ``record["absorbance"]``. ``REASON_NAMES[code]`` gives a
    short text label.

    Cost: a handful of elementwise passes plus one median over 5,359
    differences, about 0.1 ms for a 5,360-point trace.
    """
    a = _f(record.get("absorbance"))
    n = a.size
    reason = np.zeros(n, dtype=np.uint8)
    nonfin = ~np.isfinite(a)
    reason[nonfin] = REASON_NONFINITE

    def _chan(key):
        v = record.get(key)
        if v is None:
            return None
        v = _f(v)
        return v if v.shape == a.shape else None

    s, b, d = _chan("samp_c"), _chan("bg_c"), _chan("dark_c")
    with np.errstate(invalid="ignore"):
        if sat_ceiling is not None:
            reason[a >= sat_ceiling] = REASON_SATURATED
        if s is not None and d is not None:
            sig = dark_noise(d)
            if np.isfinite(sig):
                reason[(s - d) <= n_sigma * sig] = REASON_NOISE_FLOOR
        if b is not None and d is not None:
            ref = b - d
            fin = np.isfinite(ref)
            if fin.any():
                rmax = float(np.max(ref[fin]))
                if rmax > 0:
                    reason[ref < ref_frac * rmax] = REASON_WEAK_REF
                else:
                    reason[fin] = REASON_WEAK_REF
    return reason == REASON_OK, reason


def mask_runs(mask, x=None):
    """Contiguous runs of True in a 1-D boolean mask.

    Without ``x``: returns an int array of shape (k, 2), one row per run,
    holding half-open index bounds [start, stop), so ``mask[start:stop]``
    is all True and k is the number of runs (shape (0, 2) when none).

    With ``x`` (same length as ``mask``, monotone in either direction):
    returns a float array of shape (k, 2) of x spans for shading, row
    [x_lo, x_hi] with x_lo <= x_hi. Each run extends half way to the
    neighbouring sample on each side, so a run of one point still has a
    visible width and adjacent valid/invalid spans meet without a gap; at
    the ends of the array the span stops at the first/last x value. A
    one-point array gives a zero-width span.

    To shade untrusted regions call ``mask_runs(~mask, x)``.

    Cost: one diff and one nonzero over the mask, about 40 us for
    5,360 points.
    """
    m = np.asarray(mask, dtype=bool).ravel()
    n = m.size
    if n == 0:
        return np.zeros((0, 2), dtype=float if x is not None else np.intp)
    p = np.empty(n + 2, dtype=np.int8)
    p[0] = 0; p[-1] = 0; p[1:-1] = m
    edges = np.flatnonzero(np.diff(p))
    idx = edges.reshape(-1, 2)
    if x is None:
        return idx.astype(np.intp)
    xv = _f(x).ravel()
    if xv.size != n:
        raise ValueError("x and mask differ in length")
    if idx.shape[0] == 0:
        return np.zeros((0, 2), dtype=float)
    st = idx[:, 0]; sp = idx[:, 1] - 1          # inclusive last index
    lo = xv[st].copy(); hi = xv[sp].copy()
    has_prev = st > 0
    lo[has_prev] = 0.5 * (xv[st[has_prev]] + xv[st[has_prev] - 1])
    has_next = sp < n - 1
    hi[has_next] = 0.5 * (xv[sp[has_next]] + xv[sp[has_next] + 1])
    return np.column_stack((np.minimum(lo, hi), np.maximum(lo, hi)))


# ---------------------------------------------------------------- repeats
def repeat_stats(rep_abs):
    """Point-by-point statistics over retakes of one trace.

    ``rep_abs`` is a 2-D array of shape (n_rep, n_pts), or a list of
    equal-length 1-D arrays (one per retake); a single 1-D array counts as
    one retake. With x_k the finite values at a point and N their number:

      count = N                                           (int array)
      mean  = sum(x_k) / N,                NaN when N = 0
      sd    = sqrt(sum((x_k - mean)^2) / (N - 1)),
                                           NaN when N < 2   (ddof = 1)

    NaN values are ignored (not counted), so a retake with a gap simply
    lowers N there. With one retake: mean equals that retake, sd is NaN
    everywhere and count is 1 (0 where it is NaN). The SD is the sample
    standard deviation of the retakes, not the standard error of the mean
    (divide by sqrt(count) for that). No RuntimeWarning is emitted.

    Returns ``(mean, sd, count)``, each of shape (n_pts,). Raises
    ValueError for ragged input or more than 2 dimensions.

    Cost: three passes over the stack, about 0.15 ms for 3 retakes of
    5,360 points.
    """
    if isinstance(rep_abs, (list, tuple)):
        lens = {np.size(r) for r in rep_abs}
        if len(lens) > 1:
            raise ValueError("retakes differ in length: %s" % sorted(lens))
    x = _f(rep_abs)
    if x.ndim == 1:
        x = x[None, :]
    if x.ndim != 2:
        raise ValueError("rep_abs must be 1-D or 2-D, got %d-D" % x.ndim)
    fin = np.isfinite(x)
    cnt = fin.sum(axis=0)
    xz = np.where(fin, x, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = xz.sum(axis=0) / cnt
        dev = np.where(fin, x - mean, 0.0)
        var = (dev * dev).sum(axis=0) / (cnt - 1)
    mean[cnt == 0] = np.nan
    sd = np.sqrt(np.where(cnt >= 2, var, np.nan))
    return mean, sd, cnt.astype(np.intp)


# ---------------------------------------------------------------- heatmap
def unit_x(record, x_unit):
    """X array of a record in ``x_unit``: 'wl' nm, 'wn' cm^-1
    (= 1e7 / wl), 'ev' eV (= 1239.84193 / wl). Non-positive wl gives NaN.
    Uses ``record['wn']`` for 'wn' when present."""
    wl = _f(record["wl"])
    if x_unit == "wl":
        return wl
    if x_unit == "wn" and record.get("wn") is not None:
        return _f(record["wn"])
    if x_unit not in ("wn", "ev"):
        raise ValueError("x_unit must be 'wl', 'wn' or 'ev', got %r"
                         % (x_unit,))
    c = 1.0e7 if x_unit == "wn" else EV_NM
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(wl > 0, c / wl, np.nan)


def _pressure_edges(p, single_half=0.5):
    """Row edges for sorted pressures p (len m >= 1), duplicates kept.

    Distinct values get cells bounded by midpoints between neighbours; the
    outer edges sit half the adjacent gap beyond the first/last value
    (``single_half`` GPa either side when only one distinct value exists).
    A value that occurs c times has its cell split into c equal rows."""
    u, cnt = np.unique(p, return_counts=True)
    if u.size == 1:
        h = single_half
        ue = np.array([u[0] - h, u[0] + h])
    else:
        mid = 0.5 * (u[1:] + u[:-1])
        ue = np.concatenate(([u[0] - (mid[0] - u[0])], mid,
                             [u[-1] + (u[-1] - mid[-1])]))
    if np.all(cnt == 1):
        return ue
    parts = []
    for i in range(u.size):
        c = int(cnt[i])
        parts.append(np.linspace(ue[i], ue[i + 1], c + 1)[:-1])
    parts.append(ue[-1:])
    return np.concatenate(parts)


def heatmap_grid(records, y_key="absorbance", x_unit="wl", nx=600,
                 x_range=None, return_order=False):
    """Resample every record onto one x grid for a pressure heat map.

    Inputs: ``records`` (result dicts), ``y_key`` (a record key such as
    'absorbance', 'samp_c', 'bg_c', 'dark_c', or a callable
    ``f(record) -> array`` on the record's ``wl`` grid), ``x_unit``
    ('wl', 'wn' or 'ev', see ``unit_x``), ``nx`` (maximum columns) and an
    optional ``x_range=(lo, hi)`` in ``x_unit`` (default: the union of all
    records' finite x).

    Rows: records whose ``pressure_val`` is finite, sorted by pressure
    (stable, so equal pressures keep input order). Records with a
    non-finite pressure or no finite x are left out.

    Columns: ncol = min(nx, largest number of finite points in any kept
    record), at least 1. ``x_edges`` = ncol + 1 evenly spaced edges from
    lo to hi, ascending in ``x_unit`` whatever the input direction.

    Values: Z[i, j] is the mean of row i's finite y values whose x lies in
    [x_edges[j], x_edges[j+1]) (the last column also includes hi). Bin
    averaging keeps narrow bands from being aliased away when a record has
    more points than columns. A column that receives no sample (the record
    is coarser than the grid there, common at one end in 'wn' or 'ev')
    takes the record's linear interpolation at the column centre; that
    interpolation does not bridge NaN gaps, and columns outside the
    record's own x range stay NaN.

    Pressure edges (``p_edges``, GPa, strictly increasing, length m + 1):
    midpoints between consecutive distinct pressures, outer edges half the
    adjacent gap beyond the first and last pressure (plus or minus 0.5 GPa
    when all pressures are equal). A pressure that occurs c times keeps c
    separate rows: its cell is split into c equal sub-rows.

    Returns ``(x_edges, p_edges, Z)`` with Z of shape (m, ncol), ready for
    ``pcolormesh(x_edges, p_edges, Z)``; with ``return_order=True`` a
    fourth item, the int array of input indices of the rows in order.
    No usable records gives empty arrays (Z of shape (0, 0)).

    Cost: one bincount pair per record, about 0.15 ms per 5,360-point
    record (about 2 ms for 19 records at 636 columns).
    """
    if x_unit not in ("wl", "wn", "ev"):
        raise ValueError("x_unit must be 'wl', 'wn' or 'ev', got %r"
                         % (x_unit,))
    nx = max(1, int(nx))
    rows = []                               # (pressure, index, x, y)
    for i, r in enumerate(records):
        try:
            p = float(r.get("pressure_val"))
        except (TypeError, ValueError):
            continue
        if not np.isfinite(p):
            continue
        y = y_key(r) if callable(y_key) else r.get(y_key)
        if y is None:
            continue
        x = unit_x(r, x_unit).ravel()
        y = _f(y).ravel()
        if x.size != y.size:
            continue
        fx = np.isfinite(x)
        if not fx.any():
            continue
        rows.append((p, i, x, y))
    empty = (np.zeros(0), np.zeros(0), np.zeros((0, 0)))
    if not rows:
        return empty + (np.zeros(0, dtype=np.intp),) if return_order \
            else empty
    rows.sort(key=lambda t: t[0])           # stable
    if x_range is not None:
        lo, hi = sorted((float(x_range[0]), float(x_range[1])))
    else:
        lo = min(float(np.nanmin(t[2])) for t in rows)
        hi = max(float(np.nanmax(t[2])) for t in rows)
    if not hi > lo:
        hi = lo + (abs(lo) * 1e-6 or 1e-6)
    npts = max(int(np.isfinite(t[2]).sum()) for t in rows)
    ncol = max(1, min(nx, npts))
    x_edges = np.linspace(lo, hi, ncol + 1)
    centres = 0.5 * (x_edges[1:] + x_edges[:-1])
    scale = ncol / (hi - lo)
    Z = np.full((len(rows), ncol), np.nan)
    for k, (_, _, x, y) in enumerate(rows):
        fx = np.isfinite(x)
        use = fx & np.isfinite(y) & (x >= lo) & (x <= hi)
        if use.any():
            j = ((x[use] - lo) * scale).astype(np.intp)
            np.clip(j, 0, ncol - 1, out=j)
            s = np.bincount(j, weights=y[use], minlength=ncol)
            c = np.bincount(j, minlength=ncol)
            hit = c > 0
            Z[k, hit] = s[hit] / c[hit]
        else:
            hit = np.zeros(ncol, dtype=bool)
        if not hit.all():
            xs = x[fx]; ys = y[fx]
            if xs.size > 1 and not np.all(xs[1:] >= xs[:-1]):
                o = np.argsort(xs, kind="mergesort")
                xs = xs[o]; ys = ys[o]
            miss = ~hit
            Z[k, miss] = np.interp(centres[miss], xs, ys,
                                   left=np.nan, right=np.nan)
    p_sorted = np.array([t[0] for t in rows])
    p_edges = _pressure_edges(p_sorted)
    if return_order:
        return x_edges, p_edges, Z, np.array([t[1] for t in rows],
                                             dtype=np.intp)
    return x_edges, p_edges, Z
