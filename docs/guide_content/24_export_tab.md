EXPORT TAB

The Export tab writes figures, data files and 3D-printable solids.
Each file gets a provenance sidecar that records how it was made.


EXPORT > PRESETS & PROJECTS

  A preset stores the plot controls under a name. Pick it and press
  Load. 'Save as...' names a new one, and Delete removes it. A
  project also stores the two folders, in a .json file. Use 'Save
  project...' and 'Open project...'.


EXPORT > FIGURE

  Control                  What it does                   Default
  Journal preset           column width and house style   custom
  Set as default           apply the preset at launch     -
  W x H in, Apply          figure size, inches            7.0 x 5.0
  Transparent background   no page fill                   off
  Tight bounding box       trim white space               on
  Pad (in)                 margin around the tight box    0.10
  Face                     page color on export           auto

  Journal preset           Width                  Face
  Nature single / double   89 / 183 mm            Arial
  Science 1 / 2 / 3-col    5.7 / 12.1 / 18.4 cm   Arial
  RSI / AIP 1 / 2-col      3.37 / 6.69 in         Arial
  APS 1 / 2-col            3.4 / 7.0 in           serif
  Elsevier 1 / 2-col       90 / 190 mm            Arial

  The 3D presets also set a minimal frame, no panes and a colorbar.
  'Clean style' turns the grid off and thins the spines.


EXPORT > EXPORT

  Control                  What it does                      Default
  DPI                      raster resolution, 72 to 600      300
  Copy figure              to the clipboard (Ctrl+Shift+C)   -
  Preview at export size   draw at the printed size          off
  Also save                extra formats in one save         off
  Editable text            real text in vector files         on
  Grayscale copy           also a gray PNG                   off
  Open after               open the saved file               off
  Save plot...             PNG, PDF, SVG, EPS or TIFF        -
  Batch export             one file per shown trace          png

  Name sets the suggested file name, {tab}_{mode}_{date} by default.
  It also takes {wf}, {preset} and {cmap}. PNG, PDF and SVG carry the
  SPARTA version in their metadata.


EXPORT > DATA FILES

  Row                        Adds to each trace's CSV    Default
  Absorbance data (always)   the six base columns        on
  Defringed data             the three _notch columns    on
  Smoothed data              the smoothed columns        off
  Formula values             the active formula          off
  C/D tag in file name       _C or _D in the file name   off

  A Run writes these columns. 'Export data...', 'Export...' in the
  left panel and Ctrl+E open the Export dialog. It writes every
  loaded trace into a Destination folder. Crop keeps one wavelength
  range, for that export alone, and so do its Analysis columns
  ticks. The CSV columns view defines every
  column. These ticks are not part of a preset or project.
  'Include notes file' copies the folder's SPARTA_notes.txt too. It
  is on when the notes hold your text. A notes file already in the
  Destination with other text is kept, not replaced.


EXPORT > 3D PRINTING

  Control            What it does                     Default
  Shape              Surface cube or Folder divider   Surface cube
  Size X/Y (mm)      footprint                        80 x 80
  Height Z (mm)      height at exaggeration 1         30
  Base (mm)          slab under the surface           6
  Z exaggeration     multiply the relief              1.0
  Plate, Foot (mm)   divider plate and foot           2.0, 14

  'Surface cube' needs three or more shown traces. 'Folder divider'
  uses the selected trace. 'Export STL...' writes binary STL in mm.
  First, SPARTA checks that the mesh is closed and its volume is
  positive. A failed check stops the write.
