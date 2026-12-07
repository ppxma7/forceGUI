"""
The metric calculations.

MATLAB files: computeTRAP.m, computeMetrics.m, computeRampStuff.m,
              computeBilateralMVC.m

Each function returns a dict of metrics. The dict keys (and their ORDER) are
the same as the MATLAB struct fields, so that the *_fullstate.mat files and the
results table look the same in both versions.
"""

import numpy as np

from forcegui import figures
from forcegui.calibration import calibrate_trap
from forcegui.complexity import calc_entropy, dfa
from forcegui.filtering import lpbutter
from forcegui.matlab_compat import (downsample, is_empty, matlab_round, mean,
                                    num2str, pearson_corr, std, str2num, take,
                                    trapz, xcorr)


# ---------------------------------------------------------------------------
# Left/Right coupling (used by both TRAP and MCON in Multi Channel mode)
# ---------------------------------------------------------------------------
def _left_right_coupling(extra):
    """Filter the raw left and right traces over the plateau and compare them.

    extra is a dict with: LeftRaw, RightRaw, segment ([start, end], 1-based),
    fs and cutoff.  Returns (LRlag, LRcorr).
    """
    # Extract plateau indices
    idx1 = extra["segment"][0]
    idx2 = extra["segment"][1]

    # Extract raw L/R
    left = take(extra["LeftRaw"], idx1, idx2)
    right = take(extra["RightRaw"], idx1, idx2)

    # Filter them (same cutoff as GUI)
    left_filt = lpbutter(left, extra["cutoff"], extra["fs"])
    right_filt = lpbutter(right, extra["cutoff"], extra["fs"])

    # Cross-correlation of the mean-removed traces. Without removing the mean,
    # the mean x mean term adds a triangle peaking at zero lag that swamps
    # the real lag whenever there is a force offset.
    xc, lags = xcorr(left_filt - np.mean(left_filt),
                     right_filt - np.mean(right_filt))
    i_max = int(np.argmax(np.abs(xc)))

    lr_lag = float(lags[i_max])
    lr_corr = pearson_corr(left_filt, right_filt)
    return lr_lag, lr_corr


# ---------------------------------------------------------------------------
# MCON   (MATLAB: computeMetrics.m)
# ---------------------------------------------------------------------------
def compute_metrics(forcewave, targetwave, extra=None):
    """Tracking-error metrics for MCON: how well the force follows the target."""
    metrics = {}

    # Cross-correlation lag, on mean-removed signals (see _left_right_coupling)
    targetwave = np.asarray(targetwave, dtype=float)
    forcewave = np.asarray(forcewave, dtype=float)
    cross_corr, lags = xcorr(targetwave - np.mean(targetwave),
                             forcewave - np.mean(forcewave))
    max_index = int(np.argmax(np.abs(cross_corr)))
    metrics["lag"] = float(lags[max_index])

    # Correlation coefficient
    metrics["corr"] = pearson_corr(targetwave, forcewave)

    # Absolute error
    err = np.abs(np.asarray(forcewave) - np.asarray(targetwave))

    # AUC
    metrics["AUC"] = trapz(err)

    # Normalised AUC
    metrics["normAUC"] = metrics["AUC"] / len(targetwave)

    # Store error signal too (useful for plotting)
    metrics["errorSignal"] = err

    if not is_empty(extra):
        lr_lag, lr_corr = _left_right_coupling(extra)
        metrics["LRlag"] = lr_lag
        metrics["LRcorr"] = lr_corr

    return metrics


# ---------------------------------------------------------------------------
# TRAP   (MATLAB: computeTRAP.m)
# ---------------------------------------------------------------------------
def compute_trap(force_filt, fs, extra=None, cov_win=None):
    """Steadiness and complexity metrics for the plateau of a trapezoid.

    force_filt  filtered force segment (the plateau, app.forcewave)
    fs          sampling frequency
    extra       for multi-channel files: info to get the xcorr between the
                left and right force traces (or None)
    cov_win     optional text typed by the user with their own CoV window
                lengths in seconds, e.g. '10 3'. Default (None) is 5 and 2 s.
    """
    force_filt = np.ravel(force_filt).astype(float)
    n_samples = len(force_filt)
    metrics = {}

    # ----------------------------
    # Remove first 1 second
    # ----------------------------
    samples_to_remove = int(fs * 1)
    if n_samples > samples_to_remove:
        full_minus_1s = force_filt[samples_to_remove:]
    else:
        full_minus_1s = force_filt

    # ----------------------------
    # Lowest CoV windows (5s and 2s)
    # ----------------------------
    if is_empty(cov_win):
        window_times = [5, 2]
    else:
        window_times = str2num(cov_win)

    window_sizes = []
    for window_time in window_times:
        window_sizes.append(int(matlab_round(window_time * fs)))

    lowest_cov_data = [None] * len(window_sizes)
    best_cov = [float("nan")] * len(window_sizes)
    worst_cov = [float("nan")] * len(window_sizes)

    for w, window_size in enumerate(window_sizes):
        if n_samples < window_size:
            lowest_cov_data[w] = None
            continue

        # Slide a window along the plateau, one sample at a time,
        # and work out the CoV of every window position.
        num_segments = n_samples - window_size + 1
        cov_values = np.zeros(num_segments)

        for j in range(num_segments):
            window_data = force_filt[j:j + window_size]
            window_std = np.std(window_data, ddof=1)
            window_mean = np.mean(window_data)
            cov_values[j] = window_std / window_mean * 100

        min_index = int(np.argmin(cov_values))   # first position with the lowest CoV
        best_cov[w] = float(cov_values[min_index])
        worst_cov[w] = float(np.max(cov_values))
        lowest_cov_data[w] = force_filt[min_index:min_index + window_size]

    # ----------------------------
    # Min-max scaled CoV
    # ----------------------------
    min_force = float(np.min(force_filt))
    max_force = float(np.max(force_filt))

    if max_force > min_force:
        scaled_force = (force_filt - min_force) / (max_force - min_force)
        scaled_cov = (std(scaled_force) / mean(scaled_force)) * 100
    else:
        scaled_cov = float("nan")

    metrics["ScaledCoV"] = scaled_cov
    metrics["minForce"] = min_force
    metrics["maxForce"] = max_force

    # ----------------------------
    # CoV minus first 1 second
    # ----------------------------
    if len(full_minus_1s) > 2:
        mean_minus1 = mean(full_minus_1s)
        std_minus1 = std(full_minus_1s)
        cov_minus1 = (std_minus1 / mean_minus1) * 100
    else:
        mean_minus1 = float("nan")
        std_minus1 = float("nan")
        cov_minus1 = float("nan")

    metrics["mean_minus1"] = mean_minus1
    metrics["std_minus1"] = std_minus1
    metrics["CoV_minus1"] = cov_minus1

    # ----------------------------
    # Steady-state stats
    # ----------------------------
    metrics["steady_mean"] = mean(force_filt)
    metrics["steady_std"] = std(force_filt)
    metrics["steady_CoV"] = (metrics["steady_std"] / metrics["steady_mean"]) * 100

    # Per-window metrics (names follow the window length, e.g. CoV_5s, CoV_10s)
    for w, window_time in enumerate(window_times):
        tag = num2str(window_time)   # e.g. '5', '2', '10'
        window_data = lowest_cov_data[w]

        if window_data is not None:
            metrics[f"mean_{tag}s"] = mean(window_data)
            metrics[f"std_{tag}s"] = std(window_data)
            metrics[f"CoV_{tag}s"] = metrics[f"std_{tag}s"] / metrics[f"mean_{tag}s"] * 100
        else:
            metrics[f"mean_{tag}s"] = float("nan")
            metrics[f"std_{tag}s"] = float("nan")
            metrics[f"CoV_{tag}s"] = float("nan")

        metrics[f"worstCoV_{tag}s"] = worst_cov[w]
        metrics[f"ratioCoV_{tag}s"] = best_cov[w] / worst_cov[w]

    # ----------------------------
    # Yank (derivative of force)
    # ----------------------------
    dt = 1 / fs
    yank = np.diff(force_filt) / dt
    yank = np.concatenate(([yank[0]], yank))   # repeat the first value so the length matches

    metrics["mean_yank"] = float(np.mean(np.abs(yank)))
    metrics["RMS_yank"] = float(np.sqrt(np.mean(yank ** 2)))

    # ----------------------------
    # Entropy & DFA (downsampled by 20)
    # ----------------------------
    ds_factor = 20
    force_ds = downsample(force_filt, ds_factor)

    m = 2
    r = 0.1
    ap_en, samp_en = calc_entropy(force_ds, m, r)
    metrics["ApEn"] = ap_en
    metrics["SampEn"] = samp_en

    min_scale = 4
    max_scale = matlab_round(len(force_ds) / 4)
    num_scales = 20

    dfa_results = dfa(force_ds, min_scale, max_scale, num_scales)
    alpha57 = dfa_results[3]
    metrics["DFA57_alpha"] = alpha57

    if not is_empty(extra):
        lr_lag, lr_corr = _left_right_coupling(extra)
        metrics["LRlag"] = lr_lag
        metrics["LRcorr"] = lr_corr

    return metrics


# ---------------------------------------------------------------------------
# Ramps   (MATLAB: computeRampStuff.m)
# ---------------------------------------------------------------------------
def _fit_straight_line(ramp):
    """Fit a straight line to a ramp. Returns (fit, residuals)."""
    x = np.arange(1, len(ramp) + 1)
    p = np.polyfit(x, ramp, 1)
    fit = np.polyval(p, x)
    residuals = ramp - fit
    return fit, residuals


def compute_ramp_stuff(upramp, downramp, target_up=None, target_down=None):
    """How wobbly is the force around a perfectly straight ramp?

    A straight line is fitted to each ramp and the residuals measured.
    (target_up / target_down are accepted, like MATLAB, but not used: the
    target-based version is commented out in the MATLAB code.)
    Also opens a figure of both ramps and their fits.
    """
    upramp = np.ravel(upramp).astype(float)
    downramp = np.ravel(downramp).astype(float)

    fit_up, res_up = _fit_straight_line(upramp)
    fit_dn, res_dn = _fit_straight_line(downramp)

    M = {"up": {}, "down": {}}

    M["up"]["sd"] = std(res_up)
    M["up"]["rmse"] = float(np.sqrt(np.mean(res_up ** 2)))

    M["down"]["sd"] = std(res_dn)
    M["down"]["rmse"] = float(np.sqrt(np.mean(res_dn ** 2)))

    # Normalise by the range of the ramp: the wobble is X% of the total ramp amplitude
    M["up"]["rmse_norm"] = M["up"]["rmse"] / (np.max(upramp) - np.min(upramp))
    M["down"]["rmse_norm"] = M["down"]["rmse"] / (np.max(downramp) - np.min(downramp))

    figures.plot_ramp_fits(upramp, fit_up, M["up"]["rmse_norm"],
                           downramp, fit_dn, M["down"]["rmse_norm"])
    return M


# ---------------------------------------------------------------------------
# MVC   (MATLAB: computeBilateralMVC.m)
# ---------------------------------------------------------------------------
def compute_bilateral_mvc(data, rig, calib, cutoff):
    """MVC_Bilat, MVC_L and MVC_R, using the bilateral peak's index for L and R.

    Returns (mvc_bi, mvc_l, mvc_r, idx) where idx is 1-based like MATLAB.
    """
    force_left = data["ForceL"]
    force_right = data["ForceR"]

    # need to filter here otherwise get different numbers
    force_left_filt = lpbutter(force_left, cutoff, data["fs"])
    force_right_filt = lpbutter(force_right, cutoff, data["fs"])

    # Calibrate each channel independently
    force_left_cal, _ = calibrate_trap(force_left_filt, rig, "left", [], calib)
    force_right_cal, _ = calibrate_trap(force_right_filt, rig, "right", [], calib)

    both_columns = np.column_stack([force_left_filt, force_right_filt])
    force_bi_cal, _ = calibrate_trap(both_columns, rig, "bilateral", [], calib)

    # Bilat peak + its index
    peak_position = int(np.argmax(force_bi_cal))
    mvc_bi = float(force_bi_cal[peak_position])

    # L and R at that SAME index (not their own peaks)
    mvc_l = float(force_left_cal[peak_position])
    mvc_r = float(force_right_cal[peak_position])

    # debugging:
    print(f"L peak: {np.max(force_left_cal):.4f}, R peak: {np.max(force_right_cal):.4f}, "
          f"L MVC from Bi MVC index: {mvc_l:.4f}, L MVC from Bi MVC index: {mvc_r:.4f}")

    idx = peak_position + 1   # MATLAB index (1-based)
    return mvc_bi, mvc_l, mvc_r, idx
