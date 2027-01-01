from __future__ import annotations


from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Iterator, NamedTuple

from .component import Component
from .connection import Connection, Match, match_ends
from .optical_object import OpticalObject


@dataclass(frozen=True)
class Placement:
    component: Component
    flipped: bool = False

    def __post_init__(self):
        if self.flipped and not self.component.reversible:
            raise ValueError(f"{self.component.name} cannot be flipped")

    @property
    def tel(self) -> list[Connection]:
        return self.component.cam if self.flipped else self.component.tel

    @property
    def cam(self) -> list[Connection]:
        return self.component.tel if self.flipped else self.component.cam


class Joint(NamedTuple):
    left: Placement
    right: Placement
    match: Match


class Stack(OpticalObject):
    """Ordered references. Editing operations use direct, zero-based indices."""

    def __init__(self, name: str, items: Iterable[OpticalObject] = (), *,
                 objectid: str | None = None):
        super().__init__(name, objectid)
        self._items: list[Placement | Stack] = []
        for item in items:
            self.add(item)

    @property
    def items(self) -> tuple[Placement | Stack, ...]:
        return tuple(self._items)

    def _contains(self, target: Stack) -> bool:
        return self is target or any(
            isinstance(item, Stack) and item._contains(target) for item in self._items
        )

    def add(self, item: OpticalObject, *, flipped: bool = False) -> None:
        self.insert(len(self._items), item, flipped=flipped)

    def insert(self, index: int, item: OpticalObject, *, flipped: bool = False) -> None:
        if isinstance(item, Stack):
            if flipped or item._contains(self):
                raise ValueError("A nested stack cannot be flipped or create a cycle")
            self._items.insert(index, item)
        elif isinstance(item, Component):
            self._items.insert(index, Placement(item, flipped))
        else:
            raise TypeError("Expected a Component or Stack")

    def remove(self, index: int) -> None:
        self._items.pop(index)

    def flip(self, index: int) -> None:
        item = self._items[index]
        if isinstance(item, Stack):
            raise ValueError("Only individual components can be flipped")
        self._items[index] = Placement(item.component, not item.flipped)

    def placements(self) -> Iterator[Placement]:
        """Expand nested stacks in optical order, retaining repeated uses."""
        for item in self._items:
            if isinstance(item, Stack):
                yield from item.placements()
            else:
                yield item

    @property
    def tel(self) -> list[Connection]:
        first = next(self.placements(), None)
        return first.tel if first else []

    @property
    def cam(self) -> list[Connection]:
        last = next(reversed(list(self.placements())), None)
        return last.cam if last else []

    def joints(self) -> list[Joint]:
        from itertools import pairwise

        return [Joint(left, right, match_ends(left.cam, right.tel))
                for left, right in pairwise(self.placements())]

    def length(self) -> float | None:
        return _total(p.component.length() for p in self.placements())

    def mass(self) -> float | None:
        return _total(p.component.mass() for p in self.placements())

    def missing_measurements(self) -> dict[Component, list[str]]:
        missing = {}
        for p in self.placements():
            part = p.component
            fields = [key for key, value in (("length", part.length()), ("mass", part.mass()))
                      if value is None]
            if fields:
                missing[part] = fields
        return missing

    def usage(self) -> Counter[Component]:
        return Counter(p.component for p in self.placements())

    def shortages(self) -> dict[Component, int]:
        return {part: count - part.qty for part, count in self.usage().items()
                if count > part.qty}


def _total(values: Iterable[float | None]) -> float | None:
    total = 0.0
    for value in values:
        if value is None:
            return None
        total += value
    return total
