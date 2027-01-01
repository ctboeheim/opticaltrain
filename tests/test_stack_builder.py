import os
from contextlib import closing
from pathlib import Path
import sqlite3
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QMessageBox

from lib import Component
from lib.backfocus import ImportResult
from lib.database import write_snapshot
from lib.stack_plan import Plan, load_plans, write_plan
from lib.stack_view import StackBuilder


class BuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "catalog.sqlite"
        self.start = Component("Scope", cam=["M42::male"], bf_role="start", optical_length=100)
        self.end = Component("Camera", tel=["M48::female"], bf_role="end", optical_length=6.5)
        self.ring = Component("Ring", cam=["M42:0.75:female"], tel=["M48::male"],
                              reversible=True, optical_length=10)
        write_snapshot(ImportResult(components=[self.start, self.end, self.ring]), self.path)
        self.plan = Plan("Imaging", target=17)
        self.plan.insert(0, self.start)
        self.plan.insert(1, self.end)
        write_plan(self.path, self.plan)

    def test_build_save_duplicate_delete(self):
        w = StackBuilder(self.path)
        w.show()
        self.app.processEvents()
        self.assertIn("Mismatch", w.table.item(1, 0).text())
        w.table.selectRow(0)
        w.compatible.setChecked(True)
        self.assertEqual(w.catalog.proxy.rowCount(), 1)
        self.assertEqual(w.chosen(), self.ring.objectid)
        w.insert_button.click()
        self.assertTrue(w.plan.entries[1].flipped)
        self.assertIn("16.5 mm", w.distance.text())
        self.assertIn("-0.5 mm", w.distance.text())
        self.assertTrue(all("Fits" in w.table.item(i, 0).text() for i in (1, 2)))
        w.compatible.setChecked(False)
        w.flip.click()
        self.assertIn("Mismatch", w.table.item(1, 0).text())
        w.flip.click()
        w.up.click()
        self.assertEqual(w.start.currentIndex(), 2)
        w.down.click()
        self.assertEqual(w.start.currentIndex(), 1)
        w.save_button.click()
        self.assertTrue(load_plans(self.path)[0].entries[1].flipped)
        with patch.object(w, "ask_name", return_value="Copy"):
            w.create(True)
        w.table.selectRow(1)
        w.remove.click()
        w.save_button.click()
        self.assertEqual([len(p.entries) for p in load_plans(self.path)], [3, 2])
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w.delete()
        self.assertEqual(len(load_plans(self.path)), 1)
        self.assertEqual(len(w.parts), 3)
        w.close()

    def test_new_unsaved_and_filters(self):
        w = StackBuilder(self.path)
        with patch.object(w, "ask_name", return_value="New"):
            w.create(False)
        self.assertEqual(w.table.rowCount(), 0)
        w.catalog.search.setText("Ring")
        w.catalog.refresh()
        w.insert()
        w.insert()
        self.assertIn("1 short", w.totals.text())
        w.start.setCurrentIndex(1)
        w.end.setCurrentIndex(2)
        w.end.activated.emit(2)
        w.target.setValue(10)
        self.assertEqual(w.plan.backfocus(w.parts), 10)
        w.up.click()
        self.assertIn("precede", w.distance.text())
        w.drop()
        self.assertIsNone(w.plan.end)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            w.switch(0)
        self.assertEqual(w.plan.name, "New")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard):
            w.switch(0)
        self.assertEqual(w.plan.name, "Imaging")
        self.assertEqual(len(load_plans(self.path)), 1)
        w.close()

    def test_failed_save_and_stale_edit(self):
        old = load_plans(self.path)[0]
        self.plan.name = "Renamed"
        write_plan(self.path, self.plan)
        with self.assertRaises(ValueError):
            write_plan(self.path, old, delete=True)
        self.plan.insert(2, Component("Not in catalog"))
        with self.assertRaises(sqlite3.IntegrityError):
            write_plan(self.path, self.plan)
        self.assertEqual(len(load_plans(self.path)[0].entries), 2)

    def test_diagram_tracks_draft_and_selection(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from lib.connection import Status

        w = StackBuilder(self.path)
        w.show()
        w.diagram_button.click()
        self.app.processEvents()
        canvas = w.diagram.canvas
        self.assertTrue(canvas.isVisible())
        self.assertTrue(w.diagram.isWindow())
        self.assertTrue(w.table.isVisible())
        self.assertTrue(w.catalog.isVisible())
        self.assertEqual(canvas.joints[0].match.status, Status.INCOMPATIBLE)
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=canvas.center(0).toPoint())
        self.assertEqual(w.table.currentRow(), 0)
        w.compatible.setChecked(True)
        w.insert()
        self.assertEqual(canvas.current, 1)
        self.assertEqual(canvas.actual, 16.5)
        self.assertEqual((canvas.start, canvas.end), (0, 2))
        self.assertTrue(canvas.items[1].flipped)
        self.assertTrue(all(j.match.status == Status.COMPATIBLE for j in canvas.joints))
        w.reverse()
        self.assertFalse(canvas.items[1].flipped)
        QTest.keyClick(canvas, Qt.Key.Key_Right)
        self.assertEqual(w.table.currentRow(), 2)
        w.drop()
        self.assertIsNone(canvas.actual)
        self.assertEqual(canvas.end, -1)
        w.diagram.close()
        self.assertFalse(canvas.isVisible())
        self.assertTrue(w.table.isVisible())
        self.assertEqual(w.table.currentRow(), 1)
        w.open_plan(Plan("Empty"))
        w.diagram_button.click()
        self.assertFalse(canvas.items)
        self.assertFalse(canvas.grab().isNull())
        w.close()
        self.assertFalse(w.diagram.isVisible())

    def test_diagram_window_preferences(self):
        from PySide6.QtCore import QSettings
        settings = QSettings(str(self.path.with_suffix(".ini")), QSettings.Format.IniFormat)
        w = StackBuilder(self.path, settings)
        w.show()
        w.diagram_button.click()
        w.diagram.resize(630, 340)
        w.close()
        second = StackBuilder(self.path, settings)
        second.show()
        self.app.processEvents()
        self.assertTrue(second.table.isVisible())
        self.assertTrue(second.diagram.isVisible())
        self.assertEqual(second.diagram.width(), 630)
        second.diagram.close()
        second.close()
        self.assertFalse(settings.value("diagram", type=bool))

    def test_component_requirement_and_target_modes(self):
        from lib.component_editor import ComponentEditor
        from lib.catalog import read_catalog
        from lib.stack_plan import Plan
        w = StackBuilder(self.path)
        self.assertEqual(w.target.value(), 17)
        self.assertFalse(w.auto_target.isChecked())
        editor = ComponentEditor(self.path, self.start.objectid)
        editor.backfocus.setText("100")
        editor.accept()
        self.assertEqual(editor.result(), editor.DialogCode.Accepted)
        row, = read_catalog(self.path, self.start.objectid)
        self.assertEqual(row.part.backfocus, 100)
        w.component_changed(row)
        self.assertEqual(w.target.value(), 17)
        w.auto_target.click()
        self.assertEqual(w.target.value(), 100)
        self.assertTrue(w.auto_target.isChecked())
        w.save()
        saved, = load_plans(self.path)
        self.assertIsNone(saved.target)
        self.assertTrue(saved.auto_planes)
        w.open_plan(saved)
        self.assertEqual(w.target.value(), 100)
        w.target.setValue(90)
        self.assertFalse(w.auto_target.isChecked())
        w.save()
        w.open_plan(load_plans(self.path)[0])
        self.assertEqual(w.target.value(), 90)
        w.auto_target.click()
        w.save()
        w.close()

    def test_nearest_reference_follows_insertion_and_removal(self):
        self.start.backfocus = 120
        reducer = Component("Reducer", bf_role="start", backfocus=105, optical_length=30)
        parts = {p.objectid:p for p in (self.start, self.end, self.ring, reducer)}
        plan = Plan("Automatic")
        for i, p in enumerate((self.start, self.ring, self.end)):
            plan.insert(i, p)
        plan.resolve_planes(parts)
        self.assertEqual(plan.effective_target(parts), 120)
        plan.insert(1, reducer)
        plan.resolve_planes(parts)
        self.assertEqual(plan.index(plan.start), 1)
        self.assertEqual(plan.effective_target(parts), 105)
        self.assertEqual(plan.backfocus(parts), 16.5)
        reducer.backfocus = None
        self.assertIsNone(plan.effective_target(parts))
        plan.remove(1)
        plan.resolve_planes(parts)
        self.assertEqual(plan.effective_target(parts), 120)
        plan.target = 105
        plan.resolve_planes(parts)
        self.assertEqual(plan.effective_target(parts), 105)

    def test_copy_reference_and_insert_local_only(self):
        from PySide6.QtCore import QTimer
        from lib.database import refresh_reference
        part = Component("Source", objectid=self.start.objectid, qty=3, type="type_adapter")
        refresh_reference(ImportResult(components=[part], reference_ids={part.objectid}), self.path)
        w = StackBuilder(self.path)
        catalog = w.catalog
        catalog.selector.setCurrentIndex(1)
        self.assertFalse(w.insert_button.isEnabled())
        w.insert()
        self.assertEqual(len(w.plan.entries), 2)
        self.assertTrue(catalog.table.isColumnHidden(0))
        self.assertTrue(catalog.delete.isHidden())
        self.assertTrue(catalog.new_component.isHidden())
        self.assertTrue(catalog.duplicate.isHidden())

        def copy():
            dialog = self.app.activeModalWidget()
            dialog.name.setText("Corrected")
            dialog.accept()

        QTimer.singleShot(0, copy)
        catalog.edit.click()
        self.assertFalse(catalog.reference)
        self.assertFalse(catalog.new_component.isHidden())
        self.assertFalse(catalog.duplicate.isHidden())
        oid = w.chosen()
        self.assertNotEqual(oid, part.objectid)
        self.assertEqual(w.parts[oid].name, "Corrected")
        self.assertEqual(w.parts[oid].qty, 0)
        self.assertEqual(w.parts[part.objectid].name, "Scope")
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT source_id FROM components WHERE objectid=?", (oid,)).fetchone(),
                             (part.objectid,))
            self.assertEqual(db.execute("SELECT name FROM reference_components").fetchone(), ("Source",))
        w.insert()
        self.assertEqual(w.plan.entries[-1].part_id, oid)
        with patch.object(QMessageBox, "warning") as warning:
            catalog.delete.click()
            warning.assert_called_once()
        w.mark(False)
        w.close()
