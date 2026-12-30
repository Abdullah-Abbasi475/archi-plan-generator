import pytest

from engine.geometry import Setbacks
from engine.rules import RulesError, find_category, get_setbacks, load_rules, mumty_max_area

CDA = load_rules("cda_islamabad.json")

# Typed separately from the JSON, reading Schedule-I on gazette page 2539(115):
# width, depth, house type, expected row, front, side 1, side 2, rear
SCHEDULE_I = [
    (25, 50, "terraced", "A1", 5, 0, 0, 5),
    (30, 60, "terraced", "A2", 6, 0, 0, 6),
    (35, 70, "terraced", "A3", 10, 0, 0, 8),
    (40, 80, "terraced", "A4", 10, 0, 4, 10),
    (40, 80, "semi_detached", "B1", 10, 0, 5, 10),
    (50, 90, "detached", "C1", 15, 5, 5, 10),
    (60, 90, "detached", "C2", 15, 10, 5, 10),
    (75, 120, "detached", "D1", 20, 10, 10, 10),
    (80, 135, "detached", "D2", 25, 10, 10, 10),
    (90, 135, "detached", "D3", 30, 10, 10, 10),
    (100, 180, "detached", "D4", 40, 15, 15, 10),
]


@pytest.mark.parametrize("width, depth, kind, row, front, side_1, side_2, rear", SCHEDULE_I)
def test_cda_schedule_i(width, depth, kind, row, front, side_1, side_2, rear):
    category = find_category(CDA, width, depth, kind)
    assert category["id"] == row
    assert get_setbacks(category) == Setbacks(front=front, rear=rear, left=side_1, right=side_2)
    assert category["max_storeys"] == 2
    assert category["max_height_ft"] == 30


def test_side_1_can_be_on_the_right():
    category = find_category(CDA, 40, 80, "terraced")
    assert get_setbacks(category, side_1="right") == Setbacks(front=10, rear=10, left=4, right=0)


def test_ambiguous_plot_asks_for_house_type():
    with pytest.raises(RulesError, match="terraced, semi_detached"):
        find_category(CDA, 40, 80)


def test_plot_outside_the_table_is_refused():
    # Exactly 10 marla (2722.5 sq ft) on a 35 ft front: the 30-35 ft row stops at 300 sq yd.
    with pytest.raises(RulesError, match="No CDA category"):
        find_category(CDA, 35, 2722.5 / 35)


def test_unknown_house_type_and_file_are_explained():
    with pytest.raises(RulesError, match="Unknown house type"):
        find_category(CDA, 35, 70, "castle")
    with pytest.raises(RulesError, match="cda_islamabad.json"):
        load_rules("nowhere.json")


def test_mumty_share():
    assert mumty_max_area(find_category(CDA, 35, 70), 1820) == pytest.approx(1820 / 3)
    assert mumty_max_area(find_category(CDA, 50, 90), 1000) == 250


def test_placeholder_is_marked_unverified():
    assert load_rules("placeholder_society.json")["verified"] is False
    assert CDA["verified"] is True
