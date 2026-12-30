"""The data that describes a finished plan: floors and the rooms on them."""

from dataclasses import dataclass, field

from shapely.geometry import Polygon, box

from engine.geometry import check_number

ROOM_KINDS = ("habitable", "kitchen", "bathroom", "other")
STOREYS = ("ground", "first", "second", "third")  # what counts towards the storey limit
MUMTY = "mumty"                                   # stair tower on the roof; not a storey


@dataclass(frozen=True)
class Rect:
    """A rectangle placed on the plot: (x, y) is its bottom-left corner."""

    x: float
    y: float
    width: float
    depth: float

    def __post_init__(self):
        for name in ("x", "y", "width", "depth"):
            check_number(name, getattr(self, name))
        if self.width <= 0 or self.depth <= 0:
            raise ValueError("width and depth must be positive")

    @property
    def polygon(self) -> Polygon:
        return box(self.x, self.y, self.x + self.width, self.y + self.depth)


@dataclass(frozen=True)
class Room:
    """kind is one of ROOM_KINDS. Bedrooms, lounges and drawing rooms are 'habitable'."""

    name: str
    kind: str
    rect: Rect
    height: float = 10  # floor to ceiling, feet

    def __post_init__(self):
        if self.kind not in ROOM_KINDS:
            raise ValueError(f"Room kind must be one of {', '.join(ROOM_KINDS)}, got {self.kind!r}")
        check_number("Room height", self.height)


@dataclass(frozen=True)
class Floor:
    """level is 'ground', 'first', 'second', 'third' or 'mumty'."""

    level: str
    outline: Rect
    height: float  # floor to floor, feet
    rooms: list[Room] = field(default_factory=list)

    def __post_init__(self):
        if self.level not in STOREYS + (MUMTY,):
            raise ValueError(f"Unknown floor level {self.level!r}")
        check_number("Floor height", self.height)
        if self.height <= 0:
            raise ValueError("Floor height must be positive")


@dataclass(frozen=True)
class Plan:
    plot_width: float
    plot_depth: float
    floors: list[Floor]
    plinth: float = 0       # ground floor level above the road, feet
    units: int = 1          # separate homes in the building
    porch_area: float = 0   # car porch, square feet

    def __post_init__(self):
        for name in ("plinth", "units", "porch_area"):
            check_number(name, getattr(self, name))
        levels = [f.level for f in self.floors]
        if len(set(levels)) != len(levels):
            raise ValueError("Each floor level can appear only once")
        storeys = [s for s in STOREYS if s in levels]
        if not storeys or storeys != list(STOREYS[: len(storeys)]):
            raise ValueError("Floors must start at 'ground' with no level skipped")

    @property
    def storeys(self) -> list[Floor]:
        return [f for f in self.floors if f.level in STOREYS]

    @property
    def mumty(self) -> Floor | None:
        return next((f for f in self.floors if f.level == MUMTY), None)

    @property
    def height(self) -> float:
        """Road level to the main roof. The mumty has its own height limit."""
        return self.plinth + sum(f.height for f in self.storeys)
