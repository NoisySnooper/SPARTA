STYLE TAB

The Style tab sets the colors, the typeface, the labels, the legend
and colorbar, and the reference lines.


STYLE > COLORS & COLORMAP

  Control                       What it does                    Default
  Colormap                      color scale across the traces   batlow
  Set as default                use this map at every launch    -
  Reverse colormap              flip the scale                  off
  Shades                        continuous, discrete or auto    auto
  Levels                        discrete steps, 2 to 24         6
  Trace colors...               one trace's color by hand       -
  Lock colors to all datasets   keep colors as traces hide      on
  Tint plot with theme          plot background follows theme   on
  Text color                    tick numbers and axis labels    auto

  Filter narrows the map list, and the keys [ and ] step through it.
  'auto' shades are discrete for eight traces or fewer. A color set
  by hand wins everywhere. The Crameri maps (batlow, roma, hawaii,
  lajolla) are perceptually uniform and color-blind safe.


STYLE > FONTS

  The typeface for all figure text, with Bold and Italic per item.
  The default face, Jost, has no italic. Pick Arial or Segoe UI for
  italic text. Mathtext works in any label box, as in $\lambda$ or
  Fe$^{2+}$.


STYLE > TITLE & AXIS LABELS

  Control              What it does                    Default
  Title, X/Y/Z label   label text and size             automatic
  Title pos, pad       left, center or right; gap      center
  Title X / Title Y    pinned position                 blank
  X pos / Y pos        slide a label along its axis    center
  Footnote             small note at the bottom-left   blank

  Type both X and Y to pin a position, in axes fractions. Blank one
  to release it.


STYLE > LEGEND

  Control                     What it does              Default
  Show legend                 one entry per trace       on
  Branch tags                 ' - C' / ' - D' suffix    on
  Location                    position, also outside    best
  Columns, Font size          up to 16 columns          2, 9
  Auto-fit oversized legend   shrink to fit the page    on
  Swatch                      color box or line         color box
  Direct labels at curves     value at each curve end   off

  The small C and D boxes rename the branches on screen only. File
  names and the D list keep C and D. Auto-fit adds columns first,
  then lowers the font, and writes the values back here. Frame styles
  the legend and colorbar borders.


STYLE > COLORBAR

  Control         What it does                 Default
  Show colorbar   scale of the series          off
  Bar label       bar title                    Pressure (GPa)
  Location        right, left, top or bottom   right
  # ticks         tick count; 0 is automatic   0

  'Auto: colorbar for many traces' shows a bar above about 10 traces.
  It is off by default. With legend and bar both on, SPARTA moves an
  outside legend clear of the bar.


STYLE > REFERENCE LINES

  Vertical lines at given wavelengths (nm) and horizontal lines at
  given absorbances, separated by commas or spaces. Each set has its
  own color, pattern, width and opacity. 'Auto every N' with Fill
  lays down a regular comb.
