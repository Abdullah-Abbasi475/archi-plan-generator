"""Quick demo: load rules, compute the buildable area for a plot, draw it."""

from engine.drawing import draw_plot
from engine.geometry import buildable_envelope, make_plot
from engine.rules import get_setbacks, load_rules

PLOT_WIDTH = 30   # feet (demo value)
PLOT_DEPTH = 60   # feet (demo value)
CATEGORY = "residential_demo"


def main():
    rules = load_rules("placeholder_society.json")
    setbacks = get_setbacks(rules, CATEGORY)

    plot = make_plot(PLOT_WIDTH, PLOT_DEPTH)
    envelope = buildable_envelope(PLOT_WIDTH, PLOT_DEPTH, setbacks)

    print(f"Plot area:      {plot.area:.1f} sq ft")
    if envelope is None:
        print("No buildable area: the setbacks use up the whole plot.")
    else:
        print(f"Buildable area: {envelope.area:.1f} sq ft")
        print(f"Ground coverage: {envelope.area / plot.area:.0%} of the plot")

    draw_plot(plot, envelope, "output.png", title=f"{PLOT_WIDTH} x {PLOT_DEPTH} ft plot")
    print("Saved drawing to output.png")


if __name__ == "__main__":
    main()
