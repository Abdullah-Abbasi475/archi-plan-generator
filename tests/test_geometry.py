import pytest

from engine.geometry import Setbacks, buildable_envelope, make_plot


def test_plot_area():
    assert make_plot(30, 60).area == 1800


def test_envelope_area_by_hand():
    # Plot 30 x 60. Width left for building: 30 - 3 - 3 = 24.
    # Depth left for building: 60 - 10 - 5 = 45. Area = 24 * 45 = 1080.
    env = buildable_envelope(30, 60, Setbacks(front=10, rear=5, left=3, right=3))
    assert env.area == 1080
    assert env.bounds == (3, 10, 27, 55)  # (min_x, min_y, max_x, max_y)


def test_zero_setbacks_gives_whole_plot():
    env = buildable_envelope(30, 60, Setbacks(0, 0, 0, 0))
    assert env.area == 1800


def test_setbacks_too_big_gives_none():
    assert buildable_envelope(20, 40, Setbacks(front=20, rear=20, left=0, right=0)) is None


def test_negative_setback_rejected():
    with pytest.raises(ValueError):
        Setbacks(front=-1, rear=0, left=0, right=0)


def test_invalid_plot_rejected():
    with pytest.raises(ValueError):
        make_plot(0, 60)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "30", None, True])
def test_non_numbers_rejected(bad):
    with pytest.raises(ValueError):
        make_plot(bad, 60)


def test_sliver_is_not_buildable():
    # 7 ft wide plot minus 3 + 3 leaves a 1 ft strip.
    thin = Setbacks(front=10, rear=5, left=3, right=3)
    assert buildable_envelope(7, 60, thin).area == 45
    assert buildable_envelope(7, 60, thin, min_width=8.5) is None
