CSV COLUMNS

Every CSV file SPARTA writes, and every column in it. All files are
UTF-8 with one header row. A blank cell means NaN.


TRACE CSV

  {DAC}_{sample}_{value}[_C|_D]_absorbance.csv, one per trace. A Run
  and the Export dialog write it. The ticks in EXPORT > DATA FILES add
  the columns after the first six, in this order.

  Column                      Unit      Content
  Wavelength_nm               nm        the anchor channel's grid
  Wavenumber_cm-1             cm^-1     1e7 / Wavelength_nm
  Absorbance                  -         -log10[(S - D) / (B - D)]
  Dark                        counts    dark channel
  Background                  counts    background channel
  Sample                      counts    sample channel
  Absorbance_notch            -         A from the cleaned channels
  Background_notch            counts    cleaned background
  Sample_notch                counts    cleaned sample
  Absorbance_smoothed         -         Absorbance after smoothing
  Absorbance_notch_smoothed   -         Absorbance_notch after smoothing
  <key> [<unit>]              formula   the active formula

  Absorbance is blank for a trace without all three channels. A
  channel with no detected fringe leaves its _notch column blank.
  Absorbance_notch equals Absorbance where nothing was removed. A
  formula key that repeats a column name gets _formula appended.


ANALYSIS COLUMNS

  The Export dialog's Analysis columns ticks add these last, for that
  one export only. A Run never writes them. The reference rows show
  while DATA > COMPARE & QUALITY names a reference.

  Tick                        Column header
  Difference from reference   Absorbance_minus_ref [ref: LABEL]
  Ratio to reference          Absorbance_over_ref [ref: LABEL]
  Validity flag               Valid [thresholds], in full below
  Repeat statistics           Absorbance_mean, Absorbance_sd, N_repeats

      Valid [ref_frac 0.01; n_sigma 3; sat_ceiling 4]

  The reference columns use the raw Absorbance. Valid is 1 where the
  point can be trusted, else 0. The repeat columns cover the retakes
  (_2, _3 files); one take gives a blank SD and N_repeats 1.


OTHER FILES FROM THE MAIN WINDOW

  File                        Columns
  {label}_{key}.csv           Wavelength_nm, <key>
  data table, Open in Excel   the six base columns
  Export D list (CSV)         pressure_GPa
  Load previous run (read)    finds the base columns by name

  'Save formula CSVs...' writes {label}_{key}.csv. Its first lines
  are comments: '# formula:', '# expr:', '# unit:', '# latex:',
  '# trace:' and '# tool:'.


BAND FIT TABLE

  band_fit.csv, from 'Save table...' in the Band fit window. One row
  per band per fitted trace. Each center, fwhm, height, area and eta
  column has an _err twin after it, its 1-sigma uncertainty.

  Column                          Content
  label, pressure, pressure_str   the trace and its series value
  band, shape, baseline           band number and the model
  center_cm1, center_nm           band center
  fwhm_cm1, height, area          width, peak height, area
  eta                             Lorentzian fraction, Pseudo-Voigt
  window_lo_cm1, window_hi_cm1    the fit window
  npts, redchi, r2, rms           points fitted and fit quality
  noise_sigma, weighting          noise estimate and weighting used
  converged, message              yes for a trusted fit; the warnings


FILES FROM THE FRINGE WORKBENCH

  cleaned_spectrum_<stem>_<stamp>.csv, from 'Export cleaned
  spectrum':

  Column             Content
  Wavenumber_cm      1e7 / wavelength, cm^-1
  Background_notch   cleaned background
  Sample_notch       cleaned sample
  Absorbance_notch   log10(Background_notch / Sample_notch)

  notch_overrides.csv, from 'Write notches file for batch':

  Column           Content
  stem             the spectrum's file stem
  channel          Background or Sample
  nt_um            notch centre, n*t in um
  is_fundamental   1 for the fundamental, else 0
  halfwidth_um     notch half-width, um

  fft_results_series_<stamp>.csv, from 'Export results CSV':

  Column                       Content
  series, label, stem          the series name and the point
  pressure_gpa                 pressure of the point, GPa
  sample_um                    measured path, rectangle role, um
  sampledia_um                 measured path, half-filled role, um
  mediumdia_um                 measured path, diamond role, um
  n_s, n_medium, n_layer2      indices used in the solve
  t_s_um, t_layer2_um, L_um    solved thicknesses and gap, um
  nl2tl2_um                    n_layer2 * t_layer2, um
  medium_model, layer2_model   the index models named
  layer2                       True when layer 2 is on
  series_id                    the input folder path
