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
DROP TABLE IF EXISTS observations;
DROP TABLE IF EXISTS reference_sizes;
DROP TABLE IF EXISTS import_warnings;
DROP TABLE IF EXISTS mechs;
"""

_SCHEMA = """
CREATE TABLE reference_sizes(label TEXT PRIMARY KEY NOT NULL, standard TEXT NOT NULL UNIQUE,
    kind TEXT, diameter REAL, pitch REAL, source TEXT);
CREATE TABLE components (
    objectid TEXT PRIMARY KEY, brand TEXT, name TEXT, type TEXT,
    optical_length REAL, mass REAL, qty INTEGER CHECK(qty >= 0),
    reversible INTEGER, bf_role TEXT, notes TEXT,
    tel TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(tel) AND json_type(tel)='array'),
    cam TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(cam) AND json_type(cam)='array'),
    backfocus REAL CHECK(backfocus >= 0)
);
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
            db.executemany("INSERT INTO components VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                (p.objectid, p.brand, p.name, p.type, p.length(), p.mass(), p.qty,
                 p.reversible, p.bf_role, p.notes, json.dumps(connections(p.tel)), json.dumps(connections(p.cam)),
                 p.backfocus)
                for p in result.components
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
