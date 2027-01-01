"""Read Backfocus JSON without running Backfocus or its startup catalog merge."""
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from .component import Component
from .stack import Stack
from .reference_sizes import references


def _id(*keys):
    return str(uuid5(NAMESPACE_URL, json.dumps(["backfocus", *keys])))


@dataclass
class ImportResult:
    components: list[Component] = field(default_factory=list)
    stacks: list[Stack] = field(default_factory=list)
    settings: dict[str, dict] = field(default_factory=dict)
    observations: Counter = field(default_factory=Counter)
    reference_ids: set[str] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)

    @staticmethod
    def connection(row, side):
        label = row.get(side + "side_thread", "").strip()
        if not label:
            return []
        gender = row.get(side + "side_gender", "").strip().lower()
        pitch = ""
        metric = re.fullmatch(r"M(\d+(?:\.\d+)?)(?:\s*[x×]\s*(\d+(?:\.\d+)?))?", label, re.I)
        if metric:
            label, pitch = "M" + metric[1], metric[2] or ""
        elif label in ('1.25"', '2"'):
            label = "Eyepiece125" if label == '1.25"' else "Eyepiece2"
            if gender and row.get("type") != "type_eyepiece":
                gender = {"male": "female", "female": "male"}[gender]
        elif label == "SC (Schmidt-Cassegrain)":
            label, pitch = "SCT", "24"
        elif label == "CS":
            pitch = "32"
        return [f"{label}:{pitch}:{gender}"]

    def component(self, row, objectid, qty):
        part = Component(
            row["name"], brand=row.get("brand", ""), objectid=objectid,
            type=row.get("type", ""), optical_length=row.get("optical_length"),
            mass=row.get("mass"), qty=qty, notes=row.get("notes", ""),
            reversible=row.get("reversible", False), bf_role=row.get("bf_role") or None,
            backfocus=row.get("backfocus"),
            tel=self.connection(row, "t"), cam=self.connection(row, "c"),
        )
        self.components.append(part)
        return part


def _key(row):
    return row.get("brand", ""), row["name"]


def _differences(row, candidate):
    return {k: (v, candidate.get(k)) for k, v in row.items()
            if k not in ("flipped", "ghost") and v != candidate.get(k)}


def load_backfocus(path: str | Path) -> ImportResult:
    # Backfocus stores mm and g even when display preferences are inches/oz.
    with open(path, encoding="utf-8-sig") as file:
        data = json.load(file)
    result = ImportResult()
    index = defaultdict(list)
    for row in data["parts"]:
        key = _key(row)
        candidates = index[key]
        part = result.component(row, _id("part", *key, len(candidates)), row.get("qty", 0))
        result.reference_ids.add(part.objectid)
        candidates.append((row, part))
        # Count only original catalog ends, independent of qty and saved copies.
        for side in ("t", "c"):
            label = row.get(side + "side_thread", "").strip()
            gender = row.get(side + "side_gender", "").strip()
            result.observations[label, gender] += 1

    for number, config in enumerate(data["configurations"]):
        stack = Stack(config["name"], objectid=_id("stack", number, config["name"]))
        result.settings[stack.objectid] = {k: v for k, v in config.items() if k != "stack"}
        for position, row in enumerate(config["stack"]):
            key = _key(row)
            context = f"{stack.name} [{position + 1}] {' '.join(key)}"
            candidates = [] if row.get("ghost") else index[key]
            # Prefer the closest specification, then owned stock for ties.
            def rank(pair):
                source, part = pair
                changes = _differences(row, source)
                return len(changes.keys() - {"qty", "notes"}), not part.qty, len(changes)

            matches = sorted(candidates, key=rank)
            if not matches or (len(matches) > 1 and rank(matches[0]) == rank(matches[1])):
                reason = "ambiguous" if matches else "uncatalogued"
                result.warnings.append(f"{context}: {reason}, separate definition with qty 0")
                part = result.component(row, _id("local", stack.objectid, position), 0)
            else:
                source, part = matches[0]
                changes = _differences(row, source)
                if changes:
                    details = ", ".join(f"{k}: {a!r} -> {b!r}" for k, (a, b) in changes.items())
                    result.warnings.append(f"{context}: saved -> catalog: {details}")
            flipped = row.get("flipped", False)
            if flipped and not part.reversible:
                raise ValueError(f"{context}: saved flip conflicts with non-reversible part")
            stack.add(part, flipped=flipped)
        result.stacks.append(stack)
    return result


def import_report(result: ImportResult) -> str:
    """Summarize source records separately from the editable catalog."""
    standards = {row[0]: row[1] for row in references()}
    counts = Counter()
    for (label, gender), ends in result.observations.items():
        counts[label] += ends
    lines = ["# Backfocus import report", "", "Interface | Ends | Missing gender | Default standard",
             "--- | ---: | ---: | ---"]
    for label, total in counts.most_common():
        missing = result.observations[label, ""]
        lines.append(f"{label or '(no label)'} | {total} | {missing} | {standards.get(label, '—')}")
    lines.extend(["", f"## Import warnings ({len(result.warnings)})", ""])
    lines.extend(f"- {message}" for message in result.warnings)
    return "\n".join(lines) + "\n"
