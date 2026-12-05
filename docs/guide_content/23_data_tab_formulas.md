DATA TAB

The Data tab holds the smoothing filter, the compare and quality
controls, the trace list and your own formulas. Fringe removal is on
the Fringe tab.


DATA > SMOOTHING

  Control                 What it does                      Default
  Show smoothed           smoothed curve over the raw one   off
  Raw opacity             how much of the raw curve shows   0.3
  No raw background       hide the raw curve                off
  Smoothing settings...   edit the five filter steps        -
  Reset                   restore the defaults              -

  The filter runs five steps on the raw absorbance. Removed points
  become gaps (NaN).

  Step                   Rule                               Defaults
  1. Saturation cutoff   drop A > Max absorbance            4.0
  2. Density filter      blank windows with few points      50, 10
  3. Hampel despike      |A - med| > Sigma * 1.4826 * MAD   5, 3.0
  4. Savitzky-Golay      fit, split at 600 nm               101/2, 51/2
  5. Jump filter         drop |dA| > Max jump               0.2, 1, 2

  Steps 1, 2, 3 and 5 have Enable boxes. Step 4 always runs. Steps 1,
  2, 3 and 5 are the Igor values verbatim. Step 4 gives window and
  order, left and right of the split, in points.

  A 101-point window flattens a narrow band. Smoothing changes the
  plot only. To write it, tick Smoothed data in EXPORT > DATA FILES.


DATA > COMPARE & QUALITY

  Control                         What it does             Default
  Compare to                      reference trace          None
  Difference, Ratio               trace minus or over it   Difference
  Shade unreliable regions        gray bands per reason    off
  Show repeat spread (+/- 1 SD)   band over the retakes    off

  They work in Overlay, 2D stacked and Inspect. Hover a grayed-out
  control to read why it is off.


DATA > TRACES

  One row per trace. The check shows the trace, and D marks it as
  decompression. Double-click a row to solo that trace. All, None,
  Only C and Only D set the whole list.

  A colored dot before a row is a quality warning. Hover it.

  Warning                               When it fires
  no absorbance (raw channels: ...)     a channel is missing
  N point(s) at A >= 4                  over 3 points and over 1%
  negative absorbance over N point(s)   over 5% below -0.05

  The D box starts from the _C or _D tag in the file name. Without a
  tag, a built-in list of known experiments sets it. A tick by hand
  overrides both.

  'Decompression list...' reads a .csv or .txt of values, as a
  pressure_GPa column or plain numbers. Each value marks the nearest
  trace within 0.05 as D. SPARTA keeps the list per DAC and sample.
  'Export D list (CSV) by selection' writes the D values back out.


DATA > FORMULAS

  Write your own quantity over the loaded columns. Pick its row dot to
  plot it. The Y axis then reads 'formula: <name>'.

  Symbol       Column
  S, B, D      raw sample, background, dark counts
  wl           wavelength, nm
  A            absorbance, -log10[(S - D) / (B - D)]
  Sf, Bf, Af   defringed channels and absorbance (df on)
  As           smoothed absorbance (Show smoothed on)
  t            sample n*t of the trace, um; NaN on a miss

  Operators: + - * / ** and parentheses. Functions: log10, log, exp,
  sqrt, abs, minimum, maximum. Exponents are capped at 8. SPARTA
  checks the text against this list before it runs anything.

  Built in, read-only: Absorbance, Transmittance, Absorption
  coefficient and A/t. Press Duplicate to start from one.

      Absorption coefficient = log(10) * A / (t * 1e-4)   in cm^-1

  Do not read this builtin as alpha. It divides by the optical path
  n*t, so it gives alpha / n.

  'Save formula CSVs...' writes {label}_{key}.csv per trace: the
  wavelength and the formula. Formula values in EXPORT > DATA FILES
  adds the formula as one column of each trace's CSV.
