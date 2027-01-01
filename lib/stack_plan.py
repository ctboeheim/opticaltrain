"""Editable flat train. Reference markers point at occurrences, not part IDs."""
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass, field
import json
import sqlite3
from uuid import uuid4

from .connection import match_ends, Status
from .stack import Stack


@dataclass(eq=False)
class Entry:
    part_id: str
    flipped: bool = False


@dataclass
class Plan:
    name: str
    entries: list[Entry] = field(default_factory=list)
    target: float | None = None
    start: Entry | None = None
    end: Entry | None = None
    settings: dict = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid4()))
    original: tuple | None = None
    auto_planes: bool = True

    def resolve_planes(self, parts):
        """Find the last sensor and the nearest start on its telescope side."""
        if not self.auto_planes:
            return
        self.end = next((e for e in reversed(self.entries)
                         if parts[e.part_id].bf_role == "end"), None)
        upstream = self.entries[:self.index(self.end)] if self.end else self.entries
        self.start = next((e for e in reversed(upstream)
                           if parts[e.part_id].bf_role == "start"), None)

    def effective_target(self, parts):
        # Only manual overrides are persisted. Never cache a component default.
        if self.target is not None:
            return self.target
        return parts[self.start.part_id].backfocus if self.start else None

    def duplicate(self, name):
        other = deepcopy(self)
        other.name, other.id, other.original = name, str(uuid4()), None
        return other

    def insert(self, index, part, flipped=False):
        if flipped and not part.reversible:
            raise ValueError("This component cannot be flipped.")
        entry = Entry(part.objectid, flipped)
        self.entries.insert(index, entry)
        if not self.auto_planes:
            return
        if part.bf_role == "start" and self.start is None:
            self.start = entry
        if part.bf_role == "end" and self.end is None:
            self.end = entry

    def remove(self, index):
        entry = self.entries.pop(index)
        if entry is self.start:
            self.start = None
        if entry is self.end:
            self.end = None

    def stack(self, parts):
        stack = Stack(self.name, objectid=self.id)
        for entry in self.entries:
            stack.add(parts[entry.part_id], flipped=entry.flipped)
        return stack

    def index(self, entry):
        return self.entries.index(entry) if entry is not None else -1

    def backfocus(self, parts):
        start, end = self.index(self.start), self.index(self.end)
        if not 0 <= start < end:
            return None
        # Backfocus uses the exit plane of the start and includes the sensor offset.
        return Stack("Backfocus", (parts[e.part_id] for e in self.entries[start+1:end+1])).length()


def compatible_insertions(stack, position, parts):
    """Return ID -> flip required. Prefer normal orientation when both fit."""
    items = stack.items
    left = items[position - 1].cam if position else None
    right = items[position].tel if position < len(items) else None
    options = {}
    cache = {}
    for part in parts:
        for flipped in ([False, True] if part.reversible else [False]):
            tel, cam = (part.cam, part.tel) if flipped else (part.tel, part.cam)
            key = (tuple(tel), tuple(cam))
            if key not in cache:
                cache[key] = (
                    (left is None or match_ends(left, tel).status == Status.COMPATIBLE)
                    and (right is None or match_ends(cam, right).status == Status.COMPATIBLE)
                )
            if cache[key]:
                options[part.objectid] = flipped
                break
    return options


def _record(db, oid):
    row = db.execute("SELECT name,settings FROM stacks WHERE objectid=?", (oid,)).fetchone()
    if row is None:
        return None
    entries = db.execute("SELECT component_id,flipped FROM placements "
                         "WHERE stack_id=? ORDER BY position", (oid,)).fetchall()
    return (*row, entries)


def load_plans(path):
    plans = []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        for oid, in db.execute("SELECT objectid FROM stacks ORDER BY rowid"):
            record = _record(db, oid)
            name, settings, rows = record
            config = json.loads(settings)
            plan = Plan(name, [Entry(*row) for row in rows], config.get("target_backfocus"),
                        settings=config, id=oid, original=record,
                        auto_planes=config.get("auto_planes", False))
            for role in ("start", "end"):
                i = config.get(f"bf_{role}_idx", -1)
                if isinstance(i, int) and 0 <= i < len(rows):
                    setattr(plan, role, plan.entries[i])
            plans.append(plan)
    return plans


def write_plan(path, plan, *, delete=False):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        if _record(db, plan.id) != plan.original:
            raise ValueError("Stack changed elsewhere. Reopen the builder to reload it.")
        db.execute("DELETE FROM placements WHERE stack_id=?", (plan.id,))
        if delete:
            db.execute("DELETE FROM stacks WHERE objectid=?", (plan.id,))
        else:
            for entry in plan.entries:
                if entry.flipped and not db.execute(
                    "SELECT 1 FROM components WHERE objectid=? AND reversible=1", (entry.part_id,)
                ).fetchone():
                    raise ValueError("A flipped component is no longer reversible. Reload the catalog.")
            settings = dict(plan.settings, name=plan.name, bf_start_idx=plan.index(plan.start),
                            bf_end_idx=plan.index(plan.end), target_backfocus=plan.target,
                            auto_planes=plan.auto_planes)
            db.execute("INSERT INTO stacks(objectid,name,settings) VALUES (?,?,?) "
                       "ON CONFLICT(objectid) DO UPDATE SET name=excluded.name,settings=excluded.settings",
                       (plan.id, plan.name, json.dumps(settings)))
            db.executemany("INSERT INTO placements(stack_id,position,component_id,flipped) "
                           "VALUES (?,?,?,?)", ((plan.id, i, e.part_id, e.flipped)
                                                  for i, e in enumerate(plan.entries)))
        saved = _record(db, plan.id)
    plan.original = saved
