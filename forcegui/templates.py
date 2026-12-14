"""
Loading templates: one per kind of data file.

MATLAB files: selectTemplate.m, template_single.m, template_ramp.m,
              template_derby.m, template_multi.m, template_dual.m,
              template_multiContract.m, template_mvc.m

Instead of one load function per file type, select_template() picks a
template from the dropdown settings, and loading.load_data_generic() uses it
to unpack the file. See loading.py for what each part of a template means.
"""

import re

import numpy as np

from forcegui import figures
from forcegui.filtering import lpbutter
from forcegui.force_aliases import force_aliases
from forcegui.loading import first_alias_present, first_cell, pick_field, scale_target
from forcegui.matlab_compat import empty_signal, is_empty, matlab_round, std


# ===========================================================================
# Which template?   (MATLAB: selectTemplate.m)
# ===========================================================================
def select_template(mode, rig, analysis, redo_flag):
    """Pick the loading template from the Mode / Rig / Analysis dropdowns.
    Returns the string "redo" when the Redo? box is ticked."""
    if redo_flag:
        return "redo"

    if analysis == "TRAP_multi":
        return template_multi_contract()

    if analysis == "MVC":
        return template_mvc()

    if mode == "Single Channel":
        if rig == "Derby Chair":
            if analysis == "TRAP":
                return template_derby()
            elif analysis == "MCON":
                return template_single()
            elif analysis == "RAMP":
                return template_ramp()

        elif analysis == "RAMP":
            return template_ramp()

        else:
            return template_single()

    elif mode == "Multi Channel":
        # Multi-channel TRAP
        return template_multi()

    elif mode == "Dual Channel":
        # Dual-channel TRAP
        return template_dual()

    raise ValueError(f"No template for Mode={mode}, Rig={rig}, Analysis={analysis}")


# ===========================================================================
# Small functions used as template "fallbacks"
# (MATLAB used anonymous functions like @(S) [] for these)
# ===========================================================================
def return_empty(S):
    """Fallback that gives an empty value (MATLAB: @(S) [])."""
    return empty_signal()


def fs_2048(S):
    """Fallback sampling frequency for the Derby Chair."""
    return 2048.0


def get_fs(S):
    """Sampling frequency from fsamp or SamplingFrequency, else 2000 Hz."""
    if "fsamp" in S:
        return S["fsamp"]
    elif "SamplingFrequency" in S:
        return S["SamplingFrequency"]
    else:
        return 2000.0


def as_column_matrix(block):
    """Make sure a data block is 2-D (samples x channels), even with one channel."""
    block = np.asarray(block, dtype=float)
    if block.ndim == 1:
        block = block.reshape(-1, 1)
    return block


def get_time_from_file(S):
    """S.Time (or S.Time{1} if it is a cell), else empty."""
    if "Time" in S:
        return first_cell(S["Time"])
    return empty_signal()


# ===========================================================================
# SINGLE CHANNEL   (MATLAB: template_single.m)
# ===========================================================================
def template_single():
    A = force_aliases()
    template = {
        "type": "single",
        # Only use aliases for simple cases
        "fields": {
            "Force": A["Force"],
            "Acq": ["Acq", "Acquisition"],
            "Perf": ["Perf", "Performance"],
            "Target": A["Target"],
            "fs": A["fs"],
            "Time": A["Time"],
        },
        "fallbacks": {
            "Force": return_empty,
            "Acq": return_empty,
            "Perf": return_empty,
            "Target": return_empty,
            "fs": return_empty,
            "Time": return_empty,
        },
        "scaling": {
            "Target": scale_target,
        },
        # special extractor for MCON / legacy TRAP
        "special": {
            "extract": extract_single,
        },
    }
    return template


def extract_single(S):
    data = {}

    # --- CASE 1: S.Data exists (MCON or legacy TRAP) ---
    if "Data" in S:
        block = as_column_matrix(first_cell(S["Data"]))
        n_columns = block.shape[1]

        if n_columns > 2:
            if isinstance(S["Data"], list):   # S.Data is a cell
                data["Force"] = block[:, 0]
                if n_columns >= 2:
                    data["Acq"] = block[:, 1]
                if n_columns >= 3:
                    data["Perf"] = block[:, 2]
                if n_columns >= 4:
                    data["Target"] = block[:, 3]
            else:
                # Plain-matrix layout (e.g. Derby Chair OTB export, 75 cols).
                # MATLAB columns: 66 = force, 73 = acquired, 74 = performed,
                # 75 = requested
                data["Force"] = block[:, 65]
                data["Acq"] = block[:, 72]
                data["Perf"] = block[:, 73]
                data["Target"] = block[:, 74]

        elif n_columns == 2:
            data["Force"] = block[:, 0]
            data["Target"] = block[:, 1]

        elif n_columns == 1:
            data["Force"] = block[:, 0]

    # --- CASE 2: Newer files with named fields ---
    # (nothing to do here: the generic loader finds them by name)

    # --- Scaling ---
    if "Target" in data and not is_empty(data["Target"]):
        data["Target"] = scale_target(data["Target"], data["Force"])

    # --- Time and sampling frequency ---
    A = force_aliases()
    t = pick_field(S, A["Time"], empty_signal())
    t = first_cell(t)
    data["Time"] = t
    data["fs"] = pick_field(S, A["fs"], 2000.0)

    # --- Description ---
    if "Description" in S:
        data["Description"] = S["Description"]

    return data


# ===========================================================================
# RAMP   (MATLAB: template_ramp.m)
# ===========================================================================
def template_ramp():
    A = force_aliases()
    template = {
        "type": "ramp",
        "fields": {
            "Force": A["Force"],
            "Target": [],
        },
        "fallbacks": {
            "Force": return_empty,
            "Target": return_empty,
            "fs": get_fs,
            "Time": return_empty,
        },
        "scaling": {},   # no scaling
        "special": {},   # no special logic
    }
    return template


# ===========================================================================
# DERBY CHAIR   (MATLAB: template_derby.m)
# ===========================================================================
def template_derby():
    A = force_aliases()
    template = {
        "type": "derby",
        "fields": {
            "Force": A["Force"],
            "Target": [],
        },
        "fallbacks": {
            "Force": extract_derby_force,
            "Target": return_empty,
            "fs": fs_2048,
            "Time": return_empty,
        },
        "scaling": {},   # no scaling
        "special": {
            "RawForce": True,
        },
    }
    return template


def extract_derby_force(S):
    """Old Derby Chair exports: force is column 66 of the Data block. If the
    block has fewer columns, use the first channel whose Description contains
    'AUX'. Files without Data use S.FORCE.
    (MATLAB: extractDerbyForce in template_derby.m)"""
    likely_channel = 66   # MATLAB column number (1-based)

    # First channel described as AUX (0-based column index), if any
    descriptions = S.get("Description", [])
    if isinstance(descriptions, str):   # a single description loads as one string
        descriptions = [descriptions]
    backup_channel = None
    for k, text in enumerate(descriptions):
        if "AUX" in str(text):
            backup_channel = k
            break

    if "Data" in S:
        block = as_column_matrix(first_cell(S["Data"]))
        n_columns = block.shape[1]
        if n_columns >= likely_channel:
            return block[:, likely_channel - 1]
        elif backup_channel is not None and n_columns > backup_channel:
            return block[:, backup_channel]
        else:
            raise ValueError(
                f"extractDerbyForce: Data has {n_columns} columns; "
                f"channel {likely_channel} is out of range."
            )
    elif "FORCE" in S:
        return np.ravel(S["FORCE"])
    else:
        raise ValueError("extractDerbyForce: Neither Data nor FORCE field exists.")


# ===========================================================================
# MULTI CHANNEL   (MATLAB: template_multi.m)
# ===========================================================================
def template_multi():
    template = {
        "type": "multi",
        # Only Data is needed; everything else is handled in extract_multi
        "fields": {
            "Data": ["Data"],
        },
        "fallbacks": {
            "Data": return_empty,   # new files won't have Data; extract_multi handles it
        },
        "scaling": {},   # scaling handled inside extract_multi
        "special": {
            "extract": extract_multi,
        },
    }
    return template


def extract_multi(S):
    data = {}

    # --- Resolve the force data block ---
    A = force_aliases()
    force_name = first_alias_present(S, A["Force"])
    target_name = first_alias_present(S, A["Target"])
    new_format = force_name is not None

    if new_format:
        # New format: Force is channels x samples, so transpose to samples x channels
        force_data = as_column_matrix(np.asarray(S[force_name]).T)
        target_vec = empty_signal()
        if target_name is not None:
            target_vec = np.ravel(S[target_name])

    elif "Data" in S:
        if isinstance(S["Data"], list):    # cell
            force_data = as_column_matrix(S["Data"][0])
        elif isinstance(S["Data"], dict):  # struct
            force_data = S["Data"]
        else:
            raise ValueError("Unexpected format for S.Data")
        target_vec = empty_signal()

    else:
        raise ValueError("extractMulti: Cannot resolve force data from file")

    # Plot every channel for a sanity check
    figures.plot_all_channels(force_data)
    n_columns = force_data.shape[1]

    # --- Extract channels ---
    if new_format:
        # New 7-channel format (raw only, columns 1-3)
        data["ForceL"] = force_data[:, 0]
        data["ForceR"] = force_data[:, 1]
        data["ForceBi"] = force_data[:, 2]
        # columns 4-6 are MVC-normalised -- skip

        # Target: separate Target variable, or column 7
        if not is_empty(target_vec):
            data["Target"] = target_vec
        elif n_columns >= 7:
            data["Target"] = force_data[:, 6]
        else:
            raise ValueError("No target found")

        # MVC scaling for target
        if "mvc_value" in S and not is_empty(S["mvc_value"]):
            mvc = S["mvc_value"]
            data["TargetL"] = data["Target"] * mvc
            data["TargetR"] = data["Target"] * mvc
            data["TargetBi"] = data["Target"] * mvc
        else:
            data["TargetL"] = scale_target(data["Target"], data["ForceL"])
            data["TargetR"] = scale_target(data["Target"], data["ForceR"])
            data["TargetBi"] = scale_target(data["Target"], data["ForceBi"])

        # Acq/Perf not present in new format -- leave empty
        data["AcqL"] = empty_signal()
        data["AcqR"] = empty_signal()
        data["AcqBi"] = empty_signal()
        data["PerfL"] = empty_signal()
        data["PerfR"] = empty_signal()
        data["PerfBi"] = empty_signal()

    else:
        # --- Legacy format: fixed column numbers ---
        data["ForceL"] = force_data[:, 0]
        data["ForceR"] = force_data[:, 1]
        data["ForceBi"] = force_data[:, 2]
        data["AcqL"] = force_data[:, 3]
        data["AcqR"] = force_data[:, 6]
        data["AcqBi"] = force_data[:, 9]
        data["PerfL"] = force_data[:, 4]
        data["PerfR"] = force_data[:, 7]
        data["PerfBi"] = force_data[:, 10]

        # --- Target detection: channels described as 'requested' ---
        description = S.get("Description", [])
        target_columns = []
        for i, text in enumerate(description):
            if "requested" in text:
                target_columns.append(i)

        if len(target_columns) == 0:
            print("No target columns found... continuing...")
        else:
            # Use the first 'requested' column that actually varies
            # (looks for variation in the signal, not just if it is zero)
            correct_column = None
            for column in target_columns:
                if std(force_data[:, column]) != 0:
                    correct_column = column
                    break

            if correct_column is None:
                print("No valid target column found... continuing...")
            else:
                data["Target"] = force_data[:, correct_column]
                data["TargetL"] = scale_target(data["Target"], data["ForceL"])
                data["TargetR"] = scale_target(data["Target"], data["ForceR"])
                data["TargetBi"] = scale_target(data["Target"], data["ForceBi"])

    # --- Time vector ---
    data["Time"] = get_time_from_file(S)

    # --- Sampling frequency ---
    fs_name = first_alias_present(S, A["fs"])
    has_signal_fsamp = isinstance(S.get("signal"), dict) and "fsamp" in S["signal"]
    if fs_name is not None:
        data["fs"] = S[fs_name]
    elif has_signal_fsamp:
        data["fs"] = S["signal"]["fsamp"]
    else:
        data["fs"] = 2000.0

    # --- Description ---
    if "Description" in S:
        data["Description"] = S["Description"]

    return data


# ===========================================================================
# DUAL CHANNEL   (MATLAB: template_dual.m)
# For Nikki canapi data that is multi channel but only two channels (L and R)
# ===========================================================================
def template_dual():
    template = {
        "type": "dual",
        "fields": {
            "Data": ["Data"],
        },
        "fallbacks": {
            "Data": missing_data_error,
        },
        "scaling": {},
        "special": {
            "extract": extract_dual,
        },
    }
    return template


def missing_data_error(S):
    raise ValueError("Dual-channel file missing Data")


def extract_dual(S):
    data = {}

    # --- Resolve Data block ---
    if "Data" not in S:
        raise ValueError("Dual-channel file missing Data")
    if isinstance(S["Data"], list):
        block = as_column_matrix(S["Data"][0])
    elif isinstance(S["Data"], dict):
        block = S["Data"]
    else:
        raise ValueError("Unexpected format for S.Data")

    # --- Extract channels: count the AUX channels in the Description ---
    n_aux = 0
    for text in S.get("Description", []):
        if "aux" in text.lower():
            n_aux = n_aux + 1

    if n_aux == 2:
        # Nikki/canapi format: columns 1+2 are raw force
        data["ForceL"] = block[:, 0]
        data["ForceR"] = block[:, 1]
    elif n_aux == 3:
        # 3-channel format: L, R, Bi (untested)
        data["ForceL"] = block[:, 0]
        data["ForceR"] = block[:, 1]
        data["ForceBi"] = block[:, 2]

    # --- Time vector ---
    data["Time"] = get_time_from_file(S)

    # --- Sampling frequency ---
    if "SamplingFrequency" in S:
        data["fs"] = S["SamplingFrequency"]
    else:
        data["fs"] = 2000.0

    # --- Description ---
    if "Description" in S:
        data["Description"] = S["Description"]

    return data


# ===========================================================================
# TRAP_multi: several contractions in one recording
# (MATLAB: template_multiContract.m)
# ===========================================================================
def template_multi_contract():
    template = {
        "type": "multiContract",
        "fields": {
            "Data": ["Data"],
        },
        "fallbacks": {
            "Data": return_empty,
            "fs": get_fs,
            "Time": return_empty,
        },
        "scaling": {
            "Target": scale_target,
        },
        "special": {
            "segment": segment_multi_contract,
        },
    }
    return template


def find_true_runs(mask):
    """Find each run of consecutive True values in a 1-D boolean array.
    Returns a list of (first, last) Python indices (0-based, inclusive).
    (This replaces MATLAB's bwconncomp for a 1-D signal.)"""
    runs = []
    run_start = None
    for i, value in enumerate(mask):
        if value and run_start is None:
            run_start = i                      # a run begins
        if not value and run_start is not None:
            runs.append((run_start, i - 1))   # a run just ended
            run_start = None
    if run_start is not None:
        runs.append((run_start, len(mask) - 1))   # run that lasts until the end
    return runs


def segment_multi_contract(S):
    """Find each contraction automatically and cut it out.

      1. Low-pass at 20 Hz.
      2. Anything above 20% of max force, lasting >= 5 s, is a plateau.
      3. Each contraction is extended outward until force drops below 10% of
         max, plus 1.5 s padding either side (so you can draw the ramps).

    Returns a list of dicts, one per contraction. Start/PlateauStart/
    PlateauEnd/End are MATLAB (1-based) sample numbers.
    """
    if "Data" in S:
        block = as_column_matrix(first_cell(S["Data"]))
        force = block[:, 0]
        target = block[:, 3]
        fs = S["SamplingFrequency"]
    else:
        # Find any variable named Ch<number>, e.g. Ch1, Ch4, Ch12
        channel_names = []
        for name in S.keys():
            if re.search(r"Ch\d+$", name):
                channel_names.append(name)
        if len(channel_names) == 0:
            raise ValueError("No channel fields matching Ch<number> found in file")

        # pick the FIRST matching channel
        channel = S[channel_names[0]]
        force = np.ravel(channel["values"]).astype(float)
        fs = 1 / channel["interval"]
        target = empty_signal()

    force = np.asarray(force, dtype=float)

    # Signals recorded upside down: shift so they are positive
    if np.all(force <= 0):
        force = force - np.min(force)

    has_target = not is_empty(target)
    if has_target:
        target = target - np.min(target)
        target = scale_target(target, force)

    force_filt = lpbutter(force, 20, fs)

    # --- Plateaus: above 20% of max for at least 5 s ---
    threshold = 0.2 * np.max(force_filt)
    above = force_filt > threshold

    min_duration = int(matlab_round(5.0 * fs))
    plateau_runs = []
    for first, last in find_true_runs(above):
        run_length = last - first + 1
        if run_length >= min_duration:   # MATLAB bwareaopen removes shorter runs
            plateau_runs.append((first, last))

    baseline = 0.1 * np.max(force_filt)
    padding = int(matlab_round(1.5 * fs))   # change this for longer tails - easier to draw ramp
    n = len(force_filt)

    contractions = []
    for first, last in plateau_runs:
        # Work in MATLAB (1-based) sample numbers to match the saved files
        plateau_start = first + 1
        plateau_end = last + 1

        # walk left until the force drops below the baseline
        start_idx = plateau_start
        while start_idx > 1 and force_filt[start_idx - 1] > baseline:
            start_idx = start_idx - 1

        # walk right until the force drops below the baseline
        end_idx = plateau_end
        while end_idx < n and force_filt[end_idx - 1] > baseline:
            end_idx = end_idx + 1

        # add padding, without going past the ends of the recording
        start_idx = max(1, start_idx - padding)
        end_idx = min(n, end_idx + padding)

        contraction = {}
        contraction["Start"] = float(start_idx)
        contraction["PlateauStart"] = float(plateau_start)
        contraction["PlateauEnd"] = float(plateau_end)
        contraction["End"] = float(end_idx)

        contraction["Force"] = force[start_idx - 1:end_idx]
        contraction["ForceFilt"] = force_filt[start_idx - 1:end_idx]
        contraction["Time"] = np.arange(0, end_idx - start_idx + 1) / fs
        contraction["fs"] = fs

        if has_target:
            contraction["Target"] = target[start_idx - 1:end_idx]

        contractions.append(contraction)

    figures.plot_detected_contractions(contractions, force_filt)

    if len(contractions) == 0:
        raise ValueError("No contractions found (nothing above 20% of max force for 5 s)")

    return contractions


# ===========================================================================
# MVC   (MATLAB: template_mvc.m)
# ===========================================================================
def template_mvc():
    template = {
        "type": "mvc",
        "fields": {},   # handled by special.extract
        "fallbacks": {
            "fs": return_empty,
            "Time": return_empty,
        },
        "scaling": {},   # no target, no scaling
        "special": {
            "extract": extract_mvc,
        },
    }
    return template


def extract_mvc(S):
    data = {}

    has_signal_mvc = isinstance(S.get("signal_mvc"), dict)

    # Preferred: direct force fields
    if "ForceL" in S and "ForceR" in S:
        data["ForceL"] = np.ravel(S["ForceL"])
        data["ForceR"] = np.ravel(S["ForceR"])
        if "ForceBi" in S:
            data["ForceBi"] = np.ravel(S["ForceBi"])
        else:
            data["ForceBi"] = data["ForceL"] + data["ForceR"]

    # Legacy: signal_mvc structure (row 1 = bilateral, 2 = left, 3 = right)
    elif has_signal_mvc and "auxiliary" in S["signal_mvc"]:
        aux = np.atleast_2d(S["signal_mvc"]["auxiliary"])
        if aux.shape[0] >= 3:
            data["ForceBi"] = aux[0, :]
            data["ForceL"] = aux[1, :]
            data["ForceR"] = aux[2, :]
        else:
            f = aux[0, :]
            data["ForceBi"] = f
            data["ForceL"] = f
            data["ForceR"] = f

    # Legacy: single force channel
    elif "Force" in S:
        f = np.ravel(S["Force"])
        data["ForceBi"] = f
        data["ForceL"] = f
        data["ForceR"] = f

    else:
        raise ValueError("extractMVC: Cannot find force channels")

    # Sampling frequency: fsamp, then signal_mvc.fsamp, then any accepted name
    if "fsamp" in S:
        fs = S["fsamp"]
    elif has_signal_mvc and "fsamp" in S["signal_mvc"]:
        fs = S["signal_mvc"]["fsamp"]
    else:
        fs = pick_field(S, force_aliases()["fs"], 2000.0)

    data["fs"] = fs
    data["Target"] = empty_signal()

    return data
