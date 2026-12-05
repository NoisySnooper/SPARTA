"""Ruby R1 fluorescence pressure scales (pure: no Tk, no matplotlib).

SPARTA reads pressure from the file name. This module turns a measured
ruby R1 line into a pressure, with a 1-sigma uncertainty, so the number in
the file name can be checked or replaced.

Scales (key: reference)

``"ruby2020"`` (default)
    G. Shen et al. (IPPS task group), "Toward an international practical
    pressure scale: A proposal
    for an IPPS ruby gauge (IPPS-Ruby2020)", High Pressure Research 40(3),
    299-314 (2020). doi:10.1080/08957959.2020.1791107

        P = A (dl/l0) [1 + B (dl/l0)],  A = 1870 +/- 10 GPa, B = 5.63 +/- 0.03

``"mao1986_hydro"``
    H. K. Mao, J. Xu and P. M. Bell, "Calibration of the ruby pressure
    gauge to 800 kbar under quasi-hydrostatic conditions", Journal of
    Geophysical Research 91(B5), 4673-4676 (1986).
    doi:10.1029/JB091iB05p04673

        P = (A/B) [(l/l0)^B - 1],  A = 1904 GPa, B = 7.665 (argon medium)

``"mao1978_nonhydro"``
    H. K. Mao, P. M. Bell, J. W. Shaner and D. J. Steinberg, "Specific
    volume measurements of Cu, Mo, Pd, and Ag and calibration of the ruby
    R1 fluorescence pressure gauge from 0.06 to 1 Mbar", Journal of
    Applied Physics 49, 3276-3283 (1978). doi:10.1063/1.325277
    (the non-hydrostatic "Mao-78" gauge)

        P = (A/B) [(l/l0)^B - 1],  A = 1904 GPa, B = 5

Calibrated ranges (``p_max_GPa``): Ruby2020 150 GPa (stated in the paper),
Mao 1986 80 GPa (calibration to 800 kbar), Mao 1978 100 GPa (0.06 to
1 Mbar), Dewaele 2008 not set. A pressure above the limit is still
returned; the provenance only flags it.

``"dewaele2008"``
    A. Dewaele, M. Torrent, P. Loubeyre and M. Mezouar, "Compression
    curves of transition metals in the Mbar range: Experiments and
    projector augmented-wave calculations", Physical Review B 78, 104102
    (2008). doi:10.1103/PhysRevB.78.104102

        P = (A/B) [(l/l0)^B - 1],  A = 1920 GPa, B = 9.61

Temperature correction of the R1 line
    D. D. Ragan, R. Gustavsen and D. Schiferl, "Calibration of the ruby R1
    and R2 fluorescence shifts as a function of temperature from 0 to
    600 K", Journal of Applied Physics 72, 5539-5544 (1992).
    doi:10.1063/1.351951

        nu_R1(T) = 14423 + 4.49e-2 T - 4.81e-4 T^2 + 3.71e-7 T^3  (cm-1)

    Only the DIFFERENCE nu(T) - nu(T_ref) is used, so whether the fit's
    wavenumbers are air or vacuum values cancels. Convention: the thermal
    shift of R1 (Ragan et al. 1992) is removed from the measured line
    before the pressure scale is applied, assuming the thermal shift does
    not depend on pressure (l0 is the line measured at T_ref).

Wavelengths are in nm and must all be air or all be vacuum values; every
scale uses the ratio l/l0 only. Wavenumbers are 1e7 / wavelength(nm).
"""

import math

__all__ = ["SCALES", "DEFAULT_SCALE", "DEFAULT_LAMBDA0_NM",
           "TEMP_CORRECTION", "ruby_pressure", "ruby_wavelength",
           "ruby_pressure_sigma", "r1_temperature_shift_nm",
           "corrected_wavelength", "pressure_from_r1",
           "nm_to_wavenumber", "wavenumber_to_nm", "scale_keys",
           "scale_label"]

#: Typical ambient R1 position (nm). A default only: measure your own ruby.
DEFAULT_LAMBDA0_NM = 694.25
DEFAULT_SCALE = "ruby2020"

# kind "quadratic": P = A y (1 + B y), y = (l - l0) / l0
# kind "mao":       P = (A / B) ((l / l0)^B - 1)
# sigma_A / sigma_B are the coefficient uncertainties stated in the paper;
# None means the paper's coefficients are used with no stated uncertainty,
# and the caller is told the scale part of the error bar is missing.
# p_max_GPa is the top of the calibrated range (None: not set); it is
# reported, never enforced.
SCALES = {
    "ruby2020": {
        "label": "Ruby2020 (Shen et al. 2020)",
        "kind": "quadratic",
        "A": 1870.0, "B": 5.63,
        "sigma_A": 10.0, "sigma_B": 0.03,
        "p_max_GPa": 150.0,
        "citation": ("Shen et al., High Pressure Research 40, 299-314 "
                     "(2020)"),
        "doi": "10.1080/08957959.2020.1791107",
    },
    "dewaele2008": {
        "label": "Dewaele et al. 2008",
        "kind": "mao",
        "A": 1920.0, "B": 9.61,
        "sigma_A": None, "sigma_B": None,
        "p_max_GPa": None,
        "citation": "Dewaele et al., Phys. Rev. B 78, 104102 (2008)",
        "doi": "10.1103/PhysRevB.78.104102",
    },
    "mao1986_hydro": {
        "label": "Mao et al. 1986, quasi-hydrostatic",
        "kind": "mao",
        "A": 1904.0, "B": 7.665,
        "sigma_A": None, "sigma_B": None,
        "p_max_GPa": 80.0,
        "citation": "Mao, Xu and Bell, J. Geophys. Res. 91, 4673-4676 (1986)",
        "doi": "10.1029/JB091iB05p04673",
    },
    "mao1978_nonhydro": {
        "label": "Mao et al. 1978, non-hydrostatic",
        "kind": "mao",
        "A": 1904.0, "B": 5.0,
        "sigma_A": None, "sigma_B": None,
        "p_max_GPa": 100.0,
        "citation": ("Mao, Bell, Shaner and Steinberg, J. Appl. Phys. 49, "
                     "3276-3283 (1978)"),
        "doi": "10.1063/1.325277",
    },
}

# Ragan, Gustavsen and Schiferl 1992 (see module docstring)
TEMP_CORRECTION = {
    "label": "Ragan et al. 1992",
    "coeffs_cm1": (14423.0, 4.49e-2, -4.81e-4, 3.71e-7),
    "t_min_K": 15.0, "t_max_K": 600.0,
    "t_ref_K": 298.0,
    "citation": "Ragan, Gustavsen and Schiferl, J. Appl. Phys. 72, "
                "5539-5544 (1992)",
    "doi": "10.1063/1.351951",
}


# ------------------------------------------------------------ helpers ---
def _num(x, name):
    """A finite float, or ValueError naming the argument."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ValueError("%s must be a number" % name)
    if not math.isfinite(v):
        raise ValueError("%s must be finite" % name)
    return v


def _pos(x, name):
    v = _num(x, name)
    if v <= 0.0:
        raise ValueError("%s must be positive" % name)
    return v


def _scale(scale):
    key = str(scale).strip().lower()
    if key not in SCALES:
        raise ValueError("unknown scale %r (choose from %s)"
                         % (scale, ", ".join(sorted(SCALES))))
    return key, SCALES[key]


def scale_keys():
    """Scale keys in display order, the default first."""
    return ["ruby2020", "dewaele2008", "mao1986_hydro", "mao1978_nonhydro"]


def scale_label(scale):
    return _scale(scale)[1]["label"]


def nm_to_wavenumber(lambda_nm):
    """Wavelength (nm) to wavenumber (cm-1)."""
    return 1.0e7 / _pos(lambda_nm, "lambda_nm")


def wavenumber_to_nm(nu_cm1):
    """Wavenumber (cm-1) to wavelength (nm)."""
    return 1.0e7 / _pos(nu_cm1, "nu_cm1")


# ------------------------------------------------------------- scales ---
def _p_and_grad(lam, lam0, s):
    """P and its partial derivatives (dP/dl, dP/dl0, dP/dA, dP/dB)."""
    A, B = s["A"], s["B"]
    if s["kind"] == "quadratic":
        y = (lam - lam0) / lam0
        p = A * y * (1.0 + B * y)
        dpdy = A * (1.0 + 2.0 * B * y)
        return (p, dpdy / lam0, -dpdy * lam / (lam0 * lam0),
                y * (1.0 + B * y), A * y * y)
    x = lam / lam0
    xb = x ** B
    p = (A / B) * (xb - 1.0)
    return (p, A * xb / lam,           # A x^(B-1) / l0 == A x^B / l
            -A * xb / lam0,
            (xb - 1.0) / B,
            A * (xb * math.log(x) / B - (xb - 1.0) / (B * B)))


def ruby_pressure(lambda_nm, lambda0_nm=DEFAULT_LAMBDA0_NM,
                  scale=DEFAULT_SCALE):
    """Pressure (GPa) from the R1 wavelength on the chosen scale.

    A line below lambda0 gives a small negative pressure, as the equations
    do; no clipping is applied."""
    lam = _pos(lambda_nm, "lambda_nm")
    lam0 = _pos(lambda0_nm, "lambda0_nm")
    return _p_and_grad(lam, lam0, _scale(scale)[1])[0]


def ruby_wavelength(pressure_GPa, lambda0_nm=DEFAULT_LAMBDA0_NM,
                    scale=DEFAULT_SCALE):
    """Inverse of ruby_pressure: the R1 wavelength (nm) at a pressure."""
    p = _num(pressure_GPa, "pressure_GPa")
    lam0 = _pos(lambda0_nm, "lambda0_nm")
    s = _scale(scale)[1]
    A, B = s["A"], s["B"]
    if s["kind"] == "quadratic":
        disc = 1.0 + 4.0 * B * p / A
        if disc < 0.0:
            raise ValueError("pressure below the scale's minimum")
        y = (math.sqrt(disc) - 1.0) / (2.0 * B)
        return lam0 * (1.0 + y)
    base = 1.0 + B * p / A
    if base <= 0.0:
        raise ValueError("pressure below the scale's minimum")
    return lam0 * base ** (1.0 / B)


def ruby_pressure_sigma(lambda_nm, sigma_lambda_nm=0.0,
                        lambda0_nm=DEFAULT_LAMBDA0_NM, sigma_lambda0_nm=0.0,
                        scale=DEFAULT_SCALE, include_scale=True):
    """Pressure and its 1-sigma uncertainty by first-order propagation.

    The wavelength terms and the scale coefficient terms are added in
    quadrature. The two Ruby2020 coefficient uncertainties (A and B) are
    treated as independent 1-sigma values. For a scale with no stated
    coefficient uncertainty the error bar covers the wavelength term only.

    Returns a dict: ``P``, ``sigma`` (total), ``sigma_wavelength``,
    ``sigma_scale`` (None when the scale states no uncertainty or
    include_scale is False) and ``scale_sigma_known``."""
    lam = _pos(lambda_nm, "lambda_nm")
    lam0 = _pos(lambda0_nm, "lambda0_nm")
    sl = abs(_num(sigma_lambda_nm, "sigma_lambda_nm"))
    sl0 = abs(_num(sigma_lambda0_nm, "sigma_lambda0_nm"))
    s = _scale(scale)[1]
    p, dl, dl0, da, db = _p_and_grad(lam, lam0, s)
    sw = math.hypot(dl * sl, dl0 * sl0)
    known = s["sigma_A"] is not None and s["sigma_B"] is not None
    ss = None
    if known and include_scale:
        ss = math.hypot(da * s["sigma_A"], db * s["sigma_B"])
    total = math.hypot(sw, ss) if ss is not None else sw
    return {"P": p, "sigma": total, "sigma_wavelength": sw,
            "sigma_scale": ss, "scale_sigma_known": known}


# -------------------------------------------------------- temperature ---
def _nu_r1(t):
    c0, c1, c2, c3 = TEMP_CORRECTION["coeffs_cm1"]
    return c0 + t * (c1 + t * (c2 + t * c3))


def r1_temperature_shift_nm(temperature_K, t_ref_K=None, lambda_nm=None,
                            allow_extrapolation=False):
    """How far the R1 line sits from its T_ref position at temperature T,
    at zero pressure (nm, positive = red shift on heating).

    The Ragan et al. (1992) wavenumber difference is converted to a
    wavelength difference at ``lambda_nm`` (default: the ambient line);
    dl = -l^2 dnu / 1e7 to first order, applied exactly here."""
    tc = TEMP_CORRECTION
    t = _pos(temperature_K, "temperature_K")
    tr = tc["t_ref_K"] if t_ref_K is None else _pos(t_ref_K, "t_ref_K")
    if not allow_extrapolation:
        for v, nm in ((t, "temperature_K"), (tr, "t_ref_K")):
            if v < tc["t_min_K"] or v > tc["t_max_K"]:
                raise ValueError(
                    "%s = %g K is outside the %g to %g K range of %s"
                    % (nm, v, tc["t_min_K"], tc["t_max_K"], tc["label"]))
    lam = (DEFAULT_LAMBDA0_NM if lambda_nm is None
           else _pos(lambda_nm, "lambda_nm"))
    nu_ref = 1.0e7 / lam
    nu_t = nu_ref + (_nu_r1(t) - _nu_r1(tr))
    return 1.0e7 / nu_t - lam


def corrected_wavelength(lambda_nm, temperature_K, t_ref_K=None,
                         allow_extrapolation=False):
    """The measured R1 line with the thermal shift removed, so it can be
    compared with a lambda0 measured at T_ref."""
    lam = _pos(lambda_nm, "lambda_nm")
    return lam - r1_temperature_shift_nm(temperature_K, t_ref_K, lam,
                                         allow_extrapolation)


def pressure_from_r1(lambda_nm, sigma_lambda_nm=0.0,
                     lambda0_nm=DEFAULT_LAMBDA0_NM, scale=DEFAULT_SCALE,
                     temperature_K=None, t_ref_K=None,
                     sigma_lambda0_nm=0.0):
    """The one call the dialog makes: pressure, sigma and provenance.

    ``temperature_K`` None means no temperature correction (lambda0 was
    measured at the sample's temperature). Otherwise the thermal shift of
    R1 (Ragan et al. 1992) is removed from the measured line before the
    pressure scale is applied, assuming the thermal shift does not depend
    on pressure. A pressure above the scale's calibrated range is returned
    and flagged in ``prov["above_calibrated_range"]``, never refused. Returns ``(P, sigma, prov)``;
    ``prov`` is a plain dict of everything needed to reproduce the number.
    Raises ValueError on any bad input."""
    key, s = _scale(scale)
    lam = _pos(lambda_nm, "lambda_nm")
    lam_used = lam
    shift = None
    tref = None
    if temperature_K is not None:
        tref = (TEMP_CORRECTION["t_ref_K"] if t_ref_K is None
                else _pos(t_ref_K, "t_ref_K"))
        shift = r1_temperature_shift_nm(temperature_K, tref, lam)
        lam_used = lam - shift
    r = ruby_pressure_sigma(lam_used, sigma_lambda_nm, lambda0_nm,
                            sigma_lambda0_nm, key)
    prov = {
        "method": "ruby R1 fluorescence",
        "scale": key,
        "scale_label": s["label"],
        "scale_citation": s["citation"],
        "scale_doi": s["doi"],
        "A_GPa": s["A"], "B": s["B"],
        "lambda_nm": lam,
        "sigma_lambda_nm": abs(float(sigma_lambda_nm)),
        "lambda0_nm": float(lambda0_nm),
        "sigma_lambda0_nm": abs(float(sigma_lambda0_nm)),
        "temperature_K": (None if temperature_K is None
                          else float(temperature_K)),
        "t_ref_K": tref,
        "temperature_shift_nm": shift,
        "lambda_corrected_nm": lam_used,
        "temperature_citation": (None if temperature_K is None else
                                 TEMP_CORRECTION["citation"]),
        "temperature_doi": (None if temperature_K is None else
                            TEMP_CORRECTION["doi"]),
        "pressure_GPa": r["P"],
        "sigma_GPa": r["sigma"],
        "sigma_wavelength_GPa": r["sigma_wavelength"],
        "sigma_scale_GPa": r["sigma_scale"],
        "scale_sigma_included": r["sigma_scale"] is not None,
        "p_max_GPa": s["p_max_GPa"],
        "above_calibrated_range": (s["p_max_GPa"] is not None
                                   and r["P"] > s["p_max_GPa"]),
    }
    return r["P"], r["sigma"], prov
