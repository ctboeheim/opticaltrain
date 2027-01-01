import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QSettings

from lib.catalog import read_catalog
from lib.catalog_view import CatalogView
from lib.backfocus import ImportResult
from lib.component import Component
from lib.database import write_snapshot


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_filters_sort_and_settings(self):
        with TemporaryDirectory() as temp:
            db = Path(temp) / "test.sqlite"
            settings = QSettings(str(Path(temp) / "catalog.ini"), QSettings.Format.IniFormat)
            parts = [
                Component("Extension", brand="ZWO", type="type_adapter", optical_length=21,
                          tel=["M42::female", "M48:0.75:male"]),
                Component("Spacer", brand="ZWO", type="type_spacer", optical_length=3, qty=0),
                Component("Ring", brand="Other", type="type_adapter", optical_length=10),
            ]
            write_snapshot(ImportResult(components=parts), db)
            before = db.read_bytes()
            rows = read_catalog(db)
            v = CatalogView(rows, settings)
            v.table.sortByColumn(6, Qt.SortOrder.AscendingOrder)
            self.assertEqual([v.proxy.index(i, 6).data() for i in range(3)], ["3", "10", "21"])
            v.owned.setChecked(True)
            self.assertEqual(v.proxy.rowCount(), 2)
            v.brand.setCurrentText("ZWO")
            v.search.setText("M48 → 21 zwo")
            v.refresh()
            self.assertEqual(v.proxy.rowCount(), 1)
            self.assertIn("M42×0.75* F", v.proxy.index(0, 4).data())
            self.assertIn("M48:0.75:male", v.detail.text())
            v.kind.setCurrentText("Spacer")
            self.assertEqual(v.proxy.rowCount(), 0)
            v.reset()
            self.assertEqual(v.proxy.rowCount(), 3)
            v.zoom(1)
            v.close()
            reopened = CatalogView(rows, settings)
            self.assertEqual(reopened.text_size, v.text_size)
            reopened.close()
            self.assertEqual(db.read_bytes(), before)

    def test_sorted_double_click_save_and_cancel(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest
        from lib.component_editor import ComponentEditor
        with TemporaryDirectory() as temp:
            db = Path(temp) / "test.sqlite"
            first = Component("First", brand="Alpha", mass=2, type="type_camera")
            second = Component("Second", brand="Bravo", mass=10, type="type_adapter",
                               tel=["M42::female"])
            write_snapshot(ImportResult(components=[first, second]), db)
            view = CatalogView(read_catalog(db), database=db)
            view.show()
            view.table.sortByColumn(7, Qt.SortOrder.DescendingOrder)
            self.app.processEvents()
            index = view.proxy.index(0, 2)
            self.assertEqual(index.data(), "Second")
            seen = []

            def save():
                dialog = self.app.activeModalWidget()
                seen.append(dialog.original["objectid"])
                dialog.name.setText("Modified")
                dialog.brand.setText("New brand")
                dialog.qty.setValue(0)
                dialog.mass.setText("1.5")
                dialog.tel.add("M48:0.75:male")
                dialog.accept()

            pos = view.table.visualRect(index).center()
            target = view.table.viewport()
            QTest.mouseClick(target, Qt.MouseButton.LeftButton, pos=pos)
            QTimer.singleShot(0, save)
            QTest.mouseDClick(target, Qt.MouseButton.LeftButton, pos=pos)
            self.assertEqual(seen, [second.objectid])
            self.assertEqual(view.table.currentIndex().siblingAtColumn(2).data(), "Modified")
            self.assertEqual(view.owned_count, 1)
            self.assertGreater(view.brand.findText("New brand"), 0)
            rows = read_catalog(db)
            self.assertEqual(rows[0].values[2], "First")
            self.assertEqual(rows[1].values[7], 1.5)
            self.assertIn("M48:0.75:male", rows[1].details)
            before = db.read_bytes()
            dialog = ComponentEditor(db, first.objectid)
            dialog.name.setText("Cancelled")
            dialog.reject()
            self.assertEqual(db.read_bytes(), before)
            view.owned.setChecked(True)
            QTimer.singleShot(0, lambda: self.clear_quantity())
            view.edit_component(view.proxy.index(0, 2))
            self.assertEqual(view.proxy.rowCount(), 0)
            self.assertIn("Saved", view.detail.text())
            view.close()

    def clear_quantity(self):
        dialog = self.app.activeModalWidget()
        dialog.qty.setValue(0)
        dialog.accept()

    def test_new_duplicate_delete(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QMessageBox
        from unittest.mock import patch
        with TemporaryDirectory() as temp:
            path = Path(temp) / "test.sqlite"
            write_snapshot(ImportResult(), path)
            view = CatalogView([], database=path)

            def add():
                dialog = self.app.activeModalWidget()
                dialog.name.setText("Spacer")
                dialog.qty.setValue(2)
                dialog.tel.add("M42::female")
                dialog.accept()

            QTimer.singleShot(0, add)
            self.assertTrue(view.new_component.isEnabled())
            self.assertFalse(view.duplicate.isEnabled())
            view.new_component.click()
            self.assertTrue(view.duplicate.isEnabled())
            QTimer.singleShot(0, lambda: self.app.activeModalWidget().accept())
            view.duplicate.click()
            first, second = read_catalog(path)
            self.assertNotEqual(first.objectid, second.objectid)
            self.assertEqual(first.part.qty, 2)
            self.assertEqual(second.part.qty, 0)
            self.assertEqual(second.part.name, "Spacer copy")
            self.assertEqual(first.part.tel, second.part.tel)
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
                view.delete.click()
            self.assertEqual([r.objectid for r in read_catalog(path)], [first.objectid])
            view.close()
