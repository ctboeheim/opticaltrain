"""Write a new SQLite snapshot of the imported optical train model."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .backfocus import ImportResult
from .connection import connections
from .reference_sizes import references


_RESET = """
DROP VIEW IF EXISTS audit;
DROP TABLE IF EXISTS placements;
DROP TABLE IF EXISTS stacks;
DROP TABLE IF EXISTS unresolved_connections;
DROP TABLE IF EXISTS components;
DROP TABLE IF EXISTS reference_components;
DROP TABLE IF EXISTS observations;
DROP TABLE IF EXISTS reference_sizes;
DROP TABLE IF EXISTS import_warnings;
DROP TABLE IF EXISTS mechs;
"""

_FIELDS = """
    objectid TEXT PRIMARY KEY, brand TEXT, name TEXT, type TEXT,
    optical_length REAL, mass REAL, qty INTEGER CHECK(qty >= 0),
    reversible INTEGER, bf_role TEXT, notes TEXT,
    tel TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(tel) AND json_type(tel)='array'),
    cam TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(cam) AND json_type(cam)='array'),
    backfocus REAL CHECK(backfocus >= 0)
"""
_REFERENCE = f"CREATE TABLE reference_components ({_FIELDS})"
_SCHEMA = f"""
CREATE TABLE reference_sizes(label TEXT PRIMARY KEY NOT NULL, standard TEXT NOT NULL UNIQUE,
    kind TEXT, diameter REAL, pitch REAL, source TEXT);
{_REFERENCE};
CREATE TABLE components ({_FIELDS}, source_id TEXT);
CREATE TABLE stacks (
    objectid TEXT PRIMARY KEY, name TEXT, settings TEXT NOT NULL
);
CREATE TABLE placements (
    stack_id TEXT REFERENCES stacks(objectid), position INTEGER,
    component_id TEXT REFERENCES components(objectid), flipped INTEGER,
    PRIMARY KEY(stack_id, position)
);
"""


def write_snapshot(result: ImportResult, path: str | Path, *, rebuild: bool = False) -> None:
    """Rebuild only on explicit request. DDL and data share one transaction."""
    path = Path(path)
    existing = rebuild and path.exists()
    if not existing:
        path.touch(exist_ok=False)
    try:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript("BEGIN IMMEDIATE;" + (_RESET if existing else "") + _SCHEMA)
            db.executemany("INSERT INTO reference_sizes VALUES (?,?,?,?,?,?)", references())
            source = _write_reference(db, result)
            linked = {item.component.objectid for stack in result.stacks for item in stack.placements()}
            db.executemany("INSERT INTO components VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                (*_values(p), p.objectid if p.objectid in source else None)
                for p in result.components
                if p.qty or p.objectid in linked or p.objectid not in source
            ))
            for stack in result.stacks:
                db.execute("INSERT INTO stacks VALUES (?,?,?)", (
                    stack.objectid, stack.name, json.dumps(result.settings[stack.objectid])
                ))
                db.executemany("INSERT INTO placements VALUES (?,?,?,?)", (
                    (stack.objectid, i, item.component.objectid, item.flipped)
                    for i, item in enumerate(stack.placements())
                ))
    except BaseException:
        if not existing:
            path.unlink(missing_ok=True)
        raise


def _values(p):
    return (p.objectid, p.brand, p.name, p.type, p.length(), p.mass(), p.qty,
            p.reversible, p.bf_role, p.notes, json.dumps(connections(p.tel)),
            json.dumps(connections(p.cam)), p.backfocus)


def _write_reference(db, result):
    rows = [_values(p) for p in result.components if p.objectid in result.reference_ids]
    db.executemany("INSERT INTO reference_components VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   ((*row[:6], 0, *row[7:]) for row in rows))
    # Compare legacy rows against the original quantities, including edits to zero.
    return {row[0]: row for row in rows}


def refresh_reference(result, path):
    """Replace only the searchable Backfocus definitions."""
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("DELETE FROM reference_components")
        if not _write_reference(db, result):
            raise ValueError("Empty Backfocus catalog. Refresh cancelled.")


def migrate_catalog(result, path):
    """Split a legacy catalog under a write lock, saving the original before DDL."""
    path = Path(path).resolve()
    backup = path.with_suffix(".before-catalog-split.sqlite")
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='reference_components'").fetchone():
            raise ValueError("Catalog already migrated.")
        backup.touch(exist_ok=False)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as reader, \
                closing(sqlite3.connect(backup)) as dest:
            reader.backup(dest)
            if dest.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Backup integrity check failed.")
        db.execute(_REFERENCE)
        source = _write_reference(db, result)
        if not source:
            raise ValueError("Empty Backfocus catalog. Migration cancelled.")
        linked = {r[0] for r in db.execute("SELECT DISTINCT component_id FROM placements")}
        rows = db.execute("SELECT * FROM components").fetchall()
        db.execute("ALTER TABLE components ADD COLUMN source_id TEXT")
        db.executemany("DELETE FROM components WHERE objectid=?", (
            (row[0],) for row in rows if not row[6] and row[0] not in linked
            and row == source.get(row[0])
        ))
        db.execute("""UPDATE components SET source_id=objectid
                      WHERE objectid IN (SELECT objectid FROM reference_components)""")
        if db.execute("PRAGMA foreign_key_check").fetchall() or (
                db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]):
            raise ValueError("Migration integrity check failed.")
    return backup
