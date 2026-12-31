"""What each room is used for: the family can rename a room to suit its life.

The walls stay where they are, so a new use can never break a size rule. Only a
room with its own door and a window to open ground can become a bedroom.
"""

from dataclasses import replace

from engine.design_check import OUTSIDE, _beyond, _sides
from engine.plan import Floor, Plan, Room


class LayoutError(ValueError):
    """This house cannot be placed on this plot; the message says why."""


BEDROOM = "Bedroom"
LIVING_USES = ("TV lounge", "Family lounge", "Sitting room", "Drawing room", "Drawing and dining", "Dining room",
               "Study", "Home office", "Prayer room", "Play room", "Library", "Gym")
SMALL_USES = ("Store", "Laundry", "Pantry", "Dressing room")
SMALL_ROOMS = ("Store", "Pantry", "Dressing")   # how the layouts name them


def _is_bedroom(name: str) -> bool:
    return name.startswith(BEDROOM)


def bedroom_count(plan: Plan) -> int:
    return sum(_is_bedroom(r.name) for f in plan.floors for r in f.rooms)


def _can_be_bedroom(room: Room, floor: Floor, openings: list) -> bool:
    """Private, with a window, and not the way to another room (its own bathroom is fine)."""
    if _beyond(room, "open", openings) or OUTSIDE not in _beyond(room, "window", openings):
        return False
    seen, queue = [room], [r for r in floor.rooms if r.kind in ("porch", "stairs")]
    while queue:
        here = queue.pop()
        if here in seen:
            continue
        seen.append(here)
        queue += [r for kind in ("door", "open") for r in _beyond(here, kind, openings) if isinstance(r, Room)]
    return all(r in seen for r in floor.rooms if r.kind in ("habitable", "kitchen"))


def uses_for(plan: Plan) -> dict[tuple[str, str], list[str]]:
    """For every room that can change: (level, name now) and its possible uses, the present one first."""
    found = {}
    for floor in plan.floors:
        openings = [(o, _sides(o, floor, plan)) for o in floor.openings]
        for room in floor.rooms:
            if room.kind == "habitable":
                uses = list(LIVING_USES)
                if not _is_bedroom(room.name) and _can_be_bedroom(room, floor, openings):
                    uses.insert(0, BEDROOM)
            elif room.kind == "other" and room.name.startswith(SMALL_ROOMS):
                uses = list(SMALL_USES)
            else:
                continue
            found[floor.level, room.name] = [room.name] + [u for u in uses if u != room.name]
    return found


def change_uses(plan: Plan, changes: tuple[tuple[str, str, str], ...]) -> Plan:
    """Return the plan with rooms renamed. Each change is (level, name now, new use)."""
    allowed = uses_for(plan)
    names = {}
    numbers = [int(n) for f in plan.floors for r in f.rooms if _is_bedroom(r.name)
               for n in [r.name.removeprefix(BEDROOM).strip()] if n.isdigit()]
    next_number = max(numbers, default=0) + 1
    for level, name, use in changes:
        if (level, name) not in allowed:
            raise LayoutError(f"There is no {name!r} to change on the {level} floor")
        if use not in allowed[level, name]:
            raise LayoutError(f"{name} on the {level} floor cannot be used as {use!r}. "
                              f"Choose from: {', '.join(allowed[level, name])}")
        if use == BEDROOM:
            use, next_number = f"{BEDROOM} {next_number}", next_number + 1
        names[level, name] = use
    floors = [replace(f, rooms=[replace(r, name=names.get((f.level, r.name), r.name)) for r in f.rooms])
              for f in plan.floors]
    return replace(plan, floors=floors)
