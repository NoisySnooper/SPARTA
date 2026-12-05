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
    notes', a scratchpad kept between launches. The gear sets this
    box's font and size.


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


Right panel controls

  'Find a setting' opens the section that holds a control. Collapse
    all folds every section. Reset all returns every plot control to
    its default and keeps the data.
  The Quick Access strip above the tabs holds copies of common
    controls. By default it shows the Stacked & 3D mode, sm, df,
    line width, colormap, theme background and both axis units. Its
    gear picks what it carries.
