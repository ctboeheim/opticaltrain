"""Optical train builder with a shared, searchable catalog."""
from copy import deepcopy
import sqlite3

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHeaderView,
    QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton, QSplitter,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .catalog import read_catalog
from .catalog_view import CatalogView
from .connection import Status
from .path_diagram import PathScroll
from .stack_plan import Plan, compatible_insertions, load_plans, write_plan


def button(layout, label, action):
    control = QPushButton(label)
    control.clicked.connect(action)
    layout.addWidget(control)
    return control


def number(value):
    return "—" if value is None else f"{value:g}"


class StackBuilder(QWidget):
    def __init__(self, database, settings=None):
        super().__init__()
        self.database = database
        self.settings = settings
        self.plans = load_plans(database)
        rows = read_catalog(database)
        self.parts = {r.objectid: r.part for r in rows}
        self.rows_by_id = {r.objectid: r for r in rows}
        self.catalog = CatalogView(rows, database=database)
        self.setWindowTitle("Optical Train — Stack Builder")
        screen = self.screen().availableGeometry()
        self.resize(min(1240, screen.width()-24), min(900, screen.height()-60))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.split = QSplitter(Qt.Orientation.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(7)
        layout.addWidget(self.split)
        pane = QWidget()
        top = QVBoxLayout(pane)
        top.setContentsMargins(18, 16, 18, 4)
        self.split.addWidget(pane)
        self.split.addWidget(self.catalog)
        # Keep the full handle draggable around the one-pixel divider.
        handle_layout = QVBoxLayout(self.split.handle(1))
        handle_layout.setContentsMargins(18, 0, 18, 0)
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: white;")
        divider.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        handle_layout.addWidget(divider)
        header = QHBoxLayout()
        top.addLayout(header)
        title = QLabel("Optical train")
        font = title.font()
        font.setBold(True)
        font.setPointSize(19)
        title.setFont(font)
        header.addWidget(title)
        header.addSpacing(12)
        self.picker = QComboBox()
        self.picker.setAccessibleName("Stack")
        header.addWidget(self.picker, 1)
        self.state = QLabel()
        header.addWidget(self.state)
        self.diagram_button = QPushButton("Diagram")
        self.diagram_button.setToolTip("Show the optical path in a separate window")
        header.addWidget(self.diagram_button)
        button(header, "New", lambda: self.create(False))
        button(header, "Duplicate", lambda: self.create(True))
        button(header, "Rename", self.rename)
        self.save_button = button(header, "Save", self.save)
        self.save_button.setDefault(True)
        button(header, "Delete…", self.delete)
        QShortcut(QKeySequence.StandardKey.Save, self, activated=self.save)
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(["Joint", "Component", "Telescope end", "Camera end",
                                             "Length (mm)", "Mass (g)", "Backfocus", "Stock", "Flipped"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        for i, width in enumerate((98, 290, 150, 150, 110, 86, 98, 78, 75)):
            self.table.setColumnWidth(i, width)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        top.addWidget(self.table, 1)
        self.diagram = PathScroll(self)
        self.diagram_button.clicked.connect(lambda: self.show_diagram(True))
        self.diagram.canvas.selected.connect(lambda row: self.table.setCurrentCell(row, 1))
        self.diagram.canvas.edit.connect(lambda row: self.edit_part(row, 1))
        tools = QHBoxLayout()
        top.addLayout(tools)
        self.up = button(tools, "↑ Up", lambda: self.move_entry(-1))
        self.down = button(tools, "↓ Down", lambda: self.move_entry(1))
        self.flip = button(tools, "Flip", self.reverse)
        self.remove = button(tools, "Remove", self.drop)
        tools.addStretch()
        self.totals = QLabel()
        tools.addWidget(self.totals)
        focus = QHBoxLayout()
        top.addLayout(focus)
        focus.addWidget(QLabel("<b>Backfocus</b>"))
        self.auto_planes = QCheckBox("Auto planes")
        self.auto_planes.setToolTip("Choose the last sensor and nearest preceding Start component")
        self.auto_planes.toggled.connect(self.planes_changed)
        focus.addWidget(self.auto_planes)
        self.start = QComboBox()
        self.end = QComboBox()
        for role, box in (("Start", self.start), ("End", self.end)):
            focus.addWidget(QLabel(role))
            box.setAccessibleName("Backfocus " + role)
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(10)
            focus.addWidget(box, 1)
            box.activated.connect(self.focus_changed)
        self.auto_target = QCheckBox("Auto target")
        self.auto_target.setToolTip("Use the selected Start component’s backfocus. Type a value to override.")
        self.auto_target.toggled.connect(self.target_mode_changed)
        focus.addWidget(self.auto_target)
        self.target = QDoubleSpinBox()
        self.target.setRange(-0.001, 100000)
        self.target.setDecimals(3)
        self.target.setSuffix(" mm")
        self.target.setSpecialValueText("Unset")
        self.target.setToolTip("Type a target to override it for this stack. Check Auto target to reset.")
        self.target.setKeyboardTracking(False)
        self.target.valueChanged.connect(self.target_changed)
        focus.addWidget(self.target)
        self.distance = QLabel()
        self.distance.setMinimumWidth(235)
        focus.addWidget(self.distance)
        self.side = QComboBox()
        self.side.addItems(["After selection", "Before selection"])
        self.compatible = QCheckBox("Compatible only")
        self.compatible.setToolTip("Check both neighboring joints. Flip a reversible part if required.")
        self.catalog.heading.addWidget(self.compatible)
        self.catalog.heading.addWidget(self.side)
        self.insert_button = button(self.catalog.heading, "Insert", self.insert)
        self.side.currentIndexChanged.connect(self.update_selection)
        self.compatible.toggled.connect(self.update_selection)
        self.catalog.in_use = lambda oid: any(e.part_id == oid for e in self.plan.entries)
        self.catalog.catalogChanged.connect(self.update_selection)
        self.catalog.componentRemoved.connect(self.component_removed)
        self.catalog.componentChanged.connect(self.component_changed)
        self.catalog.table.selectionModel().currentRowChanged.connect(self.update_insert)
        self.table.currentCellChanged.connect(self.update_selection)
        self.table.cellDoubleClicked.connect(self.edit_part)
        self.picker.activated.connect(self.switch)
        self.split.setSizes([450, 410])
        if settings and settings.contains("geometry"):
            self.restoreGeometry(settings.value("geometry"))
            self.split.restoreState(settings.value("split"))
        self.open_plan(self.plans[0] if self.plans else Plan("Untitled"))

        self.diagram_placed = False
        self.restore_diagram = bool(settings and settings.value("diagram", False, type=bool))

    def showEvent(self, event):
        super().showEvent(event)
        if self.restore_diagram:
            self.restore_diagram = False
            self.show_diagram(True)

    def show_diagram(self, visible=True):
        if not visible:
            self.diagram.hide()
            return
        if not self.diagram_placed:
            self.diagram_placed = True
            if not (self.settings and self.settings.contains("diagramGeometry")
                    and self.diagram.restoreGeometry(self.settings.value("diagramGeometry"))):
                screen = self.screen().availableGeometry()
                self.diagram.resize(min(self.width(), screen.width() - 24), 340)
                # Prefer space outside the builder. On a laptop start over the catalog.
                frame = self.frameGeometry()
                x = max(screen.left(), min(frame.left(), screen.right() - self.diagram.width()))
                y = frame.bottom() + 8
                if y + self.diagram.height() + 36 > screen.bottom():
                    y = frame.top() - self.diagram.height() - 40
                    if y < screen.top():
                        y = screen.bottom() - self.diagram.height() - 36
                self.diagram.move(x, y)
        self.diagram.showNormal()
        self.diagram.raise_()
        self.diagram.activateWindow()
        self.diagram.select(self.table.currentRow())
        self.diagram.canvas.setFocus()

    def open_plan(self, plan, dirty=False):
        self.plan = deepcopy(plan)
        # A definition may have changed since a stack was saved.
        for entry in self.plan.entries:
            if entry.flipped and not self.parts[entry.part_id].reversible:
                entry.flipped = False
                dirty = True
        self.sync_picker()
        self.mark(dirty)
        self.draw(len(plan.entries) - 1)

    def sync_picker(self):
        self.picker.clear()
        for p in self.plans:
            self.picker.addItem(p.name, p.id)
        i = self.picker.findData(self.plan.id)
        if i < 0:
            self.picker.addItem(self.plan.name, self.plan.id)
            i = self.picker.count() - 1
        self.picker.setItemText(i, self.plan.name)
        self.picker.setCurrentIndex(i)

    def mark(self, dirty=True):
        self.diagram.setWindowTitle(f"Optical path — {self.plan.name}")
        self.dirty = dirty
        self.state.setText("Unsaved" if dirty else "")
        self.save_button.setEnabled(dirty or self.plan.original is None)

    def proceed(self):
        if not self.dirty:
            return True
        b = QMessageBox.StandardButton
        choice = QMessageBox.question(self, "Unsaved stack", f"Save changes to {self.plan.name}?",
                                      b.Save | b.Discard | b.Cancel, b.Save)
        return choice == b.Discard or (choice == b.Save and self.save())

    def switch(self, index):
        oid = self.picker.itemData(index)
        if oid != self.plan.id and self.proceed():
            self.open_plan(next(p for p in self.plans if p.id == oid))
        else:
            self.sync_picker()

    def ask_name(self, text):
        name, ok = QInputDialog.getText(self, "Stack name", "Name", text=text)
        return name.strip() if ok else ""

    def rename(self):
        name = self.ask_name(self.plan.name)
        if name and name != self.plan.name:
            self.plan.name = name
            self.sync_picker()
            self.mark()

    def create(self, duplicate):
        name = self.ask_name(self.plan.name + " copy" if duplicate else "")
        if not name:
            return
        if duplicate:
            # Copy the current draft, including any edits, without updating its source.
            self.open_plan(self.plan.duplicate(name), True)
        elif self.proceed():
            self.open_plan(Plan(name), True)

    def save(self):
        if not self.dirty and self.plan.original is not None:
            return True
        try:
            write_plan(self.database, self.plan)
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Cannot save stack", str(exc))
            return False
        self.plans = load_plans(self.database)
        self.sync_picker()
        self.mark(False)
        return True

    def delete(self):
        b = QMessageBox.StandardButton
        if QMessageBox.question(self, "Delete stack", f"Delete “{self.plan.name}” and its placements? "
                                "Catalog components will be kept.", b.Yes | b.No, b.No) != b.Yes:
            return
        if self.plan.original is not None:
            try:
                write_plan(self.database, self.plan, delete=True)
            except (ValueError, sqlite3.Error) as exc:
                QMessageBox.warning(self, "Cannot delete stack", str(exc))
                return
        self.plans = load_plans(self.database)
        self.open_plan(self.plans[0] if self.plans else Plan("Untitled"))

    def closeEvent(self, event):
        if not self.proceed():
            event.ignore()
            return
        if self.settings:
            self.settings.setValue("diagram", self.diagram.isVisible())
            if self.diagram_placed:
                self.settings.setValue("diagramGeometry", self.diagram.saveGeometry())
            self.settings.setValue("geometry", self.saveGeometry())
            self.settings.setValue("split", self.split.saveState())
        self.diagram.close()
        super().closeEvent(event)

    def draw(self, selected):
        plan = self.plan
        plan.resolve_planes(self.parts)
        self.stack = plan.stack(self.parts)
        shortages = self.stack.shortages()
        self.totals.setText(f"{len(plan.entries)} parts     ·     {number(self.stack.length())} mm"
                            f"     ·     {number(self.stack.mass())} g     ·     {sum(shortages.values())} short")
        joints = self.stack.joints()
        styles = {Status.COMPATIBLE: ("✓ Fits", "#198754"),
                  Status.UNKNOWN: ("? Unknown", "#bb7900"),
                  Status.INCOMPATIBLE: ("× Mismatch", "#d04848")}
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(plan.entries))
            for box in (self.start, self.end):
                box.clear()
                box.addItem("Unset")
            for i, entry in enumerate(plan.entries):
                part = self.parts[entry.part_id]
                row = self.rows_by_id[entry.part_id]
                tel, cam = row.values[4:6]
                if entry.flipped:
                    tel, cam = cam, tel
                for box in (self.start, self.end):
                    box.addItem(f"{i + 1}. {part.name}")
                match = joints[i-1].match if i else None
                joint, color = styles[match.status] if match else ("—", None)
                stock = f"−{shortages[part]}" if part in shortages else ""
                values = (joint, f"{part.brand} {part.name}".strip(), tel or "—", cam or "—",
                          number(part.length()), number(part.mass()), "", stock, "Yes" if entry.flipped else "")
                for column, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    item.setToolTip(value)
                    if column == 0 and match:
                        item.setForeground(QColor(color))
                        item.setToolTip(match.reason + "".join(f"\n{a} ↔ {b}" for a, b in match.pairs))
                    if column == 7 and stock:
                        item.setForeground(QColor("#d04848"))
                        item.setToolTip(f"Short by {shortages[part]} across this stack")
                    if column in (4, 5):
                        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    self.table.setItem(i, column, item)
            self.start.setCurrentIndex(plan.index(plan.start) + 1)
            self.end.setCurrentIndex(plan.index(plan.end) + 1)
            if plan.entries:
                self.table.setCurrentCell(max(0, min(selected, len(plan.entries)-1)), 1)
        self.show_focus()
        self.update_selection()

    def show_focus(self):
        for i, entry in enumerate(self.plan.entries):
            roles = [role for role in ("start", "end") if getattr(self.plan, role) is entry]
            self.table.item(i, 6).setText("/".join(roles).title())
        actual = self.plan.backfocus(self.parts)
        self.diagram.canvas.set_path(self.stack, self.plan.index(self.plan.start),
                                     self.plan.index(self.plan.end), actual)
        target = self.plan.effective_target(self.parts)
        with QSignalBlocker(self.auto_planes), QSignalBlocker(self.auto_target), QSignalBlocker(self.target):
            self.auto_planes.setChecked(self.plan.auto_planes)
            self.auto_target.setChecked(self.plan.target is None)
            self.target.setValue(self.target.minimum() if target is None else target)
        delta = "—" if actual is None or target is None else f"{round(actual-target, 6):+g}"
        if self.plan.start and self.plan.end and self.start.currentIndex() >= self.end.currentIndex():
            self.distance.setText("Start must precede end")
        else:
            self.distance.setText(f"Actual {number(actual)} mm     Δ {delta} mm")

    def planes_changed(self, enabled):
        self.plan.auto_planes = enabled
        self.draw(self.table.currentRow())
        self.mark()

    def target_mode_changed(self, automatic):
        if automatic:
            self.plan.target = None
        else:
            self.plan.target = max(0, self.target.value())
        self.show_focus()
        self.mark()
        if not automatic:
            self.target.setFocus()
            self.target.selectAll()

    def target_changed(self, value):
        self.plan.target = value if value >= 0 else None
        self.show_focus()
        self.mark()

    def focus_changed(self):
        self.plan.auto_planes = False
        for key, box in (("start", self.start), ("end", self.end)):
            n = box.currentIndex()
            setattr(self.plan, key, self.plan.entries[n-1] if n > 0 else None)
        self.show_focus()
        self.mark()

    def position(self):
        n = self.table.currentRow()
        return len(self.plan.entries) if n < 0 else n + (self.side.currentIndex() == 0)

    def update_selection(self):
        i = self.table.currentRow()
        self.diagram.select(i)
        self.up.setEnabled(i > 0)
        self.down.setEnabled(0 <= i < len(self.plan.entries) - 1)
        self.remove.setEnabled(i >= 0)
        self.flip.setEnabled(i >= 0 and self.parts[self.plan.entries[i].part_id].reversible)
        self.compatible.setEnabled(not self.catalog.reference)
        self.side.setEnabled(not self.catalog.reference)
        if self.catalog.reference:
            self.update_insert()
            return
        proxy = self.catalog.proxy
        if self.compatible.isChecked() or proxy.allowed is not None:
            proxy.allowed = (compatible_insertions(self.stack, self.position(), self.parts.values())
                             if self.compatible.isChecked() else None)
            self.catalog.refresh()
        if self.compatible.isChecked() and not proxy.allowed:
            self.catalog.detail.setText("No verified fit here. Select a different insertion point or turn off Compatible only.")
        self.update_insert()

    def chosen(self):
        if self.catalog.reference:
            return None
        index = self.catalog.proxy.mapToSource(self.catalog.table.currentIndex())
        return self.catalog.model.rows[index.row()].objectid if index.isValid() else None

    def update_insert(self):
        oid = self.chosen()
        self.insert_button.setEnabled(oid is not None)
        self.insert_button.setText("Insert flipped" if (self.catalog.proxy.allowed or {}).get(oid) else "Insert")

    def insert(self):
        oid = self.chosen()
        if oid is None:
            return
        n = self.position()
        self.plan.insert(n, self.parts[oid], (self.catalog.proxy.allowed or {}).get(oid, False))
        self.mark()
        self.draw(n)

    def move_entry(self, delta):
        i = self.table.currentRow()
        entries = self.plan.entries
        entries.insert(i + delta, entries.pop(i))
        self.mark()
        self.draw(i + delta)

    def reverse(self):
        i = self.table.currentRow()
        entry = self.plan.entries[i]
        entry.flipped = not entry.flipped
        self.mark()
        self.draw(i)

    def drop(self):
        i = self.table.currentRow()
        self.plan.remove(i)
        self.mark()
        self.draw(i)

    def edit_part(self, row, column):
        self.catalog.open_editor("edit", self.plan.entries[row].part_id)

    def component_removed(self, oid):
        del self.parts[oid]
        del self.rows_by_id[oid]
        self.update_selection()

    def component_changed(self, row):
        self.rows_by_id[row.objectid] = row
        self.parts[row.objectid] = row.part
        if not row.part.reversible:
            for entry in self.plan.entries:
                if entry.part_id == row.objectid and entry.flipped:
                    entry.flipped = False
                    self.mark()
        self.draw(self.table.currentRow())
