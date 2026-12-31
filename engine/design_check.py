"""Good-design checks: can you live in it?

These are common-sense rules, not law, so they are kept apart from the
compliance checker. Like that checker, this one looks only at the finished
drawing: it works out what each door and window touches by itself.
"""

from shapely.geometry import Point

from engine.checker import Result
from engine.geometry import make_plot
from engine.plan import Floor, Opening, Plan, Room

WIDE_GAP = 4  # feet: a gap this wide lets daylight into the next room
PROBE = 0.6  # feet: far enough from the middle of a wall to be past its face
SOURCE = "good practice, not a CDA clause"
OUTSIDE, NEIGHBOUR = "outside", "neighbour"


def _sides(opening: Opening, floor: Floor, plan: Plan) -> list[Room | str | None]:
    """What lies on each side: a room, open ground, the neighbour, or None (solid wall)."""
    x, y = (opening.x1 + opening.x2) / 2, (opening.y1 + opening.y2) / 2
    dx, dy = (0, PROBE) if opening.horizontal else (PROBE, 0)
    found = []
    for point in (Point(x - dx, y - dy), Point(x + dx, y + dy)):
        room = next((r for r in floor.rooms if r.rect.polygon.contains(point)), None)
        if room is not None:
            found.append(room)
        elif floor.outline.polygon.covers(point):
            found.append(None)
        else:
            found.append(OUTSIDE if make_plot(plan.plot_width, plan.plot_depth).contains(point) else NEIGHBOUR)
    return found


def check_design(plan: Plan) -> list[Result]:
    """Check daylight, that every room can be reached, and that floors line up."""
    results = []
    for floor in plan.floors:
        openings = [(o, _sides(o, floor, plan)) for o in floor.openings]
        for o, sides in openings:
            if None in sides or NEIGHBOUR in sides:
                results.append(Result(f"{o.kind.capitalize()}, {floor.level}", False,
                                      f"at ({o.x1:g}, {o.y1:g}) opens into a wall or the neighbour", SOURCE))
        for room in floor.rooms:
            if room.kind in ("habitable", "kitchen", "bathroom"):
                results.append(_check_daylight(room, floor, openings))
        results.append(_check_reachable(floor, openings))
    results += _check_alignment(plan)
    if plan.units == 2:
        results.append(_check_separate(plan))
    return results


def _check_separate(plan: Plan) -> Result:
    """Two homes: from the porch to the stairs without entering the ground floor home."""
    floor = plan.floors[0]
    openings = [(o, _sides(o, floor, plan)) for o in floor.openings]
    shared, queue = [], [r for r in floor.rooms if r.kind == "porch"]
    gaps, stairs = [], False
    while queue:
        room = queue.pop()
        if room in shared:
            continue
        shared.append(room)
        for kind in ("door", "open"):
            for other in _beyond(room, kind, openings):
                if not isinstance(other, Room):
                    continue
                stairs = stairs or other.kind == "stairs"
                if kind == "open" and other.kind == "other":
                    queue.append(other)
                elif kind == "open" and other.kind != "stairs":
                    gaps.append(other.name)
                elif kind == "door" and room.kind == "porch" and other.kind == "other":
                    queue.append(other)   # the entrance hall
    if gaps:
        detail = f"no door between the shared entrance and {', '.join(gaps)}"
    else:
        detail = "each home has its own front door" if stairs else "the way upstairs goes through the ground floor home"
    return Result("Two homes kept apart", stairs and not gaps, detail, SOURCE)


def _beyond(room: Room, kind: str, openings: list, min_width: float = 0) -> list:
    """What you see from a room through its openings of one kind."""
    return [other for o, (a, b) in openings
            if o.kind == kind and max(o.x2 - o.x1, o.y2 - o.y1) >= min_width
            for here, other in ((a, b), (b, a)) if here == room]


def _check_daylight(room: Room, floor: Floor, openings: list) -> Result:
    views = _beyond(room, "window", openings)
    well = any(isinstance(v, Room) and v.kind == "air_well" for v in views)
    borrowed = any(isinstance(r, Room) and OUTSIDE in _beyond(r, "window", openings)
                   for r in _beyond(room, "open", openings, WIDE_GAP))
    if OUTSIDE in views:
        ok, detail = True, "window to open ground"
    elif well and room.kind != "habitable":
        ok, detail = True, "window to the air well"
    elif well and borrowed:
        ok, detail = True, "no window to open ground, only the air well and a wide gap to a bright room; may be dim"
    else:
        ok, detail = False, "only an air well window; not enough for a living room" if well else "no window"
    return Result(f"Daylight in {room.name}, {floor.level}", ok, detail, SOURCE)


def _check_reachable(floor: Floor, openings: list) -> Result:
    """Walk through the doors: from outside on the ground floor, from the stairs above it."""
    start = [r for r in floor.rooms if r.kind == ("porch" if floor.level == "ground" else "stairs")]
    if floor.level == "ground":
        start += [r for o, s in openings if o.kind == "door" and OUTSIDE in s for r in s if isinstance(r, Room)]
    seen, queue = [], start
    while queue:
        room = queue.pop()
        if room in seen:
            continue
        seen.append(room)
        for o, sides in openings:
            if o.kind != "window" and room in sides:
                queue += [r for r in sides if isinstance(r, Room)]
    missed = [r.name for r in floor.rooms if r not in seen and r.kind != "air_well"]
    return Result(f"Doors, {floor.level}", not missed,
                  f"no way into {', '.join(missed)}" if missed else "every room can be reached", SOURCE)


def _check_alignment(plan: Plan) -> list[Result]:
    results = []
    for kind, floors in (("stairs", plan.floors), ("air_well", plan.storeys)):
        places = [{r.rect for r in f.rooms if r.kind == kind} for f in floors]
        if any(places):
            same = all(p == places[0] for p in places)
            name = kind.replace("_", " ").capitalize()
            results.append(Result(f"{name} line up", same,
                                  "same place on every floor" if same else "moves between floors", SOURCE))
    return results
