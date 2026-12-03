"""
Complexity metrics: Approximate Entropy, Sample Entropy and DFA.

MATLAB files: FastApEn.m, FastSampEn.m, calc_entropy.m, DFA.m
"""

import numpy as np
from scipy.spatial.distance import cdist

from forcegui import figures
from forcegui.matlab_compat import matlab_round, std


def _embed(U, n_rows, length):
    """Build the matrix of overlapping patterns used by ApEn/SampEn.
    Row i holds U[i], U[i+1], ..., U[i+length-1]."""
    X = np.zeros((n_rows, length))
    for i in range(n_rows):
        X[i, :] = U[i:i + length]
    return X


def fast_ap_en(U, m, r):
    """MATLAB: FastApEn(U, m, r) -- Approximate Entropy.

    m  embedding dimension (pattern length)
    r  tolerance, as a fraction of the standard deviation of U
    """
    U = np.ravel(U).astype(float)
    N = len(U)
    r = r * std(U)   # Scale r by standard deviation

    # Precompute m and m+1 pattern matrices
    # (note: N-m rows for m, N-m-1 rows for m+1, exactly as in the MATLAB code)
    Xm = _embed(U, N - m, m)
    Xm1 = _embed(U, N - m - 1, m + 1)

    # Distance between two patterns = largest absolute difference
    # (MATLAB pdist2(..., 'chebychev') = scipy cdist(..., 'chebyshev'))
    Dm = cdist(Xm, Xm, "chebyshev")
    Dm1 = cdist(Xm1, Xm1, "chebyshev")

    Cm = np.sum(Dm <= r, axis=1) / (N - m)
    Cm1 = np.sum(Dm1 <= r, axis=1) / (N - m - 1)

    # Compute ApEn
    ap_en = np.mean(np.log(np.maximum(Cm, 1e-10))) - np.mean(np.log(np.maximum(Cm1, 1e-10)))
    return float(ap_en)


def fast_samp_en(U, m, r):
    """MATLAB: FastSampEn(U, m, r) -- Sample Entropy."""
    U = np.ravel(U).astype(float)
    N = len(U)
    r = r * std(U)   # Scale r by standard deviation

    # Construct embedded matrices for patterns of length m and m+1
    Xm = _embed(U, N - m, m)
    Xm1 = _embed(U, N - m - 1, m + 1)

    # Compute pairwise distances
    Dm = cdist(Xm, Xm, "chebyshev")
    Dm1 = cdist(Xm1, Xm1, "chebyshev")

    # Count matches (excluding self-matches, hence the -1)
    B = np.sum(Dm <= r, axis=1) - 1
    A = np.sum(Dm1 <= r, axis=1) - 1

    # Compute probabilities
    B_prob = np.sum(B) / ((N - m) * (N - m - 1))
    A_prob = np.sum(A) / ((N - m - 1) * (N - m - 2))

    # Compute SampEn
    if B_prob == 0:
        return float("nan")   # Avoid log(0)

    with np.errstate(divide="ignore"):
        samp_en = -np.log(A_prob / B_prob)
    return float(samp_en)


def calc_entropy(U, m, r):
    """MATLAB: [ApEn, SampEn] = calc_entropy(U, m, r)"""
    ap_en = fast_ap_en(U, m, r)
    samp_en = fast_samp_en(U, m, r)
    return ap_en, samp_en


# ---------------------------------------------------------------------------
# Detrended Fluctuation Analysis
# ---------------------------------------------------------------------------
def dfa(signal, min_scale, max_scale, num_scales):
    """MATLAB: [alpha, F, n_vals, alpha57, F57, n_vals57] = DFA(signal, min_scale, max_scale, num_scales)

    Detrended Fluctuation Analysis (DFA) scaling exponent.
    Includes no specified box size (DFA), and specified as 57 (DFA57) as per
    previous pubs.

    Inputs:
      signal      input time series (1-D)
      min_scale   minimum window size (e.g. 4)
      max_scale   maximum window size (e.g. length(signal)/4)
      num_scales  number of scales to analyse (e.g. 20)
    Outputs (as a tuple, same order as MATLAB):
      alpha, F, n_vals           DFA with num_scales window sizes
      alpha57, F57, n_vals57     DFA with exactly 57 log-spaced window sizes
    Also opens a figure of both fits (like MATLAB).
    """
    signal = np.ravel(signal).astype(float)
    N = len(signal)

    # Step 1: Compute Integrated Profile
    profile = np.cumsum(signal - np.mean(signal))

    # --- DFA using user-defined num_scales ---
    n_vals = np.logspace(np.log10(min_scale), np.log10(max_scale), num_scales)
    n_vals = np.unique(matlab_round(n_vals))   # unique integer window sizes
    F = _compute_F(profile, n_vals, N)
    alpha = _compute_alpha(n_vals, F)

    # --- DFA57: using exactly 57 log-spaced box sizes ---
    n_vals57 = np.logspace(np.log10(4), np.log10(max_scale), 57)
    n_vals57 = np.unique(matlab_round(n_vals57))
    F57 = _compute_F(profile, n_vals57, N)
    alpha57 = _compute_alpha(n_vals57, F57)

    # --- Plot DFA Results ---
    figures.plot_dfa(n_vals, F, alpha, n_vals57, F57, alpha57)

    return alpha, F, n_vals, alpha57, F57, n_vals57


def _compute_F(profile, n_vals, N):
    """Fluctuation function F(n): for each window size n, cut the profile into
    windows, remove a straight-line trend from each, and average the RMS."""
    F = np.zeros(len(n_vals))

    for i, n_float in enumerate(n_vals):
        n = int(n_float)
        num_segments = N // n
        rms_values = np.zeros(num_segments)

        x = np.arange(1, n + 1)
        for j in range(num_segments):
            segment = profile[j * n:(j + 1) * n]
            p = np.polyfit(x, segment, 1)   # Linear detrend
            trend = np.polyval(p, x)
            detrended = segment - trend
            rms_values[j] = np.sqrt(np.mean(detrended ** 2))   # Compute RMS

        F[i] = np.mean(rms_values)   # Average RMS across all segments

    return F


def _compute_alpha(n_vals, F):
    """Slope of log(F) against log(n): the DFA scaling exponent."""
    log_n = np.log(n_vals)
    log_F = np.log(F)
    p = np.polyfit(log_n, log_F, 1)   # Fit linear model in log-log space
    return float(p[0])
