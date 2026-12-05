ABSORBANCE REFERENCE

The equations SPARTA uses, how a Run builds a spectrum, and when not
to trust a result.


ABSORBANCE

  SPARTA computes the absorbance at each wavelength from the
  dark-corrected sample and background counts:

      A = -log10[(S - D) / (B - D)]

  S is the sample, B the background (reference) and D the dark
  channel. A is blank (NaN) where the ratio is zero, negative or
  infinite. The
  definition is the Beer-Lambert absorbance (Swinehart, J. Chem.
  Educ. 39, 333, 1962).

      transmittance [%] = 100 * 10^(-A)
      wavenumber [cm-1] = 1e7 / wavelength [nm]
      energy [eV]       = 1239.84 / wavelength [nm]


FRINGE THICKNESS

  A layer of index n and thickness t gives a ripple that repeats in
  wavenumber (1/lambda). Maxima fall where 2 n t = m lambda, for whole
  numbers m. The ripple period is therefore:

      delta(1/lambda) = 1 / (2 n t)

  The FFT over 1/lambda puts the ripple at f = 2 n t. SPARTA reports
  n*t = f / 2, in um. Divide by n for the physical thickness. The
  relation is the thin-film interference condition (Swanepoel, J.
  Phys. E 16, 1214, 1983).


HOW A RUN BUILDS A SPECTRUM

  1. Files group by DAC, sample, value and branch.
  2. Each group anchors on the sample channel at its highest retake.
     Without a sample, it anchors on the background, then the dark.
  3. Other channels pair by retake number, else by their latest.
  4. The segments all channels share are joined and sorted by
     wavelength. A group with no shared segment is skipped.
  5. A channel on another wavelength grid is interpolated onto the
     anchor grid. Points outside its own range become NaN.
  6. A group without all three channels loads as raw counts. Its
     label carries a tag such as [S only] or [S+B].


DO NOT TRUST THIS WHEN

  - A is near 4 or above. Little light reached the detector, and the
    ratio is noise.
  - A is negative over a range. The sample is brighter than the
    background: lamp drift or a mismatched pair.
  - The value reads 0. The file name may have had no value token.
    The log then says "assumed 0 GPa".
  - An n*t point falls off the trend. The detector may have found a
    harmonic at 2 or 3 times the true path. Check its p-value.
  - You read n*t as a thickness. It is the optical path, n times t.
  - You read 'Absorption coefficient' as alpha. It divides by n*t,
    so it equals alpha / n.
  - A band is narrower than the Savitzky-Golay window. Smoothing
    flattens it.
  - A notch sits on a real absorption band. Defringing removes part
    of the band. Check with 'Defringe compare'.
  - You read the 3D shape between two traces. That surface is
    interpolated.
