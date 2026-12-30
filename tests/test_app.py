"""Use the screen the way a person does, without a browser."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import side_1_for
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


@pytest.mark.parametrize("size", range(5))
def test_every_listed_size_and_style_gives_a_passing_house(app, size):
    pick(app.selectbox, "Plot size").select_index(size).run()
    for style in ("lounge_hub", "typical", "bedrooms_upstairs"):
        pick(app.radio, "House style").set_value(style).run()
        assert not app.exception and "passes all" in app.success[0].value


def test_bedrooms_and_extra_room_are_asked_only_when_there_is_a_choice(app):
    assert not [r for r in app.radio if r.label == "Bedrooms"]
    pick(app.radio, "House style").set_value("bedrooms_upstairs").run()
    pick(app.selectbox, "Use the extra room").select("Prayer room").run()
    pick(app.radio, "Bedrooms").set_value(4).run()
    assert not app.exception
    assert not [s for s in app.selectbox if s.label.startswith("Use the extra room")]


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


def test_narrow_plot_is_explained(app):
    own_size(app, 25.0, 50.0)
    assert "does not fit" in app.warning[0].value and not app.success
    assert any("No style fits this size yet" in m.value for m in app.markdown)


def test_shallow_plot_is_pointed_to_the_styles_that_fit(app):
    own_size(app, 30.0, 56.0)
    assert any("These styles do fit: Bedroom downstairs" in m.value for m in app.markdown)


def test_plot_outside_the_rules_is_explained(app):
    own_size(app, 35.0, 80.0)
    assert "no row for a 35 x 80 ft plot" in app.error[0].value
