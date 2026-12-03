"""
DEFAULT CALIBRATION   (MATLAB: defaultCalibration.m)

Users can edit this file to update calibration values for their rig.
Do not change the structure names.

The "Edit Calib" button in the app opens this file. The app re-reads it every
time you press Filter, so you can change a value, save, and press Filter again
without restarting the app.
"""


def default_calibration():
    calib = {}

    # --- ANKLE (linear regression: M and b) ---
    calib["ankle"] = {
        "Left":  {"M": 0.0938, "b": 0.0206},
        "Right": {"M": 0.1282, "b": 0.027019},
    }

    # Mollie
    # calib["ankle"]["Right"] = {"M": 135.92, "b": 0.06250374}

    # --- HAND (simple scale factor) ---
    calib["hand"] = {
        "Left":  {"scale": 1.070},
        "Right": {"scale": 1.070},
    }

    # --- KNEE ---
    calib["knee"] = {
        "Left":  {"scale": 11},
        "Right": {"scale": 19.6},
    }

    # --- ARM ---
    calib["arm"] = {
        "Left":  {"scale": 21.2},
        "Right": {"scale": 10.7},
    }

    # --- DERBY CHAIR ---
    # Single scale factor for both TRAP and MCON
    # calib["derby"] = {"scale": 0.1823}
    calib["derby"] = {"scale": 208}

    # --- CUSTOM ---
    calib["custom"] = {
        "Left":  {"scale": 1},
        "Right": {"scale": 1},
    }

    return calib
