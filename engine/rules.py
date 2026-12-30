"""Load an authority's building rules from rules/ and pick the row for a plot.

Nothing here is specific to CDA. A new society or city is a new JSON file in
the same shape as rules/placeholder_society.json.
"""

import json
from fractions import Fraction
from pathlib import Path

from engine.geometry import Setbacks, make_plot

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"
SQ_FT_PER_SQ_YD = 9


class RulesError(ValueError):
    """The rules cannot answer the question; the message says why."""


def load_rules(filename: str) -> dict:
    """Read one rules file and return it as a dictionary."""
    available = sorted(p.name for p in RULES_DIR.glob("*.json"))
    if filename not in available:
        raise RulesError(f"No rules file '{filename}'. Available: {', '.join(available)}")
    with open(RULES_DIR / filename, encoding="utf-8") as f:
        return json.load(f)


def _in_range(value: float, limits: dict) -> bool:
    return value >= limits["min"] and (limits["max"] is None or value <= limits["max"])


def _whole_sizes(width: float, depth: float) -> tuple[int, int]:
    """Plot area in square yards and frontage in feet.

    The table is written in whole square yards and whole feet ("up to 150",
    then "151 to 200"), so both are rounded to whole numbers before matching.
    That rounding is our assumption, not something the regulations state.
    """
    return round(make_plot(width, depth).area / SQ_FT_PER_SQ_YD), round(width)


def matching_categories(rules: dict, width: float, depth: float, house_type: str | None = None) -> list[dict]:
    """Return every row of the rules table that fits this plot; there may be none."""
    area, frontage = _whole_sizes(width, depth)
    return [
        c for c in rules["categories"]
        if _in_range(area, c["plot_area_sq_yd"])
        and _in_range(frontage, c["frontage_ft"])
        and house_type in (None, c["house_type"])
    ]


def find_category(rules: dict, width: float, depth: float, house_type: str | None = None) -> dict:
    """Return the one row of the rules table that fits this plot."""
    area, frontage = _whole_sizes(width, depth)
    known_types = sorted({c["house_type"] for c in rules["categories"]})
    if house_type is not None and house_type not in known_types:
        raise RulesError(f"Unknown house type '{house_type}'. Choose from: {', '.join(known_types)}")

    matches = matching_categories(rules, width, depth, house_type)
    plot = f"a {width:g} x {depth:g} ft plot ({area} sq yd, {frontage} ft wide)"
    if not matches:
        raise RulesError(f"No {rules['authority']} category fits {plot}. Ask the authority which row applies.")
    if len(matches) > 1:
        options = ", ".join(c["house_type"] for c in matches)
        raise RulesError(f"More than one {rules['authority']} category fits {plot}. Give the house type: {options}")
    return matches[0]


def get_setbacks(category: dict, side_1: str = "left") -> Setbacks:
    """Turn a category's setbacks into left/right ones.

    The rules name the sides "side_1" and "side_2". side_1 says which side of
    the plot, seen from the road, takes the first of the two.
    """
    if side_1 not in ("left", "right"):
        raise ValueError("side_1 must be 'left' or 'right'")
    s = category["setbacks_ft"]
    left, right = s["side_1"], s["side_2"]
    if side_1 == "right":
        left, right = right, left
    return Setbacks(front=s["front"], rear=s["rear"], left=left, right=right)


def mumty_max_area(category: dict, envelope_area: float) -> float:
    """Largest stair tower allowed: a share of the permissible ground floor block."""
    return float(Fraction(category["mumty_max_share_of_ground_block"])) * envelope_area


def smallest_room_width(rules: dict) -> float:
    """Narrowest legal habitable room, in feet."""
    return rules["min_room_sizes"]["kinds"]["habitable"]["width_ft"]
