"""Plot geometry and the buildable envelope.

Coordinate convention (all units in feet):
    - The plot's bottom-left corner is (0, 0).
    - x runs left to right across the plot WIDTH (the frontage).
    - y runs from the road-facing FRONT (y = 0) to the REAR (y = depth).
"""

import math
from dataclasses import dataclass

from shapely.geometry import Polygon, box


def check_number(name: str, value: float) -> None:
    """Stop with a clear message unless value is an ordinary, finite number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a number, got {value!r}")


@dataclass(frozen=True)
class Setbacks:
    """Mandatory open gaps between the plot boundary and the building."""

    front: float
    rear: float
    left: float
    right: float

    def __post_init__(self):
        for name in ("front", "rear", "left", "right"):
            value = getattr(self, name)
            check_number(f"Setback '{name}'", value)
            if value < 0:
                raise ValueError(f"Setback '{name}' cannot be negative")


def make_plot(width: float, depth: float) -> Polygon:
    """Return a rectangular plot as a Shapely polygon."""
    check_number("Plot width", width)
    check_number("Plot depth", depth)
    if width <= 0 or depth <= 0:
        raise ValueError("Plot width and depth must be positive")
    return box(0, 0, width, depth)


def buildable_envelope(
    width: float, depth: float, setbacks: Setbacks, min_width: float = 0
) -> Polygon | None:
    """Return the area where building is allowed, or None if there is no useful room.

    min_width is the narrowest strip worth building on, in feet. Pass the
    smallest legal room width so that a 1 ft sliver is not called buildable.
    """
    make_plot(width, depth)  # checks the numbers
    min_x = setbacks.left
    max_x = width - setbacks.right
    min_y = setbacks.front
    max_y = depth - setbacks.rear

    if max_x <= min_x or max_y <= min_y:
        return None
    if min(max_x - min_x, max_y - min_y) < min_width:
        return None
    return box(min_x, min_y, max_x, max_y)
