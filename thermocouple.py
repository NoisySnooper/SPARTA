"""Thermocouple voltage to temperature (pure: no Tk, no numpy).

Turns the voltage of a type S, R or B thermocouple into a temperature, with
cold-junction compensation, so a heated-cell temperature can be read off
the meter and carried into the ruby temperature correction. The type set
and the cold-junction handling follow the thermocouple part of the GSECARS
online calculator, https://millenia.cars.aps.anl.gov/gsecars/ruby/ruby.htm

Nhan Ta / Lee Lab, Dec 2026.

Reference for the coefficients (the NIST ITS-90 inverse functions):
G. W. Burns, M. G. Scroger, G. F. Strouse, M. C. Croarkin and
W. F. Guthrie, "Temperature-Electromotive Force Reference Functions and
Tables for the Letter-Designated Thermocouple Types Based on the ITS-90",
NIST Monograph 175 (1993).

Inverse functions
-----------------
Each type has two to four voltage ranges. In each range

    T (C) = sum_i k_i * V^i,   V in mV, i = 0 .. 10,

with the coefficients, the range limits and the stated error (C) exactly
as the GSECARS page has them (``BLOCKS``). The values are exact with the
cold junction at 0 C.

Range boundaries. The page's conditions are strict (``V < 1.874`` for the
first type S range, ``V > 1.874 and V < 11.95`` for the second), so a
voltage exactly on a boundary matches no range there and the page keeps
whatever coefficients it loaded last (those of the lowest range, from its
cold-junction search), which is right only at the first boundary. Here a
range owns its upper boundary: a voltage exactly on a boundary uses the
range BELOW it. The two neighbouring polynomials agree there to well under
0.1 C. The lowest range also takes every voltage under it and the highest
every voltage above it, as on the page; ``convert`` adds a note when the
voltage lies outside the type's fitted range (``FIT_RANGE_MV``, the NIST
limits).

Cold junction
-------------
The meter reads the voltage between the hot junction and the cold junction
(the reference end). The page adds to the measured voltage the EMF at
which the type's LOWEST-range polynomial returns the cold-junction
temperature. It finds that EMF by stepping V upward from 0 in 0.0001 mV
steps and stopping one step past the closest approach, so its value lies
up to two steps (0.0002 mV) above the root. ``cold_junction_emf`` finds
the same root by bisection on that polynomial; the two give temperatures
that agree to well within 0.05 C over the page's valid range.

* When the polynomial at V = 0 already reaches the cold-junction
  temperature the EMF is 0. For type B that is every cold junction below
  about 98 C (its lowest polynomial starts at 98.4 C): type B is almost
  insensitive to the cold-junction temperature, and only works above about
  90 C.
* Types S and R pass through 0 C at 0 mV. A cold junction below 0 C has a
  negative EMF, which the page's upward scan cannot reach; here the root
  is found on the negative side as well (the lowest range is fitted down
  to -50 C).
* The page's correction is valid up to a 250 C cold junction, the top of
  the lowest range for S and R (type R's lowest range ends at 249.95 C, so
  up to 250 C its polynomial is followed a little past its boundary, as
  the page does). Above 250 C the lowest polynomial no longer applies, so
  the root is found on the full piecewise function instead and
  ``convert`` adds a note.
"""

import math

#: The types, in menu order.
TYPES = ("S", "R", "B")

#: Menu labels.
TYPE_LABELS = {
    "S": "Type S (Pt-10% Rh / Pt)",
    "R": "Type R (Pt-13% Rh / Pt)",
    "B": "Type B (Pt-30% Rh / Pt-6% Rh)",
}

#: The fitted voltage range of each type, mV (NIST Monograph 175).
FIT_RANGE_MV = {
    "S": (-0.235, 18.693),
    "R": (-0.226, 21.103),
    "B": (0.291, 13.820),
}

#: The cold-junction correction is valid up to this temperature, C.
CJ_VALID_MAX_C = 250.0

#: Type B works only above about this temperature, C.
TYPE_B_MIN_C = 90.0

# One range: (upper boundary in mV or None for the top range, k0..k10,
# stated error in C). Ranges run upward; each owns its upper boundary.
BLOCKS = {
    "S": (
        (1.874,
         (0.00000000E+00, 1.84949460E+02, -8.00504062E+01, 1.02237430E+02,
          -1.52248592E+02, 1.88821343E+02, -1.59085941E+02, 8.23027880E+01,
          -2.34181944E+01, 2.79786260E+00, 0.00000000E+00),
         0.02),
        (11.95,
         (1.29150718E+01, 1.46629886E+02, -1.53471340E+01, 3.14594597E+00,
          -4.16325784E-01, 3.18796377E-02, -1.29163750E-03, 2.18347509E-05,
          -1.44737951E-07, 8.21127213E-09, 0.00000000E+00),
         0.01),
        (17.536,
         (-8.08780112E+01, 1.62157310E+02, -8.53686945E+00, 4.71968698E-01,
          -1.44169367E-02, 2.08161889E-04, 0.0, 0.0, 0.0, 0.0, 0.0),
         0.0002),
        (None,
         (5.33387513E+04, -1.23589230E+04, 1.09265761E+03, -4.26569369E+01,
          6.24720542E-01, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
         0.002),
    ),
    "R": (
        (1.923,
         (0.00000000E+00, 1.88913800E+02, -9.38352900E+01, 1.30686190E+02,
          -2.27035800E+02, 3.51456590E+02, -3.89539000E+02, 2.82394710E+02,
          -1.26072810E+02, 3.13536110E+01, -3.31877690E+00),
         0.02),
        (13.228,
         (1.33458451E+01, 1.47264457E+02, -1.84402484E+01, 4.03112973E+00,
          -6.24942836E-01, 6.46841205E-02, -4.45875043E-03, 1.99471015E-04,
          -5.31340179E-06, 6.48197622E-08, 0.00000000E+00),
         0.005),
        (19.739,
         (-8.19959942E+01, 1.55396204E+02, -8.34219766E+00, 4.27943355E-01,
          -1.19157791E-02, 1.49229009E-04, 0.0, 0.0, 0.0, 0.0, 0.0),
         0.0005),
        (None,
         (3.40617784E+04, -7.02372917E+03, 5.58290381E+02, -1.95239464E+01,
          2.56074023E-01, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
         0.001),
    ),
    "B": (
        (2.431,
         (9.84233210E+01, 6.99715000E+02, -8.47653040E+02, 1.00526440E+03,
          -8.33459520E+02, 4.55085420E+02, -1.55230370E+02, 2.98867500E+01,
          -2.47428600E+00, 0.0, 0.0),
         0.03),
        (None,
         (2.13150710E+02, 2.85105040E+02, -5.27428870E+01, 9.91608040E+00,
          -1.29653030E+00, 1.11958700E-01, -6.06251990E-03, 1.86616960E-04,
          -2.48785850E-06, 0.0, 0.0),
         0.02),
    ),
}


def _type(tc_type):
    """'S', 'R' or 'B' from 's', 'Type S' or a menu label."""
    if not isinstance(tc_type, str):
        raise ValueError("unknown thermocouple type %r" % (tc_type,))
    t = tc_type.strip()
    for k, lab in TYPE_LABELS.items():
        if t == lab:
            return k
    t = t.upper()
    if t.startswith("TYPE"):
        t = t[4:].strip()
    if t in BLOCKS:
        return t
    raise ValueError("unknown thermocouple type %r (S, R or B)" % (tc_type,))


def _num(x, name):
    """A finite float, or ValueError."""
    if isinstance(x, bool):
        raise ValueError("%s is not a number" % name)
    try:
        v = float(str(x).strip().replace(",", ".")) if isinstance(x, str) \
            else float(x)
    except (TypeError, ValueError):
        raise ValueError("%s is not a number" % name)
    if math.isnan(v) or math.isinf(v):
        raise ValueError("%s is not a number" % name)
    return v


def type_keys():
    """The type letters, in menu order."""
    return list(TYPES)


def type_label(tc_type):
    """The menu label of a type."""
    return TYPE_LABELS[_type(tc_type)]


def _poly(k, v):
    """sum k_i v^i, by Horner."""
    t = 0.0
    for c in reversed(k):
        t = t * v + c
    return t


def _block_index(key, emf):
    blocks = BLOCKS[key]
    for i, (hi, _k, _e) in enumerate(blocks):
        if hi is None or emf <= hi:
            return i
    return len(blocks) - 1


def range_label(tc_type, index):
    """'1.874 to 11.95 mV' for range ``index`` of a type; the outer ends
    are the type's fitted limits."""
    key = _type(tc_type)
    blocks = BLOCKS[key]
    lo = FIT_RANGE_MV[key][0] if index == 0 else blocks[index - 1][0]
    hi = blocks[index][0]
    if hi is None:
        hi = FIT_RANGE_MV[key][1]
    return "%g to %g mV" % (lo, hi)


def emf_to_temperature(tc_type, emf_mV):
    """(T_C, err_C, range label) for a voltage with the cold junction at
    0 C. A voltage exactly on a range boundary uses the range below it."""
    key = _type(tc_type)
    v = _num(emf_mV, "Voltage")
    i = _block_index(key, v)
    _hi, k, err = BLOCKS[key][i]
    return _poly(k, v), err, range_label(key, i)


def _piecewise(key, v):
    _hi, k, _e = BLOCKS[key][_block_index(key, v)]
    return _poly(k, v)


def _bisect(f, target, lo, hi, n=80):
    """The v in [lo, hi] where the increasing f(v) reaches target."""
    for _ in range(n):
        mid = 0.5 * (lo + hi)
        if f(mid) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def cold_junction_emf(tc_type, cold_junction_C):
    """The EMF (mV) to add to the measured voltage for a cold junction at
    ``cold_junction_C``: the root of the type's lowest-range polynomial,
    0 when that polynomial at V = 0 already reaches the temperature (type B
    below about 98 C). See the module docstring for the page's stepping
    and for cold junctions below 0 C or above 250 C."""
    key = _type(tc_type)
    tcj = _num(cold_junction_C, "Cold junction")
    hi0, k0, _e = BLOCKS[key][0]
    f = lambda v: _poly(k0, v)
    f0 = f(0.0)
    vmin, vmax = FIT_RANGE_MV[key]
    if tcj == f0:
        return 0.0
    if tcj < f0:
        # S and R reach below 0 C on the negative side of 0 mV; type B's
        # polynomial starts at 98 C and has nothing below it
        if vmin < 0.0 and f(vmin) <= tcj:
            return _bisect(f, tcj, vmin, 0.0)
        if vmin < 0.0:
            return vmin
        return 0.0
    if f(hi0) >= tcj:
        return _bisect(f, tcj, 0.0, hi0)
    if tcj <= CJ_VALID_MAX_C:
        # type R's lowest range tops out at 249.95 C: up to 250 C the
        # page's polynomial is followed a little past its boundary
        top = hi0 * 1.05
        if f(top) >= tcj:
            return _bisect(f, tcj, 0.0, top)
    # above 250 C the lowest polynomial no longer applies: the full
    # piecewise function
    g = lambda v: _piecewise(key, v)
    if g(vmax) <= tcj:
        return vmax
    return _bisect(g, tcj, 0.0, vmax)


def convert(tc_type, emf_mV, cold_junction_C=0.0):
    """Convert a measured voltage. Returns a dict:

    ``T_C``, ``T_K`` (T_C + 273.15), ``err_C`` (the stated error of the
    polynomial used), ``emf_total_mV`` (measured plus cold-junction EMF),
    ``emf_cold_junction_mV``, ``emf_measured_mV``, ``cold_junction_C``,
    ``type``, ``range`` (the voltage range of the polynomial used) and
    ``notes``, a list of plain sentences. Raises ValueError only for a
    non-number or an unknown type."""
    key = _type(tc_type)
    emf = _num(emf_mV, "Voltage")
    tcj = _num(cold_junction_C, "Cold junction")
    cj = cold_junction_emf(key, tcj)
    total = emf + cj
    t, err, rng = emf_to_temperature(key, total)
    notes = []
    if tcj > CJ_VALID_MAX_C:
        notes.append("The cold-junction correction is valid up to %g C."
                     % CJ_VALID_MAX_C)
    lo, hi = FIT_RANGE_MV[key]
    if total < lo or total > hi:
        notes.append("The total voltage %.3f mV is outside the range type "
                     "%s is fitted for (%g to %g mV)." % (total, key, lo, hi))
    if key == "B" and t < TYPE_B_MIN_C:
        notes.append("Type B only works above about %g C." % TYPE_B_MIN_C)
    return {"type": key, "T_C": t, "T_K": t + 273.15, "err_C": err,
            "emf_measured_mV": emf, "emf_total_mV": total,
            "emf_cold_junction_mV": cj, "cold_junction_C": tcj,
            "range": rng, "notes": notes}
