RECIPES: ANALYSIS AND FIGURES

Six tasks, step by step. Each one assumes a folder is loaded. The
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


EXPORT A FIGURE

  1. In EXPORT > FIGURE, pick a Journal preset. It sets the width,
     fonts, line weight, spines, ticks and DPI.
  2. In EXPORT > EXPORT, tick 'Preview at export size (WYSIWYG)'.
  3. Above about ten traces, use STYLE > COLORBAR or 'Direct labels
     at curves' in STYLE > LEGEND.
  4. For italic text, pick Arial or Segoe UI in STYLE > FONTS.
  5. Press 'Save plot...'. PDF and SVG are vector. PNG uses the DPI
     box.
  6. Press 'Export settings' in the Progress card to log the settings
     for a methods section.


PRINT A 3D MODEL

  1. Show three or more traces for 'Surface cube'. For 'Folder
     divider', select one trace.
  2. Smooth or defringe first. Noise prints as thin fins.
  3. In EXPORT > 3D PRINTING, pick Shape and set the sizes in mm.
  4. Press 'Export STL...'. SPARTA checks the mesh before it writes.
  5. Read the status line: triangle count, watertight result, size.
