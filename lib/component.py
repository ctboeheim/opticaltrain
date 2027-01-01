from .connection import Connection, connections
from .optical_object import OpticalObject


class Component(OpticalObject):
    """One shared inventory entry. Quantity never scales its measurements."""

    def __init__(
        self, name: str, *, objectid: str | None = None, brand: str = "",
        type: str = "", optical_length: float | None = None,
        mass: float | None = None, qty: int = 1, bf_role: str | None = None,
        backfocus: float | None = None,
        reversible: bool = False, tel: tuple[str, ...] | list[str] = (),
        cam: tuple[str, ...] | list[str] = (), notes: str = "",
    ):
        super().__init__(name, objectid)
        self.brand = brand
        self.type = type
        self.optical_length = optical_length
        self.mass_g = mass
        self.qty = qty
        self.bf_role = bf_role
        self.backfocus = backfocus
        self.reversible = reversible
        self.tel = tel
        self.cam = cam
        self.notes = notes

    @property
    def qty(self) -> int:
        return self._qty

    @qty.setter
    def qty(self, value: int):
        if type(value) is not int or value < 0:
            raise ValueError("Quantity must be a nonnegative integer")
        self._qty = value

    @property
    def tel(self) -> list[Connection]:
        return self._tel

    @tel.setter
    def tel(self, value: list[Connection]):
        self._tel = connections(value)

    @property
    def cam(self) -> list[Connection]:
        return self._cam

    @cam.setter
    def cam(self, value: list[Connection]):
        self._cam = connections(value)

    def length(self) -> float | None:
        return self.optical_length

    def mass(self) -> float | None:
        return self.mass_g
