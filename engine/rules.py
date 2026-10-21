"""Load a society's building rules from a JSON file in the rules/ folder."""

import json
from pathlib import Path

from engine.geometry import Setbacks

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"


def load_rules(filename: str) -> dict:
    """Read one rules file and return it as a dictionary."""
    path = RULES_DIR / filename
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def get_setbacks(rules: dict, plot_category: str) -> Setbacks:
    """Pick the setbacks for one plot category out of a loaded rules dictionary."""
    category = rules["categories"][plot_category]
    s = category["setbacks"]
    return Setbacks(front=s["front"], rear=s["rear"], left=s["left"], right=s["right"])
