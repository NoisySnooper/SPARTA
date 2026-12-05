FRINGE WORKBENCH

A regular ripple on a spectrum is light reflected between the layers
of the cell. The workbench removes the ripple, or reads it as a
thickness. The df box applies the same cleaning to the main plot.


Opening it

  Click Fringe at the right end of the session-tab row above the
  plot, and Plot to go back. The controls are the cards of the Fringe
  tab. Pop out moves the charts to their own window.


The charts

  The left column holds the FFT of the Background (top) and the
  Sample (bottom), against n*t in um. Stems mark the model's predicted
  peaks, dashed stems their harmonics. Shaded bands are notches, and
  the dashed vertical line is the low-pass cutoff. The right column
  holds the spectra: raw in ink, cleaned in red. A channel with no
  fringe reads "no fringe detected (p=..)".

      Marker            Meaning
      filled triangle   the fundamental
      filled circle     found automatically
      filled diamond    placed by you
      hollow            listed but switched off


The mouse

  Left-click a peak to add a notch, and again to remove it.
  Right-click a peak to pin it as the fundamental or to give it a
  role. Drag the dashed line to move the cutoff. Drag a role shape
  along the top of a chart, and the drop solves the cell.

      Shape         Path it marks
      rectangle     the sample
      half-filled   the sample and the anvils
      diamond       the medium only


FRINGE > STACK

      Control        What it does              Default
      Anvil          diamond index model       Eremets n(P)
      Medium         index of the medium       Other, 1.2
      Layer 2        a second layer            off
      n sample       index for the stems       1.5
      d2, t, d1      layer thicknesses, um     0, 20, 0

  The two Fit peaks buttons detect the three peaks, solve, and write
  the answers into the boxes. Distinct fits the rectangle and the
  sample-diamond as two peaks, and Shared as one hump. Plot point adds
  the solve to the series, and Results plot draws it.

  When n sample crosses a neighbouring index, interface pairs 12, 13,
  24 and 34 invert. The n*t positions hold, and only the phase turns
  over. The diamond model is from Eremets et al., High Press. Res. 9,
  347 (1992).


FRINGE > SESSION

  Load parent folder and Load raw spectra read the CSVs a Run wrote.
  Save session writes series_continuity.json beside the input data,
  in the format of Matthew Diamond's program. Load session reads it.


FRINGE > PRESSURE POINT

  The dropdown, the arrows, Page Up and Page Down pick the spectrum.
  A tick on a label means the saved file matches it.


FRINGE > DETECTION

      Control         What it does            Default
      Window (nm)     wavelength range        600 to 800
      n*t band (um)   n*t range searched      8 to 300
      Fisher p        largest p accepted      1e-4
      Agree tol       agreement of windows    0.15

  The window sets the FFT bin width in n*t:

      bin = 1 / (2 (1/lambda_min - 1/lambda_max))

  The 600 to 800 nm window gives a bin near 1.2 um. Two peaks closer
  than one bin are not resolvable. The test is Fisher's g test
  (Fisher, Proc. R. Soc. A 125, 54, 1929; Wichert et al.,
  Bioinformatics 20, 5, 2004).


FRINGE > FFT REMOVAL

      Control           What it does           Default
      Low-pass cutoff   remove n*t above, um   15
      Edge              tanh, erf or hard      tanh, 2 um
      Notch list        centres, half-widths   3 um
      Clear notches     empty one channel      -

  This card cleans for the df box and for the Defringed data columns.
  Each trace cleans at its own notch list, or at the detected
  fundamental until you open it here. A channel with no detected
  fringe keeps its counts. A notch on a real absorption band removes
  part of the band too.


FRINGE > REFRACTIVE INDEX FROM INTENSITY

  Compute fits runs the cosine fit and the band integral over every
  window. The fitted n appears in each panel title. History reopens
  an earlier run.


FRINGE > PANELS

  The buttons open Notch list, Predicted lines, Results and Info.
  Error bars (multiscale variance) is off by default, because it is
  slow.


Results vs pressure

  Six charts show n_s, n_medium and n_layer2 over t_s, L and
  t_layer2. Export results CSV writes fft_results_series_<stamp>.csv.

  The fringe analysis is a port of Matthew R. Diamond's
  defringe_dac.py, used under the MIT license.
