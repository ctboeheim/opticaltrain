"""Edit a shared catalog component and its two lists of interfaces."""
import json
from math import isfinite
import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from .catalog import edit_data, insert_component, save_component
from .connection import Connection


class EndEditor(QGroupBox):
    def __init__(self, title, codes, labels, defaults):
        super().__init__(title)
        self.labels = labels
        self.defaults = defaults
        layout = QVBoxLayout(self)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setMinimumSize(365, 102)
        body = QWidget()
        self.lines = QVBoxLayout(body)
        self.lines.setContentsMargins(0, 0, 0, 0)
        self.lines.setAlignment(Qt.AlignmentFlag.AlignTop)
        area.setWidget(body)
        layout.addWidget(area)
        self.rows = []
        self.empty = QLabel("No connections")
        self.lines.addWidget(self.empty)
        add = QPushButton("+ Add connection")
        add.setAutoDefault(False)
        add.clicked.connect(lambda: self.add())
        layout.addWidget(add, alignment=Qt.AlignmentFlag.AlignLeft)
        for code in codes:
            self.add(code)

    def add(self, code="::"):
        name, pitch, gender = (Connection(code) if code != "::" else code).split(":")
        line = QWidget()
        layout = QHBoxLayout(line)
        layout.setContentsMargins(0, 0, 0, 0)
        label = QComboBox()
        label.setEditable(True)
        label.setAccessibleName("Interface")
        label.addItems(self.labels)
        label.setCurrentText(name)
        label.lineEdit().setPlaceholderText("Interface")
        label.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        label.setMinimumContentsLength(8)
        field = QLineEdit(pitch)
        field.setAccessibleName("Thread pitch")
        field.setMaximumWidth(85)
        field.setToolTip("Pitch in mm, or threads per inch for SCT and CS. Blank uses the default.")
        sex = QComboBox()
        sex.setAccessibleName("Gender")
        for value in ("", "male", "female"):
            sex.addItem(value.title() or "Unknown", value)
        sex.setCurrentIndex(sex.findData(gender))
        remove = QPushButton("−")
        remove.setFixedWidth(30)
        remove.setAutoDefault(False)
        remove.setToolTip("Remove this connection")
        layout.addWidget(label, 1)
        for widget in (field, sex, remove):
            layout.addWidget(widget)
        self.lines.addWidget(line)
        row = (label, field, sex)
        self.rows.append(row)
        self.empty.hide()

        def update_hint(text):
            default = self.defaults.get(text, {"SCT": 24, "CS": 32}.get(text))
            field.setPlaceholderText(f"{default:g}*" if default else "Pitch")

        def discard():
            self.rows.remove(row)
            line.hide()
            line.deleteLater()
            self.empty.setVisible(not self.rows)

        # A pitch belongs to one interface. Do not carry SCT TPI into a metric thread.
        label.currentTextChanged.connect(lambda: field.clear())
        label.currentTextChanged.connect(update_hint)
        update_hint(name)
        remove.clicked.connect(discard)
        if not name:
            label.setFocus()

    def codes(self):
        result = []
        for label, pitch, gender in self.rows:
            try:
                code = Connection(f"{label.currentText()}:{pitch.text()}:{gender.currentData()}")
            except ValueError as exc:
                raise ValueError(f"{self.title()} — enter an interface and a positive pitch or leave pitch blank.") from exc
            if code.pitch and code.label not in ("CS", "SCT") and code.label in self.labels and not (code.label.startswith("M") and code.label[1:2].isdigit()):
                raise ValueError(f"{code.label} does not use a thread pitch.")
            if code in result:
                raise ValueError(f"{self.title()} — duplicate connection {code}")
            result.append(code)
        return json.dumps(result)


def measurement(field, title):
    text = field.text().strip()
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        value = float("nan")
    if not isfinite(value) or value < 0:
        raise ValueError(f"{title} must be a nonnegative number or blank.")
    return value


class ComponentEditor(QDialog):
    def __init__(self, path, objectid=None, parent=None, *, mode="edit"):
        super().__init__(parent)
        self.path = path
        self.mode = mode
        self.saved_id = None
        self.original, kinds, labels, defaults = edit_data(path, objectid, reference=mode == "copy")
        part = self.original
        self.setWindowTitle({"edit": "Edit component", "new": "New component",
                             "duplicate": "Duplicate component", "copy": "Copy to My Catalog"}[mode])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        form = QGridLayout()
        self.brand = QLineEdit(part["brand"])
        self.name = QLineEdit(part["name"] + (" copy" if mode == "duplicate" else ""))
        self.kind = QComboBox()
        for kind in kinds:
            text = kind.removeprefix("type_").replace("_", " ")
            self.kind.addItem(text.upper() if text in ("oag", "dslr") else text.title(), kind)
        self.kind.setCurrentIndex(self.kind.findData(part["type"]))
        self.qty = QSpinBox()
        self.qty.setRange(0, 2147483647)
        self.qty.setValue(part["qty"] if mode == "edit" else 0)
        self.length = QLineEdit()
        self.mass = QLineEdit()
        for field, key in ((self.length, "optical_length"), (self.mass, "mass")):
            field.setPlaceholderText("Unknown")
            if part[key] is not None:
                field.setText(str(part[key]))
        self.backfocus = QLineEdit()
        self.backfocus.setPlaceholderText("No requirement")
        self.backfocus.setToolTip("Distance from this part’s camera-side plane to the sensor. A value sets the Start role.")
        if part["backfocus"] is not None:
            self.backfocus.setText(str(part["backfocus"]))
        self.role = QComboBox()
        self.role.addItem("None", None)
        self.role.addItem("Start", "start")
        self.role.addItem("End", "end")
        self.role.setCurrentIndex(self.role.findData(part["bf_role"]) if part["bf_role"] else 0)
        self.backfocus.textEdited.connect(self.suggest_start)
        self.reversible = QCheckBox("Reversible")
        self.reversible.setChecked(bool(part["reversible"]))
        for i, (title, widget) in enumerate((
            ("Brand", self.brand), ("Component", self.name), ("Type", self.kind), ("Owned", self.qty),
            ("Optical length (mm)", self.length), ("Mass (g)", self.mass), ("Backfocus role", self.role),
            ("Backfocus (mm)", self.backfocus),
        )):
            label = QLabel(title)
            label.setBuddy(widget)
            form.addWidget(label, i // 2, i % 2 * 2)
            form.addWidget(widget, i // 2, i % 2 * 2 + 1)
        form.addWidget(self.reversible, 4, 1)
        form.setColumnStretch(1, 2)
        form.setColumnStretch(3, 3)
        layout.addLayout(form)
        ends = QHBoxLayout()
        self.tel = EndEditor("Telescope end", json.loads(part["tel"]), labels, defaults)
        self.cam = EndEditor("Camera end", json.loads(part["cam"]), labels, defaults)
        ends.addWidget(self.tel)
        ends.addWidget(self.cam)
        layout.addLayout(ends, 1)
        layout.addWidget(QLabel("Pitch in mm or TPI for SCT and CS. Blank uses the default (*) where available."))
        layout.addWidget(QLabel("Notes"))
        self.notes = QPlainTextEdit(part["notes"] or "")
        self.notes.setTabChangesFocus(True)
        self.notes.setFixedHeight(80)
        layout.addWidget(self.notes)
        bottom = QHBoxLayout()
        bottom.addWidget(QLabel("Changes apply to all stacks using this component." if mode == "edit"
                                else "Set Owned to 0 for a part you’re considering."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        bottom.addWidget(buttons)
        layout.addLayout(bottom)
        self.name.setFocus()

    def suggest_start(self, text):
        if text.strip() and self.role.currentData() is None:
            self.role.setCurrentIndex(self.role.findData("start"))

    def accept(self):
        try:
            if not self.name.text().strip():
                raise ValueError("A component name is required.")
            requirement = measurement(self.backfocus, "Backfocus")
            role = self.role.currentData()
            if requirement is not None:
                if role == "end":
                    raise ValueError("Set the role to Start or clear the backfocus requirement for a sensor.")
                role = "start"
            changes = dict(
                brand=self.brand.text(), name=self.name.text(), type=self.kind.currentData(),
                qty=self.qty.value(), reversible=self.reversible.isChecked(),
                optical_length=measurement(self.length, "Optical length"),
                mass=measurement(self.mass, "Mass"), bf_role=role, backfocus=requirement,
                notes=self.notes.toPlainText(), tel=self.tel.codes(), cam=self.cam.codes(),
            )
            if self.mode == "edit":
                save_component(self.path, self.original, changes)
                self.saved_id = self.original["objectid"]
            else:
                source = self.original["objectid"] if self.mode == "copy" else self.original.get("source_id")
                self.saved_id = insert_component(self.path, changes, source)
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.warning(self, "Cannot save component", str(error))
            return
        super().accept()
