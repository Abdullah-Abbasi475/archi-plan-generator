"""Room sizes: the family can move an inside wall to make a room bigger or smaller.

The house keeps its outer walls, so space one room gains always comes from the
rooms on the other side of the wall. Stairs and air wells stay where they are,
because they must line up on every floor. A move is refused if it breaks a rule
of the authority or a comfort check, or leaves no space for a door or window.
"""

from dataclasses import dataclass, replace

from engine.checker import check_plan
from engine.design_check import _sides, check_design
from engine.plan import Floor, Opening, Plan, Rect, Room
from engine.room_uses import SMALL_ROOMS, LayoutError

SIDES = ("left", "right", "front", "rear")
STEP = 0.5             # feet
FIXED = ("stairs", "air_well")
EPS = 1e-6
WALL = 0.75            # 9 inch brick
# Design choices, in feet. These are ours, not legal limits; the checker does the law.
MIN_CLEAR = {"other": 3, "porch": 9}   # passages and stores; a porch shorter than this holds no car
MIN_GAP = 3            # narrowest way through without a door
MIN_PIER = 0.5         # wall left between two doors or windows

Change = tuple[str, str, str, float]   # level, room, side, feet the wall moves outward


@dataclass(frozen=True)
class Reach:
    """How far one wall can move. feet is every step, smallest room first; sizes is the room's
    width or depth at each. The reasons say what stops the wall at each end."""

    neighbours: list[str]
    feet: list[float]
    sizes: list[float]
    why_not_smaller: str
    why_not_bigger: str


def _span(rect: Rect, along_x: bool) -> tuple[float, float]:
    return (rect.x, rect.x + rect.width) if along_x else (rect.y, rect.y + rect.depth)


def _overlap(a: tuple[float, float], b: tuple[float, float]) -> float:
    return min(a[1], b[1]) - max(a[0], b[0])


def _floor(plan: Plan, level: str) -> Floor:
    floor = next((f for f in plan.floors if f.level == level), None)
    if floor is None:
        raise LayoutError(f"This house has no {level} floor")
    return floor


def _wall(floor: Floor, name: str, side: str) -> tuple[dict[str, bool], list[str]] | None:
    """The rooms that change if this wall moves, or None if it must stay.

    Returns {room: True if the wall is at its right or rear end}, and the rooms
    across the wall. One straight wall can touch many rooms; all move together.
    """
    if side not in SIDES:
        raise LayoutError(f"Unknown side {side!r}. Choose from: {', '.join(SIDES)}")
    room = next((r for r in floor.rooms if r.name == name), None)
    if room is None:
        raise LayoutError(f"There is no {name!r} on the {floor.level} floor")
    moves_x, at_end = side in ("left", "right"), side in ("right", "rear")
    found, queue = {name: at_end}, [room]
    while queue:
        here = queue.pop()
        here_end = found[here.name]
        face = _span(here.rect, moves_x)[here_end]
        for other in floor.rooms:
            distance = _span(other.rect, moves_x)[not here_end] - face
            # Rooms across a wall are one wall thickness apart.
            if (other.name not in found and EPS < (distance if here_end else -distance) < WALL + 0.01
                    and _overlap(_span(here.rect, not moves_x), _span(other.rect, not moves_x)) > EPS):
                found[other.name] = not here_end
                queue.append(other)
    across = [n for n, end in found.items() if end != at_end]
    if not across or any(r.kind in FIXED for r in floor.rooms if r.name in found):
        return None
    return found, across


def movable_walls(plan: Plan, level: str, name: str) -> list[str]:
    floor = _floor(plan, level)
    return [side for side in SIDES if _wall(floor, name, side)]


def open_walls(plan: Plan, changes: tuple[Change, ...], level: str, name: str) -> list[str]:
    """The walls that can move now. plan already has the changes; the last wall moved can always move back."""
    movable = movable_walls(plan, level, name)
    return [s for s in SIDES if s in movable or (changes and changes[-1][:3] == (level, name, s))]


def rooms_to_resize(plan: Plan) -> list[tuple[str, str]]:
    """Every (level, room) people may want to resize that has a wall that can move."""
    return [(f.level, r.name) for f in plan.floors for r in f.rooms
            if r.kind not in FIXED and (r.kind != "other" or r.name.startswith(SMALL_ROOMS))
            and movable_walls(plan, f.level, r.name)]


def _stretch(rect: Rect, moves_x: bool, at_end: bool, shift: float) -> Rect:
    start, end = _span(rect, moves_x)
    start, end = (start, end + shift) if at_end else (start + shift, end)
    return replace(rect, x=start, width=end - start) if moves_x else replace(rect, y=start, depth=end - start)


def _refit(opening: Opening, before: list[Room], after: list[Room]) -> Opening:
    """Keep a door, window or gap in the same relative place on its wall."""
    along_x = opening.horizontal
    # Both rooms move with their shared wall, so its line follows the first room.
    def line(room):
        start, end = _span(room.rect, not along_x)
        return start if abs(start - at) < abs(end - at) else end

    at = opening.y1 if along_x else opening.x1
    use_end = line(before[0]) == _span(before[0].rect, not along_x)[1]
    at += _span(after[0].rect, not along_x)[use_end] - line(before[0])

    def shared(rooms):
        spans = [_span(r.rect, along_x) for r in rooms]
        return max(s[0] for s in spans), min(s[1] for s in spans)

    (old_start, old_end), (new_start, new_end) = shared(before), shared(after)
    start, end = (opening.x1, opening.x2) if along_x else (opening.y1, opening.y2)
    width, free = end - start, (old_end - old_start) - (end - start)
    if opening.kind == "open" and free < EPS:   # a gap as wide as the room stays so
        new_width, place = new_end - new_start, 0
        if new_width < min(MIN_GAP, width) - EPS:
            raise LayoutError(f"the way between {' and '.join(r.name for r in after)} would be too narrow")
    else:
        new_width, place = width, (start - old_start) / free if free > EPS else 0.5
        if new_width > new_end - new_start + EPS:
            what = "gap" if opening.kind == "open" else opening.kind
            where = f"between {after[0].name} and {after[1].name}" if len(after) > 1 else f"of {after[0].name}"
            raise LayoutError(f"the {what} {where} would no longer fit")
    start = new_start + place * (new_end - new_start - new_width)
    ends = (start, at, start + new_width, at) if along_x else (at, start, at, start + new_width)
    return Opening(opening.kind, *ends)


def _close_openings(floor: Floor) -> int:
    """How many pairs of openings in one wall touch or nearly touch."""
    lines = [(o.horizontal, o.y1 if o.horizontal else o.x1, (o.x1, o.x2) if o.horizontal else (o.y1, o.y2))
             for o in floor.openings]
    return sum(a[0] == b[0] and abs(a[1] - b[1]) < 0.1 and _overlap(a[2], b[2]) > EPS - MIN_PIER
               for i, a in enumerate(lines) for b in lines[:i])


def _thin_walls(floor: Floor) -> list[str]:
    """Pairs of rooms with less than a full wall between them."""
    pairs = []
    for i, a in enumerate(floor.rooms):
        for b in floor.rooms[:i]:
            if all(_overlap(_span(a.rect, x), _span(b.rect, x)) > EPS - WALL for x in (True, False)):
                pairs.append(f"{b.name} and {a.name}")
    return pairs


def _move(plan: Plan, change: Change) -> Plan:
    """Move one wall, without asking the checkers."""
    level, name, side, feet = change
    floor = _floor(plan, level)
    wall = _wall(floor, name, side)
    if wall is None:
        raise LayoutError(f"The {side} wall of {name} on the {level} floor cannot move")
    moves_x, shift = side in ("left", "right"), feet if side in ("right", "rear") else -feet

    rooms = {r.name: r for r in floor.rooms}
    for other, at_end in wall[0].items():
        room = rooms[other]
        start, end = _span(room.rect, moves_x)
        size = end - start + (shift if at_end else -shift)
        # A room that starts out smaller than our choice may stay, not shrink.
        if size <= EPS or (size < end - start and size < MIN_CLEAR.get(room.kind, 0) - EPS):
            raise LayoutError(f"{other} would be too small to use")
        rooms[other] = replace(room, rect=_stretch(room.rect, moves_x, at_end, shift))

    openings = []
    for o in floor.openings:
        before = [r for r in _sides(o, floor, plan) if isinstance(r, Room)]
        touched = any(r.name in wall[0] for r in before)
        openings.append(_refit(o, before, [rooms[r.name] for r in before]) if touched else o)
    new_floor = replace(floor, rooms=list(rooms.values()), openings=openings)
    if _close_openings(new_floor) > _close_openings(floor):
        raise LayoutError("two doors or windows would run into each other")
    if thin := _thin_walls(new_floor):
        raise LayoutError(f"there would be no full wall between {thin[0]}")
    porch = sum(r.rect.width * r.rect.depth for r in new_floor.rooms if r.kind == "porch")
    return replace(plan, floors=[new_floor if f is floor else f for f in plan.floors],
                   porch_area=porch if level == "ground" else plan.porch_area)


def _failures(plan: Plan, rules: dict, house_type: str | None, side_1: str) -> dict[str, str]:
    """Every failed check, by rule, in words that make sense while moving a wall."""
    found = {}
    for r in check_design(plan):
        if not r.passed:
            dark = r.rule.startswith("Daylight in ")
            found[r.rule] = f"{r.rule.removeprefix('Daylight in ').rsplit(', ', 1)[0]} would lose its daylight" \
                if dark else f"{r.rule}: {r.detail}"
    report = check_plan(plan, rules, house_type, side_1)
    rooms = {f"{r.name}, {f.level}": r.name for f in plan.floors for r in f.rooms}
    for r in report.results:
        if not r.passed:
            found[r.rule] = f"{rooms[r.rule]} would be smaller than {report.authority} allows" \
                if r.rule in rooms else f"{r.rule} would break a {report.authority} rule ({r.detail})"
    return found


def change_sizes(plan: Plan, changes: tuple[Change, ...], rules: dict, house_type: str | None = None,
                 side_1: str = "left", known: dict[str, str] | None = None) -> Plan:
    """Return the plan with walls moved, one after the other, or raise LayoutError.

    A fault the plan already had, such as two homes on a small plot, stays the
    family's decision; a move only has to add no new one. known holds those
    faults, if they are worked out already.
    """
    if changes and known is None:
        known = _failures(plan, rules, house_type, side_1)
    for change in changes:
        plan = _move(plan, change)
        new = [text for rule, text in _failures(plan, rules, house_type, side_1).items() if rule not in known]
        if new:
            raise LayoutError(new[0])
    return plan


def add_change(changes: tuple[Change, ...], change: Change) -> tuple[Change, ...]:
    """Add a move to the list. Moving the same wall again counts as one move."""
    if changes and changes[-1][:3] == change[:3]:
        change = (*change[:3], changes[-1][3] + change[3])
        changes = changes[:-1]
    return (*changes, change) if abs(change[3]) > EPS else changes


def wall_reach(plan: Plan, changes: tuple[Change, ...], level: str, name: str, side: str, rules: dict,
               house_type: str | None = None, side_1: str = "left") -> Reach:
    """Try the wall step by step both ways. plan is the house before any of the changes."""
    now = 0.0   # where this wall already stands, if it was the last to move
    if changes and changes[-1][:3] == (level, name, side):
        now, changes = changes[-1][3], changes[:-1]
    start = change_sizes(plan, changes, rules, house_type, side_1)
    wall = _wall(_floor(start, level), name, side)
    if wall is None:
        raise LayoutError(f"The {side} wall of {name} on the {level} floor cannot move")
    room = next(r for r in _floor(start, level).rooms if r.name == name)
    size = room.rect.width if side in ("left", "right") else room.rect.depth

    known = _failures(start, rules, house_type, side_1)
    found, reasons = [0.0], {}
    for direction in (-STEP, STEP):
        feet = direction
        while True:
            try:
                change_sizes(start, ((level, name, side, feet),), rules, house_type, side_1, known)
            except LayoutError as error:
                reasons[direction] = str(error)
                break
            found.append(feet)
            feet += direction
    found.sort()
    return Reach(wall[1], [f - now for f in found], [size + f for f in found], reasons[-STEP], reasons[STEP])
