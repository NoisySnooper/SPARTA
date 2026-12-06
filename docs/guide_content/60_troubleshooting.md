TROUBLESHOOTING

Find the symptom, then read the cause and the fix. For a Run, read
the Progress log first.


SYMPTOMS

  Symptom               Cause                    Fix
  No traces after Run   a parent folder          pick the segment folder
  Every file skipped    another naming scheme    press Guess format
  Run writes nothing    SPARTA CSVs, not raw     point at raw files
  No absorbance         a channel is missing     Inspect one trace
  Value reads 0         no value token           fix the name or file
  Segment looks wrong   '.' as decimal and sep   use p as decimal
  Dot: A >= 4           saturated or blocked     check at the beamline
  Dot: negative A       lamp drift, bad pair     retake background
  df finds no fringe    outside band or p        widen n*t band
  n*t off the trend     harmonic detected        pin the fundamental
  Notch ate a band      notch on a feature       narrow its width
  Italic does nothing   Jost has no italic       Arial or Segoe UI
  Legend shrank         Auto-fit legend          untick Auto-fit
  Auto rescan idle      no first Run yet         Run once
  New output folder     old one held files       press Open output
  No _notch CSV file    columns are inline       open the trace CSV
  Profile refused       grammar problem          read the list shown
  Curves look coarse    preview during a drag    let go; it redraws

  "Run writes nothing": the log reads "Viewer mode: nothing written."
  A folder of *_absorbance.csv files is plotted, not reduced.

  "Curves look coarse": while a slider drags, or the plot wheels or
  pans, SPARTA draws a lighter preview. The exact figure follows when
  the motion stops, and always before a save or a copy.


SKIP REASONS

  Reason in the log                          Fix
  does not match vis_DAC_SAMPLE[_PRESSURE]   custom profile
  missing prefix '<x>'                       correct Prefix
  unrecognized trailing token '<x>'          chip 'ignore'
  missing dac token, missing sample token    default name
  segment is not numeric                     Segment sep
  no segment suffix (...)                    No number = 1
  malformed (extra extension)                rename the file
  pressure '<x>' not numeric                 decimal, units
  pressure not finite / < 0                  value of 0 or more
  role '<x>' is not a valid channel          keywords
  excluded by user                           Clear all fixes
  no shared segments -- skipped              check segments

  The built-in profile accepts only bg, s, C, D and a digit retake.
  It rejects _r and _sA as trailing tokens.


A PROFILE WILL NOT COMMIT

  'Use this profile' lists each problem. The Separator box must not
  be empty. dac and sample need a chip or a default name. A role chip
  needs channel keywords. 'reject' needs a segment separator. 'No
  number =' takes a whole number of 1 or more, or 'reject'.


SLOW OR OLDER MACHINES

  Turn on 'Reduce motion' and 'Performance mode (faster 3D)' in PLOT
  > 3D PLOT OPTIONS. Lower '3D detail (points/ridge)'. For slow pane
  dragging, turn on Performance mode in the Settings panel. The
  Windows 7 package leaves some shortcuts unbound.

  At start, a small card with the SPARTA wordmark reads "Loading..."
  until the main window has painted.


LAST RESORT

  Reset all, on the right panel's control bar, returns the plot
  controls to their defaults. NUKE, on the top bar, clears every
  session. Both ask first. Files on disk and saved presets stay.
