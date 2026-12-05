NAMING SYSTEM

A Run reads five pieces from each file name: DAC, sample, value,
channel and grating segment. A branch tag (C or D) and a retake are
optional. A naming profile says where each piece sits. The button
under the Input box opens the profile editor.


THE BUILT-IN PROFILE

  The profile '22-IR-1 default' is read-only and reads this grammar:

      vis_{DAC}_{Sample}[_{Pressure}][_bg|_s][_C|_D][_rep][.{seq}]

  - The name starts with vis and has at least three tokens.
  - No channel token means dark, _bg means background, _s sample.
  - _C or _D is the branch. A digit token is the retake. Either may
    come first.
  - The value uses p as the decimal mark: 1p39 is 1.39.
  - A missing value reads as 0, and the log says so.
  - The segment is the digits after the last dot. No dot means
    segment 1.


CUSTOM PROFILE FIELDS

  Field                 What it sets                    Example
  Prefix                fixed first token, dropped      vis
  Separator             text between tokens             _ or _,-
  <Series> decimal      decimal mark of the value       p . or ,
  Strip units           unit text cut from the value    gpa,kbar
  Segment sep           text before the segment         . or _seg
  Numbering             digits (.001) or letters (.a)   digits
  No number =           segment of a bare name          1 or reject
  Channel keyword(s)    background, sample, dark        bg,ref
  Branch keyword(s)     compression, decompression      c / d
  Default DAC Name      DAC when names omit it          Y04
  Default Sample Name   sample when names omit it       Arch29
  Token order           meaning of each token           chips

  Keywords, prefix, units and letter segments ignore case. DAC and
  sample keep their case, because they become file names.


HOW A NAME IS PARSED

  1. A trailing .csv is removed.
  2. The text after the rightmost segment separator becomes the
     segment, if it decodes. Otherwise 'No number =' applies.
  3. The rest splits on the separator. The prefix token is dropped.
  4. The token order walks left to right. dac and sample always take
     a token. Value, channel, branch and retake take one only when it
     fits, else they pass.
  5. A token left over skips the file: "unrecognized trailing token".
  6. Defaults fill the gaps: value 0, channel dark, retake 1.

  The dialog names the value field after the Series variable, such
  as Pressure.


WORKED EXAMPLES

  1. vis_Y04_Arch29_26p0_s.003 under the built-in profile.
  2. vis-D42-fo90-15.3GPa-s-c-2.003 under a custom profile: Prefix
     vis, Separator -, decimal '.', Strip units gpa, Segment sep '.'.
     The token order is dac, sample, value, role, branch, rep.
  3. 12p5_bg.001 from a single-cell folder: Prefix blank, Default DAC
     Name Y04, Default Sample Name Arch29. The token order is value,
     role.

  Ex.   DAC   Sample   Value   Channel      Branch   Rep   Seg
  1     Y04   Arch29   26.0    sample       none     1     3
  2     D42   fo90     15.3    sample       C        2     3
  3     Y04   Arch29   12.5    background   none     1     1

  Ex.   File the Run writes
  1     Y04_Arch29_26p0_absorbance.csv
  2     D42_fo90_15p3_C_absorbance.csv
  3     Y04_Arch29_12p5_absorbance.csv

  The built-in profile keeps the value token as written (26p0). A
  custom profile writes the number with p for the decimal (15p3).


TRAPS

  Decimal equal to segment separator: with '.' for both, a name ending
  in 2.5 reads the 5 as a segment. Use p as the decimal.

  Token separator equal to segment separator: any last token that
  decodes becomes the segment. Give segments their own separator.


FIXING ONE FILE

  Double-click a Preview row, or press 'Fix selected...', to type its
  fields. A fix beats the profile, and a fix that gives a channel
  brings back a skipped file. 'Exclude selected' leaves a file out.
  SPARTA stores fixes per folder and applies them on every Run.
