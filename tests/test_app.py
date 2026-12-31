"""Use the screen the way a person does, without a browser."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import STYLES, side_1_for
from engine.rules import get_setbacks, load_rules

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def app():
    screen = AppTest.from_file(APP, default_timeout=60).run()
    assert not screen.exception
    return screen


def pick(items, label):
    return next(i for i in items if i.label.startswith(label))


def own_size(app, width, depth):
    pick(app.selectbox, "Plot size").select("My own size").run()
    pick(app.number_input, "Width").set_value(width)
    pick(app.number_input, "Depth").set_value(depth).run()
    assert not app.exception


def test_opens_with_a_house_that_passes(app):
    assert "passes all" in app.success[0].value
    assert [t.label for t in app.tabs] == ["Ground floor", "First floor", "Roof"]
    assert "not an approved drawing" in app.caption[-1].value


BIG = ["lounge_hub", "typical", "bedrooms_upstairs"]


def styles(app):
    names = {label: key for key, (label, _) in STYLES.items()}
    return [names[label] for label in pick(app.radio, "House style").options]


@pytest.mark.parametrize("size, expected", list(enumerate([["compact"], [*BIG, "compact"], BIG, BIG, BIG, BIG])))
def test_every_listed_size_and_style_gives_a_passing_house(app, size, expected):
    pick(app.selectbox, "Plot size").select_index(size).run()
    assert styles(app) == expected
    for style in expected:
        pick(app.radio, "House style").set_value(style).run()
        assert not app.exception and "passes all" in app.success[0].value


def test_bedrooms_and_extra_room_are_asked_only_when_there_is_a_choice(app):
    assert not [r for r in app.radio if r.label == "Bedrooms"]
    pick(app.radio, "House style").set_value("bedrooms_upstairs").run()
    pick(app.radio, "Bedrooms").set_value(4).run()
    assert not app.exception


def test_rooms_can_be_changed_and_set_back(app):
    pick(app.radio, "House style").set_value("bedrooms_upstairs").run()
    pick(app.selectbox, "Study").select("Bedroom").run()
    pick(app.selectbox, "Family lounge").select("Prayer room").run()
    assert not app.exception and "passes all" in app.success[0].value
    pick(app.button, "Back to the general design").click().run()
    assert not app.exception
    assert (pick(app.selectbox, "Study").value, pick(app.selectbox, "Family lounge").value) == ("Study", "Family lounge")


def test_two_families_on_a_small_plot_are_shown_with_the_broken_rule(app):
    pick(app.selectbox, "Plot size").select_index(0).run()
    pick(app.radio, "Who will live here").set_value(2).run()
    assert "allows only one home" in app.warning[0].value
    assert "breaks 1 of" in app.error[0].value and "Separate homes" in app.error[0].value
    pick(app.radio, "Stairs").set_value("by_door").run()
    assert not app.exception and not app.success


def test_two_families_on_a_big_plot_pass(app):
    pick(app.selectbox, "Plot size").select_index(4).run()
    pick(app.radio, "Who will live here").set_value(2).run()
    assert styles(app) == ["typical"]
    assert "passes all" in app.success[0].value and not app.warning


def test_roof_room_can_be_left_out(app):
    pick(app.selectbox, "Plot size").select_index(0).run()
    pick(app.checkbox, "Build a room").uncheck().run()
    assert not app.exception and "passes all" in app.success[0].value
    assert not [s for s in app.selectbox if s.label == "Roof room"]


def test_house_type_is_asked_when_two_fit(app):
    assert not [r for r in app.radio if r.label == "House type"]
    own_size(app, 40.0, 80.0)
    pick(app.radio, "House type").set_value("semi_detached").run()
    assert not app.exception and app.success


def test_side_question_appears_only_when_the_gaps_differ(app):
    assert not [r for r in app.radio if r.label.startswith("Side with")]
    own_size(app, 60.0, 90.0)
    side = pick(app.radio, "Side with the smaller gap (5 ft; the other gets 10 ft)")
    side.set_value("right").run()
    assert not app.exception and app.success


@pytest.mark.parametrize("small_side", ["left", "right"])
def test_smaller_gap_lands_on_the_side_chosen(small_side):
    uneven = [c for c in load_rules("cda_islamabad.json")["categories"]
              if c["setbacks_ft"]["side_1"] != c["setbacks_ft"]["side_2"]]
    assert len(uneven) >= 3
    for category in uneven:
        gaps = get_setbacks(category, side_1_for(category, small_side))
        assert (gaps.left < gaps.right) == (small_side == "left"), category["id"]


def test_too_small_plot_is_explained(app):
    own_size(app, 20.0, 45.0)
    assert "No style fits this size yet" in app.warning[0].value and not app.success


def test_changing_to_a_small_plot_moves_to_a_style_that_fits(app):
    pick(app.radio, "House style").set_value("bedrooms_upstairs").run()
    own_size(app, 25.0, 50.0)
    assert styles(app) == ["compact"] and "passes all" in app.success[0].value
    assert any("do not suit this plot size: Lounge in the centre" in c.value for c in app.caption)


def test_plot_outside_the_rules_is_explained(app):
    own_size(app, 35.0, 80.0)
    assert "no row for a 35 x 80 ft plot" in app.error[0].value


def test_a_room_can_be_resized_undone_and_reset(app):
    pick(app.selectbox, "Room to change").select_index(3).run()   # the kitchen
    assert "**Kitchen** is now 8'6\" x 7'" in [m.value for m in app.markdown][-2]
    slider = pick(app.select_slider, "Length, moving the wall on the road side")
    slider.set_value(2.0).run()
    assert not app.exception and "passes all" in app.success[0].value
    changed = app.markdown[-1].value if "Changed" in app.markdown[-1].value else app.markdown[-2].value
    assert "Kitchen: 8'6\" x 7', now 8'6\" x 9'" in changed and "Drawing and dining: 18'9\" x 11'9\", now" in changed
    assert pick(app.selectbox, "Room to change").value == ("ground", "Kitchen")
    pick(app.select_slider, "Width").set_value(-0.5).run()
    pick(app.button, "Undo last change").click().run()
    assert any("Kitchen** is now 8'6\" x 9'" in m.value for m in app.markdown)
    pick(app.button, "Back to the general sizes").click().run()
    assert not app.exception and not any("Changed from" in m.value for m in app.markdown)


def test_sizes_follow_new_uses_and_stay_with_their_house(app):
    pick(app.selectbox, "Drawing and dining").select("Library").run()
    pick(app.selectbox, "Room to change").select_index(3).run()
    pick(app.select_slider, "Length").set_value(1.0).run()
    assert not app.exception and any("Ground floor, Library: " in m.value for m in app.markdown)
    pick(app.radio, "House style").set_value("typical").run()
    assert not app.exception and not any("Changed from" in m.value for m in app.markdown)
    pick(app.radio, "House style").set_value("lounge_hub").run()
    assert not app.exception and any("Changed from" in m.value for m in app.markdown)
