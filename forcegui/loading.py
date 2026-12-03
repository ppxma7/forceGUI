"""
Loading data files and small data helpers.

MATLAB files: loadData_generic.m, loadData_redo.m, pickField.m,
              getTargetOrEmpty.m, getTimeAxis.m, loadContractionLabels.m,
              scaleTarget.m

How loading works (same as MATLAB):
  1. templates.select_template() picks a "template" from the dropdown settings.
  2. load_data_generic() uses that template to unpack the .mat file.

A template is a dict with these parts (see templates.py):
  "type"       a name, e.g. "single"
  "fields"     {output name: [accepted variable names in the file]}
  "fallbacks"  {output name: function(S) used when no accepted name is found}
  "scaling"    {output name: function(value, force) applied after loading}
  "special"    optional extras: "extract" (custom unpacking that runs first),
               "segment" (TRAP_multi: does everything itself), "RawForce"
"""

import os

import numpy as np

from forcegui.force_aliases import force_aliases
from forcegui.matfile import load_mat
from forcegui.matlab_compat import empty_signal, is_empty, resample


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def first_alias_present(S, aliases):
    """Return the first name in `aliases` that is a variable in S, or None.
    (MATLAB: find(isfield(S, aliases), 1))"""
    for name in aliases:
        if name in S:
            return name
    return None


def pick_field(S, aliases, default):
    """MATLAB pickField.m: value of the first alias found in S, else default."""
    name = first_alias_present(S, aliases)
    if name is None:
        return default
    return S[name]


def get_target_or_empty(data, field):
    """MATLAB getTargetOrEmpty.m: data[field] if it exists and is not empty."""
    if field in data and not is_empty(data[field]):
        return data[field]
    return empty_signal()


def is_numeric_value(value):
    """MATLAB isnumeric(value) || islogical(value)"""
    if isinstance(value, np.ndarray):
        return True
    if isinstance(value, (int, float, bool)):
        return True
    return False


def vectorise(value):
    """MATLAB value(:) -- turn any numeric array into one long column.
    MATLAB reads matrices column by column, hence order='F'."""
    if isinstance(value, np.ndarray):
        return np.ravel(value, order="F")
    return value


def first_cell(value):
    """MATLAB value{1} for a cell array. Returns value itself if it is not a cell."""
    if isinstance(value, list):
        return value[0]
    return value


# ---------------------------------------------------------------------------
# Time axis   (MATLAB: getTimeAxis.m)
# ---------------------------------------------------------------------------
def get_time_axis(s, n):
    """Time axis (in seconds) for plotting n samples.

    Works with a single recording (dict) or a TRAP_multi list of contractions.
      1. If a Time vector exists, use it, shifted so it starts at 0.
      2. Otherwise build it from the sampling frequency: (0 .. n-1) / fs.
      3. Otherwise return sample numbers 1 .. n.
    """
    # If s is a list of contractions, use the first one
    # (MATLAB looked for a 'CurrentContraction' field, which never exists in Data)
    if isinstance(s, list):
        s_target = s[0]
        current = s[0].get("CurrentContraction")
        if len(s) > 1 and not is_empty(current):
            s_target = s[int(current) - 1]
    else:
        s_target = s

    time_names = ["Time", "time", "t", "TimeVector"]
    fs_names = ["fs", "fsamp", "Fs", "SamplingFrequency", "SampleRate"]

    time_name = first_alias_present(s_target, time_names)
    fs_name = first_alias_present(s_target, fs_names)

    # 1. Try to use an existing Time vector
    if time_name is not None:
        t_vec = s_target[time_name]
        if not is_empty(t_vec):
            t_vec = np.ravel(t_vec).astype(float)
            t_vec = t_vec - t_vec[0]   # ZERO-BASELINE: shift so the axis starts at 0.0 s

            if len(t_vec) >= n:
                return t_vec[:n]

            # The requested length is longer than the stored time vector:
            # extend it using fs
            if fs_name is not None and not is_empty(s_target[fs_name]):
                dt = 1.0 / s_target[fs_name]
                n_extra = n - len(t_vec)
                extra = t_vec[-1] + np.arange(1, n_extra + 1) * dt
                return np.concatenate((t_vec, extra))

            return np.arange(1, n + 1, dtype=float)   # fallback

    # 2. No time vector: compute it from the sampling frequency
    if fs_name is not None and not is_empty(s_target[fs_name]):
        fs = s_target[fs_name]
        return np.arange(n) / fs

    # 3. Fallback: sample numbers
    return np.arange(1, n + 1, dtype=float)


# ---------------------------------------------------------------------------
# TRAP_multi labels   (MATLAB: loadContractionLabels.m)
# ---------------------------------------------------------------------------
def load_contraction_labels(folder):
    """Read contractionLabels.txt (one label per line) from the data folder.
    Returns a list of labels, or an empty list if the file does not exist."""
    txt_file = os.path.join(folder, "contractionLabels.txt")
    if not os.path.isfile(txt_file):
        return []

    with open(txt_file, "r", encoding="utf-8") as f:
        lines = f.readlines()

    labels = []
    for line in lines:
        line = line.strip()
        if line != "":   # remove empty lines
            labels.append(line)
    return labels


# ---------------------------------------------------------------------------
# Target scaling   (MATLAB: scaleTarget.m)
# ---------------------------------------------------------------------------
def scale_target(target, raw):
    """Min-max rescale the target so it spans the same range as the raw force.
    If the lengths differ, the target is first resampled to the force length."""
    target = np.ravel(target).astype(float)
    raw = np.ravel(raw).astype(float)

    # If lengths differ, resample target
    if len(target) != len(raw):
        target = resample(target, len(raw), len(target))

    t_min = np.min(target)
    t_max = np.max(target)

    if t_max == t_min:
        # Flat target -> map to the mean of raw
        return np.ones(len(raw)) * np.mean(raw)

    r_min = np.min(raw)
    r_max = np.max(raw)

    return (target - t_min) / (t_max - t_min) * (r_max - r_min) + r_min


# ---------------------------------------------------------------------------
# The generic loader   (MATLAB: loadData_generic.m)
# ---------------------------------------------------------------------------
def load_data_generic(filepath, template):
    """Load a .mat file and unpack it as described by `template`.

    Returns a dict (one recording) or, for TRAP_multi, a list of dicts
    (one per contraction).
    """
    S = load_mat(filepath)
    data = {}
    A = force_aliases()

    special = template["special"]
    fallbacks = template["fallbacks"]

    # ------------------------------------------------------------
    # MULTI-CONTRACT (TRAP_multi): the template does all the work
    # ------------------------------------------------------------
    if "segment" in special:
        return special["segment"](S)

    # ------------------------------------------------------------
    # MULTI-CHANNEL etc.: a custom extractor runs first
    # ------------------------------------------------------------
    if "extract" in special:
        data = special["extract"](S)

    # ------------------------------------------------------------
    # STANDARD FIELD RESOLUTION
    # This bit is really key: based on the template, unpack the file.
    # ------------------------------------------------------------
    for key, aliases in template["fields"].items():

        # Skip if the special extractor already filled in this field
        if key in data:
            continue

        # Find the first accepted name that exists in the file
        match = first_alias_present(S, aliases)

        if match is not None:
            val = S[match]

            is_matrix = isinstance(val, np.ndarray) and val.ndim == 2 and min(val.shape) > 1
            if key == "Force" and is_matrix:
                raise ValueError(f"Force is a {val.shape[0]}x{val.shape[1]} matrix. "
                                 f"For multi-channel files set Mode = Multi Channel.")

            # make sure data is vectorised
            if is_numeric_value(val):
                val = vectorise(val)
            data[key] = val

        elif key in fallbacks:
            val = fallbacks[key](S)
            if is_numeric_value(val):
                val = vectorise(val)
            data[key] = val

        else:
            data[key] = empty_signal()

    if "Force" in data and is_empty(data["Force"]):
        raise ValueError("No force variable found. Looked for: " + ", ".join(A["Force"]))

    # ------------------------------------------------------------
    # SAMPLING FREQUENCY
    # ------------------------------------------------------------
    fs_name = first_alias_present(S, A["fs"])
    if "fs" in data and not is_empty(data["fs"]):
        pass   # already set by special.extract
    elif fs_name is not None:
        data["fs"] = S[fs_name]
    elif "fs" in fallbacks:
        data["fs"] = fallbacks["fs"](S)
    else:
        data["fs"] = 2000.0

    # ------------------------------------------------------------
    # TIME
    # ------------------------------------------------------------
    if "Time" in data and not is_empty(data["Time"]):
        pass   # already set by special.extract
    elif "Time" in S:
        data["Time"] = first_cell(S["Time"])
    elif "Time" in fallbacks:
        data["Time"] = fallbacks["Time"](S)
    else:
        data["Time"] = empty_signal()

    # ------------------------------------------------------------
    # DESCRIPTION
    # ------------------------------------------------------------
    if "Description" in S:
        data["Description"] = S["Description"]

    # ------------------------------------------------------------
    # SCALING (e.g. rescale the target to the force range)
    # ------------------------------------------------------------
    for key, scaling_function in template["scaling"].items():
        if key in data and not is_empty(data[key]):
            data[key] = scaling_function(data[key], data["Force"])

    # ------------------------------------------------------------
    # SPECIAL: RAW FORCE (Derby)
    # ------------------------------------------------------------
    if special.get("RawForce", False):
        data["RawForce"] = data["Force"]

    return data


# ---------------------------------------------------------------------------
# Redo   (MATLAB: loadData_redo.m)
# ---------------------------------------------------------------------------
def load_data_redo(filepath):
    """Load a previously saved analysis so it can be recomputed.

    * A forceGUI *_fullstate.mat file is returned as-is; the app then copies
      each variable (Data, PerfFilt, Segments, ...) back into its state.
    * Older files with startMin/stopMin/startMax/stopMax are converted.
    """
    S = load_mat(filepath)
    S["alreadyProcessed"] = True

    # --- Alias lists (add new variable names here) ---
    force_filtered_aliases = ["force_trace_filtered", "ForceFiltered", "ForceFilt", "PerfFilt"]
    force_raw_aliases = ["force_trace_unfiltered", "Force", "Torque", "Perf"]

    if "startMax" not in S:
        return S

    data_struct = {}
    data_struct["Segments"] = {
        "Ramp1": np.array([S["startMin"], S["stopMin"]]),
        "Ramp2": np.array([S["startMax"], S["stopMax"]]),
        "Plateau": np.array([S["stopMin"] + 1, S["startMax"] - 1]),
    }
    plateau = data_struct["Segments"]["Plateau"]
    first = int(plateau[0]) - 1   # Python index of the first plateau sample
    last = int(plateau[1])        # Python slice end (one past the last sample)

    data_struct["Data"] = {}

    # --- Legacy exact-match first (preserves original behaviour) ---
    if "force_trace_filtered" in S:
        data_struct["PerfFilt"] = S["force_trace_filtered"]
        data_struct["Data"]["Force"] = S["force_trace_unfiltered"]

    elif "PerfFilt" in S:   # MCON
        data_struct["PerfFilt"] = S["PerfFilt"]
        data_struct["Data"]["Force"] = S["Perf"]
        data_struct["Data"]["Target"] = S["Target"]
        data_struct["TargetFilt"] = S["TargetFilt"]
        data_struct["targetwave"] = data_struct["TargetFilt"][first:last]

    else:
        # --- Flexible alias fallback for new data ---
        filt_match = first_alias_present(S, force_filtered_aliases)
        raw_match = first_alias_present(S, force_raw_aliases)

        if filt_match is None:
            raise ValueError("Cannot find filtered force variable")
        data_struct["PerfFilt"] = S[filt_match]

        if raw_match is None:
            raise ValueError("Cannot find raw force variable")
        data_struct["Data"]["Force"] = S[raw_match]

        # --- Target (optional) ---
        if "Target" in S:
            data_struct["Data"]["Target"] = S["Target"]
            data_struct["TargetFilt"] = S["TargetFilt"]
            data_struct["targetwave"] = data_struct["TargetFilt"][first:last]

    data_struct["forcewave"] = data_struct["PerfFilt"][first:last]

    # --- fs ---
    if "fs" in S:
        data_struct["Data"]["fs"] = S["fs"]
    else:
        data_struct["Data"]["fs"] = 2048.0
        print("just using 2048")

    return data_struct
