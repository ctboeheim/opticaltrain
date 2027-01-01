"""Reusable catalog widget."""
import sqlite3

from PySide6.QtCore import Qt, QTimer, QSignalBlocker, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QPushButton, QTableView, QVBoxLayout, QWidget,
)

from .catalog import delete_component, read_catalog
from .component_editor import ComponentEditor
from .catalog_model import CatalogFilter, CatalogModel


class CatalogView(QWidget):
    componentChanged = Signal(object)
    componentRemoved = Signal(str)
    catalogChanged = Signal()


    def __init__(self, rows, settings=None, parent=None, *, database=None):
        super().__init__(parent)
        self.settings = settings
        self.database = database
        self.local_rows = rows
        self.reference = False
        self.in_use = lambda oid: False
        self.model = CatalogModel(rows, self)
        self.proxy = CatalogFilter(self.model, self)
        self.setWindowTitle("Optical Train — Component Catalog")
        self.resize(1220, 720)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(12)
        self.heading = heading = QHBoxLayout()
        self.selector = QComboBox()
        self.selector.setAccessibleName("Catalog")
        self.selector.addItem("My Catalog")
        if database is not None:
            self.selector.addItem("Backfocus · Read only")
            self.selector.currentIndexChanged.connect(self.switch)
        heading.addWidget(self.selector)
        if database is not None:
            self.new_component = QPushButton("New…")
            self.duplicate = QPushButton("Duplicate…")
            self.edit = QPushButton("Edit…")
            self.delete = QPushButton("Delete…")
            self.new_component.clicked.connect(lambda: self.open_editor("new"))
            self.duplicate.clicked.connect(lambda: self.edit_component(self.table.currentIndex(), duplicate=True))
            self.edit.clicked.connect(lambda: self.edit_component(self.table.currentIndex()))
            self.delete.clicked.connect(self.delete_selected)
            self.new_component.setToolTip("Create a blank component in My Catalog")
            self.duplicate.setToolTip("Create an independent copy of the selected component")
            for action in (self.new_component, self.duplicate, self.edit, self.delete):
                heading.addWidget(action)
        heading.addStretch()
        layout.addLayout(heading)

        controls = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search parts, brands, connections or dimensions")
        self.search.setAccessibleName("Search components")
        self.search.setClearButtonEnabled(True)
        controls.addWidget(self.search, 1)
        self.brand = QComboBox()
        self.kind = QComboBox()
        for box, column, label in ((self.brand, 1, "brands"), (self.kind, 3, "types")):
            box.setAccessibleName(label)
            box.addItem("All " + label, "")
            for value in sorted({r.values[column] for r in rows if r.values[column]}, key=str.casefold):
                box.addItem(value, value)
            controls.addWidget(box)
        self.owned = QCheckBox("Owned only")
        controls.addWidget(self.owned)
        clear = QPushButton("Reset")
        clear.clicked.connect(self.reset)
        controls.addWidget(clear)
        layout.addLayout(controls)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        if database is not None:
            self.table.doubleClicked.connect(self.edit_component)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        for col, width in enumerate((54, 144, 300, 135, 155, 155, 116, 95)):
            header.resizeSection(col, width)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setMinimumSectionSize(48)
        self.table.sortByColumn(1, Qt.SortOrder.AscendingOrder)
        self.table.setSortingEnabled(True)
        layout.addWidget(self.table, 1)
        self.detail = QLabel()
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)
        footer = QHBoxLayout()
        footer.addWidget(QLabel("M = male    F = female    ? = unknown gender    * = assumed pitch"))
        footer.addStretch()
        self.count = QLabel()
        footer.addWidget(self.count)
        footer.addSpacing(12)
        self.text_size = self.table.font().pointSize()
        for label, delta in (("A−", -1), ("A+", 1)):
            button = QPushButton(label)
            button.setAccessibleName("Increase table text" if delta > 0 else "Decrease table text")
            button.clicked.connect(lambda checked=False, d=delta: self.zoom(d))
            footer.addWidget(button)
        layout.addLayout(footer)
        if settings is not None:
            if settings.contains("geometry"):
                self.restoreGeometry(settings.value("geometry"))
            if settings.contains("columns"):
                header.restoreState(settings.value("columns"))
            self.text_size = settings.value("size", self.text_size, type=int)
        self.zoom(0)
        self.timer = QTimer(self, interval=140, singleShot=True)
        self.timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.brand.currentIndexChanged.connect(self.refresh)
        self.kind.currentIndexChanged.connect(self.refresh)
        self.owned.toggled.connect(self.refresh)
        self.table.selectionModel().currentRowChanged.connect(self.show_detail)
        QShortcut(QKeySequence.StandardKey.Find, self, activated=self.focus_search)
        self.total = len(rows)
        self.owned_count = sum(row.values[0] > 0 for row in rows)
        self.refresh()
        self.search.setFocus()

    def switch(self, index):
        try:
            rows = read_catalog(self.database, reference=True) if index else self.local_rows
        except (ValueError, sqlite3.Error) as error:
            with QSignalBlocker(self.selector):
                self.selector.setCurrentIndex(int(self.reference))
            QMessageBox.warning(self, "Catalog error", str(error))
            return
        self.reference = bool(index)
        self.proxy.allowed = None
        self.table.setColumnHidden(0, self.reference)
        for widget in (self.owned, self.new_component, self.duplicate, self.delete):
            widget.setVisible(not self.reference)
        self.edit.setText("Copy to My Catalog…" if self.reference else "Edit…")
        self.search.clear()
        with QSignalBlocker(self.owned):
            self.owned.setChecked(False)
        self.display_rows(rows, reset=True)
        self.catalogChanged.emit()

    def display_rows(self, rows, reset=False):
        self.model.beginResetModel()
        self.model.rows = rows
        self.model.endResetModel()
        self.total = len(rows)
        self.owned_count = sum(row.values[0] > 0 for row in rows)
        for box, col in ((self.brand, 1), (self.kind, 3)):
            selected = "" if reset else box.currentData()
            choices = {r.values[col] for r in rows if r.values[col]}
            with QSignalBlocker(box):
                while box.count() > 1:
                    box.removeItem(1)
                for value in sorted(choices, key=str.casefold):
                    box.addItem(value, value)
                box.setCurrentIndex(max(0, box.findData(selected)))
        self.refresh()

    def delete_selected(self):
        index = self.proxy.mapToSource(self.table.currentIndex())
        if self.reference or not index.isValid():
            return
        row = self.local_rows[index.row()]
        if self.in_use(row.objectid):
            QMessageBox.warning(self, "Component in use", "Remove this part from the current stack first.")
            return
        if QMessageBox.question(self, "Delete component", f"Delete {row.values[2]} from My Catalog?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            delete_component(self.database, row.objectid)
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, "Cannot delete component", str(error))
            return
        self.local_rows = [r for r in self.local_rows if r.objectid != row.objectid]
        self.display_rows(self.local_rows)
        self.componentRemoved.emit(row.objectid)

    def edit_component(self, index, *, duplicate=False):
        if index.isValid():
            row = self.model.rows[self.proxy.mapToSource(index).row()]
            mode = "copy" if self.reference else ("duplicate" if duplicate else "edit")
            self.open_editor(mode, row.objectid)

    def open_editor(self, mode, oid=None):
        try:
            dialog = ComponentEditor(self.database, oid, self, mode=mode)
            try:
                if not dialog.exec():
                    return
                updated, = read_catalog(self.database, dialog.saved_id)
            finally:
                dialog.deleteLater()
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, "Catalog error", str(error))
            return
        if mode == "edit":
            self.local_rows = [updated if r.objectid == oid else r for r in self.local_rows]
        else:
            self.local_rows = [*self.local_rows, updated]
            self.reset()
        if self.reference:
            self.selector.setCurrentIndex(0)
        else:
            self.display_rows(self.local_rows)
        self.componentChanged.emit(updated)
        position = self.local_rows.index(updated)
        visible = self.proxy.mapFromSource(self.model.index(position, 2))
        if visible.isValid():
            self.table.selectRow(visible.row())
            self.table.scrollTo(visible)
        else:
            self.detail.setText("Saved. The component no longer matches the filters.")

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def zoom(self, delta):
        self.text_size = max(10, min(24, self.text_size + delta))
        font = self.table.font()
        font.setPointSize(self.text_size)
        self.table.setFont(font)
        self.table.verticalHeader().setDefaultSectionSize(self.table.fontMetrics().height() + 12)

    def reset(self):
        self.search.clear()
        for box in (self.brand, self.kind):
            box.setCurrentIndex(0)
        self.owned.setChecked(False)
        self.refresh()
        self.search.setFocus()

    def refresh(self):
        self.timer.stop()
        self.proxy.apply(self.search.text(), self.brand.currentData(),
                         self.kind.currentData(), self.owned.isChecked())
        count = self.proxy.rowCount()
        owned = "" if self.reference else f"    ·    {self.owned_count:,} owned"
        self.count.setText(f"{count:,} of {self.total:,} shown{owned}")
        if self.database is not None:
            for action in (self.edit, self.duplicate, self.delete):
                action.setEnabled(bool(count))
        if count:
            self.table.selectRow(0)
            self.show_detail()
        else:
            self.detail.setText("No matching components. Try fewer search terms or reset the filters.")

    def show_detail(self):
        index = self.proxy.mapToSource(self.table.currentIndex())
        if index.isValid():
            self.detail.setText(self.model.rows[index.row()].details)

    def closeEvent(self, event):
        if self.settings is not None:
            self.settings.setValue("geometry", self.saveGeometry())
            self.table.showColumn(0)
            self.settings.setValue("columns", self.table.horizontalHeader().saveState())
            self.settings.setValue("size", self.text_size)
        super().closeEvent(event)
