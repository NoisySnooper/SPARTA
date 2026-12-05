"""
bandfit.py  --  absorption band fitting for SPARTA (pure numpy + scipy).

No Tk here.  The window that drives this lives in `bandfit_panel.py`.

THE MODEL
    y(x) = sum_i band_i(x) + baseline(x)

fitted on a WAVENUMBER axis (cm-1) inside a window [lo, hi].  Bands are
symmetric in energy, which is why the fit is done in cm-1 and not in nm.

    gaussian    h * exp(-4 ln2 (x - c)^2 / w^2)
    lorentzian  h / (1 + 4 (x - c)^2 / w^2)
    pvoigt      h * (eta * L + (1 - eta) * G), same c, w, h for both parts

c is the band center (cm-1), w the full width at half maximum (cm-1), h the
peak height (absorbance) and eta the Lorentzian fraction of a pseudo-Voigt.
One shape is used for every band of a fit.

The baseline is a polynomial (none, constant, linear, quadratic) in the
reduced coordinate t = (x - mid) / half, which runs from -1 to 1 across the
window.  The coefficients in a result are in t, not in x; `evaluate` and
`baseline_values` do the conversion.

AREA is analytic:  gaussian  h w sqrt(pi / (4 ln2))
                   lorentzian h w pi / 2
                   pvoigt     eta * lorentzian + (1 - eta) * gaussian
in absorbance x cm-1.

UNCERTAINTIES are 1 sigma from the Jacobian covariance at the solution,
scaled by the reduced chi-square, so they hold when no per-point sigma is
known.  The area error carries the h, w, eta correlations.

A FIT RESULT is a plain dict:
    ok          the optimizer ran and produced numbers
    converged   ok, the optimizer reported success, no parameter sits on a
                bound and the covariance is not singular: the numbers can
                be trusted
    message     one plain sentence or a few, for the user
    warnings    list of the individual problems behind the message
    shape, baseline, n_bands, window (lo, hi in cm-1)
    bands       list of dicts, one per band, keys
                center center_err fwhm fwhm_err height height_err
                area area_err eta eta_err   (cm-1 / absorbance)
    baseline_coef, baseline_err   (in t, constant term first)
    mid, half   the t mapping
    redchi, r2, rms, npts, nfree
    noise_sigma the per-point noise estimated from the window (NaN when
                sigma was supplied or no estimate was possible)
    weighting   "supplied", "estimated" or "unit": what weighted the fit.
                With "estimated" or "supplied", redchi is a dimensionless
                reduced chi-square (near 1 for an adequate model)
    x, y, yfit, resid   the fitted window (x ascending, cm-1)
    params, cov         the raw vector and its covariance

`fit_series(records, ...)` fits every trace in pressure order, seeding each
fit from the previous good one, and returns one row per trace per band
(`ROW_COLUMNS`); `write_bandfit_csv(rows, path)` writes them.

Nhan Ta / Lee Lab, Dec 2026.
"""

import csv
import math

import numpy as np
from scipy.optimize import least_squares

SHAPES = ("gaussian", "lorentzian", "pvoigt")
BASELINES = ("none", "constant", "linear", "quadratic")
BASELINE_ORDER = {"none": -1, "constant": 0, "linear": 1, "quadratic": 2}

LN2 = math.log(2.0)
G_AREA = math.sqrt(math.pi / (4.0 * LN2))   # gaussian area per (h * w)
L_AREA = math.pi / 2.0                      # lorentzian area per (h * w)

# The one row layout of the series table and its CSV.
ROW_COLUMNS = ("label", "pressure", "pressure_str", "band", "shape",
               "baseline", "center_cm1", "center_cm1_err", "center_nm",
               "center_nm_err", "fwhm_cm1", "fwhm_cm1_err", "height",
               "height_err", "area", "area_err", "eta", "eta_err",
               "window_lo_cm1", "window_hi_cm1", "npts", "redchi", "r2",
               "rms", "noise_sigma", "weighting", "converged", "message")

_BAND_KEYS = ("center", "center_err", "fwhm", "fwhm_err", "height",
              "height_err", "area", "area_err", "eta", "eta_err")

# A covariance whose condition number passes this is called singular.
COND_MAX = 1e12
# A band no taller than this many residual RMS is noise, not a band.
NOISE_K = 3.0
# Above this reduced chi-square the model does not describe the data to
# within the noise.  With white noise and the hundreds of degrees of freedom
# a band window holds, redchi scatters by sqrt(2 / nfree), a few percent,
# so a value of 1.5 already says "more than noise" (a band missing from the
# model gives tens to hundreds).  2.0 leaves room for the noise estimate
# itself, which comes from first differences and is good to roughly 10 to
# 20 percent, and for mildly correlated detector noise; it is not applied to
# smoothed data, where the noise is correlated on purpose.
REDCHI_MAX = 2.0


def estimate_noise(y):
    """Per-point noise of y, robustly, from first differences.

    1.4826 * MAD(diff(y)) / sqrt(2): the differences cancel a smooth signal
    and the median ignores spikes.  Falls back to the plain standard
    deviation of the differences, and returns NaN when neither gives a
    positive finite number (a window too short, or constant data)."""
    y = np.asarray(y, float)
    y = y[np.isfinite(y)]
    if y.size < 8:
        return float("nan")
    d = np.diff(y)
    s = 1.4826 * float(np.median(np.abs(d - np.median(d)))) / math.sqrt(2.0)
    if not (np.isfinite(s) and s > 0):
        s = float(np.std(d)) / math.sqrt(2.0)
    return s if (np.isfinite(s) and s > 0) else float("nan")


# ---------------------------------------------------------------------------
# line shapes
# ---------------------------------------------------------------------------
def gaussian(x, c, w, h):
    x = np.asarray(x, float)
    return h * np.exp(-4.0 * LN2 * ((x - c) / w) ** 2)


def lorentzian(x, c, w, h):
    x = np.asarray(x, float)
    return h / (1.0 + 4.0 * ((x - c) / w) ** 2)


def pseudo_voigt(x, c, w, h, eta):
    return eta * lorentzian(x, c, w, h) + (1.0 - eta) * gaussian(x, c, w, h)


def band_values(shape, x, c, w, h, eta=None):
    """One band on x (cm-1)."""
    if shape == "gaussian":
        return gaussian(x, c, w, h)
    if shape == "lorentzian":
        return lorentzian(x, c, w, h)
    if shape == "pvoigt":
        return pseudo_voigt(x, c, w, h, 0.5 if eta is None else eta)
    raise ValueError("unknown band shape %r" % (shape,))


def band_area(shape, fwhm, height, eta=None):
    """Analytic area of one band, absorbance x cm-1."""
    if shape == "gaussian":
        k = G_AREA
    elif shape == "lorentzian":
        k = L_AREA
    elif shape == "pvoigt":
        e = 0.5 if eta is None else eta
        k = e * L_AREA + (1.0 - e) * G_AREA
    else:
        raise ValueError("unknown band shape %r" % (shape,))
    return height * fwhm * k


def nm_to_cm1(v):
    """Wavelength in nm to wavenumber in cm-1 (and back: the map is its own
    inverse).  Non-positive input gives NaN."""
    v = np.asarray(v, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(v > 0, 1e7 / np.where(v > 0, v, 1.0), np.nan)
    return float(out) if out.ndim == 0 else out


cm1_to_nm = nm_to_cm1


# ---------------------------------------------------------------------------
# the parameter vector
# ---------------------------------------------------------------------------
def _per_band(shape):
    return 4 if shape == "pvoigt" else 3


def _n_base(baseline):
    return BASELINE_ORDER[baseline] + 1


def _split(p, shape, n_bands):
    k = _per_band(shape)
    bands = [p[i * k:(i + 1) * k] for i in range(n_bands)]
    return bands, p[n_bands * k:]


def _model_and_jac(p, x, t, shape, n_bands, n_base, want_jac=True):
    k = _per_band(shape)
    y = np.zeros_like(x)
    J = np.zeros((x.size, p.size)) if want_jac else None
    a = 4.0 * LN2
    for i in range(n_bands):
        c, w, h = p[i * k], p[i * k + 1], p[i * k + 2]
        u = (x - c) / w
        u2 = u * u
        G = np.exp(-a * u2)
        L = 1.0 / (1.0 + 4.0 * u2)
        if shape == "gaussian":
            eta = 0.0
        elif shape == "lorentzian":
            eta = 1.0
        else:
            eta = p[i * k + 3]
        S = eta * L + (1.0 - eta) * G
        y += h * S
        if want_jac:
            dG_dc = G * 2.0 * a * u / w
            dG_dw = G * 2.0 * a * u2 / w
            L2 = L * L
            dL_dc = L2 * 8.0 * u / w
            dL_dw = L2 * 8.0 * u2 / w
            J[:, i * k] = h * (eta * dL_dc + (1.0 - eta) * dG_dc)
            J[:, i * k + 1] = h * (eta * dL_dw + (1.0 - eta) * dG_dw)
            J[:, i * k + 2] = S
            if shape == "pvoigt":
                J[:, i * k + 3] = h * (L - G)
    off = n_bands * k
    tp = np.ones_like(t)
    for j in range(n_base):
        y += p[off + j] * tp
        if want_jac:
            J[:, off + j] = tp
        tp = tp * t
    return y, J


# ---------------------------------------------------------------------------
# initial guesses
# ---------------------------------------------------------------------------
def _smooth(y):
    n = y.size
    if n < 9:
        return y.copy()
    win = max(5, (n // 30) | 1)
    win = min(win, n - 1 if (n - 1) % 2 else n - 2)
    try:
        from scipy.signal import savgol_filter
        return savgol_filter(y, win, 2)
    except Exception:
        ker = np.ones(win) / float(win)
        return np.convolve(y, ker, mode="same")


def _edge_means(x, y):
    m = max(2, x.size // 20)
    return float(np.mean(y[:m])), float(np.mean(y[-m:]))


def _base_guess(x, y, baseline, mid, half):
    """Baseline coefficients (in t) through the window's two edges."""
    nb = _n_base(baseline)
    if nb == 0:
        return np.zeros(0)
    left, right = _edge_means(x, _smooth(y))
    coef = np.zeros(nb)
    if nb == 1:
        coef[0] = min(left, right)
    else:
        coef[0] = 0.5 * (left + right)
        coef[1] = 0.5 * (right - left)
    return coef


def _halfmax_width(x, r, i, default):
    h = r[i]
    if not np.isfinite(h) or h <= 0:
        return default
    lo = i
    while lo > 0 and r[lo] > 0.5 * h:
        lo -= 1
    hi = i
    while hi < r.size - 1 and r[hi] > 0.5 * h:
        hi += 1
    w = abs(x[hi] - x[lo])
    # a half-maximum crossing found on one side only: mirror it
    if lo == 0 and hi < r.size - 1:
        w = 2.0 * abs(x[hi] - x[i])
    elif hi == r.size - 1 and lo > 0:
        w = 2.0 * abs(x[i] - x[lo])
    return w if w > 0 else default


def guess_bands(x, y, n_bands, baseline="linear", centers=None):
    """Starting (center, fwhm, height) for each band.

    Automatic: smooth the window, take away a straight line through its two
    edges (unless the baseline is 'none'), then pick the most prominent
    peaks; any band still missing is placed greedily at the largest part of
    what the bands so far do not explain.  With `centers`, those centers are
    used and only the widths and heights are estimated.
    """
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    span = float(x[-1] - x[0])
    dx = span / max(1, x.size - 1)
    ys = _smooth(y)
    if baseline == "none":
        r = ys.copy()
    else:
        left, right = _edge_means(x, ys)
        r = ys - (left + (right - left) * (x - x[0]) / span)
    default_w = span / (3.0 * max(1, n_bands))
    wmin, wmax = 3.0 * dx, span
    ptp = float(np.nanmax(ys) - np.nanmin(ys)) if ys.size else 1.0
    hmin = max(1e-3 * ptp, 1e-6)
    out = []
    if centers is not None:
        for c in list(centers)[:n_bands]:
            i = int(np.argmin(np.abs(x - float(c))))
            h = max(float(r[i]), hmin)
            w = _halfmax_width(x, r, i, default_w)
            out.append((float(x[i]), float(np.clip(w, wmin, wmax)), h))
    else:
        picks = []
        try:
            from scipy.signal import find_peaks
            pk, prop = find_peaks(r, prominence=max(0.03 * ptp, 1e-12))
            order = np.argsort(prop["prominences"])[::-1]
            picks = [int(pk[j]) for j in order[:n_bands]]
        except Exception:
            picks = []
        for i in picks:
            w = _halfmax_width(x, r, i, default_w)
            out.append((float(x[i]), float(np.clip(w, wmin, wmax)),
                        max(float(r[i]), hmin)))
    # greedy fill for whatever is still missing
    work = r.copy()
    for c, w, h in out:
        work = work - gaussian(x, c, w, h)
    while len(out) < n_bands:
        i = int(np.argmax(work))
        h = float(work[i])
        if not np.isfinite(h) or h <= hmin:
            # nothing left to explain: spread the rest evenly
            j = len(out)
            c = x[0] + span * (j + 1.0) / (n_bands + 1.0)
            out.append((float(c), float(default_w), hmin))
            continue
        w = float(np.clip(_halfmax_width(x, work, i, default_w), wmin, wmax))
        out.append((float(x[i]), w, h))
        work = work - gaussian(x, x[i], w, h)
    if centers is None:
        out.sort(key=lambda b: b[0])
    return out


def _linear_prefit(x, y, t, guess, nb, wmin, wmax):
    """Refine the guessed widths and heights with the centers held.

    For a set of trial widths (one width shared by every band, plus the
    guessed per-band widths) the heights and the baseline are LINEAR, so
    each trial is one least-squares solve.  The trial that explains the
    data best is the start.  A half-maximum width read off two blended
    bands is far too wide, and a start like that walks the optimizer into
    a wrong minimum; this costs a dozen small solves and avoids it.
    Returns ([(c, w, h, None), ...], baseline coefficients or None).
    """
    cs = np.array([g[0] for g in guess], float)
    span = float(x[-1] - x[0])
    trials = [np.array([g[1] for g in guess], float)]
    for w in np.geomspace(max(wmin * 2, span / 40.0), span / 1.5, 10):
        trials.append(np.full(cs.size, w))
    cols_b = []
    tp = np.ones_like(t)
    for _j in range(nb):
        cols_b.append(tp)
        tp = tp * t
    best = None
    for ws in trials:
        ws = np.clip(ws, wmin * 1.01, wmax * 0.99)
        cols = [gaussian(x, c, w, 1.0) for c, w in zip(cs, ws)] + cols_b
        A = np.column_stack(cols)
        try:
            coef, *_rest = np.linalg.lstsq(A, y, rcond=None)
        except np.linalg.LinAlgError:
            continue
        hs = coef[:cs.size]
        if np.any(hs <= 0):
            # a negative band is no start: refit with those bands dropped
            keep = hs > 0
            A2 = np.column_stack([c for c, k in zip(cols[:cs.size], keep)
                                  if k] + cols_b) if (keep.any() or nb) \
                else None
            if A2 is None:
                continue
            try:
                c2, *_rest = np.linalg.lstsq(A2, y, rcond=None)
            except np.linalg.LinAlgError:
                continue
            hs = np.zeros(cs.size)
            hs[keep] = c2[:int(keep.sum())]
            coef = np.concatenate([hs, c2[int(keep.sum()):]])
            ssr = float(np.sum((A2 @ c2 - y) ** 2))
        else:
            ssr = float(np.sum((A @ coef - y) ** 2))
        if best is None or ssr < best[0]:
            best = (ssr, ws.copy(), hs.copy(), coef[cs.size:].copy())
    if best is None:
        return [(c, w, h, None) for c, w, h in guess], None
    _ssr, ws, hs, base = best
    ptp = float(np.max(y) - np.min(y)) or 1.0
    hs = np.where(hs > 0, hs, 1e-2 * ptp)
    return ([(float(c), float(w), float(h), None)
             for c, w, h in zip(cs, ws, hs)], base if nb else None)


# ---------------------------------------------------------------------------
# the fit
# ---------------------------------------------------------------------------
def _prepare(x, y, window, sigma=None):
    x = np.asarray(x, float).ravel()
    y = np.asarray(y, float).ravel()
    if x.shape != y.shape:
        raise ValueError("x and y differ in length")
    s = None if sigma is None else np.broadcast_to(
        np.asarray(sigma, float), x.shape).ravel()
    ok = np.isfinite(x) & np.isfinite(y)
    if s is not None:
        ok &= np.isfinite(s) & (s > 0)
    if window is not None:
        lo, hi = sorted((float(window[0]), float(window[1])))
        ok &= (x >= lo) & (x <= hi)
    else:
        lo = hi = None
    x, y = x[ok], y[ok]
    s = None if s is None else s[ok]
    order = np.argsort(x, kind="mergesort")
    x, y = x[order], y[order]
    s = None if s is None else s[order]
    if lo is None and x.size:
        lo, hi = float(x[0]), float(x[-1])
    return x, y, s, lo, hi


def _empty_result(shape, baseline, n_bands, window, message, x=None, y=None):
    nan = float("nan")
    bands = [dict((k, nan) for k in _BAND_KEYS) for _ in range(n_bands)]
    return {"ok": False, "converged": False, "message": message,
            "warnings": [message], "shape": shape, "baseline": baseline,
            "n_bands": n_bands, "window": window, "bands": bands,
            "baseline_coef": np.zeros(0), "baseline_err": np.zeros(0),
            "mid": nan, "half": nan, "redchi": nan, "r2": nan, "rms": nan,
            "noise_sigma": nan, "weighting": "",
            "npts": 0 if x is None else int(x.size), "nfree": 0,
            "x": np.zeros(0) if x is None else x,
            "y": np.zeros(0) if y is None else y,
            "yfit": np.zeros(0), "resid": np.zeros(0),
            "params": np.zeros(0), "cov": None}


def fit_bands(x, y, n_bands=1, shape="gaussian", baseline="linear",
              window=None, centers=None, init=None, sigma=None,
              max_nfev=None, check_redchi=True):
    """Fit `n_bands` bands plus a baseline to y(x), x in cm-1.

    window   (lo, hi) in cm-1; None fits every finite point
    centers  optional starting centers (cm-1), one per band
    init     optional earlier fit result: its band parameters seed this
             fit (centers, widths, heights, eta), clipped into the bounds
    sigma    optional per-point 1-sigma errors of y.  Without it the noise
             of the windowed data is estimated (`estimate_noise`) and used
             as the weight, so `redchi` is a real, dimensionless reduced
             chi-square.  The result says which: weighting is "supplied",
             "estimated" or "unit" (no usable estimate), and noise_sigma
             holds the estimate.
    check_redchi  mark the fit as needing a look when redchi passes
             REDCHI_MAX.  Pass False for smoothed data, whose noise is
             correlated and whose redchi means nothing.

    Never raises for bad data: a fit that cannot be made comes back with
    ok=False and a message.  Raises ValueError only for a bad argument
    (unknown shape or baseline, n_bands < 1).
    """
    if shape not in SHAPES:
        raise ValueError("shape must be one of %s" % (SHAPES,))
    if baseline not in BASELINES:
        raise ValueError("baseline must be one of %s" % (BASELINES,))
    n_bands = int(n_bands)
    if n_bands < 1:
        raise ValueError("n_bands must be at least 1")
    x, y, s, lo, hi = _prepare(x, y, window, sigma)
    win = (lo, hi)
    k = _per_band(shape)
    nb = _n_base(baseline)
    npar = n_bands * k + nb
    if x.size <= npar or lo is None or not hi > lo:
        msg = ("Too few points in the window (%d) for %d free parameters. "
               "Widen the window or use fewer bands." % (x.size, npar))
        return _empty_result(shape, baseline, n_bands, win, msg, x, y)
    span = hi - lo
    mid, half = 0.5 * (lo + hi), 0.5 * span
    t = (x - mid) / half
    dx = span / max(1, x.size - 1)
    wmin = max(1.5 * dx, 1e-9 * span)
    wmax = 3.0 * span

    # starting point
    base0 = None
    if init is not None and init.get("ok") and \
            len(init.get("bands", [])) == n_bands:
        starts = [(b["center"], b["fwhm"], b["height"], b.get("eta"))
                  for b in init["bands"]]
    else:
        g = guess_bands(x, y, n_bands, baseline, centers)
        starts, base0 = _linear_prefit(x, y, t, g, nb, wmin, wmax)
    p0, lb, ub = [], [], []
    ptp = float(np.max(y) - np.min(y)) or 1.0
    for c, w, h, eta in starts:
        c = float(np.clip(c, lo + 1e-6 * span, hi - 1e-6 * span))
        w = float(np.clip(w, wmin * 1.01, wmax * 0.99))
        h = float(h) if (h is not None and np.isfinite(h) and h > 0) \
            else 1e-3 * ptp
        p0 += [c, w, h]
        lb += [lo, wmin, 0.0]
        ub += [hi, wmax, np.inf]
        if shape == "pvoigt":
            e = 0.5 if (eta is None or not np.isfinite(eta)) else eta
            p0.append(float(np.clip(e, 0.01, 0.99)))
            lb.append(0.0)
            ub.append(1.0)
    if base0 is None:
        base0 = _base_guess(x, y, baseline, mid, half)
    p0 += list(base0)
    lb += [-np.inf] * nb
    ub += [np.inf] * nb
    p0, lb, ub = np.array(p0), np.array(lb), np.array(ub)

    noise = float("nan")
    if s is not None:
        weighting = "supplied"
    else:
        noise = estimate_noise(y)
        if np.isfinite(noise):
            weighting = "estimated"
            s = np.full(x.size, noise)
        else:
            weighting = "unit"
    inv_s = None if s is None else 1.0 / s

    def fun(p):
        m, _J = _model_and_jac(p, x, t, shape, n_bands, nb, want_jac=False)
        r = m - y
        return r if inv_s is None else r * inv_s

    def jac(p):
        _m, J = _model_and_jac(p, x, t, shape, n_bands, nb)
        return J if inv_s is None else J * inv_s[:, None]

    try:
        with np.errstate(all="ignore"):
            sol = least_squares(fun, p0, jac=jac, bounds=(lb, ub),
                                method="trf", x_scale="jac",
                                max_nfev=max_nfev or 200 * npar)
    except Exception as exc:                 # pragma: no cover - defensive
        msg = "The optimizer stopped with an error: %s." % (exc,)
        return _empty_result(shape, baseline, n_bands, win, msg, x, y)

    p = sol.x
    warnings = []
    yfit, J = _model_and_jac(p, x, t, shape, n_bands, nb)
    resid = y - yfit
    if inv_s is not None:
        J = J * inv_s[:, None]
    chi2 = float(np.sum((resid if inv_s is None else resid * inv_s) ** 2))
    nfree = x.size - npar
    redchi = chi2 / nfree
    sst = float(np.sum((y - np.mean(y)) ** 2))
    ssr = float(np.sum(resid ** 2))
    r2 = 1.0 - ssr / sst if sst > 0 else float("nan")
    rms = math.sqrt(ssr / x.size)

    # covariance
    cov = None
    singular = False
    try:
        # column-equilibrated, so a center in cm-1 and a height in
        # absorbance do not look degenerate merely by their units
        cn = np.sqrt(np.sum(J * J, axis=0))
        if not np.all(np.isfinite(cn)) or np.any(cn <= 0):
            singular = True
        else:
            _U, sv, Vt = np.linalg.svd(J / cn, full_matrices=False)
            if not np.all(np.isfinite(sv)) or sv[-1] <= sv[0] / COND_MAX:
                singular = True
            else:
                cs = (Vt.T / sv ** 2) @ Vt
                cov = cs / np.outer(cn, cn) * redchi
    except np.linalg.LinAlgError:
        singular = True
    if singular:
        warnings.append("The parameters are not independent (singular "
                        "covariance), so no uncertainties can be given. "
                        "Try fewer bands or a lower baseline order.")
    err = (np.sqrt(np.clip(np.diag(cov), 0.0, None)) if cov is not None
           else np.full(npar, np.nan))

    # bounds: anything resting on one is not a free answer
    names = {0: "center", 1: "width", 2: "height", 3: "mixing"}
    for i in range(n_bands):
        for j in range(k):
            idx = i * k + j
            if j == 3:
                continue                     # eta at 0 or 1 is a pure shape
            v = p[idx]
            rng = (ub[idx] - lb[idx]) if np.isfinite(ub[idx]) else \
                max(abs(v), ptp, 1e-12)
            tol = 1e-5 * rng
            if j == 2:
                if v <= max(1e-6 * ptp, 1e-12):
                    warnings.append("Band %d height went to zero: the data "
                                    "do not support this band." % (i + 1))
                continue
            if v - lb[idx] <= tol:
                warnings.append("Band %d %s hit its lower limit%s." % (
                    i + 1, names[j],
                    " (the window edge)" if j == 0 else ""))
            elif np.isfinite(ub[idx]) and ub[idx] - v <= tol:
                warnings.append("Band %d %s hit its upper limit%s." % (
                    i + 1, names[j],
                    " (the window edge)" if j == 0 else
                    " (wider than the window allows)"))
    if not sol.success:
        warnings.append("The optimizer did not converge (%s)."
                        % (str(sol.message).rstrip("."),))

    # per-band numbers
    bands = []
    for i in range(n_bands):
        o = i * k
        c, w, h = p[o], p[o + 1], p[o + 2]
        eta = p[o + 3] if shape == "pvoigt" else (
            1.0 if shape == "lorentzian" else 0.0)
        area = band_area(shape, w, h, eta)
        kk = (eta * L_AREA + (1.0 - eta) * G_AREA)
        if cov is not None:
            idx = [o + 1, o + 2] + ([o + 3] if shape == "pvoigt" else [])
            grad = [h * kk, w * kk] + (
                [h * w * (L_AREA - G_AREA)] if shape == "pvoigt" else [])
            grad = np.array(grad)
            sub = cov[np.ix_(idx, idx)]
            area_err = float(math.sqrt(max(0.0, grad @ sub @ grad)))
        else:
            area_err = float("nan")
        bands.append({
            "center": float(c), "center_err": float(err[o]),
            "fwhm": float(w), "fwhm_err": float(err[o + 1]),
            "height": float(h), "height_err": float(err[o + 2]),
            "area": float(area), "area_err": area_err,
            "eta": float(eta),
            "eta_err": float(err[o + 3]) if shape == "pvoigt" else 0.0})
        if cov is not None and h > max(1e-6 * ptp, 1e-12) and w > 0:
            if h < 2.0 * err[o + 2]:
                warnings.append("Band %d height is less than twice its "
                                "uncertainty: the data do not support this "
                                "band." % (i + 1))
            elif h < NOISE_K * rms:
                warnings.append("Band %d is no taller than the noise "
                                "(%.3g against a residual RMS of %.3g): the "
                                "data do not support this band."
                                % (i + 1, h, rms))
            elif err[o + 1] > w:
                warnings.append("Band %d is poorly constrained (its "
                                "uncertainty is larger than its value)."
                                % (i + 1))
    misfit = (check_redchi and weighting != "unit"
              and np.isfinite(redchi) and redchi > REDCHI_MAX)
    if misfit:
        warnings.append("The model does not describe the data to within "
                        "the noise (reduced chi-square %.3g): a band may be "
                        "missing, or the baseline or shape may be wrong."
                        % redchi)
    trusted = (sol.success and cov is not None and not misfit and not any(
        ("hit its" in m_) or ("do not support" in m_) for m_ in warnings))
    if trusted and not warnings:
        message = "Fit converged."
    elif trusted:
        message = "Fit converged with a caution: " + " ".join(warnings)
    else:
        message = "Fit not trustworthy: " + " ".join(warnings)
    off = n_bands * k
    return {"ok": True, "converged": bool(trusted), "message": message,
            "warnings": warnings, "shape": shape, "baseline": baseline,
            "n_bands": n_bands, "window": win, "bands": bands,
            "baseline_coef": p[off:].copy(), "baseline_err": err[off:].copy(),
            "mid": mid, "half": half, "redchi": float(redchi),
            "r2": float(r2), "rms": float(rms), "npts": int(x.size),
            "noise_sigma": float(noise), "weighting": weighting,
            "nfree": int(nfree), "x": x, "y": y, "yfit": yfit,
            "resid": resid, "params": p.copy(), "cov": cov}


def baseline_values(res, x):
    """The fitted baseline of a result on x (cm-1)."""
    x = np.asarray(x, float)
    coef = res.get("baseline_coef")
    if coef is None or len(coef) == 0 or not np.isfinite(res.get("half",
                                                                  np.nan)):
        return np.zeros_like(x)
    t = (x - res["mid"]) / res["half"]
    out = np.zeros_like(x)
    tp = np.ones_like(x)
    for cf in coef:
        out += cf * tp
        tp = tp * t
    return out


def evaluate(res, x):
    """(total, [band_1, ...], baseline) of a result on x (cm-1)."""
    x = np.asarray(x, float)
    base = baseline_values(res, x)
    comps = []
    if res.get("ok"):
        for b in res["bands"]:
            comps.append(band_values(res["shape"], x, b["center"], b["fwhm"],
                                     b["height"], b["eta"]))
    total = base + (np.sum(comps, axis=0) if comps else 0.0)
    return total, comps, base


# ---------------------------------------------------------------------------
# a series of traces
# ---------------------------------------------------------------------------
def record_xy(rec, yfunc=None):
    """(wavenumber cm-1, y) of an engine record."""
    if rec.get("wn") is not None:
        x = np.asarray(rec["wn"], float)
    else:
        x = nm_to_cm1(np.asarray(rec["wl"], float))
    y = np.asarray(yfunc(rec) if yfunc is not None else rec["absorbance"],
                   float)
    return x, y


def _pkey(rec):
    try:
        v = float(rec.get("pressure_val"))
        if np.isfinite(v):
            return (0, v)
    except (TypeError, ValueError):
        pass
    return (1, 0.0)


def pressure_order(records):
    """The records sorted by pressure_val; records without one go last,
    in their given order."""
    return sorted(list(records), key=_pkey)


def iter_series(records, window, n_bands=1, shape="gaussian",
                baseline="linear", centers=None, init=None, seed=True,
                yfunc=None, check_redchi=True):
    """Yield (record, fit result) for each record in pressure order.

    Each fit is seeded from the last CONVERGED fit before it (or from
    `init`, or from `centers`, or from the automatic guess for the first).
    One at a time, so a window can step it without blocking.
    `check_redchi` is passed on to `fit_bands`.
    """
    last = init if (init is not None and init.get("ok")) else None
    for rec in pressure_order(records):
        x, y = record_xy(rec, yfunc)
        try:
            res = fit_bands(x, y, n_bands, shape, baseline, window,
                            centers=centers, init=last if seed else None,
                            check_redchi=check_redchi)
            if seed and last is not None and not res["converged"]:
                # the seed may be what led it astray: one fresh try
                alt = fit_bands(x, y, n_bands, shape, baseline, window,
                                centers=centers, check_redchi=check_redchi)
                if alt["converged"]:
                    res = alt
        except Exception as exc:
            res = _empty_result(shape, baseline, n_bands,
                                tuple(sorted(window)) if window else None,
                                "The fit failed: %s." % (exc,))
        if res["converged"]:
            last = res
        yield rec, res


def rows_for(rec, res):
    """The table rows (one per band) of one trace's fit."""
    rows = []
    lo, hi = res.get("window") or (float("nan"), float("nan"))
    for i, b in enumerate(res["bands"]):
        c, ce = b["center"], b["center_err"]
        with np.errstate(all="ignore"):
            cnm = 1e7 / c if (np.isfinite(c) and c > 0) else float("nan")
            cnme = 1e7 / c ** 2 * ce if np.isfinite(cnm) else float("nan")
        pv = rec.get("pressure_val")
        try:
            pv = float(pv)
        except (TypeError, ValueError):
            pv = float("nan")
        rows.append({
            "label": rec.get("label", ""), "pressure": pv,
            "pressure_str": rec.get("pressure_str", ""),
            "band": i + 1, "shape": res["shape"],
            "baseline": res["baseline"],
            "center_cm1": c, "center_cm1_err": ce,
            "center_nm": cnm, "center_nm_err": cnme,
            "fwhm_cm1": b["fwhm"], "fwhm_cm1_err": b["fwhm_err"],
            "height": b["height"], "height_err": b["height_err"],
            "area": b["area"], "area_err": b["area_err"],
            "eta": b["eta"], "eta_err": b["eta_err"],
            "window_lo_cm1": lo, "window_hi_cm1": hi,
            "npts": res["npts"], "redchi": res["redchi"], "r2": res["r2"],
            "rms": res["rms"], "noise_sigma": res.get("noise_sigma"),
            "weighting": res.get("weighting", ""),
            "converged": bool(res["converged"]),
            "message": res["message"]})
    return rows


def fit_series(records, window, n_bands=1, shape="gaussian",
               baseline="linear", centers=None, init=None, seed=True,
               yfunc=None, check_redchi=True):
    """Fit every record in pressure order, seeding each fit from the
    previous good solution.

    Returns (rows, fits): rows is one dict per trace per band with the keys
    of `ROW_COLUMNS`; fits is a list of (record, result) in the same order.
    """
    rows, fits = [], []
    for rec, res in iter_series(records, window, n_bands, shape, baseline,
                                centers, init, seed, yfunc, check_redchi):
        fits.append((rec, res))
        rows.extend(rows_for(rec, res))
    return rows, fits


def _cell(v):
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (float, np.floating)):
        return "" if not np.isfinite(v) else "%.10g" % float(v)
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    return "" if v is None else str(v)


def write_bandfit_csv(rows, path):
    """Write the series rows to a CSV with the `ROW_COLUMNS` header.
    NaN is a blank cell.  Returns the number of rows written."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(ROW_COLUMNS)
        for r in rows:
            w.writerow([_cell(r.get(k)) for k in ROW_COLUMNS])
    return len(rows)
