"""Canonical connection strings and matching across two component ends."""
from decimal import Decimal
from enum import StrEnum
from itertools import product
import re
from typing import NamedTuple

from .reference_sizes import default_pitch


class Status(StrEnum):
    COMPATIBLE = "compatible"
    INCOMPATIBLE = "incompatible"
    UNKNOWN = "unknown"


class Match(NamedTuple):
    status: Status
    reason: str
    pairs: tuple[tuple["Connection", "Connection"], ...] = ()


def number(value: str) -> str:
    if not re.fullmatch(r"[0-9]*\.?[0-9]+", value) or Decimal(value) <= 0:
        raise ValueError(f"Invalid connection dimension: {value}")
    return format(Decimal(value).normalize(), "f")


class Connection(str):
    """Format: interface:pitch:gender. SCT and CS use threads per inch."""

    def __new__(cls, value: str):
        label, pitch, gender = (field.strip() for field in value.split(":"))
        label = {"ep125": "Eyepiece125", "ep1.25": "Eyepiece125",
                 "ep2": "Eyepiece2"}.get(label.casefold(), label)
        gender = gender.lower()
        if not label or gender not in ("male", "female", ""):
            raise ValueError(f"Invalid connection: {value}")
        metric = re.fullmatch(r"[mM]([0-9.]+)", label)
        if metric:
            label = "M" + number(metric[1])
        if pitch:
            pitch = number(pitch)
        return super().__new__(cls, f"{label}:{pitch}:{gender}")

    @property
    def label(self):
        return self.split(":")[0]

    @property
    def pitch(self):
        value = self.split(":")[1]
        return Decimal(value) if value else None

    def effective_pitch(self) -> Decimal | None:
        return self.pitch or default_pitch(self.label)

    @property
    def gender(self):
        return self.split(":")[2] or None

    def mate(self):
        if not self.gender:
            return None
        opposite = "female" if self.gender == "male" else "male"
        return Connection(self.rsplit(":", 1)[0] + ":" + opposite)

    def match(self, other: "Connection") -> Match:
        if self.label != other.label:
            return Match(Status.INCOMPATIBLE, "Different interfaces")
        if self.gender and self.gender == other.gender:
            return Match(Status.INCOMPATIBLE, "Same gender")
        a, b = self.effective_pitch(), other.effective_pitch()
        if a and b and a != b:
            return Match(Status.INCOMPATIBLE, "Different pitches")
        if not self.gender or not other.gender:
            return Match(Status.UNKNOWN, "Missing gender")
        threaded = re.fullmatch(r"M[0-9.]+|SCT|CS", self.label)
        if (threaded or a or b) and not (a and b):
            return Match(Status.UNKNOWN, "Missing thread pitch")
        if self.label.endswith("-bolt"):
            return Match(Status.UNKNOWN, "Bolt pattern unverified")
        return Match(Status.COMPATIBLE, "Complementary interfaces", ((self, other),))


def connections(values):
    if isinstance(values, str):
        raise TypeError("An end requires a sequence of connection strings")
    return [Connection(value) for value in values]


def match_ends(left, right) -> Match:
    """Return every verified pairing. Incomplete alternatives cannot veto a match."""
    if not left or not right:
        return Match(Status.UNKNOWN, "Missing interface")
    matches = [a.match(b) for a, b in product(connections(left), connections(right))]
    pairs = tuple(pair for match in matches for pair in match.pairs)
    if pairs:
        return Match(Status.COMPATIBLE, "Complementary interfaces", pairs)
    return next((m for m in matches if m.status == Status.UNKNOWN), matches[0])
