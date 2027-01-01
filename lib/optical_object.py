from abc import ABC, abstractmethod
from uuid import uuid4

from .connection import Connection


class OpticalObject(ABC):
    """Shared interface for components and ordered subassemblies."""

    def __init__(self, name: str, objectid: str | None = None):
        self._objectid = objectid or str(uuid4())
        self.name = name

    @property
    def objectid(self) -> str:
        return self._objectid

    @property
    @abstractmethod
    def tel(self) -> list[Connection]:
        """Telescope-facing interface."""

    @property
    @abstractmethod
    def cam(self) -> list[Connection]:
        """Camera-facing interface."""

    @abstractmethod
    def length(self) -> float | None:
        """Effective extension in mm, or None when incomplete."""

    @abstractmethod
    def mass(self) -> float | None:
        """Mass in grams, or None when incomplete."""
