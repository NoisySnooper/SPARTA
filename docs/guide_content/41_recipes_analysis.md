RECIPES: ANALYSIS AND FIGURES

Ten tasks, step by step. Each one assumes a folder is loaded. The
other Recipes view covers data and files.


REMOVE FRINGES

  1. Tick df in the Quick Access strip above the right-panel tabs.
     SPARTA notches the strongest fringe out of each trace.
  2. Read the fringe report in Progress: n*t and p-value per trace.
  3. Tick 'Defringe compare (selected trace)' in PLOT > 2D PLOT
     OPTIONS and click a curve. The gray line is the uncleaned curve.
  4. To tune one trace, open the Fringe tab. Click a peak on the left
     chart to add or remove a notch.
  5. Set the Low-pass cutoff in FRINGE > FFT REMOVAL.
  6. If no fringe is found, open FRINGE > DETECTION. Widen 'n*t band'
     or raise 'Fisher p'.
  7. The df box changes the plot only. Defringed data in EXPORT > DATA
     FILES writes the notch columns, and it is on by default.


MEASURE THICKNESS

  1. In PLOT > PLOT MODE, pick 'Thickness (fringe n*t)'.
  2. Read one point per trace: filled circles for the sample, open
     squares for the background. A triangle marks a miss.
  3. Press 'Thickness table...' for n*t and the p-value per trace.
  4. Check a point off the trend in the Fringe tab. Right-click the
     true peak to pin it as the fundamental.
  5. For physical thickness and index, describe the cell in FRINGE >
     STACK. Press one of the two Fit peaks buttons.
  6. Press Plot point to add the solve to the series. Results plot
     draws the series against pressure.
  7. Press Save session to keep the points.


SMOOTH A SPECTRUM

  1. Tick Show smoothed in DATA > SMOOTHING, or sm in the Quick Access
     strip.
  2. Set Raw opacity, or tick 'No raw background'.
  3. Press 'Smoothing settings...'. The plot redraws as you type.
  4. To keep a narrow band, lower the Savitzky-Golay window on its
     side of the split.
  5. Tick Smoothed data in EXPORT > DATA FILES to write the result.


MAKE A WATERFALL

  1. In PLOT > STACKED & 3D, set Mode to 2D stacked, or press 2.
  2. 'Auto separation (2D stacked)' sets the gap. Untick it to type
     your own Offset/step.
  3. For a 3D view, pick 3D ridge (key 3) or 3D shape (key 4).
  4. Turn the camera in PLOT > 3D PLOT OPTIONS, or press the arrow
     keys. Iso, Front, Side and Top snap it.
  5. For many traces, use STYLE > COLORBAR in place of the legend.


COMPARE EVERY TRACE WITH A REFERENCE

  1. Use Overlay, 2D stacked or Inspect, with absorbance on the Y
     axis.
  2. In DATA > COMPARE & QUALITY, pick the reference in Compare to.
  3. Pick Difference or Ratio. Ratio is blank where the reference is
     near zero. Both curves get the same df and smoothing.


SEE WHERE THE ABSORBANCE CANNOT BE TRUSTED

  1. Tick 'Shade unreliable regions' in DATA > COMPARE & QUALITY.
     Gray bands mark each reason, with its own legend entry:

      Legend           Hatch   A point is flagged when
      weak reference   //      B - D is below 1% of its maximum
      noise floor      \\      S - D is within 3 sigma of dark noise
      saturated        xx      A is 4 or above
      non-finite       none    A is missing for another cause

  2. Click a curve to shade its own mask. With no selection, SPARTA
     shades the points flagged in at least half the shown traces.


SHOW THE SPREAD OF REPEATED SCANS

  1. Run a raw folder with retakes (_2, _3 files).
  2. Tick 'Show repeat spread (±1 SD)' in DATA > COMPARE & QUALITY.
     It is off while Compare to names a reference.


FIT ABSORPTION BANDS

  1. Press Ctrl+B, or Tools > 'Band fit...'. It needs loaded traces.
  2. Pick the trace. Data picks Absorbance, 'As plotted (defringe)'
     or Smoothed.
  3. Drag across the plot to set the window, or type From and to.
     'Whole trace' takes all of it.
  4. Set Bands (1 to 8), Shape and Baseline. Centers is optional;
     blank finds the bands.
  5. Press Fit, or Return. Result gives the reduced chi-square: near
     1 fits within the noise. It means nothing on Smoothed data.
  6. 'Fit all traces' (Ctrl+Return) fits every trace in pressure
     order, each seeded from the one before. 'Parameter vs pressure'
     plots Center, FWHM, Area or Height with 1-sigma error bars.
  7. 'Save table...' writes band_fit.csv. The fit always runs in
     cm-1; Unit sets only the plot and the typed values.


CONVERT A GAUGE READING TO PRESSURE

  1. Press Ctrl+P, or Tools > 'Pressure calculator...'.
  2. Pick the Gauge: Ruby R1, Sm:YAG, Sm:SrB4O7 (lines in nm), the
     diamond anvil Raman edge or the Raman peak of a diamond in the
     chamber (cm-1). Each gauge keeps its own fields.
  3. Type the measured position and its 'Uncertainty (1σ)'.
  4. Set the zero-pressure row to your own sample at ambient pressure.
  5. Ruby only: type the sample temperature after 'at' when the
     zero-pressure line was measured at another temperature, and that
     temperature on the zero-pressure row (298 K by default). The
     Thermocouple converter can fill the sample temperature.
     T correction picks Ragan et al. 1992 (15 to 600 K, any scale) or
     Rekhi et al. 1999 as GSECARS applies it (Dewaele or Mao scales
     above 298 K).
  6. Pick the Scale. For ruby, Ruby2020 (Shen et al. 2020) is the
     default.
  7. Read P = x +/- y GPa under Result. Copy (Alt+C) copies it.
  8. 'Add to notes' (Alt+A or Enter) copies 'P +/- sigma GPa', adds
     a dated line to the folder notes and closes. No trace changes.
  The gauge set follows the GSECARS online calculator.


CONVERT A THERMOCOUPLE VOLTAGE

  1. Tools > 'Thermocouple converter...'.
  2. Pick the Type: S (Pt-10% Rh / Pt), R (Pt-13% Rh / Pt) or B
     (Pt-30% Rh / Pt-6% Rh).
  3. Type the Cold junction temperature in C (0 by default; the
     correction is valid up to 250 C) and the measured Voltage in mV.
  4. Read T in C and K under Result. The line below gives the total
     voltage, the range of the NIST ITS-90 polynomial used and that
     polynomial's fit error, which is not the uncertainty of the
     measurement. A note appears when the voltage is outside the
     fitted range, or a type B result is below about 90 C, where
     type B does not work.
  5. Copy (Alt+C) copies the result line. 'Use in Pressure
     calculator' closes the converter and opens the Pressure
     calculator on ruby with T (in K) as the sample temperature.
  The types and the cold-junction handling follow the GSECARS
  online calculator.
