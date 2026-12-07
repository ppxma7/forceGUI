"""
Spectral (frequency) analysis of the plateau.   (MATLAB: computeSpectralBands.m)

Notes
  Signal Energy: the total area under the squared signal curve across time.
  Signal Power:  the average energy per unit of time (equivalent to the
                 variance of the force trace).
"""

import math

import numpy as np
from scipy import signal as sps

from forcegui.matlab_compat import filtfilt, hanning, is_empty, nextpow2, matlab_round, take


def unfiltered_plateau(unfiltered, filtered, plateau, fallback):
    """The plateau cut from the force BEFORE the low-pass filter.
    (MATLAB: extractUnfilteredPlateau.m)

    The spectral bands go up to 30 Hz, but the plateau used for the other
    metrics (forcewave) has already been low-pass filtered (20 Hz by default),
    which would remove most of the 15-30 Hz band. So the PSD uses the same
    plateau samples taken from the unfiltered (calibrated, baseline-corrected)
    force instead.

    unfiltered  the whole unfiltered trace (app.Perf, or Data(ii).Force for TRAP_multi)
    filtered    the whole filtered trace it must match (app.PerfFilt / Data(ii).ForceFilt)
    plateau     [first, last] plateau samples, 1-based and inclusive (Segments.Plateau)
    fallback    what to use if the unfiltered plateau can't be found (forcewave)

    Returns (plateau signal, True) or (fallback, False). The fallback is used
    for fullstate files saved before Perf was exported, or if the unfiltered
    trace doesn't line up with the filtered one.
    """
    if is_empty(unfiltered) or is_empty(filtered) or is_empty(plateau):
        return fallback, False

    unfiltered = np.asarray(unfiltered, dtype=float)
    filtered = np.asarray(filtered, dtype=float)
    # must be one signal, the same length as the filtered trace
    if unfiltered.size != filtered.size or unfiltered.size != max(unfiltered.shape):
        return fallback, False
    unfiltered = np.ravel(unfiltered)

    plateau = np.ravel(plateau)
    first = int(plateau[0])
    last = int(plateau[1])
    if first < 1 or last > unfiltered.size or last <= first:
        return fallback, False

    return take(unfiltered, first, last), True


def compute_spectral_bands(force_trace, fs):
    """Low-pass filter the force trace at 35 Hz (3rd-order Butterworth),
    compute Welch's PSD for Low (1-5 Hz), Mid (5-15 Hz) and High (15-30 Hz),
    and build high-resolution STFT data for the Time-Frequency plot.

    Returns a dict with keys:
      Low, Mid, High, Total             absolute band power (N^2)
      Low_Rel, Mid_Rel, High_Rel        relative band power (%)
      t, filtF                          time vector and filtered force
      S_t, S_f, S_PdB, S_Lin            spectrogram time, frequency, power (dB), power (linear)
    """
    # Default output (returned as-is if the input is unusable)
    bands = {
        "Low": float("nan"),
        "Mid": float("nan"),
        "High": float("nan"),
        "Total": float("nan"),
        "Low_Rel": float("nan"),
        "Mid_Rel": float("nan"),
        "High_Rel": float("nan"),
        "t": np.array([]),       # Time vector for force trace
        "filtF": np.array([]),   # Low-pass filtered force trace
        "S_t": np.array([]),     # High-res TFS time vector
        "S_f": np.array([]),     # High-res TFS frequency vector
        "S_PdB": np.array([]),   # High-res TFS power matrix in dB
        "S_Lin": np.array([]),   # High-res TFS power matrix in absolute power
    }

    if force_trace is None or np.size(force_trace) == 0:
        return bands
    if fs is None or math.isnan(fs) or fs <= 0:
        return bands

    force_trace = np.ravel(force_trace).astype(float)
    N = len(force_trace)
    t = np.arange(N) / fs

    # 1. Low-pass filter at 35 Hz
    cutoff = min(35, (fs / 2) * 0.99)
    b, a = sps.butter(3, cutoff / (fs / 2), btype="low")
    filt_force = filtfilt(b, a, force_trace)

    bands["t"] = t
    bands["filtF"] = filt_force

    # Remove the mean (the steady force level) before any spectral analysis.
    # Otherwise the large DC component leaks through the Hanning window into
    # the 1-2 Hz bins and dominates Total power, so the band metrics would
    # mostly reflect how hard the person pushes rather than force fluctuations.
    # filtF above is left untouched so plots still show the real force.
    fluct = filt_force - np.mean(filt_force)

    # 2. Welch's PSD for average band metrics
    # Chops the force trace into overlapping 1 s chunks, runs an FFT on every
    # chunk and averages them. The Hanning window tapers the edges of each
    # chunk to prevent spectral leakage.
    window_length = int(matlab_round(fs))
    win = hanning(window_length)
    # noverlap = 1948   # from cabral 2024
    noverlap = int(matlab_round(window_length * 0.5))
    if noverlap >= window_length:
        noverlap = max(0, window_length - 1)

    # MATLAB pwelch's default FFT length
    nfft_welch = max(256, 2 ** nextpow2(window_length))

    # detrend=False because the mean has already been removed above (and
    # MATLAB's pwelch does not detrend, so both versions match)
    f, pxx = sps.welch(fluct, fs=fs, window=win, nperseg=window_length,
                       noverlap=noverlap, nfft=nfft_welch, detrend=False,
                       return_onesided=True, scaling="density", average="mean")

    # 3. Frequency step size and band indices
    df = f[1] - f[0]   # frequency resolution (Hz)

    low_idx = (f >= 1) & (f < 5)
    mid_idx = (f >= 5) & (f < 15)
    high_idx = (f >= 15) & (f <= 30)

    # Total power across the analysed range (N^2)
    total_power = np.sum(pxx) * df

    # --- Absolute integrated band power (N^2) ---
    # Sum the PSD values within the band and multiply by the frequency step.
    if np.any(low_idx):
        bands["Low"] = float(np.sum(pxx[low_idx]) * df)
    else:
        bands["Low"] = 0.0

    if np.any(mid_idx):
        bands["Mid"] = float(np.sum(pxx[mid_idx]) * df)
    else:
        bands["Mid"] = 0.0

    if np.any(high_idx):
        bands["High"] = float(np.sum(pxx[high_idx]) * df)
    else:
        bands["High"] = 0.0

    bands["Total"] = float(total_power)

    # --- Relative band power (%) ---
    # The share of the total force spectrum that each band contributes.
    if total_power > 0:
        bands["Low_Rel"] = bands["Low"] / total_power * 100
        bands["Mid_Rel"] = bands["Mid"] / total_power * 100
        bands["High_Rel"] = bands["High"] / total_power * 100
    else:
        bands["Low_Rel"] = 0.0
        bands["Mid_Rel"] = 0.0
        bands["High_Rel"] = 0.0

    # 4. High-resolution TFS spectrogram
    # A 2-D time-frequency map showing how the frequency content changes over
    # time. Similar to Welch but with a sliding window and no averaging.
    stft_win_len = int(matlab_round(fs * 1.0))   # 1 s window for sharp frequency definition
    if stft_win_len < 32:
        stft_win_len = 32
    stft_overlap = int(matlab_round(stft_win_len * 0.95))   # 95% overlap for dense time steps

    # High NFFT zero-padding interpolates fine frequency bins (e.g. 4096 points)
    nfft = max(4096, 2 ** nextpow2(stft_win_len * 4))

    S, F_spec, T_spec = _matlab_spectrogram(fluct, hanning(stft_win_len),
                                            stft_overlap, nfft, fs)

    # Power in decibels (eps avoids log of zero)
    eps = np.finfo(float).eps
    P_dB = 10 * np.log10(np.abs(S) ** 2 + eps)

    # Absolute power density (always >= 0), but hard to see high frequencies
    P_linear = np.abs(S) ** 2 / (fs * np.sum(hanning(stft_win_len) ** 2))

    # Restrict frequency output range up to 35 Hz
    freq_mask = F_spec <= cutoff

    bands["S_f"] = F_spec[freq_mask]
    bands["S_t"] = T_spec
    bands["S_PdB"] = P_dB[freq_mask, :]
    bands["S_Lin"] = P_linear[freq_mask, :]

    return bands


def _matlab_spectrogram(x, window, noverlap, nfft, fs):
    """MATLAB [S, F, T] = spectrogram(x, window, noverlap, nfft, fs) for a real signal.

    S  complex FFT of each windowed segment (rows = frequencies, columns = times)
    F  frequencies (Hz), 0 .. fs/2
    T  time (s) at the middle of each segment
    """
    window_length = len(window)
    step = window_length - noverlap
    n_segments = (len(x) - noverlap) // step

    n_freqs = nfft // 2 + 1
    S = np.zeros((n_freqs, n_segments), dtype=complex)

    for k in range(n_segments):
        start = k * step
        segment = x[start:start + window_length] * window
        S[:, k] = np.fft.rfft(segment, nfft)

    F = np.arange(n_freqs) * fs / nfft
    T = (window_length / 2 + np.arange(n_segments) * step) / fs
    return S, F, T
