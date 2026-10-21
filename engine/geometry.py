"""Phase 1: plot geometry and the buildable envelope.

Coordinate convention (all units in feet):
    - The plot's bottom-left corner is (0, 0).
    - x runs left to right across the plot WIDTH.
    - y runs from the road-facing FRONT (y = 0) to the REAR (y = depth).
"""

from dataclasses import dataclass

from shapely.geometry import Polygon, box


@dataclass(frozen=True)
class Setbacks:
    """Mandatory open gaps between the plot boundary and the building."""

    front: float
    rear: float
    left: float
    right: float

    def __post_init__(self):
        for name in ("front", "rear", "left", "right"):
            if getattr(self, name) < 0:
                raise ValueError(f"Setback '{name}' cannot be negative")


def make_plot(width: float, depth: float) -> Polygon:
    """Return a rectangular plot as a Shapely polygon."""
    if width <= 0 or depth <= 0:
        raise ValueError("Plot width and depth must be positive")
    return box(0, 0, width, depth)


def buildable_envelope(width: float, depth: float, setbacks: Setbacks) -> Polygon | None:
    """Return the area where building is allowed, or None if setbacks leave no room."""
    plot = make_plot(width, depth)
    min_x = setbacks.left
    max_x = width - setbacks.right
    min_y = setbacks.front
    max_y = depth - setbacks.rear

    if max_x <= min_x or max_y <= min_y:
        return None

    envelope = box(min_x, min_y, max_x, max_y)
    # Safety net: the envelope must always sit inside the plot.
    assert plot.contains(envelope) or plot.equals(envelope)
    return envelope
