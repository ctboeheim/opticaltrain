"""Catalog queries and single-component updates. Independent of Qt."""
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from .component import Component
from .connection import Connection


def tokens(value):
    return re.findall(r"[^\W_]+(?:\.\d+)?", value.casefold())


def describe_end(values, defaults):
    labels = []
    for code in values:
        conn = Connection(code)
        name = conn.label
        if conn.pitch:
            name += f"×{conn.pitch}" if name.startswith("M") else f"-{conn.pitch}"
        elif name in defaults:
            name += f"×{defaults[name]:g}*"
        name = {"Eyepiece125": '1.25″', "Eyepiece2": '2″'}.get(name, name)
        labels.append(f"{name} { {'male':'M', 'female':'F', None:'?'}[conn.gender] }")
    return " / ".join(labels)


@dataclass(frozen=True)
class CatalogRow:
    objectid: str
    values: tuple
    search: str
    details: str
    part: Component


def read_catalog(path: Path, objectid=None, *, reference=False) -> list[CatalogRow]:
    rows = []
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        defaults = dict(db.execute("SELECT label,pitch FROM reference_sizes "
                                   "WHERE kind='thread' AND label LIKE 'M%' AND pitch IS NOT NULL"))
        table = "reference_components" if reference else "components"
        where = "WHERE objectid=?" if objectid is not None else ""
        for oid, qty, brand, name, kind, tel, cam, length, mass, notes, reversible, role, backfocus in db.execute(
            "SELECT objectid,qty,brand,name,type,tel,cam,optical_length,mass,notes,reversible,bf_role,backfocus "
            f"FROM {table} {where} ORDER BY brand COLLATE NOCASE,name COLLATE NOCASE",
            (objectid,) if where else ()
        ):
            raw_kind = kind
            kind = kind.removeprefix("type_").replace("_", " ")
            kind = kind.upper() if kind in ("oag", "dslr") else kind.title()
            left, right = json.loads(tel), json.loads(cam)
            values = (qty, brand, name, kind, describe_end(left, defaults),
                      describe_end(right, defaults), length, mass)
            details = [f"Telescope   {', '.join(left) or '—'}",
                       f"Camera   {', '.join(right) or '—'}"]
            if backfocus is not None:
                details.append(f"Backfocus   {backfocus:g} mm")
            if reversible:
                details.append("Reversible")
            if notes:
                details.append(notes)
            fields = [*values[1:], *left, *right, notes]
            search = " ".join(tokens(" ".join(str(x) for x in fields if x is not None)))
            part = Component(name, objectid=oid, brand=brand, type=raw_kind, qty=qty,
                             optical_length=length, mass=mass, notes=notes, bf_role=role, backfocus=backfocus,
                             reversible=bool(reversible), tel=left, cam=right)
            rows.append(CatalogRow(oid, values, search, "     ·     ".join(details), part))
    return rows


def edit_data(path, objectid, *, reference=False):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        table = "reference_components" if reference else "components"
        if objectid is None:
            row = dict(brand="", name="", type="type_adapter", qty=0, reversible=False,
                       optical_length=None, mass=None, backfocus=None, bf_role=None,
                       tel="[]", cam="[]", notes="")
        else:
            row = db.execute(f"SELECT * FROM {table} WHERE objectid=?", (objectid,)).fetchone()
            if row is None:
                raise ValueError("This component no longer exists. Reopen the catalog.")
        kinds = [r[0] for r in db.execute(
            "SELECT type FROM components UNION SELECT type FROM reference_components "
            "UNION SELECT 'type_adapter' ORDER BY type")]
        labels = {Connection(r[0]).label for r in db.execute(
            " UNION ".join(f"SELECT value FROM {catalog}, json_each({end})"
                           for catalog in ("components", "reference_components")
                           for end in ("tel", "cam"))
        )}
        defaults = dict(db.execute("SELECT label,pitch FROM reference_sizes WHERE kind='thread' "
                                   "AND label LIKE 'M%'"))
        return dict(row), kinds, sorted(labels | defaults.keys()), defaults


def save_component(path, original, changes):
    """Preserve stack references and reject stale edits from another window."""
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT * FROM components WHERE objectid=?", (original["objectid"],)).fetchone()
        if current is None or dict(current) != original:
            raise ValueError("The record changed elsewhere. Cancel and reopen the editor to reload it.")
        if original["reversible"] and not changes.get("reversible", True):
            if db.execute("SELECT 1 FROM placements WHERE component_id=? AND flipped=1 LIMIT 1",
                          (original["objectid"],)).fetchone():
                raise ValueError("Unflip this component in its saved stacks before disabling Reversible.")
        db.execute("""UPDATE components SET brand=:brand, name=:name, type=:type,
                      optical_length=:optical_length, mass=:mass, qty=:qty,
                      reversible=:reversible, bf_role=:bf_role, backfocus=:backfocus, notes=:notes,
                      tel=:tel, cam=:cam WHERE objectid=:objectid""",
                   {**original, **changes, "objectid": original["objectid"]})


def insert_component(path, changes, source_id=None):
    oid = str(uuid4())
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("""INSERT INTO components
                      (objectid, brand, name, type, optical_length, mass, qty, reversible,
                       bf_role, backfocus, notes, tel, cam, source_id)
                      VALUES (:objectid, :brand, :name, :type, :optical_length, :mass, :qty,
                              :reversible, :bf_role, :backfocus, :notes, :tel, :cam, :source_id)""",
                   {**changes, "objectid": oid, "source_id": source_id})
    return oid


def delete_component(path, oid):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM placements WHERE component_id=?", (oid,)).fetchone():
            raise ValueError("Remove this part from saved stacks before deleting it.")
        db.execute("DELETE FROM components WHERE objectid=?", (oid,))
