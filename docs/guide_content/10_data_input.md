LEFT PANEL AND WINDOW

This view covers everything outside the six right-panel tabs: the
left panel, the top bar and the plot area.


LEFT PANEL > FOLDERS

  Control                What it does
  Input folder           the folder of segment files; Enter rescans it
  Output folder          where a Run writes
  Run                    reduce the input folder (Ctrl+Enter)
  Export...              open the Export dialog (Ctrl+E)
  Open output            open the folder the last Run wrote
  Load previous run...   plot the CSVs of a finished Run

  The arrow beside Browse lists the last 5 folders and 'Open in
    Explorer'. On Windows, a folder dragged onto the window becomes
    the input folder.
  A Run writes to <output>/<input folder>_absorbance/. If that
    folder holds files, SPARTA adds a timestamp: _YYYYMMDD_HHMM.
  Run and 'Export...' are the two primary buttons. While a run
    loads, a file writes, a figure saves or the theme switches, the
    cursor waits and the status line under the plot names the step.


LEFT PANEL > NAME FORMAT

  The button under the Input box names the profile in force and opens
    its editor. See the Naming system view.


LEFT PANEL > RESCAN

  Rescan, or F5, compares the folder with the file list of the last
    Run. New files re-reduce the whole folder. The Auto rescan pill
    in PLOT > PLOT MODE repeats this on a timer.


LEFT PANEL > PROGRESS AND GUIDE / NOTES

  Progress logs every run and action, with the reason for every
    skipped file. 'Copy log' copies it. 'Export settings' prints the
    plot settings into the log.
  Guide / notes is this box. The dropdown picks a guide view or 'My
    notes'. The gear sets this box's font and size.
  My notes has a Scope row. General is one scratchpad, the same in
    every folder, kept between launches. This folder is the file
    SPARTA_notes.txt in the loaded run's output folder, never in the
    raw data folder. It saves as you type.
  A new notes file starts with the fields Sample, DAC, Culet,
    Gasket, Pressure medium, Pressure scale, Beamline, Date and
    Operator, then Notes:. Every Run rewrites the run record at the
    end of the file (version, source folder, run time, traces loaded,
    files skipped). Text above the record is yours and stays.


TOP BAR > TOOLS

  Control                     What it does
  Band fit...                 fit bands to the loaded traces (Ctrl+B)
  Pressure calculator...      gauge reading to pressure (Ctrl+P):
                              ruby, Sm:YAG, Sm:SrB4O7, diamond Raman
  Thermocouple converter...   type S, R or B voltage to temperature,
                              with a cold-junction correction

  The Recipes: analysis and figures view has a recipe for each.
    Band fit needs loaded traces. With none, the status line says so.


TOP BAR > THEME

  High Contrast is the most legible theme. Colorblind Safe and
    Colorblind Safe Dark use the Okabe-Ito palette.


TOP BAR > SETTINGS

  Control            What it does                    Default
  Font               typeface of the interface       Jost
  Text size          interface text size, 3 to 15    auto
  Helper tips        hover tips on or off            on
  Performance mode   resize panes once, on release   off
  Tutorial           start the guided tour           -
  About              version, license, credits       -

  The gear beside Theme opens this panel. Esc or a click outside
    closes it. OpenDyslexic is the dyslexia-friendly font.
  Settings live in .sparta_settings.json next to the program. At the
    first start, an older .quicklook_settings.json is copied to that
    name once and left in place.
  NUKE, on the top bar, clears every session tab to one blank tab.
    It asks first. Files on disk and saved presets stay.


PLOT AREA > SESSION TABS

  Each tab is an independent session: data, folders, settings and
    undo history. '+' or Ctrl+T opens a tab, Ctrl+W closes it, and
    Ctrl+Tab cycles. Double-click a tab to rename it.


PLOT AREA > DATA TABLE

  The Data table button, or Ctrl+D, opens a table of the selected
    trace under the plot. 'Copy all (TSV)' copies it for Excel.
    'Open in Excel' saves the six base columns as a CSV and opens it.


PLOT AREA > SKIPPED FILES

  After a Run that skipped files, a banner above the plot reads "N
    files were skipped." Details lists each file and its reason, and
    'Copy list' copies that list. The × closes the banner. The same
    reasons are in Progress.


Right panel controls

  'Find a setting' opens the section that holds a control. Collapse
    all folds every section. Reset all returns every plot control to
    its default and keeps the data.
  The Simple view switch, in the Plotting Options title row, shows
    only the sections a first figure needs. The Fringe tab stays
    whole. Off is Full view, the default. Find still searches every
    section and tags a hidden hit "in Full view"; going to it turns
    Full view on. SPARTA remembers the switch. Presets, projects and
    the plot do not change.
  The ? on a section header opens this box at that section's
    heading. On a Fringe section with math behind it, the ? opens
    the math window, and its Open in Guide button comes here.
  The Quick Access strip above the tabs holds copies of common
    controls. By default it shows the Stacked & 3D mode, sm, df,
    line width, colormap, theme background and both axis units. Its
    gear picks what it carries.
