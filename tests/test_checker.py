from dataclasses import replace

import pytest

from engine.checker import check_plan
from engine.plan import Floor, Plan, Rect, Room
from engine.rules import load_rules
from run_demo import sample_plan

CDA = load_rules("cda_islamabad.json")
GOOD = sample_plan()
GROUND, FIRST, MUMTY = GOOD.floors


def failures(plan, **options):
    return [r.rule for r in check_plan(plan, CDA, **options).results if not r.passed]


def with_floors(*floors):
    return replace(GOOD, floors=list(floors))


def test_good_plan_passes_and_every_result_has_a_clause():
    report = check_plan(GOOD, CDA)
    assert report.passed, str(report)
    assert report.category == "A3"
    assert all(r.clause for r in report.results)


def test_building_in_the_front_setback_fails():
    too_far_forward = replace(FIRST, outline=Rect(0, 9, 35, 52))
    assert failures(with_floors(GROUND, too_far_forward)) == ["Setbacks, first"]


def test_third_storey_fails():
    low = [replace(f, height=9, rooms=[]) for f in (GROUND, FIRST)]
    assert failures(with_floors(*low, Floor("second", GROUND.outline, 9))) == ["Storeys"]


@pytest.mark.parametrize("change, rule", [
    ({"plinth": 3.6}, "Plinth level"),
    ({"units": 2}, "Housing units"),
    ({"porch_area": 181}, "Car porch"),
])
def test_single_limits(change, rule):
    assert failures(replace(GOOD, **change)) == [rule]


def test_height_limits():
    assert failures(with_floors(replace(GROUND, height=17.1), FIRST)) == ["Building height", "Floor height, ground"]
    # Exactly on both limits is allowed: 2 + 14 + 14 = 30.
    assert failures(with_floors(replace(GROUND, height=14), replace(FIRST, height=14))) == []


def test_mumty_limits():
    # Limit: one third of 35 x 52 = 606.67 sq ft.
    assert failures(with_floors(GROUND, FIRST, replace(MUMTY, outline=Rect(0, 30, 20, 30.3)))) == []
    assert failures(with_floors(GROUND, FIRST, replace(MUMTY, outline=Rect(0, 30, 20, 30.4)))) == ["Mumty area"]
    assert failures(with_floors(GROUND, FIRST, replace(MUMTY, height=10.5))) == ["Mumty height"]


def test_mumty_may_hold_one_room_and_one_washroom_but_no_kitchen():
    room = MUMTY.rooms[0]
    wash = Room("Roof bath", "bathroom", Rect(12, 30, 5, 5))
    second = Room("Extra room", "habitable", Rect(0, 42, 12, 12))
    kitchen = Room("Roof kitchen", "kitchen", Rect(12, 36, 5, 9))
    def roof(*rooms):
        return with_floors(GROUND, FIRST, replace(MUMTY, rooms=list(rooms)))
    assert failures(roof(room, wash)) == []
    assert failures(roof(room, second)) == ["Mumty rooms"]
    assert failures(roof(room, kitchen)) == ["Mumty kitchens"]


@pytest.mark.parametrize("room", [
    Room("R", "habitable", Rect(0, 10, 9, 11)),               # 99 sq ft
    Room("R", "habitable", Rect(0, 10, 8, 20)),               # 8 ft wide
    Room("R", "habitable", Rect(0, 10, 12, 12), height=8.9),  # low ceiling
    Room("R", "kitchen", Rect(0, 10, 5, 8.9)),                # 44.5 sq ft
    Room("R", "bathroom", Rect(0, 10, 3, 7.9)),               # 23.7 sq ft
])
def test_small_rooms_fail(room):
    assert failures(with_floors(replace(GROUND, rooms=[room]))) == ["R, ground"]


def test_drawing_mistakes_fail():
    a = Room("A", "habitable", Rect(0, 10, 12, 12))
    b = Room("B", "habitable", Rect(11, 10, 12, 12))
    outside = Room("C", "other", Rect(30, 10, 10, 10))
    assert failures(with_floors(replace(GROUND, rooms=[a, b]))) == ["A and B, ground"]
    assert failures(with_floors(replace(GROUND, rooms=[outside]))) == ["C, ground"]


def test_missing_ground_floor_is_rejected():
    with pytest.raises(ValueError):
        Plan(35, 70, floors=[FIRST])


def test_demo_rules_are_flagged_in_the_report():
    report = check_plan(GOOD, load_rules("placeholder_society.json"))
    assert "DEMO RULES" in str(report)
