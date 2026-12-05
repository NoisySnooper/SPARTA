AXES TAB

The Axes tab sets the units, ranges, ticks and frame. The data does
not change.


AXES > AXIS

  Control           What it does                              Default
  X axis            wavelength, wavenumber or photon energy   wavelength
  Y axis            absorbance, a raw channel or a formula    absorbance
  Top axis          a second unit across the top              none
  Right axis        mirror of the left, or % transmittance    none
  Flip X / Flip Y   reverse an axis                           off
  Label gap         axis to label distance, points            4

  The conversions are in the Absorbance reference view. Keep X min
  above 0 for a top axis or a log X axis.


AXES > LIMITS & SCALE

  Control              What it does                       Default
  X / Y / Z min, max   axis limits; blank fits the data   blank
  Scale                linear or log, per axis            linear
  Reset axes           clear the limits and fit again     -

  A zoom on the plot fills these boxes, so the zoom holds. Return in
  a box applies it. Log scale drops points at or below zero. The Z
  row acts on 3D only.


AXES > TICKS

  Control                 What it does                 Default
  Major / minor spacing   tick step in axis units      blank (auto)
  Marks                   out, in or inout             out
  Minor ticks             draw minor ticks             off
  Ticks on all sides      ticks on top and right too   off
  Tick length, width      points                       3.5, 2.0, 0.8
  X format / Y format     decimals or scientific       auto
  Rotate X                tick label angle, 0 to 90    0


AXES > FRAME & GRID

  Control                 What it does                        Default
  Major grid              color, pattern, width, opacity      off
  Minor grid              the same, needs minor ticks         off
  Axis line               spine thickness, points             0.8
  Axis color              spine color; 'auto' follows theme   auto
  Hide top/right spines   two-spine journal look              off
