"""Reusable catalog widget."""
import sqlite3

from PySide6.QtCore import Qt, QTimer, QSignalBlocker, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QPushButton, QTableView, QVBoxLayout, QWidget,
)

from .catalog import read_catalog
from .component_editor import ComponentEditor
from .catalog_model import CatalogFilter, CatalogModel


class CatalogView(QWidget):
    componentChanged = Signal(object)

    def __init__(self, rows, settings=None, parent=None, *, database=None):
        super().__init__(parent)
        self.settings = settings
        self.database = database
        self.model = CatalogModel(rows, self)
        self.proxy = CatalogFilter(self.model, self)
        self.setWindowTitle("Optical Train — Component Catalog")
        self.resize(1220, 720)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(12)
        title = QLabel("Component catalog")
        font = title.font()
        font.setPointSize(19)
        font.setBold(True)
        title.setFont(font)
        self.heading = heading = QHBoxLayout()
        heading.addWidget(title)
        heading.addStretch()
        self.count = QLabel()
        heading.addWidget(self.count)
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
        if database is not None:
            self.table.doubleClicked.connect(self.edit_component)
            edit = QPushButton("Edit…")
            edit.clicked.connect(lambda: self.edit_component(self.table.currentIndex()))
            footer.addWidget(edit)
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

    def edit_component(self, index):
        if not index.isValid():
            return
        source = self.proxy.mapToSource(index)
        self.edit_source(source)

    def edit_source(self, source):
        old = self.model.rows[source.row()]
        try:
            dialog = ComponentEditor(self.database, old.objectid, self)
            try:
                if not dialog.exec():
                    return
            finally:
                dialog.deleteLater()
            updated, = read_catalog(self.database, old.objectid)
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, "Catalog error", str(error))
            return
        self.model.rows[source.row()] = updated
        self.model.dataChanged.emit(self.model.index(source.row(), 0),
                                    self.model.index(source.row(), self.model.columnCount() - 1))
        self.owned_count += (updated.values[0] > 0) - (old.values[0] > 0)
        for box, col in ((self.brand, 1), (self.kind, 3)):
            if old.values[col] != updated.values[col]:
                selected = box.currentData()
                choices = {r.values[col] for r in self.model.rows if r.values[col]}
                with QSignalBlocker(box):
                    while box.count() > 1:
                        box.removeItem(1)
                    for value in sorted(choices, key=str.casefold):
                        box.addItem(value, value)
                    box.setCurrentIndex(max(0, box.findData(selected)))
        self.refresh()
        visible = self.proxy.mapFromSource(source)
        if visible.isValid():
            self.table.selectRow(visible.row())
            self.table.scrollTo(visible)
        else:
            self.detail.setText("Saved. The edited component no longer matches the filters.")

        self.componentChanged.emit(updated)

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
        self.count.setText(f"{count:,} of {self.total:,} shown    ·    {self.owned_count:,} owned in catalog")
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
            self.settings.setValue("columns", self.table.horizontalHeader().saveState())
            self.settings.setValue("size", self.text_size)
        super().closeEvent(event)
