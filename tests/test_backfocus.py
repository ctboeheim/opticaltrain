import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from unittest.mock import patch

from lib import Connection, Status
from lib.backfocus import import_report, load_backfocus
from lib.database import write_snapshot


class ImportTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "source.json"

    def load(self, parts, stack):
        self.path.write_text(json.dumps({
            "length_unit": "in", "mass_unit": "oz", "parts": parts,
            "configurations": [{"name": "Test", "stack": stack, "target_backfocus": 105}]
        }))
        return load_backfocus(self.path)

    def test_duplicates_and_snapshot(self):
        part = dict(brand="Generic", name="Spacer", qty=1, mass=16,
                    optical_length=15, reversible=True)
        saved = dict(part, mass=20, flipped=True)
        result = self.load([dict(part, qty=0), part], [saved, part])
        placements = result.stacks[0].items
        self.assertIs(placements[0].component, result.components[1])
        self.assertIs(placements[0].component, placements[1].component)
        self.assertTrue(placements[0].flipped)
        self.assertEqual(result.stacks[0].length(), 30)
        self.assertEqual(result.stacks[0].mass(), 32)
        self.assertIn("mass", result.warnings[0])
        db = self.path.with_suffix(".sqlite")
        write_snapshot(result, db)
        with self.assertRaises(FileExistsError):
            write_snapshot(result, db)
        with closing(sqlite3.connect(db)) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("SELECT component_id, flipped FROM placements WHERE position=0").fetchone(),
                             (result.components[1].objectid, 1))
            self.assertEqual({row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table','view')")},
                {"components", "reference_components", "stacks", "placements", "reference_sizes"})
            self.assertEqual([row[1] for row in conn.execute("PRAGMA table_info(placements)")],
                             ["stack_id", "position", "component_id", "flipped"])
            self.assertIn(result.warnings[0], import_report(result))
            self.assertEqual(conn.execute("SELECT count(*) FROM reference_components").fetchone()[0], 2)

    def test_slip_and_default_pitch(self):
        parts = [
            dict(name="Visual back", cside_thread='1.25"', cside_gender="Male"),
            dict(name="Barlow", tside_thread='1.25"', tside_gender="Female",
                 cside_thread="M42", cside_gender="Male"),
            dict(name="Camera", tside_thread="M42", tside_gender="Female"),
        ]
        result = self.load(parts, parts)
        self.assertEqual(result.components[0].cam, ["Eyepiece125::female"])
        self.assertEqual(Connection("EP1.25::male").mate(), "Eyepiece125::female")
        self.assertEqual(Connection("EP2::male"), "Eyepiece2::male")
        self.assertIsNone(result.components[1].cam[0].pitch)
        self.assertEqual([j.match.status for j in result.stacks[0].joints()],
                         [Status.COMPATIBLE, Status.COMPATIBLE])

    def test_unresolved(self):
        part = dict(name="Part", qty=1)
        result = self.load([part, part], [part, dict(name="Other")])
        self.assertEqual(len(result.warnings), 2)
        self.assertEqual([p.component.qty for p in result.stacks[0].items], [0, 0])

    def test_unresolved_gender_in_full_database(self):
        result = self.load([dict(name="Ring", tside_thread="M42")], [])
        db = self.path.with_suffix(".sqlite")
        write_snapshot(result, db)
        with closing(sqlite3.connect(db)) as conn:
            self.assertEqual(conn.execute("SELECT tel,cam FROM reference_components").fetchone(),
                             ('["M42::"]', '[]'))
            self.assertFalse(conn.execute("SELECT name FROM sqlite_master WHERE name='mechs'").fetchall())

    def test_arrays_and_rebuild(self):
        result = self.load([dict(name="Ring", qty=1, tside_thread="M42x0.75", tside_gender="Male",
                                 cside_thread="SC (Schmidt-Cassegrain)", cside_gender="Female")], [])
        part = result.components[0]
        self.assertEqual(part.tel, ["M42:0.75:male"])
        self.assertEqual(part.cam, ["SCT:24:female"])
        part.tel = [*part.tel, "M48:0.75:female"]
        db = self.path.with_suffix(".sqlite")
        write_snapshot(result, db)
        write_snapshot(result, db, rebuild=True)
        result.components.append(part)
        with self.assertRaises(sqlite3.IntegrityError):
            write_snapshot(result, db, rebuild=True)
        with closing(sqlite3.connect(db)) as conn:
            self.assertEqual(json.loads(conn.execute("SELECT tel FROM components").fetchone()[0]), part.tel)
            self.assertIn("M42x0.75 | 1 | 0", import_report(result))
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE components SET cam='{}'")

    def test_unique_default_and_database_override(self):
        db = self.path.with_suffix(".sqlite")
        write_snapshot(self.load([], []), db)
        with closing(sqlite3.connect(db)) as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("INSERT INTO reference_sizes(label, standard) VALUES ('M42','M42×1')")
            conn.execute("UPDATE reference_sizes SET pitch=1, standard='M42×1' WHERE label='M42'")
            conn.commit()
        with patch("lib.reference_sizes.DATABASE", db):
            self.assertEqual(Connection("M42::male").effective_pitch(), 1)
            self.assertEqual(Connection("M42:0.75:male").effective_pitch(), 0.75)

    def test_bayonet_diameters(self):
        db = self.path.with_suffix(".sqlite")
        write_snapshot(self.load([], []), db)
        with closing(sqlite3.connect(db)) as conn:
            rows = conn.execute("SELECT label, diameter, pitch FROM reference_sizes WHERE kind='bayonet'").fetchall()
            self.assertEqual(len(rows), 8)
            self.assertTrue(all(d > 0 and pitch is None for _, d, pitch in rows))
            self.assertIn(("Nikon F", 47, None), rows)
        self.assertEqual(Connection("EOS::male").match(Connection("Canon RF::female")).status,
                         Status.INCOMPATIBLE)

    def test_split_preserves_edits_and_refresh_only_changes_reference(self):
        from lib.database import migrate_catalog, refresh_reference
        from lib.catalog import delete_component
        parts = [dict(name=name, qty=0) for name in ("Unused", "Edited", "Linked", "Owned")]
        parts[-1]["qty"] = 1
        result = self.load(parts, [parts[2]])
        path = self.path.with_suffix(".sqlite")
        ids = result.reference_ids
        result.reference_ids = set()
        write_snapshot(result, path)
        result.reference_ids = ids
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DROP TABLE reference_components")
            db.execute("ALTER TABLE components DROP COLUMN source_id")
            db.execute("UPDATE components SET notes='Measured' WHERE name='Edited'")
            placements = db.execute("SELECT * FROM placements").fetchall()
        backup = migrate_catalog(result, path)
        with closing(sqlite3.connect(backup)) as old:
            self.assertEqual(old.execute("SELECT count(*) FROM components").fetchone(), (4,))
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(dict(db.execute("SELECT name, notes FROM components")),
                             {"Edited": "Measured", "Linked": "", "Owned": ""})
            self.assertEqual(db.execute("SELECT * FROM placements").fetchall(), placements)
            self.assertEqual(db.execute("SELECT count(*) FROM reference_components").fetchone(), (4,))
            with self.assertRaises(ValueError):
                delete_component(path, placements[0][2])
            with self.assertRaises(ValueError):
                migrate_catalog(result, path)
            local = db.execute("SELECT * FROM components").fetchall()
            changed = self.load([dict(name="New")], [])
            refresh_reference(changed, path)
            changed.components *= 2
            with self.assertRaises(sqlite3.IntegrityError):
                refresh_reference(changed, path)
            self.assertEqual(db.execute("SELECT name FROM reference_components").fetchall(), [("New",)])
            self.assertEqual(db.execute("SELECT * FROM components").fetchall(), local)
            self.assertEqual(db.execute("SELECT * FROM placements").fetchall(), placements)
