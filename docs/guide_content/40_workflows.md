RECIPES: DATA AND FILES

Eight tasks, step by step. The other Recipes view covers analysis and
figures.


REDUCE A FOLDER

  1. Set Input folder to the folder that holds the segment files.
     SPARTA reads that one folder, not its subfolders.
  2. Set Output folder to any folder you can write to.
  3. Open the button under the Input box. In its Preview, green rows
     parse and red rows are skipped.
  4. Press Run, or Ctrl+Enter. Esc cancels a run.
  5. Read the summary line: "Found N measurement group(s); M file(s)
     skipped."
  6. Look for colored dots in DATA > TRACES. Hover a dot for the
     warning.
  7. Press 'Open output' to open the folder the Run wrote.


FIX A FILE NAME THAT DID NOT PARSE

  1. Press Details on the skipped-files banner above the plot, or
     read the SKIP reason in Progress. Troubleshooting explains each
     reason.
  2. Open the button under the Input box and press 'Guess format'.
  3. Check the count "matched N / M files" and the red rows.
  4. If the guess is wrong, set the boxes and the chips under 'Teach
     by example'. Naming system explains each field.
  5. For one odd file, double-click its Preview row and type its
     fields. 'Exclude selected' leaves it out instead.
  6. Press 'Use this profile', then Run.


COMPARE TRACES

  1. Mark the decompression points: tick D in DATA > TRACES, or load
     a file with 'Decompression list...'.
  2. Press Only C or Only D to read one branch alone.
  3. Style the D branch in PLOT > 2D PLOT OPTIONS, under
     Decompression traces. It is dashed by default.
  4. Type a wavelength in 'Absorbance readout at...' (PLOT > PLOT
     MODE). It lists the absorbance of every shown trace there.
  5. Pick 'Inspect one trace' to see the sample, background and dark
     counts behind one absorbance curve.
  6. For a second dataset, press Ctrl+T and Run it in the new session
     tab. Ctrl+Tab switches tabs.


EXPORT DATA

  1. In EXPORT > DATA FILES, tick the columns each CSV carries.
  2. A Run writes those columns. For traces already loaded, press
     Ctrl+E, or 'Export...' in the left panel.
  3. In the dialog, set Destination. Tick Crop and type two
     wavelengths to keep one range.
  4. Press Export. SPARTA writes one CSV per loaded trace and one
     _export.provenance.json. 'Include notes file' also copies
     SPARTA_notes.txt; it is on when the notes hold your text.
  5. For the selected trace alone, press Ctrl+D. In the data table,
     press 'Copy all (TSV)' or 'Open in Excel'.


RELOAD A PREVIOUS RUN

  1. Press 'Load previous run...' in the left panel.
  2. Pick the output subfolder a Run wrote, the folder of
     *_absorbance.csv files.
  3. SPARTA plots the curves. It recomputes nothing and writes
     nothing.
  4. Smoothing and df still apply, because the CSV keeps the raw
     counts.
  5. A blank session tab also lists recent runs for one-click
     reopening.


SAVE AND REUSE A PRESET

  1. Style the plot.
  2. In EXPORT > PRESETS & PROJECTS, press 'Save as...' and type a
     name.
  3. Later, pick the preset in the list and press Load.
  4. A preset stores the plot controls only. Data, folders and the
     DATA FILES ticks stay as they are.
  5. To keep the folders too, press 'Save project...'. 'Open
     project...' restores everything from that .json file.


KEEP NOTES WITH A RUN

  1. Run a folder, or press 'Load previous run...'.
  2. In Guide / notes, pick 'My notes', then Scope: This folder.
  3. Fill the template fields and write under Notes:. The text saves
     as you type, to SPARTA_notes.txt in the output folder.
  4. Each Run rewrites only the run record at the end of the file.
  5. Pressure calculator > 'Add to notes' adds a dated pressure line
     (gauge, line, scale, result).
  6. The Export dialog copies the file with 'Include notes file'.


WORK FROM THE COMMAND LINE

  1. In a terminal in the program folder, type one of:

      python cli.py reduce FOLDER [--out DIR] [-v]
      python cli.py export FOLDER --out DIR [--columns a,b]
                           [--crop LO,HI] [--notes | --no-notes]
      python cli.py figure FOLDER --out FILE [--preset FILE]
                           [--size WxH] [--dpi N]

  2. reduce writes one CSV per trace, by default to FOLDER_absorbance.
     export writes the Export dialog's CSVs. --columns takes
     absorbance, defringed, smoothed, formula and cd_tagged; --crop is
     in nm. --notes or --no-notes forces the notes file copy; the
     default copies it when it holds notes. figure saves a .png, .pdf
     or .svg; --size is in inches.
  3. export and figure need a desktop session and take about 15 to
     20 s. No window opens.
  4. Raw files are read with the built-in name format. Your settings
     are never touched. Exit codes: 0 success, 1 failure, 2 usage.
