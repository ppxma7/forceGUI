"""
Calibration: converting raw load-cell signals into Newtons.

MATLAB files: calibrateTRAP.m, calibrateDerby.m, defaultCalibration.m

The calibration VALUES live in default_calibration.py (edit that file for
your rig). This file holds the formulas.
"""

import importlib

import numpy as np

from forcegui import default_calibration as default_calibration_module

GRAVITY = 9.81


def get_default_calibration():
    """Return the calibration values from default_calibration.py.

    The file is re-read every time (importlib.reload) so that edits made via
    the "Edit Calib" button take effect straight away, the same as MATLAB,
    which always re-reads the .m file.
    """
    importlib.reload(default_calibration_module)
    return default_calibration_module.default_calibration()


def _column(raw, index):
    """Column `index` (0 = first) of an N x 2 array, like MATLAB raw(:,1)."""
    raw = np.asarray(raw, dtype=float)
    return raw[:, index]


def calibrate_trap(raw, rig, channel, target_raw, calib):
    """MATLAB: [forceN, targetN] = calibrateTRAP(raw, rig, channel, targetRaw, Calib)

    Used for TRAP, RAMP and MVC (not MCON on normal rigs, not Derby Chair).

    raw         force signal. For channel 'bilateral' this is an N x 2 array
                with Left in column 1 and Right in column 2.
    rig         'None', 'Ankle', 'Hand', 'Knee', 'Arm' or 'Custom'
    channel     'Left', 'Right' or 'Bilateral'
    target_raw  target signal (can be empty)
    calib       dict from get_default_calibration() (possibly edited by the GUI)

    Returns (force_newtons, target_newtons).
    """
    rig = rig.lower()
    channel = channel.lower()

    raw = np.asarray(raw, dtype=float)
    target_raw = np.asarray(target_raw, dtype=float)

    # --- NO CALIBRATION: pass through as-is ---
    if rig == "none":
        if channel == "bilateral" and raw.ndim == 2 and raw.shape[1] == 2:
            # otherwise bilat will plot two lines later
            force_n = _column(raw, 0) + _column(raw, 1)
            target_n = target_raw
        else:
            force_n = raw
            target_n = target_raw
        return force_n, target_n

    # --- ANKLE: linear regression (M + b) ---
    if rig == "ankle":
        if channel == "left":
            m = calib["ankle"]["Left"]["M"]
            b = calib["ankle"]["Left"]["b"]
            force_n = ((raw - b) / m) * GRAVITY
            target_n = ((target_raw - b) / m) * GRAVITY

        elif channel == "right":
            m = calib["ankle"]["Right"]["M"]
            b = calib["ankle"]["Right"]["b"]
            force_n = ((raw - b) / m) * GRAVITY
            target_n = ((target_raw - b) / m) * GRAVITY

        elif channel == "bilateral":
            m_left = calib["ankle"]["Left"]["M"]
            b_left = calib["ankle"]["Left"]["b"]
            m_right = calib["ankle"]["Right"]["M"]
            b_right = calib["ankle"]["Right"]["b"]

            force_left = ((_column(raw, 0) - b_left) / m_left) * GRAVITY
            force_right = ((_column(raw, 1) - b_right) / m_right) * GRAVITY
            target_left = ((target_raw - b_left) / m_left) * GRAVITY
            target_right = ((target_raw - b_right) / m_right) * GRAVITY

            force_n = force_left + force_right
            target_n = target_left + target_right
        return force_n, target_n

    # --- OTHER RIGS (hand, knee, arm, custom): simple scale factor ---
    scale_left = calib[rig]["Left"]["scale"]
    scale_right = calib[rig]["Right"]["scale"]

    if channel == "left":
        force_n = raw * scale_left * GRAVITY
        target_n = target_raw * scale_left * GRAVITY

    elif channel == "right":
        force_n = raw * scale_right * GRAVITY
        target_n = target_raw * scale_right * GRAVITY

    elif channel == "bilateral":
        force_n = (_column(raw, 0) * scale_left + _column(raw, 1) * scale_right) * GRAVITY
        target_n = (target_raw * scale_left + target_raw * scale_right) * GRAVITY

    return force_n, target_n


def calibrate_derby(perf_raw, target_raw, analysis_mode, calib):
    """MATLAB: [perfCal, targetCal] = calibrateDerby(perfRaw, targetRaw, analysisMode, Calib)

    Derby Chair uses one fixed scale factor (no 9.81).
    """
    scale = calib["derby"]["scale"]

    perf_cal = np.asarray(perf_raw, dtype=float) * scale

    if analysis_mode == "MCON":
        target_cal = np.asarray(target_raw, dtype=float) * scale
    else:
        # TRAP Derby Chair has no target
        target_cal = np.array([])

    return perf_cal, target_cal
