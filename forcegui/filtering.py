"""
Low-pass filtering.   (MATLAB: lpbutter.m)
"""

import numpy as np
from scipy import signal as sps

from forcegui.matlab_compat import filtfilt


def lpbutter(x, cutoff_frequency, fsamp):
    """Zero-phase 5th-order Butterworth low-pass filter.

    INPUTS:
      x                 signal to be filtered
      cutoff_frequency  cutoff frequency (in Hz)
      fsamp             sampling frequency (in Hz)
    OUTPUT:
      the filtered signal

    Special cases (same as MATLAB):
      cutoff >= Nyquist (fsamp/2)  -> signal returned unchanged
      cutoff <= 0                  -> signal of zeros
    """
    if cutoff_frequency >= fsamp / 2:
        return x

    if cutoff_frequency <= 0:
        return 0 * np.asarray(x, dtype=float)

    # MATLAB: [b,a] = butter(5, cutoff_frequency/fsamp*2, 'low');
    normalised_cutoff = cutoff_frequency / fsamp * 2
    b, a = sps.butter(5, normalised_cutoff, btype="low")

    return filtfilt(b, a, np.asarray(x, dtype=float))
