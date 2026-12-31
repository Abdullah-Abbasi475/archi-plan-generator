import random

import pytest

from engine.checker import check_plan
from engine.design_check import check_design
from engine.layout import LayoutError, RoomList, generate_house
from engine.room_sizes import (FIXED, SIDES, _close_openings, _thin_walls, add_change, movable_walls, open_walls,
                               rooms_to_resize, wall_reach)
from engine.rules import load_rules

CDA = load_rules("cda_islamabad.json")
HOUSES = [
    ((25, 50), RoomList(3, "compact")), ((25, 50), RoomList(3, "compact", stairs="by_door")),
    ((30, 60), RoomList(3, "compact", stairs="own_door")), ((25, 50), RoomList(3, "compact", homes=2)),
    ((30, 60), RoomList(4, "lounge_hub")), ((50, 90), RoomList(4, "lounge_hub")),
    ((35, 70), RoomList()), ((35, 70), RoomList(4)), ((50, 90), RoomList(homes=2)),
    ((35, 70), RoomList(4, "bedrooms_upstairs")), ((30, 60), RoomList(3, "bedrooms_upstairs")),
]


def build(size, wanted, sizes=()):
    return generate_house(*size, CDA, wanted=RoomList(wanted.bedrooms, wanted.style, homes=wanted.homes,
                                                      stairs=wanted.stairs, sizes=tuple(sizes)))


def room(plan, level, name):
    return next(r for f in plan.floors if f.level == level for r in f.rooms if r.name == name)


def problems(plan):
    return {r.rule for r in check_plan(plan, CDA).results + check_design(plan) if not r.passed}


@pytest.mark.parametrize("size, wanted", HOUSES)
def test_untouched_houses_have_full_walls_and_clear_openings(size, wanted):
    for floor in build(size, wanted).floors:
        assert _thin_walls(floor) == [] and _close_openings(floor) == 0


@pytest.mark.parametrize("size, wanted", HOUSES)
def test_any_series_of_offered_moves_keeps_a_good_house(size, wanted):
    start, chance = build(size, wanted), random.Random(7)
    changes, moved = (), 0
    for _ in range(12):
        level, name = chance.choice(rooms_to_resize(start))
        sides = open_walls(build(size, wanted, changes), changes, level, name)
        if not sides:
            continue
        side = chance.choice(sides)
        feet = chance.choice(wall_reach(start, changes, level, name, side, CDA).feet)
        changes, moved = add_change(changes, (level, name, side, feet)), moved + (feet != 0)
    plan = build(size, wanted, changes)
    assert moved and problems(plan) == problems(start)
    for old, new in zip(start.floors, plan.floors):
        assert _thin_walls(new) == [] and _close_openings(new) == 0
        assert old.outline == new.outline and len(old.openings) == len(new.openings)
        assert [r for r in old.rooms if r.kind in FIXED] == [r for r in new.rooms if r.kind in FIXED]


def test_space_moves_from_one_room_to_its_neighbours():
    before = build((30, 60), RoomList(4, "lounge_hub"))
    after = build((30, 60), RoomList(4, "lounge_hub"), [("ground", "Kitchen", "front", 2)])
    for name, gain in (("Kitchen", 2), ("TV lounge", 2), ("Guest toilet", 2), ("Drawing and dining", -2), ("Car porch", -2)):
        assert room(after, "ground", name).rect.depth == room(before, "ground", name).rect.depth + gain
    assert after.floors[1:] == before.floors[1:]
    porch = room(after, "ground", "Car porch").rect
    assert after.porch_area == porch.width * porch.depth


def test_impossible_moves_are_explained():
    hub, compact = ((30, 60), RoomList(4, "lounge_hub")), ((25, 50), RoomList(3, "compact"))
    for house, change, words in (
        (hub, ("ground", "Bedroom 1", "right", 0.5), "Bathroom 1 would be smaller than CDA allows"),
        (hub, ("ground", "Bedroom 1", "left", 1), "cannot move"),
        (hub, ("ground", "Kitchen", "rear", 1), "cannot move"),
        (hub, ("ground", "Pool", "left", 1), "no 'Pool'"),
        (hub, ("second", "Kitchen", "left", 1), "no second floor"),
        (hub, ("ground", "Kitchen", "up", 1), "Unknown side"),
        (hub, ("ground", "Car porch", "right", 1), "TV lounge would lose its daylight"),
        (compact, ("ground", "Car porch", "right", 0.5), "maximum 100"),
    ):
        with pytest.raises(LayoutError, match=words):
            build(*house, [change])


def test_moving_the_same_wall_again_is_one_change():
    a, b = ("ground", "Kitchen", "front", 1.0), ("ground", "Kitchen", "right", 0.5)
    assert add_change(add_change((), a), a) == (("ground", "Kitchen", "front", 2.0),)
    assert add_change((a, b), (*b[:3], -0.5)) == (a,)
    assert add_change((a, b), a) == (a, b, a)
    start = build((30, 60), RoomList(4, "lounge_hub"))
    first, again = wall_reach(start, (), *a[:3], CDA), wall_reach(start, (a,), *a[:3], CDA)
    assert first.sizes == again.sizes and [f - 1 for f in first.feet] == again.feet


def test_stairs_and_air_wells_never_move():
    for size, wanted in HOUSES:
        plan = build(size, wanted)
        for floor in plan.floors:
            for r in floor.rooms:
                if r.kind in FIXED:
                    assert movable_walls(plan, floor.level, r.name) == [], SIDES
