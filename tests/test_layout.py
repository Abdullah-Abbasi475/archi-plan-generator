from dataclasses import replace

import pytest

from engine.checker import check_plan
from engine.design_check import _sides, check_design
from engine.drawing import draw_plan, feet_inches
from engine.layout import BEDROOM_CHOICES, STAIRS_CHOICES, LayoutError, RoomList, generate_house
from engine.plan import Opening, Rect, Room
from engine.room_uses import bedroom_count, uses_for
from engine.rules import RulesError, load_rules

CDA = load_rules("cda_islamabad.json")
HOUSES = [(style, n) for style, choices in BEDROOM_CHOICES.items() for n in choices]
BIG_HOUSES = [h for h in HOUSES if h[0] != "compact"]
PLOTS = [
    (30, 60, "terraced"), (35, 70, "terraced"), (33.5, 72.25, "terraced"), (40, 80, "terraced"),
    (49, 80, "terraced"), (40, 80, "semi_detached"), (45, 90, "semi_detached"), (50, 90, "detached"),
    (60, 90, "detached"), (75, 120, "detached"), (80, 135, "detached"), (90, 135, "detached"),
    (100, 180, "detached"),
]


def problems(plan, house_type=None, side_1="left"):
    results = check_plan(plan, CDA, house_type, side_1).results + check_design(plan)
    return [f"{r.rule}: {r.detail}" for r in results if not r.passed]


def design_problems(plan):
    return [r.rule for r in check_design(plan) if not r.passed]


@pytest.mark.parametrize("side_1", ["left", "right"])
@pytest.mark.parametrize("style, bedrooms", BIG_HOUSES)
@pytest.mark.parametrize("width, depth, house_type", PLOTS)
def test_generated_houses_pass_every_check(width, depth, house_type, bedrooms, style, side_1):
    plan = generate_house(width, depth, CDA, house_type, side_1, RoomList(bedrooms, style))
    assert problems(plan, house_type, side_1) == []


@pytest.mark.parametrize("style, bedrooms", HOUSES)
def test_every_plot_in_steps_is_either_good_or_clearly_refused(style, bedrooms):
    built = 0
    for width in range(20, 61, 1):
        for depth in range(40, 121, 4):
            for house_type in ("terraced", "semi_detached", "detached"):
                try:
                    plan = generate_house(width, depth, CDA, house_type, wanted=RoomList(bedrooms, style))
                except RulesError:
                    continue
                except LayoutError as error:
                    assert "needs at least" in str(error) or "at most 30 ft wide" in str(error), (width, depth)
                    continue
                built += 1
                assert problems(plan, house_type) == [], (width, depth, house_type)
    assert built > (30 if style == "compact" else 100)


def rooms_on(wanted, floor):
    return [r.name for r in generate_house(35, 70, CDA, wanted=wanted).floors[floor].rooms]


def test_typical_style_is_the_default_and_has_the_rooms_asked_for():
    ground, first = rooms_on(RoomList(), 0), rooms_on(RoomList(), 1)
    assert {"Car porch", "Drawing room", "Family lounge", "Kitchen", "Bedroom 1", "Bathroom 1"} <= set(ground)
    assert {"Bedroom 2", "Bathroom 2", "Bedroom 3", "Bathroom 3", "TV lounge", "Dining room"} <= set(first)
    four = rooms_on(RoomList(bedrooms=4), 1)
    assert {"Bedroom 4", "Bathroom 4", "TV lounge and dining"} <= set(four)


def test_bedrooms_can_all_stay_upstairs():
    style = "bedrooms_upstairs"
    assert not any("Bedroom" in name for name in rooms_on(RoomList(style=style), 0))
    assert {"Bedroom 1", "Bedroom 2", "Bedroom 3", "Study"} <= set(rooms_on(RoomList(style=style), 1))
    assert "Prayer room" in rooms_on(RoomList(style=style, spare_room="Prayer room"), 1)
    assert "Bedroom 4" in rooms_on(RoomList(bedrooms=4, style=style), 1)


HUB = RoomList(4, "lounge_hub")


def test_lounge_hub_opens_onto_the_rooms_asked_for():
    """Main door into the lounge; the lounge leads to the kitchen, dining and two bedrooms."""
    plan = generate_house(30, 60, CDA, wanted=HUB)
    for floor, beds, kitchen, guests in ((plan.floors[0], {1, 2}, "Kitchen", "Drawing and dining"),
                                         (plan.floors[1], {3, 4}, "Pantry", "Dining room")):
        links = {frozenset(r.name for r in _sides(o, floor, plan) if isinstance(r, Room))
                 for o in floor.openings if o.kind != "window"}
        for name in (kitchen, guests, "Stairs", "Lobby"):
            assert {"TV lounge", name} in links
        for n in beds:
            assert {"Lobby", f"Bedroom {n}"} in links and {f"Bedroom {n}", f"Bathroom {n}"} in links
        if floor.level == "ground":
            assert {"Car porch", "TV lounge"} in links
            assert {"Car porch", guests} in links


COMPACT = RoomList(3, "compact")


@pytest.mark.parametrize("width, depth", [(25, 47.5), (25, 48.25), (25, 50), (25, 54), (27.5, 49), (25, 60), (28, 64), (30, 60)])
def test_compact_house_fits_narrow_plots(width, depth):
    assert problems(generate_house(width, depth, CDA, wanted=COMPACT)) == []


def test_compact_house_connects_the_rooms():
    plan = generate_house(25, 50, CDA, wanted=COMPACT)
    expected = [
        [("Car porch", "Entrance"), ("Entrance", "TV lounge"), ("Entrance", "Drawing and dining"),
         ("Drawing and dining", "Guest toilet"),
         ("TV lounge", "Guest toilet"), ("TV lounge", "Bedroom 1"), ("Bedroom 1", "Bathroom 1"),
         ("TV lounge", "Lobby"), ("Lobby", "Kitchen"), ("Lobby", "Stairs")],
        [("TV lounge", "Dining room"), ("Dining room", "Bedroom 2"), ("Bedroom 2", "Bathroom 2"),
         ("Dining room", "Bedroom 3"), ("Bedroom 3", "Bathroom 3"), ("Dining room", "Lobby"), ("Lobby", "Stairs"),
         ("Lobby", "Wash area"), ("Wash area", "Dining washroom")],
        [("Stairs", "Roof landing"), ("Roof landing", "Roof room"), ("Roof landing", "Roof lobby"),
         ("Roof lobby", "Roof washroom")],
    ]
    for floor, pairs in zip(plan.floors, expected, strict=True):
        links = {frozenset(r.name for r in _sides(o, floor, plan) if isinstance(r, Room))
                 for o in floor.openings if o.kind != "window"}
        assert {frozenset(p) for p in pairs} <= links


def test_roof_room_is_left_out_when_the_mumty_limit_is_too_small():
    def roof(depth):
        return [r.name for r in generate_house(25, depth, CDA, wanted=COMPACT).mumty.rooms]
    assert "Roof room" in roof(50) and "Roof washroom" in roof(50)
    assert roof(48.25) == ["Stairs", "Roof landing"]


def test_compact_house_is_refused_on_wide_and_tiny_plots():
    with pytest.raises(LayoutError, match="at most 30 ft wide"):
        generate_house(35, 70, CDA, wanted=COMPACT)
    with pytest.raises(LayoutError, match="needs at least 25 x 37.5"):
        generate_house(25, 45, CDA, wanted=COMPACT)


def test_lounge_that_borrows_no_light_is_caught():
    plan = generate_house(30, 60, CDA, wanted=HUB)
    ground = plan.floors[0]
    dark = replace(ground, openings=[o for o in ground.openings if o.kind != "window" or not o.horizontal])
    assert "Daylight in TV lounge, ground" in design_problems(replace(plan, floors=[dark, *plan.floors[1:]]))


def test_only_a_detached_porch_is_open_at_the_side():
    def open_side(*plot):
        ground = generate_house(*plot[:2], CDA, plot[2]).floors[0]
        return any(o.kind == "open" and not o.horizontal for o in ground.openings)
    assert open_side(60, 90, "detached")
    assert not open_side(35, 70, "terraced")


def test_impossible_requests_are_explained():
    with pytest.raises(LayoutError, match="needs at least 29.75"):
        generate_house(25, 50, CDA)
    with pytest.raises(LayoutError, match="3 or 4 bedrooms, not 9"):
        RoomList(bedrooms=9)
    with pytest.raises(LayoutError, match="Unknown style"):
        RoomList(style="castle")


# The checks must also catch bad plans, so break a good one on purpose.
HOUSE = generate_house(35, 70, CDA)
GROUND, FIRST, ROOF = HOUSE.floors


def with_first(**change):
    return replace(HOUSE, floors=[GROUND, replace(FIRST, **change), ROOF])


def test_missing_windows_and_doors_are_caught():
    no_windows = with_first(openings=[o for o in FIRST.openings if o.kind != "window"])
    assert "Daylight in Bedroom 2, first" in design_problems(no_windows)
    no_doors = with_first(openings=[o for o in FIRST.openings if o.kind != "door"])
    assert design_problems(no_doors) == ["Doors, first"]


def test_window_onto_the_neighbour_is_caught():
    y = GROUND.outline.y + 5
    side = Opening("window", 0.375, y, 0.375, y + 3)
    assert design_problems(with_first(openings=FIRST.openings + [side])) == ["Window, first"]


def test_bedroom_lit_only_by_the_air_well_is_caught():
    rooms = [replace(r, kind="habitable") if r.name == "Bathroom 2" else r for r in FIRST.rooms]
    assert design_problems(with_first(rooms=rooms)) == ["Daylight in Bathroom 2, first"]


def test_stairs_that_move_between_floors_are_caught():
    rooms = [replace(r, rect=replace(r.rect, y=r.rect.y + 0.1)) if r.kind == "stairs" else r for r in FIRST.rooms]
    assert "Stairs line up" in design_problems(with_first(rooms=rooms))


@pytest.mark.parametrize("kind, good, bad", [
    ("stairs", Rect(0, 10, 6.5, 12), Rect(0, 10, 6.4, 12)),     # Schedule-2 item 13: 3'3" a flight
    ("air_well", Rect(0, 10, 5, 10), Rect(0, 10, 4.9, 12)),     # item 14: 5 ft wide
    ("air_well", Rect(0, 10, 5, 10), Rect(0, 10, 5, 9.9)),      # item 14: 50 sq ft
    ("porch", Rect(0, 10, 9, 15), Rect(0, 10, 8.9, 15)),        # clause 2.12.7 (v): 9 ft wide
])
def test_stairs_wells_and_porches_follow_schedule_2(kind, good, bad):
    def ok(rect):
        plan = replace(HOUSE, floors=[replace(GROUND, rooms=[Room("X", kind, rect)]), FIRST])
        return next(r.passed for r in check_plan(plan, CDA).results if r.rule == "X, ground")
    assert ok(good) and not ok(bad)


def test_a_drawn_porch_bigger_than_stated_is_caught():
    assert HOUSE.porch_area > 100
    big = [Room("Car porch", "porch", Rect(0, 10, 12, 16))]
    plan = replace(HOUSE, floors=[replace(GROUND, rooms=big), FIRST])
    assert any(r.rule == "Car porch" and not r.passed for r in check_plan(plan, CDA).results)


def test_drawing_is_saved(tmp_path):
    draw_plan(HOUSE, str(tmp_path / "plan.png"), verified=True)
    assert (tmp_path / "plan.png").stat().st_size > 10_000
    assert feet_inches(12.75) == "12'9\"" and feet_inches(9.999) == "10'"


# Homes for two families, the stairs, and changing what a room is for.
NEW_HOUSES = [RoomList(n, style, homes=homes, stairs=stairs)
              for (style, homes), choices in STAIRS_CHOICES.items() for stairs in choices
              for n in BEDROOM_CHOICES[style] if homes == 2 or stairs != "inside"]


@pytest.mark.parametrize("wanted", NEW_HOUSES, ids=lambda w: f"{w.style}-{w.bedrooms}-{w.homes}-{w.stairs}")
def test_split_houses_break_only_the_homes_rule_and_only_on_small_plots(wanted):
    built = 0
    for width in (25, 27, 29, 30, 32, 33.5, 34, 35, 40, 45, 50, 60, 75):
        for depth in range(45, 121, 3):
            for house_type in ("terraced", "semi_detached", "detached"):
                try:
                    plan = generate_house(width, depth, CDA, house_type, wanted=wanted)
                except (RulesError, LayoutError):
                    continue
                built += 1
                allowed = wanted.homes == 1 or (house_type == "detached" and width * depth / 9 >= 488)
                expected = [] if allowed else ["Separate homes: 2 homes, maximum 1"]
                assert problems(plan, house_type) == expected, (width, depth, house_type)
    assert built > 20


def test_a_second_kitchen_counts_as_a_second_home_even_if_not_stated():
    plan = replace(generate_house(25, 50, CDA, wanted=RoomList(3, "compact", homes=2)), units=1)
    assert problems(plan) == ["Separate homes: 2 homes, maximum 1"]


def test_homes_that_are_not_separate_are_caught():
    assert "Two homes kept apart" in design_problems(replace(generate_house(30, 60, CDA, wanted=HUB), units=2))
    open_hall = generate_house(30, 60, CDA, wanted=RoomList(3, "compact", stairs="by_door"))
    assert "Two homes kept apart" in design_problems(replace(open_hall, units=2))


def test_every_offered_use_works_and_keeps_the_house_legal():
    for style, n in HOUSES:
        size = (25, 50) if style == "compact" else (35, 70)
        plan = generate_house(*size, CDA, wanted=RoomList(n, style))
        for (level, room), uses in uses_for(plan).items():
            for use in uses[1:]:
                changed = generate_house(*size, CDA, wanted=RoomList(n, style, uses=((level, room, use),)))
                assert problems(changed) == []


def test_bedrooms_are_offered_only_in_private_rooms():
    compact = uses_for(generate_house(25, 50, CDA, wanted=COMPACT))
    assert "Bedroom" not in compact["ground", "TV lounge"] and "Bedroom" not in compact["ground", "Drawing and dining"]
    study = RoomList(3, "bedrooms_upstairs", uses=(("first", "Study", "Bedroom"), ("first", "Bedroom 1", "Gym")))
    plan = generate_house(35, 70, CDA, wanted=study)
    names = [r.name for r in plan.floors[1].rooms]
    assert "Bedroom 4" in names and "Gym" in names and bedroom_count(plan) == 3


def test_impossible_choices_are_explained():
    with pytest.raises(LayoutError, match="cannot be split"):
        RoomList(4, "lounge_hub", homes=2)
    with pytest.raises(LayoutError, match="has stairs inside, not 'own_door'"):
        RoomList(stairs="own_door")
    with pytest.raises(LayoutError, match="no 'Pool' to change"):
        generate_house(35, 70, CDA, wanted=RoomList(uses=(("ground", "Pool", "Gym"),)))
    with pytest.raises(LayoutError, match="cannot be used as 'Kitchen'"):
        generate_house(35, 70, CDA, wanted=RoomList(uses=(("first", "TV lounge", "Kitchen"),)))
