"""
forceGUI -- the main app window and all of its callbacks.

MATLAB: forceGUI.mlapp

How this file is organised (same order as the MATLAB app):
  1. The app's stored state (MATLAB: "properties (Access = private)")
  2. Small helpers for plotting, alerts and the table
  3. calibrate_multi  (MATLAB: calibrateMulti)
  4. One method per callback, e.g. load_file_button_pushed
     (MATLAB: LoadFileButtonPushed)
  5. main() -- starts the app

The window itself (buttons, positions, colours) is built in gui_layout.py.

Run with:   uv run forcegui
"""

import os
import platform
import re
import subprocess
import sys
from datetime import datetime

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle
from matplotlib.widgets import RectangleSelector
from PySide6.QtCore import QEventLoop
from PySide6.QtWidgets import (QApplication, QColorDialog, QFileDialog,
                               QMessageBox, QTableWidgetItem, QWidget)

from forcegui import default_calibration as default_calibration_module
from forcegui import figures, gui_layout
from forcegui.calibration import calibrate_derby, calibrate_trap, get_default_calibration
from forcegui.filtering import lpbutter
from forcegui.loading import (get_target_or_empty, get_time_axis, load_contraction_labels,
                              load_data_generic, load_data_redo)
from forcegui.matfile import save_mat
from forcegui.matlab_compat import empty_signal, is_empty, mean, round_to_int, take
from forcegui.metrics import (compute_bilateral_mvc, compute_metrics,
                              compute_ramp_stuff, compute_trap)
from forcegui.results import (build_ramp_results_struct, build_results_struct,
                              build_trap_results_struct, order_columns_for_export,
                              write_results_csv)
from forcegui.spectral import compute_spectral_bands, unfiltered_plateau
from forcegui.templates import select_template

APP_NAME = "forceGUI v0.1.5-alpha"

# ---------------------------------------------------------------------------
# The app's stored state (MATLAB: properties (Access = private))
#
# These names are deliberately the SAME as in MATLAB, because the exported
# *_fullstate.mat files use them as variable names, and "Redo" loads a
# fullstate file back into the app by matching these names.
# ---------------------------------------------------------------------------
STATE_FIELDS = [
    "FilePath",           # full path to loaded .mat file
    "Data",               # dict from loading (list of dicts for TRAP_multi)
    "metrics",            # dict from compute_metrics / compute_trap
    "Results",            # dict from build_results_struct etc.
    "Code",               # identifier based on filename
    "PerfFilt",           # filtered performance signal
    "TargetFilt",         # filtered target signal
    "forcewave",          # selected segment (force)
    "targetwave",         # selected segment (target)
    "roi",                # handle to the current rectangle
    "highlightLine",
    "Perf",               # calibrated + baseline-corrected force (before filtering)
    "Target",             # calibrated + baseline-corrected target (before filtering)
    "ramp1ROI",
    "ramp1Line",
    "plateauROI",
    "plateauLine",
    "ramp2ROI",
    "ramp2Line",
    "Segments",           # {'Ramp1': [start, end], 'Ramp2': ..., 'Plateau': ...} (1-based)
    "targetPlot",         # the plotted target line
    "metricsRamp",
    "ResultsRamp",
    "ResultsCombined",
    "CurrentContraction", # TRAP_multi: which contraction (1, 2, ...)
    "LeftScale",
    "RightScale",
    "alreadyProcessed",
    "ContractionLabels",
    "Calib",              # calibration values used by the last Filter
]

# Fields wiped by Hard Reset (everything except the calibration).
FIELDS_TO_CLEAR = [name for name in STATE_FIELDS if name != "Calib"]


class ForceGUI(QWidget):

    def __init__(self):
        super().__init__()

        # Every state field starts empty (MATLAB properties start as [])
        for name in STATE_FIELDS:
            setattr(self, name, None)

        self.UITableData = None     # what the results table shows (MATLAB: UITable.Data)
        self.drawing_loop = None    # used while waiting for the user to draw a rectangle

        # What the plot's title/labels/grid currently are (see cla() below)
        self.axes_title = ""
        self.axes_xlabel = ""
        self.axes_ylabel = ""
        self.axes_grid = False

        gui_layout.create_components(self)
        self.startup_fcn()

    # =======================================================================
    # Helpers: plotting (so the callbacks read like the MATLAB code)
    # =======================================================================
    def cla(self, reset=False):
        """MATLAB cla(app.UIAxes): remove everything plotted, but KEEP the
        title, axis labels and grid.
        MATLAB cla(app.UIAxes, 'reset'): also clear the title, labels and grid."""
        if reset:
            self.axes_title = ""
            self.axes_xlabel = ""
            self.axes_ylabel = ""
            self.axes_grid = False

        self.UIAxes.cla()   # matplotlib's cla removes the title/labels too...
        # ...so put them back
        self.UIAxes.set_title(self.axes_title, fontweight="bold")
        self.UIAxes.set_xlabel(self.axes_xlabel)
        self.UIAxes.set_ylabel(self.axes_ylabel)
        self.UIAxes.grid(self.axes_grid)
        self.canvas.draw_idle()

    def set_axes_labels(self, title=None, xlabel=None, ylabel=None):
        """MATLAB title(ax, ...), xlabel(ax, ...), ylabel(ax, ...)"""
        if title is not None:
            self.axes_title = title
            self.UIAxes.set_title(title, fontweight="bold")
        if xlabel is not None:
            self.axes_xlabel = xlabel
            self.UIAxes.set_xlabel(xlabel)
        if ylabel is not None:
            self.axes_ylabel = ylabel
            self.UIAxes.set_ylabel(ylabel)
        self.canvas.draw_idle()

    def grid_on(self):
        """MATLAB grid(app.UIAxes, 'on')"""
        self.axes_grid = True
        self.UIAxes.grid(True)
        self.canvas.draw_idle()

    def plot(self, x, y, color, linewidth=0.5):
        """MATLAB plot(app.UIAxes, x, y, color, 'LineWidth', linewidth).
        Returns the line, so it can be hidden or deleted later.
        (MATLAB's default line width is 0.5.)"""
        line_list = self.UIAxes.plot(x, y, color=color, linewidth=linewidth)
        line = line_list[0]
        self.canvas.draw_idle()
        return line

    def legend(self, labels, fontsize=None):
        """MATLAB legend(app.UIAxes, labels): labels are given to the
        plotted lines in the order they were drawn."""
        if fontsize is None:
            self.UIAxes.legend(labels)
        else:
            self.UIAxes.legend(labels, fontsize=fontsize)
        self.canvas.draw_idle()

    def axis_auto(self):
        """MATLAB xlim(ax,'auto'); ylim(ax,'auto') -- undo any zooming."""
        self.UIAxes.relim()
        self.UIAxes.autoscale(True)
        self.UIAxes.autoscale_view()
        self.canvas.draw_idle()

    def is_valid(self, artist):
        """MATLAB isvalid(handle): is this line/rectangle still on the plot?"""
        if artist is None:
            return False
        return artist in self.UIAxes.lines or artist in self.UIAxes.patches \
            or artist in self.UIAxes.artists

    def delete_if_valid(self, field_name):
        """MATLAB: if ~isempty(app.X) && isvalid(app.X), delete(app.X); app.X = []; end"""
        artist = getattr(self, field_name)
        if self.is_valid(artist):
            artist.remove()
            self.canvas.draw_idle()
        setattr(self, field_name, None)

    def draw_rectangle(self):
        """MATLAB drawrectangle(app.UIAxes): wait until the user drags a
        rectangle on the plot. Returns the rectangle (a matplotlib patch),
        or None if the window was closed first."""

        # Zoom/pan mode in the toolbar would steal the mouse: switch it off
        if self.toolbar.mode == "zoom rect":
            self.toolbar.zoom()
        elif self.toolbar.mode == "pan/zoom":
            self.toolbar.pan()

        selected = []

        def on_select(press, release):
            # Called by matplotlib when the mouse button is released
            x_left = min(press.xdata, release.xdata)
            x_right = max(press.xdata, release.xdata)
            y_bottom = min(press.ydata, release.ydata)
            y_top = max(press.ydata, release.ydata)
            selected.append((x_left, y_bottom, x_right - x_left, y_top - y_bottom))
            self.drawing_loop.quit()   # stop waiting

        rectangle_style = dict(facecolor=(0, 0.447, 0.741), edgecolor=(0, 0.447, 0.741), alpha=0.2)
        selector = RectangleSelector(self.UIAxes, on_select, useblit=True, button=[1],
                                     interactive=False, props=rectangle_style)

        # Wait here (while the app stays responsive) until on_select runs
        self.drawing_loop = QEventLoop()
        self.drawing_loop.exec()
        self.drawing_loop = None

        selector.set_active(False)
        selector.disconnect_events()

        if len(selected) == 0:
            return None

        # Leave the rectangle on screen (like MATLAB) until the code deletes it
        x, y, width, height = selected[0]
        patch = Rectangle((x, y), width, height, **rectangle_style)
        self.UIAxes.add_artist(patch)   # add_artist: does not change the axis limits
        self.canvas.draw_idle()
        return patch

    # =======================================================================
    # Helpers: alerts, table, data access
    # =======================================================================
    def alert(self, message, title, icon="error"):
        """MATLAB uialert(app.UIFigure, message, title).
        icon: 'error' (MATLAB's default), 'warning' or 'info'."""
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(message)
        if icon == "info":
            box.setIcon(QMessageBox.Icon.Information)
        elif icon == "warning":
            box.setIcon(QMessageBox.Icon.Warning)
        else:
            box.setIcon(QMessageBox.Icon.Critical)
        box.exec()

    def set_table(self, rows):
        """MATLAB app.UITable.Data = struct2table(...).
        rows: a list of result dicts (one per table row), or None to clear."""
        self.UITableData = rows

        if rows is None or len(rows) == 0:
            self.UITable.setRowCount(0)   # MATLAB keeps the old column names
            return

        column_names = list(rows[0].keys())
        self.UITable.setColumnCount(len(column_names))
        self.UITable.setHorizontalHeaderLabels(column_names)
        self.UITable.setRowCount(len(rows))

        for row_number, row in enumerate(rows):
            for column_number, name in enumerate(column_names):
                text = format_table_value(row.get(name))
                self.UITable.setItem(row_number, column_number, QTableWidgetItem(text))

        self.UITable.resizeColumnsToContents()   # MATLAB: ColumnWidth = 'auto'

    def table_is_empty(self):
        return is_empty(self.UITableData)

    def data_item(self, index):
        """MATLAB app.Data(index), with index starting at 1.
        For single recordings Data is one dict, so Data(1) is Data itself."""
        if isinstance(self.Data, list):
            return self.Data[index - 1]
        return self.Data

    def data_has(self, field):
        """MATLAB isfield(app.Data, field) && ~isempty(app.Data.(field))"""
        return field in self.Data and not is_empty(self.Data[field])

    def segment_slot(self, contraction):
        """TRAP_multi keeps one segment dict per contraction (MATLAB: app.Segments(ii)).
        Makes the list long enough and returns the dict for `contraction` (1-based)."""
        if isinstance(self.Segments, dict):
            self.Segments = as_list(self.Segments)   # a single saved contraction
        if not isinstance(self.Segments, list):
            self.Segments = []
        while len(self.Segments) < contraction:
            self.Segments.append({"Ramp1": None, "Ramp2": None, "Plateau": None})
        return self.Segments[contraction - 1]

    def analysis(self):
        return self.AnalysisDropDown.value()

    # =======================================================================
    # Window events
    # =======================================================================
    def resizeEvent(self, event):
        """Scale every component with the window (App Designer's AutoResizeChildren)."""
        super().resizeEvent(event)
        scale_x = self.width() / gui_layout.WINDOW_WIDTH
        scale_y = self.height() / gui_layout.WINDOW_HEIGHT
        for widget, matlab_position in self.component_positions:
            gui_layout.apply_position(widget, matlab_position, scale_x, scale_y)

    def closeEvent(self, event):
        # Stop waiting for a rectangle if the window is closed mid-drawing
        if self.drawing_loop is not None:
            self.drawing_loop.quit()
        super().closeEvent(event)

    # =======================================================================
    # calibrateMulti -- calibrating the TRAP_multi files
    # =======================================================================
    def calibrate_multi(self):
        rig = self.RigDropDown.value()
        ch = self.ChannelDropDown.value().lower()
        if ch == "bilateral":
            self.alert("Select Left or Right for TRAP_multi.", "Channel")
            return

        this_calib = get_default_calibration()
        side = ch.capitalize()   # 'Left' or 'Right'
        if ch == "left":
            val = self.LeftEditField.value()
        else:
            val = self.RightEditField.value()

        if rig == "Custom":
            if val == 0:
                self.alert("Custom rig requires a value for this channel.", "Missing Calibration")
                return
            this_calib["custom"][side]["scale"] = val
        elif rig in ("Hand", "Knee", "Arm") and val != 0:
            this_calib[rig.lower()][side]["scale"] = val
        self.Calib = this_calib

        for contraction in as_list(self.Data):
            # Keep untouched copies, so calibrating again never compounds
            if is_empty(contraction.get("ForceRaw")):
                contraction["ForceRaw"] = contraction["Force"]
                contraction["ForceFiltRaw"] = contraction["ForceFilt"]

            if rig == "Derby Chair":
                contraction["Force"] = contraction["ForceRaw"] * this_calib["derby"]["scale"]
                contraction["ForceFilt"] = contraction["ForceFiltRaw"] * this_calib["derby"]["scale"]
            else:
                force, _ = calibrate_trap(contraction["ForceRaw"], rig, ch, [], this_calib)
                force_filt, _ = calibrate_trap(contraction["ForceFiltRaw"], rig, ch, [], this_calib)
                contraction["Force"] = force
                contraction["ForceFilt"] = force_filt

        self.multi_drop_down_value_changed()   # refresh plot with calibrated trace

    # =======================================================================
    # Callbacks
    # =======================================================================

    # Code that executes after component creation
    def startup_fcn(self):
        self.setWindowTitle(APP_NAME)
        print("--------------------------------------------------")
        print(f"Hello there, you are using {APP_NAME}")
        print("This is a dev build and prone to bugs")
        print("--------------------------------------------------")

    # -----------------------------------------------------------------------
    # Load File
    # -----------------------------------------------------------------------
    def load_file_button_pushed(self, event=None, file_path=None):
        """file_path: optional, to load a file without the file dialog
        (handy for scripting and testing)."""

        # should we reset before everything
        self.hard_reset_button_pushed()

        self.Segments = {}          # single-contraction default
        self.ResultsCombined = {}   # clear multi-contraction results

        if file_path is None:
            file_path, _ = QFileDialog.getOpenFileName(self, "Select a .mat file", "",
                                                       "MAT files (*.mat)")
            if file_path == "":
                return   # user pressed Cancel

        self.FilePath = file_path
        file_name = os.path.basename(file_path)

        try:
            template = select_template(self.ModeDropDown.value(), self.RigDropDown.value(),
                                       self.AnalysisDropDown.value(), self.RedoCheckBox.value())

            if isinstance(template, str) and template == "redo":
                # --- REDO CASE ---
                temp = load_data_redo(self.FilePath)

                # populate app fields directly (same names as the saved variables)
                for field_name, value in temp.items():
                    if field_name in STATE_FIELDS:
                        setattr(self, field_name, value)

                self.alreadyProcessed = True

            else:
                # --- NORMAL CASE ---
                self.Data = load_data_generic(self.FilePath, template)

        except Exception as error:
            self.alert(f"File '{file_name}' does not match expected format for:\n"
                       f"Mode: {self.ModeDropDown.value()}\n"
                       f"Rig: {self.RigDropDown.value()}\n"
                       f"Analysis: {self.AnalysisDropDown.value()}\n\n"
                       f"Details:\n{error}",
                       "Invalid File")
            return

        base = os.path.splitext(file_name)[0]
        self.Code = base

        # --- TOP BAR TITLE UPDATE ---
        self.setWindowTitle(f"Loaded - [{file_name}]")

        self.cla()   # clear raw axes

        # ---------------- big block for plotting ----------------
        if self.analysis() == "TRAP_multi":
            # don't want to plot multi stuff yet!
            self.MultiDropDown.setEnabled(True)

            n = len(as_list(self.Data))

            folder = os.path.dirname(self.FilePath)
            labels = load_contraction_labels(folder)

            if len(labels) != n:
                labels = []
                for i in range(1, n + 1):
                    labels.append(str(i))
            # store for later
            self.ContractionLabels = labels

            items = []
            for i in range(1, n + 1):
                items.append(f"Con {i}  {labels[i - 1]}")
            self.MultiDropDown.set_items(items)

            # Show contraction 1, unless a Redo file says which contraction it
            # was exported from (CurrentContraction is saved in fullstate files;
            # older files don't have it, so they open at contraction 1)
            start_index = 1
            if not is_empty(self.CurrentContraction) and int(self.CurrentContraction) <= n:
                start_index = int(self.CurrentContraction)
            self.MultiDropDown.set_value(items[start_index - 1])
            self.multi_drop_down_value_changed()

        else:
            mode = self.ModeDropDown.value()

            if mode == "Single Channel":
                if self.RigDropDown.value() == "Derby Chair":
                    # MCON must have a target
                    if self.analysis() == "MCON":
                        perf = self.Data["Force"]
                        target = self.Data["Target"]
                        x = get_time_axis(self.Data, len(perf))
                        self.targetPlot = self.plot(x, target, "b")
                        self.plot(x, perf, "r", linewidth=2)
                    else:
                        perf = self.Data["Force"]
                        x = get_time_axis(self.Data, len(perf))
                        self.plot(x, perf, "r", linewidth=2)

                elif self.analysis() == "RAMP":
                    perf = self.Data["Force"]
                    x = get_time_axis(self.Data, len(perf))
                    self.plot(x, perf, "r", linewidth=2)

                else:
                    perf = self.Data["Force"]
                    x = get_time_axis(self.Data, len(perf))
                    self.plot(x, perf, "r", linewidth=2)

                    if self.data_has("Target"):
                        target = self.Data["Target"]
                        self.targetPlot = self.plot(x, target, "b")

            elif mode == "Multi Channel":
                # Multi-channel: choose channel
                ch = self.ChannelDropDown.value()
                if ch == "Left":
                    perf = self.Data["ForceL"]
                    target = get_target_or_empty(self.Data, "TargetL")
                elif ch == "Right":
                    perf = self.Data["ForceR"]
                    target = get_target_or_empty(self.Data, "TargetR")
                else:   # Bilateral
                    perf = self.Data["ForceBi"]
                    target = get_target_or_empty(self.Data, "TargetBi")

                x = get_time_axis(self.Data, len(perf))
                self.plot(x, perf, "r", linewidth=2)
                if not is_empty(target):
                    self.plot(x, target, "b", linewidth=1)

            elif mode == "Dual Channel":
                # adding this for unique data
                ch = self.ChannelDropDown.value()
                if ch == "Left":
                    perf = self.Data["ForceL"]
                elif ch == "Right":
                    perf = self.Data["ForceR"]
                else:   # Bilateral
                    if "ForceBi" in self.Data:
                        perf = self.Data["ForceBi"]
                    else:
                        self.alert("Please just select left or right channel", "Dual Channel Error")
                        return

                x = get_time_axis(self.Data, len(perf))
                self.plot(x, perf, "r", linewidth=2)

            if self.data_has("Target"):
                self.legend(["Target", "Perf"], fontsize=8)
            else:
                self.legend(["Perf"], fontsize=8)

        self.grid_on()

        # options here for redo
        if self.alreadyProcessed == True:
            # Skip segmentation
            self.SelectSegmentButton.setEnabled(False)
            self.FilterButton.setEnabled(False)
            self.ComputeMetricsButton.setEnabled(True)
        else:
            self.FilterButton.setEnabled(True)
            self.SelectSegmentButton.setEnabled(False)
            self.ComputeMetricsButton.setEnabled(False)
            self.ExportResultsButton.setEnabled(False)

    # -----------------------------------------------------------------------
    # Filter (also does the calibration and the baseline)
    # -----------------------------------------------------------------------
    def filter_button_pushed(self, event=None):
        if self.analysis().lower() == "trap_multi":
            # we don't want to ignore filter actually
            self.calibrate_multi()
            return

        analysis = self.analysis()
        mode = self.ModeDropDown.value()
        perf_raw = None
        target_raw = empty_signal()

        # ---------------- pick the raw force and target ----------------
        if mode == "Single Channel":
            if self.RigDropDown.value() == "Derby Chair":
                if analysis == "TRAP" or analysis == "RAMP":
                    # TRAP or RAMP Derby Chair -> no target
                    perf_raw = self.Data["Force"]
                    target_raw = empty_signal()
                else:
                    # MCON Derby Chair -> normal single-channel data with target
                    perf_raw = self.Data["Force"]
                    target_raw = self.Data["Target"]
            elif analysis == "RAMP":
                perf_raw = self.Data["Force"]
                target_raw = empty_signal()
            else:
                # Normal rigs (ankle, hand, knee, arm)
                perf_raw = self.Data["Force"]
                if "Target" in self.Data:
                    target_raw = self.Data["Target"]
                else:
                    target_raw = empty_signal()

        elif mode == "Multi Channel":
            # --- MULTI-CHANNEL ---
            ch = self.ChannelDropDown.value()

            if analysis in ("TRAP", "RAMP", "MVC"):
                if ch == "Left":
                    perf_raw = self.Data["ForceL"]
                    target_raw = get_target_or_empty(self.Data, "TargetL")
                elif ch == "Right":
                    perf_raw = self.Data["ForceR"]
                    target_raw = get_target_or_empty(self.Data, "TargetR")
                elif ch == "Bilateral":
                    if "ForceL" in self.Data and "ForceR" in self.Data:
                        # two columns: calibration combines them into one
                        perf_raw = np.column_stack([self.Data["ForceL"], self.Data["ForceR"]])
                    elif "ForceBi" in self.Data:
                        perf_raw = self.Data["ForceBi"]   # no separate L/R available, fall back
                    target_raw = get_target_or_empty(self.Data, "TargetBi")
            else:   # MCON
                if ch == "Left":
                    perf_raw = self.Data["ForceL"]
                    target_raw = get_target_or_empty(self.Data, "TargetL")
                elif ch == "Right":
                    perf_raw = self.Data["ForceR"]
                    target_raw = get_target_or_empty(self.Data, "TargetR")
                elif ch == "Bilateral":
                    if self.data_has("ForceBi"):
                        perf_raw = self.Data["ForceBi"]
                    elif "ForceL" in self.Data and "ForceR" in self.Data:
                        perf_raw = self.Data["ForceL"] + self.Data["ForceR"]
                    target_raw = get_target_or_empty(self.Data, "TargetBi")

        elif mode == "Dual Channel":
            # --- DUAL-CHANNEL ---
            ch = self.ChannelDropDown.value()
            target_raw = empty_signal()
            if analysis == "TRAP":
                if ch == "Left":
                    perf_raw = self.Data["ForceL"]
                elif ch == "Right":
                    perf_raw = self.Data["ForceR"]
                elif ch == "Bilateral":
                    # why is this happening? think maybe for calibration
                    perf_raw = np.column_stack([self.Data["ForceL"], self.Data["ForceR"]])
            else:
                if ch == "Left":
                    perf_raw = self.Data["ForceL"]
                elif ch == "Right":
                    perf_raw = self.Data["ForceR"]
                elif ch == "Bilateral":
                    perf_raw = self.Data["ForceBi"]

        # ---------------- CALIBRATION STEP ----------------
        rig = self.RigDropDown.value()
        self.Calib = get_default_calibration()

        # For Derby Chair and Ankle -> use defaults only
        if rig != "Derby Chair" and rig != "Ankle":
            # For other rigs (Hand, Knee, Arm) override Left/Right scale.
            # Read GUI values
            left_value = self.LeftEditField.value()
            right_value = self.RightEditField.value()

            if rig == "Custom":
                this_channel = self.ChannelDropDown.value().lower()

                need_left = this_channel == "left" or this_channel == "bilateral"
                need_right = this_channel == "right" or this_channel == "bilateral"

                if need_left and left_value == 0:
                    self.alert("Custom rig requires a Left value for this channel.", "Missing Calibration")
                    return
                if need_right and right_value == 0:
                    self.alert("Custom rig requires a Right value for this channel.", "Missing Calibration")
                    return

                if need_left:
                    self.Calib["custom"]["Left"]["scale"] = left_value
                else:
                    self.Calib["custom"]["Left"]["scale"] = 1
                if need_right:
                    self.Calib["custom"]["Right"]["scale"] = right_value
                else:
                    self.Calib["custom"]["Right"]["scale"] = 1

            elif rig in ("Hand", "Knee", "Arm"):
                # If the user hasn't typed anything (0), keep the defaults
                rig_key = rig.lower()   # 'hand', 'knee' or 'arm'
                if left_value != 0:
                    self.Calib[rig_key]["Left"]["scale"] = left_value
                if right_value != 0:
                    self.Calib[rig_key]["Right"]["scale"] = right_value

        if rig == "Derby Chair":
            perf_cal, target_cal = calibrate_derby(perf_raw, target_raw, analysis, self.Calib)
        elif analysis == "TRAP" or analysis.lower() == "ramp" or analysis.lower() == "mvc":
            this_channel = self.ChannelDropDown.value()
            perf_cal, target_cal = calibrate_trap(perf_raw, rig, this_channel, target_raw, self.Calib)
        else:
            # MCON normal rigs: no calibration
            perf_cal = perf_raw
            target_cal = target_raw

        # now set in app
        self.Perf = np.asarray(perf_cal, dtype=float)
        self.Target = np.asarray(target_cal, dtype=float)

        # option to give it sampling freq yourself
        if self.SampFreqHzEditField.value() == 0:
            fs = self.Data["fs"]
        else:
            fs = self.SampFreqHzEditField.value()

        # ---------------- BASELINE ----------------
        if analysis.lower() == "mvc":
            # MVC rises almost immediately. For now don't baseline the MVC:
            # some people start to push before recording, so we just need the
            # peak. Undo this temp fix when the EMG reader is fixed, to add a
            # few seconds of baseline recording before MVC - MA 3/8/26
            pass
        elif analysis.lower() == "mcon":
            # DON'T BASELINE SHIFT MCON, because the errors would be altered
            # if the vertical shift happens
            pass
        else:
            # Shift to zero baseline using the mean of the first 0.5 s
            n_baseline = min(round_to_int(0.5 * fs), len(self.Perf))
            baseline = mean(self.Perf[:n_baseline])
            self.Perf = self.Perf - baseline

            if not is_empty(self.Target):
                n_baseline_t = min(round_to_int(0.5 * fs), len(self.Target))
                baseline_t = mean(self.Target[:n_baseline_t])
                self.Target = self.Target - baseline_t

        # ---------------- FILTER ----------------
        cutoff = self.CutoffHzEditField.value()   # usually 20

        self.PerfFilt = lpbutter(self.Perf, cutoff, fs)

        if is_empty(self.Target):
            self.TargetFilt = empty_signal()
        else:
            self.TargetFilt = lpbutter(self.Target, cutoff, fs)

        # ---------------- PLOT ----------------
        self.cla()
        legend_entries = []
        if self.ShowTargetCheckBox.value():
            x = get_time_axis(self.Data, len(self.TargetFilt))
            self.targetPlot = self.plot(x, self.TargetFilt, "b")
            legend_entries.append("TargetFilt")

        # Plot filtered force (MATLAB had separate branches per rig here,
        # but they all plot the same thing)
        x = get_time_axis(self.Data, len(self.PerfFilt))
        self.plot(x, self.PerfFilt, "r", linewidth=2)
        self.grid_on()

        legend_entries.append("PerfFilt")
        self.legend(legend_entries)

        if analysis.lower() == "mvc":
            self.SelectSegmentButton.setEnabled(False)
            self.ComputeMetricsButton.setEnabled(True)
        else:
            self.SelectSegmentButton.setEnabled(True)
            self.ComputeMetricsButton.setEnabled(False)
        self.ExportResultsButton.setEnabled(False)

        # --- USE SAME RAMP IDS FOR MULTI CHANNEL --- needed here because the
        # Channel dropdown comes here to reuse the segments
        has_plateau = isinstance(self.Segments, dict) and not is_empty(self.Segments.get("Plateau"))
        if mode == "Multi Channel" and has_plateau:
            idx1 = max(1, int(self.Segments["Plateau"][0]))
            idx2 = min(len(self.PerfFilt), int(self.Segments["Plateau"][1]))

            if idx2 > idx1:
                self.forcewave = take(self.PerfFilt, idx1, idx2)
                if not is_empty(self.TargetFilt) and len(self.TargetFilt) >= idx2:
                    self.targetwave = take(self.TargetFilt, idx1, idx2)
                else:
                    self.targetwave = empty_signal()
                self.ComputeMetricsButton.setEnabled(True)

    # -----------------------------------------------------------------------
    # Select Segment: draw the up ramp and the down ramp
    # -----------------------------------------------------------------------
    def select_segment_button_pushed(self, event=None):
        # defensive coding
        if is_empty(self.Data):
            self.alert("No data loaded. Load a file first.", "Selection Error")
            return

        # multi contraction defence
        is_multi = self.analysis().lower() == "trap_multi"
        if is_multi:
            ddex = self.CurrentContraction
        else:
            ddex = 1

        if is_empty(self.PerfFilt):
            self.alert("You must filter the signals before selecting a segment.", "Selection Error")
            return

        # probably unnecessary
        if len(self.PerfFilt) < 10:
            self.alert("Filtered signals look invalid. Please filter again.", "Selection Error")
            return

        self.set_table(None)   # clear table
        self.Results = None    # also clear stored results

        N = len(self.PerfFilt)
        fs = self.data_item(ddex)["fs"]

        # plotting
        self.cla()
        if self.ShowTargetCheckBox.value():
            x = get_time_axis(self.Data, len(self.TargetFilt))
            self.targetPlot = self.plot(x, self.TargetFilt, "b")
        else:
            self.targetPlot = None   # important so the callback knows it's missing

        x = get_time_axis(self.Data, N)
        self.plot(x, self.PerfFilt, "r", linewidth=2)
        self.grid_on()

        # ---------------- DRAWING PHASE ----------------
        # --- Segment 1: up ramp ---
        self.alert("Draw rectangle for UP RAMP", "Segment 1", icon="info")
        self.ramp1ROI = self.draw_rectangle()
        if self.ramp1ROI is None:
            return

        # rectangle edges (in seconds) -> sample numbers (1-based, like MATLAB)
        left_edge = self.ramp1ROI.get_x()
        right_edge = left_edge + self.ramp1ROI.get_width()
        r1_start = round_to_int(left_edge * fs) + 1
        r1_end = round_to_int(right_edge * fs) + 1

        # defensive: keep inside the trace
        r1_start = max(1, r1_start)
        r1_end = min(N, r1_end)

        self.ramp1Line = self.plot(take(x, r1_start, r1_end), take(self.PerfFilt, r1_start, r1_end),
                                   color=(0.2, 0.7, 0.2), linewidth=2.5)

        if is_multi:
            ii = self.CurrentContraction
            self.segment_slot(ii)["Ramp1"] = np.array([r1_start, r1_end], dtype=float)
        else:
            self.Segments["Ramp1"] = np.array([r1_start, r1_end], dtype=float)

        # delete rectangle
        self.delete_if_valid("ramp1ROI")

        # --- Segment 2: down ramp ---
        self.alert("Draw rectangle for DOWN RAMP", "Segment 2", icon="info")
        self.ramp2ROI = self.draw_rectangle()
        if self.ramp2ROI is None:
            return

        left_edge = self.ramp2ROI.get_x()
        right_edge = left_edge + self.ramp2ROI.get_width()
        r2_start = round_to_int(left_edge * fs) + 1
        r2_end = round_to_int(right_edge * fs) + 1

        # defensive coding in case rectangle bigger than trace
        r2_start = max(1, r2_start)
        r2_end = min(N, r2_end)

        self.ramp2Line = self.plot(take(x, r2_start, r2_end), take(self.PerfFilt, r2_start, r2_end),
                                   color=(0, 0.6, 1), linewidth=2.5)

        if is_multi:
            self.segment_slot(ii)["Ramp2"] = np.array([r2_start, r2_end], dtype=float)
        else:
            self.Segments["Ramp2"] = np.array([r2_start, r2_end], dtype=float)

        # delete
        self.delete_if_valid("ramp2ROI")

        # --- Plateau: instead of an extra rectangle, take everything between
        # the end of ramp 1 and the start of ramp 2 ---
        plateau_start = r1_end + 1
        plateau_end = r2_start - 1

        # Safety clamp
        plateau_start = max(1, plateau_start)
        plateau_end = min(len(self.PerfFilt), plateau_end)

        # Safety clamp 2
        if plateau_end <= plateau_start:
            self.alert("Ramp segments overlap — no plateau between them. Please re-select.",
                       "Segment Error")
            # Clean up any drawn lines
            self.delete_if_valid("ramp1Line")
            self.delete_if_valid("ramp2Line")
            return

        if is_multi:
            self.segment_slot(ii)["Plateau"] = np.array([plateau_start, plateau_end], dtype=float)
        else:
            self.Segments["Plateau"] = np.array([plateau_start, plateau_end], dtype=float)

        self.plateauLine = self.plot(take(x, plateau_start, plateau_end),
                                     take(self.PerfFilt, plateau_start, plateau_end),
                                     color=(0.8, 0, 0.8), linewidth=2.5)

        # Extract forcewave + targetwave from the plateau
        idx1 = plateau_start
        idx2 = plateau_end

        self.forcewave = take(self.PerfFilt, idx1, idx2)

        # Extract target segment depending on rig + analysis
        if self.analysis() == "MCON":
            # MCON ALWAYS has a target, even Derby Chair
            self.targetwave = take(self.TargetFilt, idx1, idx2)
        elif self.analysis() == "TRAP" and self.RigDropDown.value() != "Derby Chair":
            # TRAP has a target ONLY for non-Derby rigs
            if not is_empty(self.TargetFilt):
                self.targetwave = take(self.TargetFilt, idx1, idx2)
            else:
                self.targetwave = empty_signal()
        else:
            # TRAP Derby Chair -> no target
            self.targetwave = empty_signal()

        self.ComputeMetricsButton.setEnabled(True)
        self.ExportResultsButton.setEnabled(False)

    # -----------------------------------------------------------------------
    # Compute Metrics
    # -----------------------------------------------------------------------
    def compute_metrics_button_pushed(self, event=None):
        analysis = self.analysis()

        if is_empty(self.forcewave) and analysis != "MVC":
            self.alert("No segment selected. Please select a segment first.", "Compute Error")
            return

        if not self.table_is_empty():
            self.alert("Results already exist. Press Reset before recomputing.", "Compute Error")
            return

        # ---------------- MVC: no segments, no ramps, just the peak ----------------
        if analysis == "MVC":
            is_bilateral_multi = (self.ModeDropDown.value().lower() == "multi channel"
                                  and "ForceL" in self.Data and "ForceR" in self.Data
                                  and self.ChannelDropDown.value().lower() == "bilateral")

            if is_bilateral_multi:
                rig = self.RigDropDown.value()
                mvc_bi, mvc_l, mvc_r, _ = compute_bilateral_mvc(
                    self.Data, rig, self.Calib, self.CutoffHzEditField.value())

                self.metrics = {"MVC_Bilat": mvc_bi, "MVC_L": mvc_l, "MVC_R": mvc_r}
                self.Results = {"Code": self.Code, "MVC_Bilat": mvc_bi, "MVC_L": mvc_l, "MVC_R": mvc_r}
            else:
                self.metrics = {"MVC": float(np.max(self.PerfFilt))}
                self.Results = {"Code": self.Code, "MVC": self.metrics["MVC"]}

            self.ResultsRamp = None
            self.ResultsCombined = self.Results

            self.set_table([self.ResultsCombined])
            self.ExportResultsButton.setEnabled(True)
            return

        # ---------------- Ramp metrics ----------------
        is_multi = analysis.lower() == "trap_multi"
        if is_multi:
            # check for multi contraction
            ii = self.CurrentContraction
            seg_ramp1 = self.segment_slot(ii)["Ramp1"]
            seg_ramp2 = self.segment_slot(ii)["Ramp2"]

            # Use contraction-specific filtered force
            F = self.data_item(ii)["ForceFilt"]
            upramp = take(F, seg_ramp1[0], seg_ramp1[1])
            downramp = take(F, seg_ramp2[0], seg_ramp2[1])

            # No target for TRAP_multi
            targ_upramp = empty_signal()
            targ_downramp = empty_signal()
        else:
            ramp1 = self.Segments["Ramp1"]
            ramp2 = self.Segments["Ramp2"]
            upramp = take(self.PerfFilt, ramp1[0], ramp1[1])
            downramp = take(self.PerfFilt, ramp2[0], ramp2[1])

            if not is_empty(self.TargetFilt):
                targ_upramp = take(self.TargetFilt, ramp1[0], ramp1[1])
                targ_downramp = take(self.TargetFilt, ramp2[0], ramp2[1])
            else:
                targ_upramp = empty_signal()
                targ_downramp = empty_signal()

        # getting this for extra Ramp analysis
        self.metricsRamp = compute_ramp_stuff(upramp, downramp, targ_upramp, targ_downramp)
        self.ResultsRamp = build_ramp_results_struct(self.Code, self.metricsRamp)

        # Left/right coupling for Multi Channel files
        if self.ModeDropDown.value().lower() == "multi channel":
            extra = {
                "LeftRaw": self.Data["ForceL"],
                "RightRaw": self.Data["ForceR"],
                "segment": self.Segments["Plateau"],
                "fs": self.Data["fs"],
                "cutoff": self.CutoffHzEditField.value(),
            }
        else:
            extra = None

        # ---------------- CALCULATE METRICS HERE ----------------
        if "TRAP" in analysis:
            if is_multi:
                fs = self.data_item(ii)["fs"]
            else:
                fs = self.Data["fs"]

            cov_win_text = self.CoVwinEditField.value()
            if cov_win_text.strip() == "":
                cov_win = None
            else:
                cov_win = cov_win_text

            self.metrics = compute_trap(self.forcewave, fs, extra, cov_win)
            self.Results = build_trap_results_struct(self.Code, self.metrics)

        elif analysis == "RAMP":
            self.Results = None

        else:
            self.metrics = compute_metrics(self.forcewave, self.targetwave, extra)
            self.Results = build_results_struct(self.Code, self.metrics)

        # ---------------- TRAP plateau PSD frequency bands ----------------
        if "TRAP" in analysis:
            if is_multi:
                fs_psd = self.data_item(ii)["fs"]
            else:
                fs_psd = self.Data["fs"]

            # The PSD uses the plateau from the UNFILTERED force: forcewave has
            # been low-pass filtered (20 Hz by default), which would remove
            # most of the 15-30 Hz band.
            if is_multi:
                contraction = self.data_item(ii)
                psd_wave, found = unfiltered_plateau(contraction.get("Force"),
                                                     contraction.get("ForceFilt"),
                                                     self.segment_slot(ii)["Plateau"],
                                                     self.forcewave)
            else:
                psd_wave, found = unfiltered_plateau(self.Perf, self.PerfFilt,
                                                     self.Segments["Plateau"], self.forcewave)
            if not found:
                print("Warning: unfiltered force not available (e.g. a fullstate file saved "
                      "by an older version), so the PSD bands use the filtered plateau.")

            # Compute PSD frequency bands across plateau
            psd_bands = compute_spectral_bands(psd_wave, fs_psd)
            figures.plot_bands_tfs(psd_bands)

            # Append absolute band powers (N^2) to metrics and the Results table
            self.metrics["PSD_Low"] = psd_bands["Low"]
            self.metrics["PSD_Mid"] = psd_bands["Mid"]
            self.metrics["PSD_High"] = psd_bands["High"]
            self.metrics["PSD_Total"] = psd_bands["Total"]

            self.Results["PSD_Low"] = psd_bands["Low"]
            self.Results["PSD_Mid"] = psd_bands["Mid"]
            self.Results["PSD_High"] = psd_bands["High"]
            self.Results["PSD_Total"] = psd_bands["Total"]

            # Append relative band powers (%) to metrics and the Results table
            self.metrics["PSD_Low_Rel"] = psd_bands["Low_Rel"]
            self.metrics["PSD_Mid_Rel"] = psd_bands["Mid_Rel"]
            self.metrics["PSD_High_Rel"] = psd_bands["High_Rel"]

            self.Results["PSD_Low_Rel"] = psd_bands["Low_Rel"]
            self.Results["PSD_Mid_Rel"] = psd_bands["Mid_Rel"]
            self.Results["PSD_High_Rel"] = psd_bands["High_Rel"]

        # ---------------- Combine with the ramp results ----------------
        if self.Results is None:
            combined_results = {}
        else:
            combined_results = dict(self.Results)
        if self.ResultsRamp is not None:
            for name, value in self.ResultsRamp.items():
                combined_results[name] = value

        if is_multi:
            # one result row per contraction
            self.ResultsCombined = as_list(self.ResultsCombined)
            if is_empty(self.ResultsCombined):
                self.ResultsCombined = []
                for _ in range(len(as_list(self.Data))):
                    self.ResultsCombined.append(dict(combined_results))
            self.ResultsCombined[ii - 1] = combined_results
        else:
            self.ResultsCombined = combined_results

        # now show table
        if is_multi:
            self.set_table([self.ResultsCombined[ii - 1]])   # only one row
        else:
            self.set_table([self.ResultsCombined])            # normal behaviour

        self.ExportResultsButton.setEnabled(True)

    # -----------------------------------------------------------------------
    # Export Results: a CSV of the metrics and a "full state" .mat file
    # -----------------------------------------------------------------------
    def export_results_button_pushed(self, event=None):
        if is_empty(self.ResultsCombined):
            self.alert("No results to export. Compute metrics first.", "Export Error")
            return

        is_multi = self.analysis().lower() == "trap_multi"
        if is_multi:
            ii = self.CurrentContraction
            results_row = as_list(self.ResultsCombined)[ii - 1]   # only one row
        else:
            results_row = self.ResultsCombined           # normal behaviour

        # custom ordering as per Nikki
        results_row = order_columns_for_export(results_row)

        # ---------------- FILENAME ----------------
        redo_suffix = ""
        if self.RedoCheckBox.value():
            redo_suffix = "_redo"

        # original file folder and name (results are saved next to the data)
        folder = os.path.dirname(self.FilePath)
        base = os.path.splitext(os.path.basename(self.FilePath))[0]

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        if is_multi:
            label = self.ContractionLabels[ii - 1]
            suffix = f"_con{ii}_{label}"
        else:
            suffix = ""

        new_name = f"{base}{suffix}_{timestamp}_forceresults{redo_suffix}.csv"
        full_path = os.path.join(folder, new_name)

        # Try saving
        try:
            write_results_csv(full_path, results_row)
            self.alert(f"Results saved as {new_name}", "Export Successful", icon="info")
        except Exception as error:
            self.alert(str(error), "Export Error")

        # ---------------- MAT file export ----------------
        mat_name = f"{base}{suffix}_{timestamp}_fullstate{redo_suffix}.mat"
        mat_path = os.path.join(folder, mat_name)

        S = {}
        S["FilePath"] = self.FilePath
        S["Data"] = self.Data
        S["metrics"] = self.metrics
        S["metricsRamp"] = self.metricsRamp
        S["Results"] = self.Results
        S["ResultsRamp"] = self.ResultsRamp
        S["ResultsCombined"] = self.ResultsCombined
        S["Code"] = self.Code

        # Signals and segments (unchanged)
        S["PerfFilt"] = self.PerfFilt
        S["Perf"] = self.Perf   # unfiltered force, so Redo can recompute the PSD bands
        S["TargetFilt"] = self.TargetFilt
        S["forcewave"] = self.forcewave
        S["targetwave"] = self.targetwave
        S["Segments"] = self.Segments

        # Which TRAP_multi contraction this export is for, so Redo can reopen it
        S["CurrentContraction"] = self.CurrentContraction

        save_mat(mat_path, S)

    # -----------------------------------------------------------------------
    # Reset (soft): clear segments and results, keep the file loaded
    # -----------------------------------------------------------------------
    def reset_button_pushed(self, event=None):
        # 1. Remove rectangle if it exists
        self.delete_if_valid("roi")

        # 2. Remove highlight lines if they exist
        self.delete_if_valid("highlightLine")
        self.delete_if_valid("ramp1Line")
        self.delete_if_valid("plateauLine")
        self.delete_if_valid("ramp2Line")

        # 3. Reset zoom
        self.axis_auto()
        self.grid_on()

        # 4. Clear the table
        self.set_table(None)

        # Clear stored results
        self.Results = None
        self.ResultsRamp = None
        self.ResultsCombined = None
        self.metrics = None
        self.metricsRamp = None

        is_multi = self.analysis().lower() == "trap_multi"

        if not is_multi:
            self.legend(["TargetFilt", "PerfFilt"], fontsize=8)

        if is_multi:
            ii = self.CurrentContraction

            # Clear segmentation for this contraction
            self.Segments = as_list(self.Segments)
            if isinstance(self.Segments, list) and len(self.Segments) >= ii:
                self.Segments[ii - 1]["Ramp1"] = None
                self.Segments[ii - 1]["Ramp2"] = None
                self.Segments[ii - 1]["Plateau"] = None

            # (MATLAB then cleared this contraction's results, but all
            #  results were already cleared just above, so nothing to do)

        self.FilterButton.setEnabled(True)   # file is still loaded
        self.SelectSegmentButton.setEnabled(True)
        self.ComputeMetricsButton.setEnabled(False)
        self.ExportResultsButton.setEnabled(False)

    # -----------------------------------------------------------------------
    # Dropdowns
    # -----------------------------------------------------------------------
    def mode_drop_down_value_changed(self, event=None):
        # Nothing to do (MATLAB used to enable/disable the Channel dropdown here)
        pass

    def analysis_drop_down_value_changed(self, event=None):
        mode = self.AnalysisDropDown.value()
        self.RigDropDown.setEnabled(True)

        if mode == "TRAP_multi":
            self.MultiDropDown.setEnabled(True)
        else:
            self.MultiDropDown.setEnabled(False)

        if mode == "MVC":
            self.ModeDropDown.set_value("Multi Channel")
            self.ModeDropDown.setEnabled(False)
        else:
            self.ModeDropDown.setEnabled(True)

    def channel_drop_down_value_changed(self, event=None):
        # Only update if a file is loaded
        if is_empty(self.Data):
            return

        # Clear axes
        self.cla()

        # Reset buttons because this is a new view
        self.FilterButton.setEnabled(True)
        self.SelectSegmentButton.setEnabled(False)
        self.ComputeMetricsButton.setEnabled(False)
        self.ExportResultsButton.setEnabled(False)

        # Clear any previous segment or results
        self.forcewave = empty_signal()
        self.targetwave = empty_signal()
        self.set_table(None)

        if not is_empty(self.PerfFilt):
            # A filter has already been run -- rerun it for the new channel
            # (this recomputes PerfFilt/TargetFilt and reuses the segment)
            self.filter_button_pushed(event)
        else:
            mode = self.ModeDropDown.value()
            ch = self.ChannelDropDown.value()

            # Select the correct performance channel
            if mode == "Multi Channel":
                if ch == "Left":
                    perf = self.Data["ForceL"]
                    target = get_target_or_empty(self.Data, "TargetL")
                elif ch == "Right":
                    perf = self.Data["ForceR"]
                    target = get_target_or_empty(self.Data, "TargetR")
                else:   # Bilateral
                    perf = self.Data["ForceBi"]
                    target = get_target_or_empty(self.Data, "TargetBi")

                x = get_time_axis(self.Data, len(perf))
                self.plot(x, perf, "r", linewidth=2)
                if not is_empty(target):
                    self.targetPlot = self.plot(x, target, "b")
                    self.legend(["Target", "Perf"], fontsize=8)
                self.legend(["Perf"], fontsize=8)

            elif mode == "Dual Channel":
                if ch == "Left":
                    perf = self.Data["ForceL"]
                elif ch == "Right":
                    perf = self.Data["ForceR"]
                else:   # Bilateral
                    if "ForceBi" in self.Data:
                        perf = self.Data["ForceBi"]
                    else:
                        self.alert("Please just select left or right channel", "Dual Channel Error")
                        return

                x = get_time_axis(self.Data, len(perf))
                self.plot(x, perf, "r", linewidth=2)
                self.legend(["Perf"], fontsize=8)

            else:
                # single channel swapping!
                perf = self.Data["Force"]
                x = get_time_axis(self.Data, len(perf))
                if self.data_has("Target"):
                    self.targetPlot = self.plot(x, self.Data["Target"], "b")
                self.plot(x, perf, "r", linewidth=2)
                self.legend(["Target", "Perf"], fontsize=8)

        self.FilterButton.setEnabled(True)

    def rig_drop_down_value_changed(self, event=None):
        rig = self.RigDropDown.value()

        if rig == "Derby Chair":
            self.ModeDropDown.set_value("Single Channel")
            self.ModeDropDown.setEnabled(False)
            self.ChannelDropDown.setEnabled(False)
        else:
            self.ModeDropDown.setEnabled(True)
            self.ChannelDropDown.setEnabled(True)

    def multi_drop_down_value_changed(self, event=None):
        # Get selected contraction index, e.g. "Con 3  label" -> 3
        label = self.MultiDropDown.value()
        match = re.match(r"Con (\d+)", label)
        idx = int(match.group(1))

        self.CurrentContraction = idx

        # Extract data for this contraction
        contraction = self.data_item(idx)
        F = contraction["ForceFilt"]
        T = contraction["Time"]

        self.PerfFilt = F
        # ignore target for now

        # Plot it
        self.cla()
        self.plot(T, F, "r", linewidth=2)
        self.set_axes_labels(title=f"Con {idx}", xlabel="Time (s)", ylabel="Force (N)")

        if self.ShowTargetCheckBox.value():
            if "Target" in contraction:
                self.targetPlot = self.plot(T, contraction["Target"], "b", linewidth=2)

        # Enable segmentation now a contraction is shown
        self.SelectSegmentButton.setEnabled(True)
        self.ComputeMetricsButton.setEnabled(False)

    # -----------------------------------------------------------------------
    # Tick boxes
    # -----------------------------------------------------------------------
    def show_target_check_box_value_changed(self, event=None):
        if is_empty(self.TargetFilt):
            self.ShowTargetCheckBox.set_value(False)
            self.alert("No target available for this trace.", "No Target")
            return

        x = get_time_axis(self.Data, len(self.TargetFilt))

        if self.ShowTargetCheckBox.value():
            # Checkbox turned ON: if the target line does NOT exist, create it
            if not self.is_valid(self.targetPlot):
                self.targetPlot = self.plot(x, self.TargetFilt, "b")

            self.targetPlot.set_visible(True)
            self.legend(["Target", "Perf"])
        else:
            # Checkbox turned OFF
            if self.is_valid(self.targetPlot):
                self.targetPlot.set_visible(False)
            self.legend(["Perf"])

    def redo_check_box_value_changed(self, event=None):
        if self.RedoCheckBox.value():
            self.alreadyProcessed = True
        else:
            self.alreadyProcessed = False

    def mv_to_v_check_box_value_changed(self, event=None):
        # option to divide by 1000 if data are in mV
        if self.mVtoVCheckBox.value():
            factor = 1 / 1000
        else:
            factor = 1000   # toggled off - undo

        if is_empty(self.Data):
            return

        # TRAP_multi holds a list of contractions; scale each of them
        if isinstance(self.Data, list):
            recordings = self.Data
        else:
            recordings = [self.Data]

        # fields to scale (skip fs, Time, Description)
        skip = ["fs", "Time", "Description", "Data"]
        for recording in recordings:
            for name, value in recording.items():
                if name in skip:
                    continue
                if isinstance(value, np.ndarray) and value.dtype != bool:
                    recording[name] = value * factor
                elif isinstance(value, float):
                    recording[name] = value * factor

        # rescale anything already extracted/filtered downstream
        extra_fields = ["PerfFilt", "TargetFilt", "forcewave", "targetwave", "Perf", "Target"]
        for name in extra_fields:
            value = getattr(self, name)
            if not is_empty(value):
                setattr(self, name, value * factor)

    # -----------------------------------------------------------------------
    # Other buttons
    # -----------------------------------------------------------------------
    def edit_calib_button_pushed(self, event=None):
        """Open default_calibration.py in a text editor."""
        file = default_calibration_module.__file__
        if not os.path.isfile(file):
            self.alert("default_calibration.py not found.", "Error")
            return

        system = platform.system()
        try:
            if system == "Windows":
                # 'edit' opens it in an editor instead of running it
                os.startfile(file, "edit")
            elif system == "Darwin":   # macOS
                subprocess.Popen(["open", "-t", file])
            else:                      # Linux
                subprocess.Popen(["xdg-open", file])
        except OSError:
            if system == "Windows":
                subprocess.Popen(["notepad", file])
            else:
                self.alert(f"Could not open an editor. Please open this file by hand:\n{file}", "Error")

    def hard_reset_button_pushed(self, event=None):
        self.delete_if_valid("roi")

        # 2. Remove highlight lines if they exist
        self.delete_if_valid("highlightLine")
        self.delete_if_valid("ramp1Line")
        self.delete_if_valid("plateauLine")
        self.delete_if_valid("ramp2Line")

        # Close every pop-up figure window (the main plot is not a pyplot
        # figure, so it is unaffected)
        plt.close('all')

        # nuclear option
        self.cla(reset=True)

        # 3. Reset zoom
        self.axis_auto()

        # 4. Clear the table
        self.set_table(None)

        for name in FIELDS_TO_CLEAR:
            setattr(self, name, None)

        # (MATLAB then tried to clear the current TRAP_multi contraction, but
        #  everything was just cleared, so there is nothing left to do)

        self.setWindowTitle("forceGUI")

        self.FilterButton.setEnabled(True)
        self.SelectSegmentButton.setEnabled(True)
        self.ComputeMetricsButton.setEnabled(False)
        self.ExportResultsButton.setEnabled(False)

    def flip_button_pushed(self, event=None):
        """Turn the trace upside down (-force) and shift its minimum to 0.
        The target is shifted too (bring target along, hence the if after each case)."""
        mode = self.ModeDropDown.value()
        ch = self.ChannelDropDown.value()

        if mode == "Multi Channel":
            if ch == "Left":
                force_name, target_name = "ForceL", "TargetL"
            elif ch == "Right":
                force_name, target_name = "ForceR", "TargetR"
            else:
                force_name, target_name = "ForceBi", "TargetBi"

            f = -self.Data[force_name]
            self.Data[force_name] = f - np.min(f)
            self.PerfFilt = self.Data[force_name]
            if target_name in self.Data:
                tA = self.Data[target_name]
                self.Data[target_name] = tA - np.min(tA)
                self.TargetFilt = self.Data[target_name]

        elif mode == "Dual Channel":
            if ch == "Bilateral":
                self.alert("Please just select left or right channel", "Dual Channel Error")
                return

            if ch == "Left":
                force_name, other_name, target_name = "ForceL", "ForceR", "TargetL"
            else:
                force_name, other_name, target_name = "ForceR", "ForceL", "TargetR"

            f = -self.Data[force_name]
            self.Data[force_name] = f - np.min(f)
            self.PerfFilt = self.Data[force_name]

            # also apply to other channel - check this!
            f = self.Data[other_name]
            self.Data[other_name] = f - np.min(f)

            if target_name in self.Data:
                tA = self.Data[target_name]
                self.Data[target_name] = tA - np.min(tA)
                self.TargetFilt = self.Data[target_name]

        else:
            f = -self.Data["Force"]
            self.Data["Force"] = f - np.min(f)
            self.PerfFilt = self.Data["Force"]
            if "Target" in self.Data:
                tA = self.Data["Target"]
                if not is_empty(tA):
                    self.Data["Target"] = tA - np.min(tA)
                self.TargetFilt = self.Data["Target"]

        self.cla()
        x = get_time_axis(self.Data, len(self.PerfFilt))
        self.plot(x, self.PerfFilt, "r", linewidth=2)

        # fix for plotting flip error
        if not is_empty(self.TargetFilt) and len(self.TargetFilt) == len(x):
            self.plot(x, self.TargetFilt, "b", linewidth=2)

        self.grid_on()
        self.SelectSegmentButton.setEnabled(False)
        self.ComputeMetricsButton.setEnabled(False)
        self.ExportResultsButton.setEnabled(False)

    def colour_button_pushed(self, event=None):
        current = self.palette().color(self.backgroundRole())
        colour = QColorDialog.getColor(current, self, "Select Background Color")
        if not colour.isValid():
            return   # cancelled
        rgb = (colour.redF(), colour.greenF(), colour.blueF())
        gui_layout.set_background_colour(self, rgb)


# ---------------------------------------------------------------------------
# TRAP_multi helper
# ---------------------------------------------------------------------------
def as_list(value):
    """TRAP_multi stores one entry per contraction in a list (MATLAB: a struct
    array). But a MATLAB struct array with only ONE element is read back from a
    .mat file as a single dict. This wraps that dict in a list, so both cases
    can be handled the same way. An empty dict means "nothing yet": []."""
    if isinstance(value, dict):
        if len(value) == 0:
            return []
        return [value]
    return value


# ---------------------------------------------------------------------------
# Table display
# ---------------------------------------------------------------------------
def format_table_value(value):
    """How a value is shown in the results table (like MATLAB's 'short' format)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, np.ndarray):
        if value.size == 0:
            return ""
        if value.size > 1:
            return f"[{value.size} values]"
        value = value.item()

    number = float(value)
    if np.isnan(number):
        return "NaN"
    if np.isinf(number):
        return str(number)
    if number == int(number) and abs(number) < 1e5:
        return str(int(number))
    if 0.001 <= abs(number) < 1e5:
        return f"{number:.4f}"
    return f"{number:.4e}"


# ---------------------------------------------------------------------------
# Start the app
# ---------------------------------------------------------------------------
def main():
    import matplotlib
    matplotlib.use("QtAgg")   # pop-up figures use Qt windows too

    qt_app = QApplication.instance()
    if qt_app is None:
        qt_app = QApplication(sys.argv)

    window = ForceGUI()
    window.show()
    sys.exit(qt_app.exec())


if __name__ == "__main__":
    main()
