"""
Regression tests: run the Python forceGUI on example recordings and compare
every result with the numbers the MATLAB forceGUI produced for the same file.

How it works
------------
For each example, the data/ folder contains the MATLAB export of it:
  * <name>_<time>_forceresults.csv   the MATLAB results
  * <name>_<time>_fullstate.mat      the MATLAB "full state" (data, segments, ...)
and, if available, the raw recording <name>.mat.

The tests drive the real app (without showing a window): they set the
dropdowns, press Load, Filter, Select Segment, Compute and Export. Instead of
asking a person to draw the rectangles, they re-use the exact segments stored
in the MATLAB fullstate file. Then the results are checked against the CSV.

If the raw recording is NOT in data/, the file-reading step is replaced by
MATLAB's own loaded data (the "Data" saved in the fullstate file); everything
after loading is still the real Python code.

Tests are skipped automatically when their example files are not present.

Run with:   uv run pytest
"""

import copy
import csv
import glob
import os
import shutil

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")   # no window on screen

import matplotlib
matplotlib.use("Agg")   # pop-up figures are not shown

import numpy as np
import pytest
from matplotlib.patches import Rectangle
from PySide6.QtWidgets import QApplication

import forcegui.app
from forcegui.app import ForceGUI, as_list
from forcegui.matfile import load_mat

DATA_FOLDER = os.path.join(os.path.dirname(__file__), "..", "data")

# Allowed difference between Python and MATLAB (relative). Differences come
# only from floating point rounding (e.g. the order numbers are added up).
RELATIVE_TOLERANCE = 1e-6
ENTROPY_TOLERANCE = 1e-4   # see assert_close_to_matlab for why

# One entry per example recording: the file name start and the dropdown
# settings that were used in MATLAB.
EXAMPLES = [
    dict(name="SINGLE_NU_03_TA_L_S3_10HOLD_02",
         analysis="TRAP", rig="None", mode="Single Channel", channel="Left"),
    dict(name="MULTI_REPEATABILITY_02NB_TA_righ_trap_pull_50_STATIC_20260707_123006",
         analysis="TRAP", rig="None", mode="Multi Channel", channel="Right"),
    dict(name="FATIGUE_01MP_TA_PRE1_R_MCON_25_FORCE",
         analysis="MCON", rig="None", mode="Multi Channel", channel="Right"),
    dict(name="MULTI_LEGACY_FATIGUE_01MP_TA_PRE1_R_TRAP_10_FORCE",
         analysis="TRAP", rig="None", mode="Multi Channel", channel="Right"),
    dict(name="SINGLE_07RAMP30_POST._Edited_Nikki",
         analysis="RAMP", rig="None", mode="Single Channel", channel="Left"),
]

# TRAP_multi: one export per contraction. (raw file name, contraction, label)
MULTI_CONTRACTION_RAW_NAME = "MULTITRAP_OT_TRAPS_multicontractTRAP"
MULTI_CONTRACTION_EXAMPLES = [
    dict(contraction=1, label="10"),
    dict(contraction=2, label="25"),
]


# ---------------------------------------------------------------------------
# Helpers: finding and reading the example files
# ---------------------------------------------------------------------------
def find_matlab_export(name):
    """Return (MATLAB csv, MATLAB fullstate .mat), or skip the test if missing."""
    csv_files = glob.glob(os.path.join(DATA_FOLDER, name + "_*_forceresults.csv"))
    fullstate_files = glob.glob(os.path.join(DATA_FOLDER, name + "_*_fullstate.mat"))
    if len(csv_files) == 0 or len(fullstate_files) == 0:
        pytest.skip(f"MATLAB export of {name} not found in data/")
    return sorted(csv_files)[0], sorted(fullstate_files)[0]


def raw_file_path(name):
    """Path of the raw recording, or None if it is not in data/."""
    path = os.path.join(DATA_FOLDER, name + ".mat")
    if os.path.isfile(path):
        return path
    return None


def read_matlab_csv(path):
    with open(path, "r", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows[0]


# ---------------------------------------------------------------------------
# Helpers: driving the app
# ---------------------------------------------------------------------------
def make_app():
    if QApplication.instance() is None:
        QApplication([])
    app = ForceGUI()

    # Alerts would wait for someone to click OK: record them instead
    app.alerts = []

    def record_alert(message, title, icon="error"):
        app.alerts.append((title, message))

    app.alert = record_alert
    return app


def set_dropdowns(app, analysis, rig, mode, channel):
    """Set the dropdowns BEFORE loading, like a user would (running the
    same callbacks a user's click would run)."""
    app.AnalysisDropDown.set_value(analysis)
    app.analysis_drop_down_value_changed()
    app.RigDropDown.set_value(rig)
    app.rig_drop_down_value_changed()
    if app.ModeDropDown.isEnabled():
        app.ModeDropDown.set_value(mode)
    app.ChannelDropDown.set_value(channel)


def use_matlab_loaded_data(monkeypatch, data):
    """The raw file is not available: make 'Load File' return MATLAB's loaded
    data instead of reading the file. Everything else stays the real code."""
    def fake_load_data_generic(filepath, template):
        return copy.deepcopy(data)
    monkeypatch.setattr(forcegui.app, "load_data_generic", fake_load_data_generic)


def replay_segments(app, segments, fs):
    """Instead of a person drawing rectangles, give back rectangles that cover
    exactly the MATLAB segments (sample numbers are converted to seconds)."""
    rectangles = []
    for ramp_name in ["Ramp1", "Ramp2"]:
        first_sample, last_sample = segments[ramp_name]
        x_left = (first_sample - 1) / fs
        x_right = (last_sample - 1) / fs
        rectangles.append(Rectangle((x_left, 0), x_right - x_left, 1))

    def fake_draw_rectangle():
        patch = rectangles.pop(0)
        app.UIAxes.add_artist(patch)
        return patch

    app.draw_rectangle = fake_draw_rectangle


def errors_only(alerts):
    """Ignore the instructions and success messages; keep real problems."""
    problems = []
    for title, message in alerts:
        if message.startswith("Draw rectangle") or title == "Export Successful":
            continue
        problems.append((title, message))
    return problems


# ---------------------------------------------------------------------------
# Helpers: comparing with MATLAB
# ---------------------------------------------------------------------------
def assert_signals_close(python_signal, matlab_signal):
    """The largest difference must be tiny compared with the size of the signal.
    (A purely relative check fails for samples that are almost exactly zero.)"""
    python_signal = np.asarray(python_signal, dtype=float)
    matlab_signal = np.asarray(matlab_signal, dtype=float)
    assert python_signal.shape == matlab_signal.shape
    largest_difference = np.max(np.abs(python_signal - matlab_signal))
    signal_size = np.max(np.abs(matlab_signal))
    assert largest_difference / signal_size < RELATIVE_TOLERANCE, \
        f"signals differ by {largest_difference} (signal size {signal_size})"


def assert_close_to_matlab(python_row, matlab_row):
    for column, matlab_text in matlab_row.items():
        assert column in python_row, f"Python results are missing column {column}"
        python_value = python_row[column]

        if column == "Code":
            assert python_value == matlab_text
            continue

        # ApEn and SampEn COUNT how many pattern pairs are closer than a
        # threshold. The filtered signal differs from MATLAB's by about 1e-9
        # (floating point rounding inside the filter), which can move one or
        # two pairs across that threshold. So these two get a looser check.
        # (Given MATLAB's own plateau, they match MATLAB to ~14 digits:
        #  see test_redo_of_matlab_fullstate.)
        if column in ("ApEn", "SampEn"):
            tolerance = ENTROPY_TOLERANCE
        else:
            tolerance = RELATIVE_TOLERANCE

        matlab_value = float(matlab_text)
        assert np.isclose(python_value, matlab_value, rtol=tolerance, atol=1e-12), \
            f"{column}: Python {python_value!r} vs MATLAB {matlab_value!r}"


def check_export(app, tmp_path, matlab_row, expected_name_part=""):
    """Export into a temporary folder (so data/ is not touched) and check the
    CSV columns match MATLAB's, in the same order."""
    app.FilePath = str(tmp_path / os.path.basename(app.FilePath))
    app.export_results_button_pushed()
    assert errors_only(app.alerts) == [], app.alerts

    exported_csv = glob.glob(str(tmp_path / "*_forceresults.csv"))
    exported_mat = glob.glob(str(tmp_path / "*_fullstate.mat"))
    assert len(exported_csv) == 1
    assert len(exported_mat) == 1
    assert expected_name_part in os.path.basename(exported_csv[0])

    with open(exported_csv[0], "r", newline="", encoding="utf-8") as f:
        python_header = next(csv.reader(f))
    assert python_header == list(matlab_row.keys())
    return exported_mat[0]


# ---------------------------------------------------------------------------
# The tests
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("example", EXAMPLES, ids=[e["name"][:30] for e in EXAMPLES])
def test_full_pipeline_matches_matlab(example, tmp_path, monkeypatch):
    csv_path, fullstate_path = find_matlab_export(example["name"])
    matlab_state = load_mat(fullstate_path)
    matlab_row = read_matlab_csv(csv_path)

    app = make_app()
    set_dropdowns(app, example["analysis"], example["rig"], example["mode"], example["channel"])

    # --- Load File ---
    raw_path = raw_file_path(example["name"])
    if raw_path is None:
        use_matlab_loaded_data(monkeypatch, matlab_state["Data"])
        raw_path = os.path.join(DATA_FOLDER, example["name"] + ".mat")
        app.load_file_button_pushed(file_path=raw_path)
    else:
        app.load_file_button_pushed(file_path=raw_path)
        # the loader gives the same data as MATLAB's loader
        for field, matlab_value in matlab_state["Data"].items():
            if isinstance(matlab_value, np.ndarray) and matlab_value.ndim == 1 and matlab_value.size > 0:
                assert_signals_close(app.Data[field], matlab_value)
    assert errors_only(app.alerts) == [], app.alerts

    # --- Filter ---
    app.filter_button_pushed()
    assert errors_only(app.alerts) == [], app.alerts
    assert_signals_close(app.PerfFilt, matlab_state["PerfFilt"])

    # --- Select Segment (replaying the MATLAB rectangles) ---
    replay_segments(app, matlab_state["Segments"], app.Data["fs"])
    app.select_segment_button_pushed()
    assert errors_only(app.alerts) == [], app.alerts
    for segment_name in ["Ramp1", "Ramp2", "Plateau"]:
        assert np.array_equal(app.Segments[segment_name], matlab_state["Segments"][segment_name])
    assert_signals_close(app.forcewave, matlab_state["forcewave"])

    # --- Compute Metrics ---
    app.compute_metrics_button_pushed()
    assert errors_only(app.alerts) == [], app.alerts
    assert_close_to_matlab(app.ResultsCombined, matlab_row)

    # --- Export ---
    exported_mat = check_export(app, tmp_path, matlab_row)

    # --- Redo with the fullstate file Python just wrote: same results again ---
    first_results = dict(app.ResultsCombined)
    redo_app = make_app()
    set_dropdowns(redo_app, example["analysis"], example["rig"], example["mode"], example["channel"])
    redo_app.RedoCheckBox.set_value(True)
    redo_app.load_file_button_pushed(file_path=exported_mat)
    redo_app.compute_metrics_button_pushed()
    assert errors_only(redo_app.alerts) == [], redo_app.alerts
    for column, value in first_results.items():
        if column != "Code":
            assert np.isclose(redo_app.ResultsCombined[column], value, rtol=1e-12), column


@pytest.mark.parametrize("example", EXAMPLES, ids=[e["name"][:30] for e in EXAMPLES])
def test_redo_of_matlab_fullstate(example):
    """Redo: load the MATLAB fullstate file and recompute without re-drawing."""
    csv_path, fullstate_path = find_matlab_export(example["name"])

    app = make_app()
    set_dropdowns(app, example["analysis"], example["rig"], example["mode"], example["channel"])
    app.RedoCheckBox.set_value(True)
    app.redo_check_box_value_changed()

    app.load_file_button_pushed(file_path=fullstate_path)
    assert errors_only(app.alerts) == [], app.alerts
    assert app.ComputeMetricsButton.isEnabled()

    app.compute_metrics_button_pushed()
    assert errors_only(app.alerts) == [], app.alerts

    # Code becomes the fullstate file name in a redo (same as MATLAB)
    matlab_row = read_matlab_csv(csv_path)
    matlab_row["Code"] = os.path.splitext(os.path.basename(fullstate_path))[0]
    assert_close_to_matlab(app.ResultsCombined, matlab_row)


@pytest.mark.parametrize("example", MULTI_CONTRACTION_EXAMPLES,
                         ids=[f"con{e['contraction']}" for e in MULTI_CONTRACTION_EXAMPLES])
def test_trap_multi_matches_matlab(example, tmp_path, monkeypatch):
    """TRAP_multi: load, pick a contraction, Filter (calibration), segments, compute, export."""
    n = example["contraction"]
    export_name = f"{MULTI_CONTRACTION_RAW_NAME}_con{n}_{example['label']}"
    csv_path, fullstate_path = find_matlab_export(export_name)
    matlab_state = load_mat(fullstate_path)
    matlab_row = read_matlab_csv(csv_path)

    app = make_app()
    set_dropdowns(app, "TRAP_multi", "None", "Single Channel", "Left")

    # --- Load File ---
    raw_path = raw_file_path(MULTI_CONTRACTION_RAW_NAME)
    if raw_path is None:
        # Undo MATLAB's calibration step, so the data is as it was straight after loading
        contractions = copy.deepcopy(as_list(matlab_state["Data"]))
        for contraction in contractions:
            contraction["Force"] = contraction.pop("ForceRaw")
            contraction["ForceFilt"] = contraction.pop("ForceFiltRaw")
        use_matlab_loaded_data(monkeypatch, contractions)
        raw_path = os.path.join(DATA_FOLDER, MULTI_CONTRACTION_RAW_NAME + ".mat")
        app.load_file_button_pushed(file_path=raw_path)
    else:
        app.load_file_button_pushed(file_path=raw_path)
        # The contractions found automatically are the same as MATLAB's
        matlab_contractions = as_list(matlab_state["Data"])
        assert len(app.Data) == len(matlab_contractions)
        for python_c, matlab_c in zip(app.Data, matlab_contractions):
            for field in ["Start", "PlateauStart", "PlateauEnd", "End", "fs"]:
                assert python_c[field] == matlab_c[field], field
            assert_signals_close(python_c["Force"], matlab_c["ForceRaw"])
            assert_signals_close(python_c["ForceFilt"], matlab_c["ForceFiltRaw"])
            assert_signals_close(python_c["Time"], matlab_c["Time"])
            assert_signals_close(python_c["Target"], matlab_c["Target"])
    assert errors_only(app.alerts) == [], app.alerts

    # The Multi dropdown lists the contractions with the labels from contractionLabels.txt
    items = [app.MultiDropDown.itemText(i) for i in range(app.MultiDropDown.count())]
    assert len(items) == len(as_list(matlab_state["Data"]))
    assert items[n - 1] == f"Con {n}  {example['label']}"

    # --- pick the contraction in the Multi dropdown ---
    app.MultiDropDown.set_value(items[n - 1])
    app.multi_drop_down_value_changed()
    assert app.CurrentContraction == n

    # --- Filter (for TRAP_multi this applies the calibration) ---
    app.filter_button_pushed()
    assert errors_only(app.alerts) == [], app.alerts
    assert_signals_close(app.PerfFilt, matlab_state["PerfFilt"])

    # --- Select Segment ---
    matlab_segments = as_list(matlab_state["Segments"])[n - 1]
    replay_segments(app, matlab_segments, app.data_item(n)["fs"])
    app.select_segment_button_pushed()
    assert errors_only(app.alerts) == [], app.alerts
    for segment_name in ["Ramp1", "Ramp2", "Plateau"]:
        assert np.array_equal(app.segment_slot(n)[segment_name], matlab_segments[segment_name])
    assert_signals_close(app.forcewave, matlab_state["forcewave"])

    # --- Compute Metrics ---
    app.compute_metrics_button_pushed()
    assert errors_only(app.alerts) == [], app.alerts
    assert_close_to_matlab(app.ResultsCombined[n - 1], matlab_row)
    assert len(app.ResultsCombined) == len(items)   # one result row per contraction

    # --- Export: the file name gets _con<N>_<label> ---
    exported_mat = check_export(app, tmp_path, matlab_row,
                                expected_name_part=f"_con{n}_{example['label']}_")

    # --- Redo of that export reopens the SAME contraction and gives the same results ---
    # (the export saves CurrentContraction; without it Redo always opened contraction 1)
    first_results = dict(app.ResultsCombined[n - 1])
    # labels are read from the recording's folder, which is now tmp_path
    shutil.copy(os.path.join(DATA_FOLDER, "contractionLabels.txt"), tmp_path)
    redo_app = make_app()
    set_dropdowns(redo_app, "TRAP_multi", "None", "Single Channel", "Left")
    redo_app.RedoCheckBox.set_value(True)
    redo_app.load_file_button_pushed(file_path=exported_mat)
    assert redo_app.CurrentContraction == n
    assert redo_app.MultiDropDown.value() == items[n - 1]
    assert redo_app.ComputeMetricsButton.isEnabled()
    redo_app.compute_metrics_button_pushed()
    assert errors_only(redo_app.alerts) == [], redo_app.alerts
    for column, value in first_results.items():
        if column != "Code":
            assert np.isclose(redo_app.ResultsCombined[n - 1][column], value, rtol=1e-12), column


def test_trap_multi_redo_of_matlab_fullstate():
    """Redo of the contraction 1 TRAP_multi export made by MATLAB.
    (MATLAB fullstate files made before CurrentContraction was saved always
    reopen at contraction 1, so only the contraction 1 export can be redone.)"""
    export_name = f"{MULTI_CONTRACTION_RAW_NAME}_con1_10"
    csv_path, fullstate_path = find_matlab_export(export_name)

    app = make_app()
    set_dropdowns(app, "TRAP_multi", "None", "Single Channel", "Left")
    app.RedoCheckBox.set_value(True)
    app.redo_check_box_value_changed()
    app.load_file_button_pushed(file_path=fullstate_path)
    app.compute_metrics_button_pushed()
    assert errors_only(app.alerts) == [], app.alerts

    matlab_row = read_matlab_csv(csv_path)
    matlab_row["Code"] = os.path.splitext(os.path.basename(fullstate_path))[0]
    assert_close_to_matlab(app.ResultsCombined[0], matlab_row)
