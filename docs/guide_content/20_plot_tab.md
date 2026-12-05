PLOT TAB

The Plot tab sets what is drawn and how the traces are arranged:
overlay, inspect or thickness, stacked or 3D.


PLOT > PLOT MODE

  Control                    What it does                    Default
  Series variable            meaning of the name's number    Pressure
  Auto rescan                re-run on new files, 5-3600 s   off, 30 s
  Overlay all traces         all shown traces, one axes      on
  Inspect one trace          counts and absorbance           -
  Thickness (fringe n*t)     n*t per trace                   -
  Absorbance readout at...   A at one wavelength             -

  Series variable: changes labels only. Values, CSV columns and file
    names stay. Custom... takes your own name and unit.
  Thickness: S and B pick the channels. Sample points are filled
    circles, background points open squares. An open triangle marks a
    trace where the detector found no fringe. 'Thickness table...'
    lists n*t and its p-value.


PLOT > STACKED & 3D

  Control            What it does                          Default
  Mode               how the traces are arranged           off
  Offset/step        gap between stacked curves            0.2
  Auto separation    gap set from the data                 on
  Label each ridge   series value at each ridge            on

  Mode is off, 2D stacked, 3D ridge, 3D shape or Heat map. Keys 1 to
  5 pick them in that order. 3D shape joins the ridges into one
  continuous surface. Heat map colors by the Y axis channel, with the
  series value up the side.


PLOT > 2D PLOT OPTIONS

  Control            What it does                    Default
  Line style         pattern of the 2D curves        solid
  Curve line         line width, points              1.0
  Defringe compare   uncleaned curve, in gray        off
  Inset zoom         magnified X range in a corner   off
  Aspect ratio       shape of the plot box           Auto (fill)
  View               pan pad, Fit, Zoom +/-          -

  Decompression traces: the look of the D branch, dashed by default.
    Width blank follows Curve line. 'custom' takes a dash Pattern in
    points, such as 6, 3. 'bicolor' stripes a Second color over the
    trace color.


PLOT > 3D PLOT OPTIONS

  Control                What it does                   Default
  Elevation, Azimuth     camera angles, degrees         22, -60
  Zoom                   camera distance                1.0
  Box frame              which box edges draw           3 axes
  Panes                  the back walls                 grid
  3D look                walls, traces or surface       walls + traces
  Fill opacity           wall transparency              0.5
  Project                shadows on wall or floor       off
  Log Z, Clip Z spikes   log height; cap at 99%         off
  Even rank spacing      ridges at equal steps          off
  Graphics               polygon count                  medium
  Interpolation          Straight or Smooth             Straight
  Relief shading         light from the north-west      on
  Relief strength        shading depth, 0 to 1          0.6
  Mark measured traces   traces drawn on the sheet      on
  Fill underside         close the sheet into a solid   on
  3D detail              points per ridge, 200-3000     1000

  Iso, Front, Side and Top snap the camera. Graphics, Interpolation,
  Relief, Mark and Fill underside act on 3D shape. Interpolation sets
  how the sheet crosses the gap between two traces. The [?] beside it
  opens the formulas. 'Performance mode (faster 3D)' draws fewer
  points.

  Do not read values off the surface between two measured traces.
  The sheet there is interpolated. With Even rank spacing on, the
  depth axis shows rank, not value.
