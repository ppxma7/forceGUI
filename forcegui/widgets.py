"""
Thin wrappers around Qt widgets so they behave like MATLAB App Designer
components.

MATLAB                                     Python
----------------------------------------   ---------------------------------------
app.ModeDropDown.Value                     app.ModeDropDown.value()
app.ModeDropDown.Value = 'Multi Channel'   app.ModeDropDown.set_value('Multi Channel')
app.ModeDropDown.Items = {...}             app.ModeDropDown.set_items([...])
app.CutoffHzEditField.Value                app.CutoffHzEditField.value()
app.ShowTargetCheckBox.Value               app.ShowTargetCheckBox.value()
app.FilterButton.Enable = 'on'             app.FilterButton.setEnabled(True)

Note: like MATLAB, changing a value from code (set_value) does NOT run the
component's callback. Callbacks only run when the user changes something.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit


class DropDown(QComboBox):
    """MATLAB uidropdown."""

    def value(self):
        return self.currentText()

    def set_value(self, text):
        index = self.findText(text)
        if index >= 0:
            self.setCurrentIndex(index)

    def set_items(self, items):
        self.clear()
        self.addItems(items)


class NumericEditField(QLineEdit):
    """MATLAB uieditfield(..., 'numeric').

    If the user types something that is not a number, the field goes back to
    its previous value (MATLAB does the same).
    """

    def __init__(self, parent=None, value=0):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._last_valid_value = 0.0
        self.set_value(value)
        self.editingFinished.connect(self._check_input)

    def value(self):
        return self._last_valid_value

    def set_value(self, number):
        self._last_valid_value = float(number)
        self.setText(f"{number:g}")

    def _check_input(self):
        try:
            number = float(self.text())
        except ValueError:
            number = self._last_valid_value   # not a number: put the old value back
        self.set_value(number)


class TextEditField(QLineEdit):
    """MATLAB uieditfield(..., 'text')."""

    def value(self):
        return self.text()

    def set_value(self, text):
        self.setText(text)


class CheckBox(QCheckBox):
    """MATLAB uicheckbox."""

    def value(self):
        return self.isChecked()

    def set_value(self, checked):
        self.setChecked(bool(checked))
