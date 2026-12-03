"""
Small helper functions that reproduce MATLAB behaviour exactly.

Why this file exists
--------------------
Python (numpy/scipy) and MATLAB have functions with the same names that give
*slightly different answers* because of different defaults. For example:

  * MATLAB  std(x)    divides by N-1,  numpy np.std(x) divides by N
  * MATLAB  round(2.5) = 3,            numpy np.round(2.5) = 2
  * MATLAB  hanning(L) has no zeros at the ends, scipy's hann(L) does
  * MATLAB  filtfilt pads the signal by a different amount than scipy

To make the Python forceGUI give the SAME numbers as the MATLAB forceGUI,
every place in the code that needs one of these uses the helper below instead.
Each helper says which MATLAB function it copies.

Index convention
----------------
MATLAB counts from 1, Python counts from 0. forceGUI stores segment indices
(Ramp1, Ramp2, Plateau) in the *_fullstate.mat files, and those files must stay
compatible with the MATLAB version. So the app keeps segment indices
1-based, exactly like MATLAB, and uses `take()` below to cut them out of a
signal. That way the numbers you see in the .mat files are identical in both
versions.
"""

import math
import re

import numpy as np
from scipy import signal as sps


# ---------------------------------------------------------------------------
# "Is this empty?"  (MATLAB: isempty)
# ---------------------------------------------------------------------------
def is_empty(value):
    """MATLAB isempty(). Treats None, empty arrays, empty lists, empty dicts
    and empty strings as empty."""
    if value is None:
        return True
    if isinstance(value, np.ndarray):
        return value.size == 0
    if isinstance(value, (list, tuple, dict, str)):
        return len(value) == 0
    return False


def empty_signal():
    """The Python stand-in for MATLAB's [] when a *signal* is missing.
    An empty numpy array behaves like [] in arithmetic (empty in, empty out)."""
    return np.array([])


# ---------------------------------------------------------------------------
# Indexing with MATLAB-style (1-based, inclusive) indices
# ---------------------------------------------------------------------------
def take(sig, first, last):
    """MATLAB sig(first:last), where first and last are 1-based and the
    range INCLUDES last.

    Example: take(x, 1, 3) returns the first three samples, like x(1:3).
    """
    first = int(first)
    last = int(last)
    # Python slice x[a:b] starts at index a (0-based) and stops BEFORE b.
    start_python = first - 1
    stop_python = last
    return sig[start_python:stop_python]


# ---------------------------------------------------------------------------
# Rounding (MATLAB: round)
# ---------------------------------------------------------------------------
def matlab_round(x):
    """MATLAB round(): halves are rounded AWAY from zero (2.5 -> 3, -2.5 -> -3).

    numpy's np.round rounds halves to the nearest EVEN number (2.5 -> 2),
    which would give different window sizes and indices.
    Returns a float (or a float array).
    """
    x = np.asarray(x, dtype=float)
    rounded = np.sign(x) * np.floor(np.abs(x) + 0.5)
    if rounded.ndim == 0:
        return float(rounded)
    return rounded


def round_to_int(x):
    """MATLAB round() for a single number, returned as a Python int (handy for indices)."""
    return int(matlab_round(x))


# ---------------------------------------------------------------------------
# Basic statistics
# ---------------------------------------------------------------------------
def std(x):
    """MATLAB std(x): sample standard deviation (divides by N-1).
    MATLAB returns 0 for a single value, so we do too."""
    x = np.asarray(x, dtype=float)
    if x.size == 1:
        return 0.0
    return float(np.std(x, ddof=1))


def mean(x):
    """MATLAB mean(x). Returns NaN for an empty input (like MATLAB)."""
    x = np.asarray(x, dtype=float)
    if x.size == 0:
        return float("nan")
    return float(np.mean(x))


def pearson_corr(a, b):
    """MATLAB corr(a(:), b(:)): Pearson correlation coefficient."""
    a = np.ravel(a).astype(float)
    b = np.ravel(b).astype(float)
    return float(np.corrcoef(a, b)[0, 1])


def trapz(y):
    """MATLAB trapz(y): area under y with a spacing of 1 between samples."""
    return float(np.trapezoid(y))


# ---------------------------------------------------------------------------
# Signal processing
# ---------------------------------------------------------------------------
def filtfilt(b, a, x):
    """MATLAB filtfilt(b, a, x): zero-phase forward-and-backward filtering.

    scipy.signal.filtfilt does the same thing, but pads the ends of the signal
    by a slightly different number of samples. MATLAB pads by
    3 * (filter order), so we tell scipy to do the same.
    Works along the first dimension (each column separately), like MATLAB.
    """
    filter_length = max(len(a), len(b))
    pad_length = 3 * (filter_length - 1)
    x = np.asarray(x, dtype=float)
    return sps.filtfilt(b, a, x, axis=0, padtype="odd", padlen=pad_length)


def hanning(n):
    """MATLAB hanning(n) -- NOTE: not the same as MATLAB hann(n)!

    MATLAB's hanning() leaves out the zero at each end of the window:
        w(k) = 0.5 * (1 - cos(2*pi*k / (n+1))),   k = 1..n
    """
    k = np.arange(1, n + 1)
    w = 0.5 * (1.0 - np.cos(2.0 * np.pi * k / (n + 1)))
    return w


def nextpow2(n):
    """MATLAB nextpow2(n): smallest p such that 2^p >= |n|."""
    n = abs(n)
    if n == 0:
        return 0
    return int(math.ceil(math.log2(n)))


def downsample(x, factor):
    """MATLAB downsample(x, factor): keep every factor-th sample, starting with the first."""
    return x[::factor]


def xcorr(x, y):
    """MATLAB [c, lags] = xcorr(x, y): cross-correlation of two signals.

    c(m) = sum over n of  x(n + m) * y(n),   for lags m = -(N-1) ... (N-1).
    If the signals have different lengths, the shorter one is zero-padded
    (MATLAB does the same). Returns (c, lags) as numpy arrays.
    """
    x = np.ravel(x).astype(float)
    y = np.ravel(y).astype(float)

    n = max(len(x), len(y))
    x_padded = np.zeros(n)
    y_padded = np.zeros(n)
    x_padded[: len(x)] = x
    y_padded[: len(y)] = y

    # scipy's correlate uses an FFT for long signals (MATLAB does too)
    c = sps.correlate(x_padded, y_padded, mode="full")
    lags = np.arange(-(n - 1), n)
    return c, lags


def resample(x, p, q):
    """MATLAB resample(x, p, q): change the sample rate of x by a factor p/q.

    MATLAB designs its anti-aliasing filter in a specific way (a windowed
    ideal low-pass filter with a Kaiser window, beta = 5, 10 lobes each side).
    We build that exact same filter here and hand it to scipy, which then
    does the same polyphase filtering and delay correction as MATLAB.
    """
    x = np.ravel(x).astype(float)

    # MATLAB first reduces p/q to its simplest form
    divisor = math.gcd(int(p), int(q))
    p = int(p) // divisor
    q = int(q) // divisor
    if p == q:
        return x.copy()

    # --- the filter MATLAB uses (see "edit resample" in MATLAB) ---
    pq_max = max(p, q)
    cutoff = 1.0 / 2.0 / pq_max          # cutoff in cycles/sample
    n_lobes = 10
    filter_length = 2 * n_lobes * pq_max + 1
    half = (filter_length - 1) // 2
    k = np.arange(-half, half + 1)

    ideal_lowpass = 2.0 * cutoff * np.sinc(2.0 * cutoff * k)
    kaiser_window = sps.windows.kaiser(filter_length, 5.0)
    h = ideal_lowpass * kaiser_window
    # (MATLAB then multiplies h by p; scipy does that step itself)

    return sps.resample_poly(x, p, q, window=h)


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------
def num2str(value):
    """MATLAB num2str() for the simple numbers used in field names:
    5.0 -> '5', 2.5 -> '2.5'."""
    return f"{value:g}"


def str2num(text):
    """MATLAB str2num() for a list of numbers typed by the user, e.g.
    '5 2', '[5, 2]' or '10;3'. Returns a list of floats (empty if nothing valid)."""
    if text is None:
        return []
    cleaned = text.replace("[", " ").replace("]", " ")
    parts = re.split(r"[\s,;]+", cleaned.strip())
    numbers = []
    for part in parts:
        if part == "":
            continue
        try:
            numbers.append(float(part))
        except ValueError:
            # MATLAB's str2num returns [] if anything is not a number
            return []
    return numbers
