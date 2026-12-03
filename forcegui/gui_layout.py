"""
Build the window: every button, dropdown, field, the plot and the table.

MATLAB: the createComponents() method of forceGUI.mlapp

Positions are copied straight from App Designer, in MATLAB's format
[left, bottom, width, height] in pixels, measured from the BOTTOM-left
corner of a 640 x 540 window. place() converts them for Qt (which measures
from the top-left). To move a control, just change its numbers here.

When the window is resized everything is scaled proportionally, like App
Designer's AutoResizeChildren.
"""

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QLabel, QPushButton,
                               QTableWidget, QVBoxLayout, QWidget)

from forcegui.widgets import CheckBox, DropDown, NumericEditField, TextEditField

WINDOW_WIDTH = 640
WINDOW_HEIGHT = 540

# Window background colour (MATLAB: app.UIFigure.Color = [0.8902 0.9804 0.7216])
BACKGROUND_RGB = (0.8902, 0.9804, 0.7216)

GITHUB_URL = "https://github.com/ppxma7/forceGUI"


def rgb_to_css(rgb):
    """MATLAB colour [r g b] (0-1) -> CSS text 'rgb(R, G, B)' (0-255)."""
    red = round(rgb[0] * 255)
    green = round(rgb[1] * 255)
    blue = round(rgb[2] * 255)
    return f"rgb({red}, {green}, {blue})"


def place(app, widget, matlab_position):
    """Put a widget at a MATLAB [left, bottom, width, height] position."""
    app.component_positions.append((widget, matlab_position))
    apply_position(widget, matlab_position, 1.0, 1.0)


def apply_position(widget, matlab_position, scale_x, scale_y):
    left, bottom, width, height = matlab_position
    top = WINDOW_HEIGHT - bottom - height   # Qt measures from the top
    widget.setGeometry(round(left * scale_x), round(top * scale_y),
                       round(width * scale_x), round(height * scale_y))


def make_label(app, text, matlab_position):
    """A right-aligned label, like App Designer's labels next to fields."""
    label = QLabel(text, app)
    label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    place(app, label, matlab_position)
    return label


def make_button(app, text, matlab_position, callback, tooltip=None, enabled=True):
    button = QPushButton(text, app)
    place(app, button, matlab_position)
    button.clicked.connect(callback)
    button.setEnabled(enabled)
    if tooltip:
        button.setToolTip(tooltip)
    return button


def set_background_colour(app, rgb):
    """Change the window background (and the area around the plot) to rgb (0-1)."""
    palette = app.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor.fromRgbF(rgb[0], rgb[1], rgb[2]))
    app.setPalette(palette)
    app.setAutoFillBackground(True)

    app.figure.set_facecolor(rgb)
    app.canvas.draw_idle()


def create_components(app):
    """Create every component on `app` (the main window) and connect callbacks.
    Attribute names are the same as the MATLAB component names."""
    app.component_positions = []
    app.resize(WINDOW_WIDTH*1.5, WINDOW_HEIGHT*1.3)
    app.setWindowTitle("MATLAB App")

    # ------------------------------------------------------------------
    # Plot area (MATLAB: UIAxes), with a small zoom/pan toolbar on top
    # ------------------------------------------------------------------
    app.figure = Figure()
    app.figure.set_layout_engine("constrained")
    app.canvas = FigureCanvasQTAgg(app.figure)
    app.UIAxes = app.figure.add_subplot(1, 1, 1)

    app.toolbar = NavigationToolbar2QT(app.canvas, app)
    app.toolbar.setIconSize(QSize(16, 16))

    plot_area = QWidget(app)
    plot_layout = QVBoxLayout(plot_area)
    plot_layout.setContentsMargins(0, 0, 0, 0)
    plot_layout.setSpacing(0)
    plot_layout.addWidget(app.toolbar)
    plot_layout.addWidget(app.canvas)
    place(app, plot_area, [131, 169, 499, 333])

    app.set_axes_labels("Force trace", "X", "Y")
    app.grid_on()

    # ------------------------------------------------------------------
    # Left-hand buttons
    # ------------------------------------------------------------------
    app.LoadFileButton = make_button(
        app, "Load File", [17, 397, 100, 64], app.load_file_button_pushed,
        tooltip="Load your .mat file")
    app.LoadFileButton.setStyleSheet(
        "QPushButton { background-color: " + rgb_to_css((0.1882, 0.6392, 0.3294)) + ";"
        " color: " + rgb_to_css((0.8314, 1.0, 0.4392)) + ";"
        " border: 1px solid gray; border-radius: 3px; font-weight: bold; }")

    app.FilterButton = make_button(
        app, "Filter", [17, 362, 100, 22], app.filter_button_pushed, enabled=False,
        tooltip="This also includes the calibration. No need to filter if using multi contraction")

    app.SelectSegmentButton = make_button(
        app, "Select Segment", [17, 327, 100, 22], app.select_segment_button_pushed, enabled=False,
        tooltip="Choose 2 rectangles. From bottom to top of up ramp. "
                "Then from top to bottom of down ramp.")

    app.ComputeMetricsButton = make_button(
        app, "Compute Metrics", [17, 292, 100, 22], app.compute_metrics_button_pushed, enabled=False)

    app.ExportResultsButton = make_button(
        app, "Export Results", [17, 257, 100, 22], app.export_results_button_pushed, enabled=False,
        tooltip="Saves out .csv and .mat file without overwriting")

    app.ResetButton = make_button(
        app, "Reset", [17, 222, 100, 22], app.reset_button_pushed,
        tooltip="Soft reset. Clears the segments selected to draw again.")

    app.HardResetButton = make_button(
        app, "Hard Reset", [17, 187, 100, 22], app.hard_reset_button_pushed,
        tooltip="Removes everything. Will need to load data again to continue.")
    app.HardResetButton.setStyleSheet(
        "QPushButton { background-color: " + rgb_to_css((1.0, 0.7098, 0.2118)) + ";"
        " border: 1px solid gray; border-radius: 3px; }")

    # ------------------------------------------------------------------
    # Top row of dropdowns
    # ------------------------------------------------------------------
    app.AnalysisDropDownLabel = make_label(app, "Analysis", [17, 506, 50, 22])
    app.AnalysisDropDown = DropDown(app)
    app.AnalysisDropDown.set_items(["MCON", "TRAP", "TRAP_multi", "RAMP", "MVC"])
    app.AnalysisDropDown.set_value("TRAP")
    app.AnalysisDropDown.setToolTip("Choose contraction type")
    app.AnalysisDropDown.activated.connect(app.analysis_drop_down_value_changed)
    place(app, app.AnalysisDropDown, [82, 506, 81, 22])

    app.RigDropDownLabel = make_label(app, "Rig", [173, 506, 25, 22])
    app.RigDropDown = DropDown(app)
    app.RigDropDown.set_items(["None", "Ankle", "Hand", "Knee", "Arm", "Derby Chair", "Custom"])
    app.RigDropDown.set_value("None")
    app.RigDropDown.setToolTip("Choose your force load cell")
    app.RigDropDown.activated.connect(app.rig_drop_down_value_changed)
    place(app, app.RigDropDown, [213, 506, 100, 22])

    app.ModeDropDownLabel = make_label(app, "Mode", [329, 506, 35, 22])
    app.ModeDropDown = DropDown(app)
    app.ModeDropDown.set_items(["Single Channel", "Multi Channel", "Dual Channel"])
    app.ModeDropDown.set_value("Single Channel")
    app.ModeDropDown.setToolTip("Single or Multi channel force traces?")
    app.ModeDropDown.activated.connect(app.mode_drop_down_value_changed)
    place(app, app.ModeDropDown, [379, 506, 100, 22])

    app.ChannelDropDownLabel = make_label(app, "Channel", [495, 506, 50, 22])
    app.ChannelDropDown = DropDown(app)
    app.ChannelDropDown.set_items(["Left", "Right", "Bilateral"])
    app.ChannelDropDown.set_value("Left")
    app.ChannelDropDown.setToolTip("Single channel will pick up whatever is here fyi")
    app.ChannelDropDown.activated.connect(app.channel_drop_down_value_changed)
    place(app, app.ChannelDropDown, [560, 506, 70, 22])

    # Multi (contraction picker for TRAP_multi)
    app.MultiDropDownLabel = make_label(app, "Multi", [24, 475, 30, 22])
    app.MultiDropDown = DropDown(app)
    app.MultiDropDown.set_items(["Option 1", "Option 2", "Option 3", "Option 4"])
    app.MultiDropDown.setEnabled(False)
    app.MultiDropDown.activated.connect(app.multi_drop_down_value_changed)
    place(app, app.MultiDropDown, [63, 475, 67, 22])

    # ------------------------------------------------------------------
    # Left-hand tick boxes
    # ------------------------------------------------------------------
    app.mVtoVCheckBox = CheckBox("mV to V?", app)
    app.mVtoVCheckBox.setToolTip("Persistent divide by 1000")
    app.mVtoVCheckBox.clicked.connect(app.mv_to_v_check_box_value_changed)
    place(app, app.mVtoVCheckBox, [24, 149, 71, 22])

    app.ShowTargetCheckBox = CheckBox("Show Target", app)
    app.ShowTargetCheckBox.setToolTip("This sometimes works")
    app.ShowTargetCheckBox.clicked.connect(app.show_target_check_box_value_changed)
    place(app, app.ShowTargetCheckBox, [24, 124, 88, 22])

    app.RedoCheckBox = CheckBox("Redo?", app)
    app.RedoCheckBox.setToolTip("Click this if you want to re-run a trial based on a saved mat file")
    app.RedoCheckBox.clicked.connect(app.redo_check_box_value_changed)
    place(app, app.RedoCheckBox, [24, 99, 57, 22])

    # ------------------------------------------------------------------
    # Bottom-left fields
    # ------------------------------------------------------------------
    app.CutoffHzEditFieldLabel = make_label(app, "Cut off (Hz)", [29, 73, 66, 22])
    app.CutoffHzEditField = NumericEditField(app, value=20)
    app.CutoffHzEditField.setToolTip(
        "Enter cutoff frequency in Hz, i.e. where [b,a] = butter(5,cutoff_frequency/fsamp*2,'low');")
    place(app, app.CutoffHzEditField, [101, 73, 32, 22])

    app.SampFreqHzEditFieldLabel = make_label(app, "Samp Freq (Hz)", [5, 42, 90, 22])
    app.SampFreqHzEditField = NumericEditField(app, value=0)
    place(app, app.SampFreqHzEditField, [101, 42, 47, 22])

    app.CoVwinEditFieldLabel = make_label(app, "CoV win", [46, 13, 50, 22])
    app.CoVwinEditField = TextEditField(app)
    place(app, app.CoVwinEditField, [102, 13, 46, 22])

    # ------------------------------------------------------------------
    # Bottom-centre: calibration overrides, Edit Calib, Flip
    # ------------------------------------------------------------------
    app.LeftEditFieldLabel = make_label(app, "Left", [162, 42, 25, 22])
    app.LeftEditField = NumericEditField(app, value=0)
    app.LeftEditField.setToolTip("Keep at 0 to use default calibration")
    place(app, app.LeftEditField, [198, 42, 56, 22])

    app.RightEditFieldLabel = make_label(app, "Right", [158, 13, 33, 22])
    app.RightEditField = NumericEditField(app, value=0)
    app.RightEditField.setToolTip("Keep at 0 to use default calibration")
    place(app, app.RightEditField, [198, 13, 56, 22])

    app.EditCalibButton = make_button(
        app, "Edit Calib", [260, 27, 62, 22], app.edit_calib_button_pushed,
        tooltip="This will open up default_calibration.py for manual adjustment")

    app.FlipButton = make_button(app, "Flip", [381, 18, 46, 39], app.flip_button_pushed)

    # ------------------------------------------------------------------
    # Results table
    # ------------------------------------------------------------------
    app.UITable = QTableWidget(app)
    app.UITable.setColumnCount(6)
    app.UITable.setHorizontalHeaderLabels(["File", "Lag", "Corr", "AUC", "Norm AUC", ""])
    app.UITable.verticalHeader().setVisible(False)   # MATLAB: RowName = {}
    app.UITable.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    place(app, app.UITable, [162, 80, 468, 78])

    # ------------------------------------------------------------------
    # Bottom-right: Colour button and GitHub link
    # ------------------------------------------------------------------
    app.ColourButton = make_button(app, "Colour", [584, 46, 46, 22], app.colour_button_pushed)

    app.Hyperlink = QLabel(app)
    link_colour = rgb_to_css((1.0, 0.7098, 0.2118))
    app.Hyperlink.setText(
        f'<a href="{GITHUB_URL}" style="color: {link_colour}; font-style: italic;">GitHub: forceGUI</a>')
    app.Hyperlink.setOpenExternalLinks(True)
    app.Hyperlink.setToolTip("Link to GitHub web page where this repository exists")
    place(app, app.Hyperlink, [524, 24, 100, 22])

    set_background_colour(app, BACKGROUND_RGB)
