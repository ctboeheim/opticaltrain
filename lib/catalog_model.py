"""Table projection and combined search filters."""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt

from .catalog import tokens

HEADINGS = ("Qty", "Brand", "Component", "Type", "Telescope end", "Camera end", "Length (mm)", "Mass (g)")
SORT = Qt.ItemDataRole.UserRole
DISPLAY = Qt.ItemDataRole.DisplayRole


class CatalogModel(QAbstractTableModel):
    def __init__(self, rows, parent=None):
        super().__init__(parent)
        self.rows = rows

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(HEADINGS)

    def headerData(self, section, orientation, role=DISPLAY):
        if role == DISPLAY and orientation == Qt.Orientation.Horizontal:
            return HEADINGS[section]

    def data(self, index, role=DISPLAY):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        column = index.column()
        value = row.values[column]
        if role == SORT:
            return value if value is not None else -1
        if role == DISPLAY:
            if value is None or value == "":
                return "—"
            return f"{value:g}" if isinstance(value, float) else str(value)
        if role == Qt.ItemDataRole.TextAlignmentRole and column in (0, 6, 7):
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.ToolTipRole:
            return f"{row.values[1]}  {row.values[2]}\n{row.details}"


class CatalogFilter(QSortFilterProxyModel):
    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.rows = model.rows
        self.allowed = None
        self.criteria = ([], "", "", False)
        self.setSourceModel(model)
        self.setSortRole(SORT)
        self.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

    def apply(self, query, brand, kind, owned):
        self.beginFilterChange()
        self.criteria = (tokens(query), brand, kind, owned)
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(self, row, parent):
        words, brand, kind, owned = self.criteria
        item = self.rows[row]
        qty, maker, _, category = item.values[:4]
        return ((self.allowed is None or item.objectid in self.allowed)
                and (not owned or qty > 0) and (not brand or brand == maker)
                and (not kind or kind == category)
                and all(word in item.search for word in words))
