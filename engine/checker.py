"""Compliance checker: compare a finished plan with an authority's rules.

It never trusts whatever made the plan. Every result names the clause it
comes from, so a person can look it up.
"""

from dataclasses import dataclass
from itertools import combinations

from engine.geometry import buildable_envelope
from engine.plan import Floor, Plan
from engine.rules import SQ_FT_PER_SQ_YD, find_category, get_setbacks, mumty_max_area

TOLERANCE = 1e-6  # ignores tiny decimal rounding errors


@dataclass(frozen=True)
class Result:
    rule: str
    passed: bool
    detail: str
    clause: str


@dataclass(frozen=True)
class Report:
    authority: str
    category: str
    verified: bool
    results: list[Result]
    not_checked: list[str]

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results)

    def __str__(self) -> str:
        lines = [f"{self.authority} rules, category {self.category}"]
        if not self.verified:
            lines.append("WARNING: DEMO RULES. These numbers are not real.")
        for r in self.results:
            lines.append(f"[{'PASS' if r.passed else 'FAIL'}] {r.rule}: {r.detail}  ({r.clause})")
        failed = sum(not r.passed for r in self.results)
        lines.append(f"{failed} of {len(self.results)} checks failed" if failed
                     else f"All {len(self.results)} checks passed")
        lines.append("Not checked, look at these yourself:")
        lines += [f"  - {item}" for item in self.not_checked]
        lines.append("Preliminary design aid, not an approval.")
        return "\n".join(lines)


def check_plan(plan: Plan, rules: dict, house_type: str | None = None, side_1: str = "left") -> Report:
    """Check every rule we have data for and return the full report."""
    category = find_category(rules, plan.plot_width, plan.plot_depth, house_type)
    setbacks = get_setbacks(category, side_1)
    envelope = buildable_envelope(plan.plot_width, plan.plot_depth, setbacks)
    clauses = rules["clauses"]
    results: list[Result] = []

    def at_most(rule: str, value: float, limit: float, unit: str, clause: str) -> None:
        results.append(Result(rule, value <= limit + TOLERANCE,
                              f"{value:g} {unit}, maximum {limit:g}", clause))

    for floor in plan.floors:
        inside = envelope is not None and envelope.buffer(TOLERANCE).covers(floor.outline.polygon)
        results.append(Result(
            f"Setbacks, {floor.level}", inside,
            "inside the buildable area" if inside else "crosses into the compulsory open space",
            clauses["setbacks_clause"]))

    at_most("Storeys", len(plan.storeys), category["max_storeys"], "storeys", clauses["storeys_clause"])
    at_most("Building height", plan.height, category["max_height_ft"], "ft", clauses["height_clause"])
    at_most("Plinth level", plan.plinth, category["max_plinth_ft"], "ft", clauses["plinth_clause"])
    two = rules["house_rules"].get("two_homes")
    clause = clauses["units_clause"]
    # Believe the drawing over the stated number, as for the porch.
    at_most("Separate homes", max(plan.units, sum(map(_is_home, plan.storeys))),
            max_homes(rules, category, plan.plot_width, plan.plot_depth), "homes",
            f"{clause}; {two['clause']}" if two else clause)
    # Believe the drawing over the stated number if the drawn porch is bigger.
    drawn_porch = sum(r.rect.polygon.area for f in plan.floors for r in f.rooms if r.kind == "porch")
    at_most("Car porch", max(plan.porch_area, drawn_porch), category["max_porch_sq_ft"], "sq ft", clauses["porch_clause"])

    floor_height = rules["house_rules"]["max_floor_height_ft"]
    for floor in plan.storeys:
        at_most(f"Floor height, {floor.level}", floor.height, floor_height["value"], "ft", floor_height["clause"])

    if plan.mumty is not None:
        m = rules["house_rules"]["mumty"]
        limit = mumty_max_area(category, envelope.area if envelope else 0)
        at_most("Mumty area", plan.mumty.outline.polygon.area, limit, "sq ft", m["clause"])
        if category["house_type"] == "terraced":
            limit = m["max_width_share_terraced"] * plan.storeys[0].outline.width
            at_most("Mumty width", plan.mumty.outline.width, limit, "ft", m["clause"])
        at_most("Mumty height", plan.mumty.height, m["max_height_ft"], "ft", m["clause"])
        kinds = [r.kind for r in plan.mumty.rooms]
        at_most("Mumty rooms", kinds.count("habitable"), m["max_rooms"], "rooms", m["clause"])
        at_most("Mumty washrooms", kinds.count("bathroom"), m["max_washrooms"], "washrooms", m["clause"])
        if not m["kitchen_allowed"]:
            at_most("Mumty kitchens", kinds.count("kitchen"), 0, "kitchens", m["clause"])

    for floor in plan.floors:
        results += _check_rooms(floor, rules["min_room_sizes"])
        results += _check_special_spaces(floor, rules["house_rules"], len(plan.storeys))

    return Report(rules["authority"], category["id"], rules["verified"], results, rules["not_checked"])


def _is_home(floor: Floor) -> bool:
    """A home in the CDA sense: at least two habitable rooms with a kitchen and a bath."""
    kinds = [r.kind for r in floor.rooms]
    return kinds.count("habitable") >= 2 and "kitchen" in kinds and "bathroom" in kinds


def max_homes(rules: dict, category: dict, width: float, depth: float) -> int:
    """How many separate homes this plot may hold."""
    two = rules["house_rules"].get("two_homes")
    if two and width * depth / SQ_FT_PER_SQ_YD < two["min_plot_sq_yd"]:
        return min(1, category["max_units"])
    return category["max_units"]


def _check_rooms(floor: Floor, sizes: dict) -> list[Result]:
    results = []
    for room in floor.rooms:
        label = f"{room.name}, {floor.level}"
        if not floor.outline.polygon.buffer(TOLERANCE).covers(room.rect.polygon):
            results.append(Result(label, False, "sticks out of its floor", "drawing error"))
        need = sizes["kinds"].get(room.kind)
        if need is None:
            continue  # halls and stores have no minimum size; stairs, porches and wells are below
        area, width = room.rect.polygon.area, min(room.rect.width, room.rect.depth)
        ok = (area >= need["area_sq_ft"] - TOLERANCE and width >= need["width_ft"] - TOLERANCE
              and room.height >= need["height_ft"] - TOLERANCE)
        results.append(Result(
            label, ok,
            f"{area:g} sq ft, {width:g} ft wide, {room.height:g} ft high; minimum "
            f"{need['area_sq_ft']:g} sq ft, {need['width_ft']:g} ft, {need['height_ft']:g} ft",
            sizes["clause"]))
    for a, b in combinations(floor.rooms, 2):
        if a.rect.polygon.intersection(b.rect.polygon).area > TOLERANCE:
            results.append(Result(f"{a.name} and {b.name}, {floor.level}", False, "overlap", "drawing error"))
    return results


def _check_special_spaces(floor: Floor, limits: dict, storeys: int) -> list[Result]:
    """Stairs, porches and air wells, which have their own rules."""
    results = []
    well = next(s for s in limits["air_well"]["sizes"] if s["max_storeys"] is None or storeys <= s["max_storeys"])
    for room in floor.rooms:
        area, width = room.rect.polygon.area, min(room.rect.width, room.rect.depth)
        label = f"{room.name}, {floor.level}"
        if room.kind == "stairs":
            # Two flights lie side by side, so each gets half the width.
            need = limits["min_stair_flight_ft"]
            results.append(Result(label, width / 2 >= need["value"] - TOLERANCE,
                                  f"each flight {width / 2:g} ft wide, minimum {need['value']:g}", need["clause"]))
        elif room.kind == "porch":
            need = limits["porch"]
            results.append(Result(label, room.rect.width >= need["min_width_ft"] - TOLERANCE,
                                  f"{room.rect.width:g} ft wide, minimum {need['min_width_ft']:g}", need["clause"]))
        elif room.kind == "air_well":
            ok = width >= well["min_width_ft"] - TOLERANCE and area >= well["min_area_sq_ft"] - TOLERANCE
            results.append(Result(label, ok,
                                  f"{area:g} sq ft, {width:g} ft wide; minimum {well['min_area_sq_ft']:g} sq ft, "
                                  f"{well['min_width_ft']:g} ft", limits["air_well"]["clause"]))
    return results
