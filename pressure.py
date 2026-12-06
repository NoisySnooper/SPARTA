"""Pressure gauges for the diamond-anvil cell (pure: no Tk, no matplotlib).

SPARTA reads pressure from the file name. This module turns a measured
gauge line (ruby R1, Sm:YAG, Sm:SrB4O7, the diamond anvil Raman edge or
the Raman peak of a diamond in the chamber) into a pressure, with a
1-sigma uncertainty, so the number in the file name can be checked or
replaced. The gauge set and the second ruby temperature method follow the
GSECARS online calculator,
https://millenia.cars.aps.anl.gov/gsecars/ruby/ruby.htm

Nhan Ta / Lee Lab

Ruby R1 scales (key: reference)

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

Temperature correction, second method (``temp_method="gsecars"``)
    S. Rekhi, L. S. Dubrovinsky and S. K. Saxena, High Temperatures-High
    Pressures 31, 299-305 (1999). doi:10.1068/htrt161

    As the GSECARS calculator applies it (T sample, T_ref the temperature
    of the zero-pressure line, dT = T - T_ref; Mao-type scales only):

        T >= 298 K:  A' = A + 0.46299 dT
                     l0' = l0 + 0.0060823 dT + 1.0264e-6 dT^2
                     P = (A'/B) [(l/l0')^B - 1]
        80 < T < 298 K:  l' = l + 3.547e-5 - 6.8259498e-3 d
                              - 4.6231e-6 d^2 + 3.37e-8 d^3,  d = T - 298
        T <= 80 K:   l' = l + 0.92

    Below 298 K only the measured line moves and T_ref is not used (the
    zero-pressure line is taken as a 298 K value), so any ruby scale works.

Other gauges (``pressure_from_gauge``; l in nm, nu in cm-1)

``"smyag"`` Sm:YAG fluorescence, l0 = 617.77 nm
    ``"trots2013_y1"`` (default) and ``"trots2013_y2"``: D. M. Trots et
    al., J. Geophys. Res. Solid Earth 118, 5805-5813 (2013).
    doi:10.1002/2013JB010519

        Y1: P = 471.763 [1 - (l/l0)^-4.43]
        Y2: P = -167.6349 [(l/l0)^-15.38 - 1]

    ``"hess1992_y1"``: N. J. Hess and D. Schiferl, J. Appl. Phys. 71,
    2082-2086 (1992). doi:10.1063/1.351158

        P = -0.12204 (nu - nu0),  nu = 1e7 / l

``"smborate"`` Sm:SrB4O7 fluorescence, l0 = 685.51 nm

        P = c1 d (1 + c2 d) / (1 + c3 d),  d = l - l0

    ``"rashchenko2015"`` (default) c = (4.20, 0.02, 0.036): Rashchenko,
    Kurnosov, Dubrovinsky and Litasov, J. Appl. Phys. 117, 145902 (2015).
    doi:10.1063/1.4918304
    ``"jing2013_nonhydro"`` c = (3.953, 0.0044, 0.012): Jing et al.,
    J. Appl. Phys. 113, 023507 (2013). doi:10.1063/1.4774113
    ``"datchi1997"`` c = (4.032, 0.00929, 0.0232): Datchi, LeToullec and
    Loubeyre, J. Appl. Phys. 81, 3333-3339 (1997). doi:10.1063/1.365025

``"diamond_edge"`` diamond anvil Raman edge, nu0 = 1334 cm-1
    ``"akahama2006"``: Akahama and Kawamura, J. Appl. Phys. 100, 043516
    (2006). doi:10.1063/1.2335683

        P = K0 y [1 + (K0' - 1) y / 2],  y = (nu - nu0) / nu0,
        K0 = 547 GPa, K0' = 3.75  (calibrated to 310 GPa)

``"diamond_raman"`` Raman peak of a diamond in the chamber, nu0 = 1333 cm-1
    ``"dubrovinskaia2010"``: Dubrovinskaia, Dubrovinsky, Caracas and
    Hanfland, Appl. Phys. Lett. 97, 251903 (2010). doi:10.1063/1.3529454

        nu - nu0 = 2.61 P - 0.00275 P^2  (solved for P; to 270 GPa)

None of the non-ruby scales states a coefficient uncertainty, so their
error bar is the position part only.

Wavelengths are in nm and must all be air or all be vacuum values; every
scale uses the ratio l/l0 only. Wavenumbers are 1e7 / wavelength(nm).
"""

import math

__all__ = ["SCALES", "DEFAULT_SCALE", "DEFAULT_LAMBDA0_NM",
           "TEMP_CORRECTION", "ruby_pressure", "ruby_wavelength",
           "ruby_pressure_sigma", "r1_temperature_shift_nm",
           "corrected_wavelength", "pressure_from_r1",
           "nm_to_wavenumber", "wavenumber_to_nm", "scale_keys",
           "scale_label", "GAUGES", "GAUGE_SCALES", "DEFAULT_GAUGE",
           "gauge_keys", "gauge_label", "gauge_scales",
           "gauge_default_scale", "gauge_scale_label", "TEMP_METHODS",
           "DEFAULT_TEMP_METHOD", "GSECARS_TEMP", "temp_method_keys",
           "temp_method_label", "pressure_from_gauge", "gauge_position"]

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

# Rekhi, Dubrovinsky and Saxena 1999 as the GSECARS calculator applies it
# (see module docstring). Coefficients exactly as that page writes them.
GSECARS_TEMP = {
    "label": "Rekhi et al. 1999 (GSECARS)",
    "k_A": 0.46299, "k_l1": 0.0060823, "k_l2": 0.0000010264,
    "t_low_K": 80.0, "low_shift_nm": 0.92,
    "t_room_K": 298.0,
    "poly": (0.00003547, 0.0068259498, 0.0000046231, -0.0000000337),
    # the A and l0 correction is defined for the Mao-type form only
    "rekhi_scales": ("dewaele2008", "mao1986_hydro", "mao1978_nonhydro"),
    "citation": ("Rekhi, Dubrovinsky and Saxena, High Temp. - High Press. "
                 "31, 299-305 (1999)"),
    "doi": "10.1068/htrt161",
}

DEFAULT_TEMP_METHOD = "ragan1992"
TEMP_METHODS = {
    "ragan1992": {"label": TEMP_CORRECTION["label"],
                  "citation": TEMP_CORRECTION["citation"],
                  "doi": TEMP_CORRECTION["doi"]},
    "gsecars": {"label": GSECARS_TEMP["label"],
                "citation": GSECARS_TEMP["citation"],
                "doi": GSECARS_TEMP["doi"]},
}

# Non-ruby scales. kind and coefficients:
#   "power":    P = a (1 - (l/l0)^n)                 (a, n)
#   "hess":     P = k (1e7/l - 1e7/l0)               (k,)
#   "borate":   P = c1 d (1 + c2 d) / (1 + c3 d)     (c1, c2, c3), d = l - l0
#   "akahama":  P = K0 y (1 + (K0p - 1) y / 2)       (K0, K0p), y = (nu-nu0)/nu0
#   "dubrov":   nu - nu0 = b P + a P^2, solved for P (a, b)
# Y2 is written P = 167.6349 (1 - x^-15.38), the page's
# -167.6349 (x^-15.38 - 1) rearranged.
GAUGE_SCALES = {
    "trots2013_y1": {
        "label": "Trots et al. 2013, Y1 band", "kind": "power",
        "coeffs": (471.763, -4.43), "p_max_GPa": None,
        "citation": ("Trots et al., J. Geophys. Res. Solid Earth 118, "
                     "5805-5813 (2013)"),
        "doi": "10.1002/2013JB010519"},
    "trots2013_y2": {
        "label": "Trots et al. 2013, Y2 band", "kind": "power",
        "coeffs": (167.6349, -15.38), "p_max_GPa": None,
        "citation": ("Trots et al., J. Geophys. Res. Solid Earth 118, "
                     "5805-5813 (2013)"),
        "doi": "10.1002/2013JB010519"},
    "hess1992_y1": {
        "label": "Hess and Schiferl 1992, Y1 band", "kind": "hess",
        "coeffs": (-0.12204,), "p_max_GPa": None,
        "citation": "Hess and Schiferl, J. Appl. Phys. 71, 2082-2086 (1992)",
        "doi": "10.1063/1.351158"},
    "rashchenko2015": {
        "label": "Rashchenko et al. 2015", "kind": "borate",
        "coeffs": (4.20, 0.02, 0.036), "p_max_GPa": None,
        "citation": ("Rashchenko, Kurnosov, Dubrovinsky and Litasov, "
                     "J. Appl. Phys. 117, 145902 (2015)"),
        "doi": "10.1063/1.4918304"},
    "jing2013_nonhydro": {
        "label": "Jing et al. 2013, non-hydrostatic", "kind": "borate",
        "coeffs": (3.953, 0.0044, 0.012), "p_max_GPa": None,
        "citation": "Jing et al., J. Appl. Phys. 113, 023507 (2013)",
        "doi": "10.1063/1.4774113"},
    "datchi1997": {
        "label": "Datchi et al. 1997", "kind": "borate",
        "coeffs": (4.032, 0.00929, 0.0232), "p_max_GPa": None,
        "citation": ("Datchi, LeToullec and Loubeyre, J. Appl. Phys. 81, "
                     "3333-3339 (1997)"),
        "doi": "10.1063/1.365025"},
    "akahama2006": {
        "label": "Akahama and Kawamura 2006", "kind": "akahama",
        "coeffs": (547.0, 3.75), "p_max_GPa": 310.0,
        "citation": "Akahama and Kawamura, J. Appl. Phys. 100, 043516 (2006)",
        "doi": "10.1063/1.2335683"},
    "dubrovinskaia2010": {
        "label": "Dubrovinskaia et al. 2010", "kind": "dubrov",
        "coeffs": (-0.00275, 2.61), "p_max_GPa": 270.0,
        "citation": ("Dubrovinskaia, Dubrovinsky, Caracas and Hanfland, "
                     "Appl. Phys. Lett. 97, 251903 (2010)"),
        "doi": "10.1063/1.3529454"},
}

DEFAULT_GAUGE = "ruby"
# measured / zero: the dialog's row labels; short / word: the notes line
GAUGES = {
    "ruby": {
        "label": "Ruby R1 fluorescence", "unit": "nm",
        "position0": DEFAULT_LAMBDA0_NM, "method": "ruby R1 fluorescence",
        "measured": "R1 wavelength", "zero": "Zero-pressure R1",
        "short": "Ruby", "word": "R1",
        "scales": ["ruby2020", "dewaele2008", "mao1986_hydro",
                   "mao1978_nonhydro"]},
    "smyag": {
        "label": "Sm:YAG fluorescence", "unit": "nm",
        "position0": 617.77, "method": "Sm:YAG fluorescence",
        "measured": "Line wavelength", "zero": "Zero-pressure line",
        "short": "Sm:YAG", "word": "line",
        "scales": ["trots2013_y1", "trots2013_y2", "hess1992_y1"]},
    "smborate": {
        "label": "Sm:SrB4O7 fluorescence", "unit": "nm",
        "position0": 685.51, "method": "Sm:SrB4O7 fluorescence",
        "measured": "Line wavelength", "zero": "Zero-pressure line",
        "short": "Sm:SrB4O7", "word": "line",
        "scales": ["rashchenko2015", "jing2013_nonhydro", "datchi1997"]},
    "diamond_edge": {
        "label": "Diamond anvil Raman edge", "unit": "cm-1",
        "position0": 1334.0, "method": "diamond anvil Raman edge",
        "measured": "Raman edge", "zero": "Zero-pressure edge",
        "short": "Diamond anvil Raman edge", "word": "edge",
        "scales": ["akahama2006"]},
    "diamond_raman": {
        "label": "Diamond Raman (in the chamber)", "unit": "cm-1",
        "position0": 1333.0, "method": "diamond Raman (in the chamber)",
        "measured": "Raman peak", "zero": "Zero-pressure peak",
        "short": "Diamond Raman", "word": "peak",
        "scales": ["dubrovinskaia2010"]},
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


def temp_method_keys():
    """Ruby temperature-correction methods in display order, default first."""
    return ["ragan1992", "gsecars"]


def temp_method_label(method):
    return TEMP_METHODS[_temp_method(method)]["label"]


def _temp_method(method):
    key = (DEFAULT_TEMP_METHOD if method is None
           else str(method).strip().lower())
    if key not in TEMP_METHODS:
        raise ValueError("unknown temperature method %r (choose from %s)"
                         % (method, ", ".join(temp_method_keys())))
    return key


def _gsecars(lam, lam0, key, s, temperature_K, t_ref_K):
    """The GSECARS ruby temperature correction (see module docstring).

    Returns (P, dP/dl, dP/dl0, info) with info holding the corrected
    values. The arithmetic follows the page's own expressions."""
    g = GSECARS_TEMP
    t = _pos(temperature_K, "temperature_K")
    tref = g["t_room_K"] if t_ref_K is None else _pos(t_ref_K, "t_ref_K")
    A, B = s["A"], s["B"]
    dT = t - tref
    a_used, l0_used, lam_used = A, lam0, lam
    shift = None
    if t <= g["t_low_K"]:
        branch = "low"
        lam_used = lam + g["low_shift_nm"]
        shift = lam - lam_used
    elif t < g["t_room_K"]:
        branch = "poly"
        c0, c1, c2, c3 = g["poly"]
        d = t - g["t_room_K"]
        corr3 = (d ** 3) * c3
        corr2 = (d ** 2) * c2
        corr1 = d * c1
        lam_used = lam + c0 - corr1 - corr2 - corr3
        shift = lam - lam_used
    else:
        branch = "rekhi"
        if dT != 0.0 and key not in g["rekhi_scales"]:
            raise ValueError(
                "%s above 298 K corrects A and the zero-pressure line of a "
                "Dewaele or Mao scale; "
                "pick a Dewaele or Mao scale, or the %s correction"
                % (g["label"], TEMP_CORRECTION["label"]))
        a_used = A + (g["k_A"] * (t - tref))
        l0_used = lam0 + (g["k_l1"] * (t - tref)) \
            + (g["k_l2"] * ((t - tref) * (t - tref)))
    s_used = dict(s)
    s_used["A"] = a_used
    _p, dl, dl0, _da, _db = _p_and_grad(lam_used, l0_used, s_used)
    if s["kind"] == "mao":
        rat = (lam_used / l0_used) ** B
        p = (a_used / B) * rat - (a_used / B)
    else:
        p = _p
    info = {"branch": branch, "t_ref_K": tref, "dT_K": dT,
            "A_GPa_used": a_used, "lambda0_used_nm": l0_used,
            "lambda_corrected_nm": lam_used, "temperature_shift_nm": shift,
            "t_ref_ignored": t < g["t_room_K"] and tref != g["t_room_K"]}
    return p, dl, dl0, info


def pressure_from_r1(lambda_nm, sigma_lambda_nm=0.0,
                     lambda0_nm=DEFAULT_LAMBDA0_NM, scale=DEFAULT_SCALE,
                     temperature_K=None, t_ref_K=None,
                     sigma_lambda0_nm=0.0, temp_method=None):
    """The one ruby call: pressure, sigma and provenance.

    ``temperature_K`` None means no temperature correction (lambda0 was
    measured at the sample's temperature). Otherwise ``temp_method``
    picks the correction: ``"ragan1992"`` (default, also for None) removes
    the thermal shift of R1 (Ragan et al. 1992) from the measured line
    before the pressure scale is applied, assuming the thermal shift does
    not depend on pressure; ``"gsecars"`` applies the GSECARS calculator's
    form (module docstring). A pressure above the scale's calibrated range
    is returned and flagged in ``prov["above_calibrated_range"]``, never
    refused. Returns ``(P, sigma, prov)``; ``prov`` is a plain dict of
    everything needed to reproduce the number. Raises ValueError on any
    bad input."""
    key, s = _scale(scale)
    method = _temp_method(temp_method)
    lam = _pos(lambda_nm, "lambda_nm")
    lam_used = lam
    shift = None
    tref = None
    info = None
    if temperature_K is not None and method == "gsecars":
        lam0 = _pos(lambda0_nm, "lambda0_nm")
        sl = abs(_num(sigma_lambda_nm, "sigma_lambda_nm"))
        sl0 = abs(_num(sigma_lambda0_nm, "sigma_lambda0_nm"))
        p, dl, dl0, info = _gsecars(lam, lam0, key, s, temperature_K,
                                    t_ref_K)
        sw = math.hypot(dl * sl, dl0 * sl0)
        r = {"P": p, "sigma": sw, "sigma_wavelength": sw,
             "sigma_scale": None}
        tref = info["t_ref_K"]
        shift = info["temperature_shift_nm"]
        lam_used = info["lambda_corrected_nm"]
        tc = GSECARS_TEMP
    else:
        if temperature_K is not None:
            tref = (TEMP_CORRECTION["t_ref_K"] if t_ref_K is None
                    else _pos(t_ref_K, "t_ref_K"))
            shift = r1_temperature_shift_nm(temperature_K, tref, lam)
            lam_used = lam - shift
        r = ruby_pressure_sigma(lam_used, sigma_lambda_nm, lambda0_nm,
                                sigma_lambda0_nm, key)
        tc = TEMP_CORRECTION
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
                                 tc["citation"]),
        "temperature_doi": (None if temperature_K is None else tc["doi"]),
        "temp_method": method,
        "temp_method_label": TEMP_METHODS[method]["label"],
        "A_GPa_used": info["A_GPa_used"] if info else s["A"],
        "lambda0_used_nm": (info["lambda0_used_nm"] if info
                            else float(lambda0_nm)),
        "gsecars_branch": info["branch"] if info else None,
        "t_ref_ignored": bool(info and info["t_ref_ignored"]),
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


# ------------------------------------------------------------- gauges ---
def gauge_keys():
    """Gauge keys in display order, ruby first."""
    return ["ruby", "smyag", "smborate", "diamond_edge", "diamond_raman"]


def _gauge(gauge):
    key = (DEFAULT_GAUGE if gauge is None
           else str(gauge).strip().lower())
    if key not in GAUGES:
        raise ValueError("unknown gauge %r (choose from %s)"
                         % (gauge, ", ".join(gauge_keys())))
    return key, GAUGES[key]


def gauge_label(gauge):
    return _gauge(gauge)[1]["label"]


def gauge_scales(gauge):
    """The gauge's scale keys in display order, the default first."""
    return list(_gauge(gauge)[1]["scales"])


def gauge_default_scale(gauge):
    return gauge_scales(gauge)[0]


def _gauge_scale(gkey, g, scale):
    key = (g["scales"][0] if scale is None
           else str(scale).strip().lower())
    if key not in g["scales"]:
        raise ValueError("scale %r is not a %s scale (choose from %s)"
                         % (scale, g["label"], ", ".join(g["scales"])))
    return key, (SCALES[key] if gkey == "ruby" else GAUGE_SCALES[key])


def gauge_scale_label(gauge, scale=None):
    gkey, g = _gauge(gauge)
    return _gauge_scale(gkey, g, scale)[1]["label"]


def _gauge_p_and_grad(x, x0, s):
    """P and (dP/dx, dP/dx0) for a non-ruby scale, the page's arithmetic."""
    kind, c = s["kind"], s["coeffs"]
    if kind == "power":
        a, n = c
        xn = (x / x0) ** n
        return a * (1.0 - xn), -a * n * xn / x, a * n * xn / x0
    if kind == "hess":
        k = c[0]
        return (k * (1.0e7 / x - 1.0e7 / x0), -k * 1.0e7 / (x * x),
                k * 1.0e7 / (x0 * x0))
    if kind == "borate":
        c1, c2, c3 = c
        d = x - x0
        den = 1.0 + c3 * d
        if den == 0.0:
            raise ValueError("the line sits at the scale's pole")
        p = d * c1 * ((1.0 + c2 * d) / den)
        dp = c1 * ((1.0 + 2.0 * c2 * d) * den
                   - c3 * d * (1.0 + c2 * d)) / (den * den)
        return p, dp, -dp
    if kind == "akahama":
        k0, k0p = c
        p = (k0 * (x - x0) / x0) * (1.0 + 0.5 * (k0p - 1.0) * (x - x0) / x0)
        y = (x - x0) / x0
        dpdy = k0 * (1.0 + (k0p - 1.0) * y)
        return p, dpdy / x0, -dpdy * x / (x0 * x0)
    if kind == "dubrov":
        a, b = c
        cc = x0 - x
        disc = b * b - (4.0 * a * cc)
        if disc < 0.0:
            raise ValueError(
                "the Raman peak is beyond the top of this scale: no "
                "pressure gives a shift of %.1f cm-1 (the largest is "
                "about %.1f cm-1)" % (x - x0, -b * b / (4.0 * a)))
        rd = disc ** 0.5
        p = (-b + rd) / (2.0 * a)
        inv = (1.0 / rd) if rd > 0.0 else float("inf")
        return p, inv, -inv
    raise ValueError("unknown scale kind %r" % kind)


def _term(deriv, sigma):
    return 0.0 if sigma == 0.0 else abs(deriv * sigma)


def pressure_from_gauge(gauge, position, sigma_position=0.0, position0=None,
                        scale=None, temperature_K=None, t_ref_K=None,
                        temp_method=None, sigma_position0=0.0):
    """Pressure, 1-sigma and provenance for any gauge.

    ``position`` and ``position0`` are in the gauge's unit (nm for ruby,
    Sm:YAG and Sm:SrB4O7; cm-1 for the diamond gauges); ``position0``
    None takes the gauge's typical zero-pressure value. ``scale`` None
    takes the gauge's default scale. Temperature arguments apply to ruby
    only. The 1-sigma combines the measured and zero-pressure position
    terms in quadrature (and, for Ruby2020, the scale coefficients).
    Returns ``(P, sigma, prov)``; raises ValueError on any bad input."""
    gkey, g = _gauge(gauge)
    skey, s = _gauge_scale(gkey, g, scale)
    x = _pos(position, "position")
    x0 = (g["position0"] if position0 is None
          else _pos(position0, "position0"))
    sx = abs(_num(sigma_position, "sigma_position"))
    sx0 = abs(_num(sigma_position0, "sigma_position0"))
    if gkey == "ruby":
        p, sig, prov = pressure_from_r1(x, sx, x0, skey, temperature_K,
                                        t_ref_K, sx0, temp_method)
    else:
        if (temperature_K is not None or t_ref_K is not None
                or temp_method is not None):
            raise ValueError("%s has no temperature correction here"
                             % g["label"])
        p, dx, dx0 = _gauge_p_and_grad(x, x0, s)
        sig = math.hypot(_term(dx, sx), _term(dx0, sx0))
        prov = {
            "method": g["method"],
            "scale": skey,
            "scale_label": s["label"],
            "scale_citation": s["citation"],
            "scale_doi": s["doi"],
            "pressure_GPa": p,
            "sigma_GPa": sig,
            "sigma_wavelength_GPa": sig,
            "sigma_scale_GPa": None,
            "scale_sigma_included": False,
            "p_max_GPa": s["p_max_GPa"],
            "above_calibrated_range": (s["p_max_GPa"] is not None
                                       and p > s["p_max_GPa"]),
            "temperature_K": None,
            "temperature_shift_nm": None,
        }
    prov.update({
        "gauge": gkey, "gauge_label": g["label"],
        "gauge_short": g["short"], "position_word": g["word"],
        "unit": g["unit"], "position": x, "sigma_position": sx,
        "position0": x0, "sigma_position0": sx0,
    })
    return p, sig, prov


def gauge_position(gauge, pressure_GPa, position0=None, scale=None):
    """Inverse of the scale: the gauge position (its unit) at a pressure."""
    gkey, g = _gauge(gauge)
    skey, s = _gauge_scale(gkey, g, scale)
    p = _num(pressure_GPa, "pressure_GPa")
    x0 = (g["position0"] if position0 is None
          else _pos(position0, "position0"))
    if gkey == "ruby":
        return ruby_wavelength(p, x0, skey)
    kind, c = s["kind"], s["coeffs"]
    if kind == "power":
        a, n = c
        base = 1.0 - p / a
        if base <= 0.0:
            raise ValueError("pressure above the scale's maximum")
        return x0 * base ** (1.0 / n)
    if kind == "hess":
        nu = 1.0e7 / x0 + p / c[0]
        if nu <= 0.0:
            raise ValueError("pressure beyond the scale's range")
        return 1.0e7 / nu
    if kind == "borate":
        c1, c2, c3 = c
        q = c1 - p * c3
        disc = q * q + 4.0 * c1 * c2 * p
        if disc < 0.0:
            raise ValueError("pressure below the scale's minimum")
        r = math.sqrt(disc)
        d = (2.0 * p / (q + r)) if q > 0.0 else (-q + r) / (2.0 * c1 * c2)
        return x0 + d
    if kind == "akahama":
        k0, k0p = c
        h = 0.5 * (k0p - 1.0)
        disc = k0 * k0 + 4.0 * k0 * h * p
        if disc < 0.0:
            raise ValueError("pressure below the scale's minimum")
        y = 2.0 * p / (k0 + math.sqrt(disc))
        return x0 * (1.0 + y)
    a, b = c                                   # "dubrov"
    return x0 + b * p + a * p * p
