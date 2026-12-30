"""Demo: find the CDA rules for a plot, draw the buildable area, check a sample plan."""

from engine.checker import check_plan
from engine.drawing import draw_plot
from engine.geometry import buildable_envelope, make_plot
from engine.plan import Floor, Plan, Rect, Room
from engine.rules import RulesError, find_category, get_setbacks, load_rules, mumty_max_area, smallest_room_width

RULES_FILE = "cda_islamabad.json"
PLOT_WIDTH = 35    # feet, along the road
PLOT_DEPTH = 70    # feet
HOUSE_TYPE = None  # or "terraced", "semi_detached", "detached" when more than one fits


def sample_plan() -> Plan:
    """A small hand-made plan for a 35 x 70 ft plot, to show the checker working."""
    block = Rect(0, 10, 35, 52)
    ground = [Room("Lounge", "habitable", Rect(0, 10, 20, 18)),
              Room("Kitchen", "kitchen", Rect(20, 10, 15, 10)),
              Room("Bedroom 1", "habitable", Rect(0, 28, 14, 14)),
              Room("Bathroom 1", "bathroom", Rect(14, 28, 6, 8))]
    first = [Room("Bedroom 2", "habitable", Rect(0, 10, 14, 14)),
             Room("Bathroom 2", "bathroom", Rect(14, 10, 6, 8))]
    roof = [Room("Roof room", "habitable", Rect(0, 30, 12, 12), height=9)]
    return Plan(PLOT_WIDTH, PLOT_DEPTH, plinth=2, porch_area=180, floors=[
        Floor("ground", block, 11, ground),
        Floor("first", block, 11, first),
        Floor("mumty", Rect(0, 30, 17, 25), 10, roof),
    ])


def main():
    rules = load_rules(RULES_FILE)
    try:
        category = find_category(rules, PLOT_WIDTH, PLOT_DEPTH, HOUSE_TYPE)
    except RulesError as error:
        print(error)
        return

    setbacks = get_setbacks(category)
    plot = make_plot(PLOT_WIDTH, PLOT_DEPTH)
    envelope = buildable_envelope(PLOT_WIDTH, PLOT_DEPTH, setbacks, smallest_room_width(rules))

    marlas = plot.area / rules["area_units"]["marla_sq_ft"]
    print(f"Plot: {PLOT_WIDTH} x {PLOT_DEPTH} ft = {plot.area:.0f} sq ft = {marlas:.1f} marla")
    print(f"Rules: {rules['authority']} category {category['id']}, {category['house_type']}")
    if envelope is None:
        print("No useful buildable area is left after the setbacks.")
    else:
        print(f"Setbacks: front {setbacks.front}, rear {setbacks.rear}, left {setbacks.left}, right {setbacks.right} ft")
        print(f"Buildable per floor: {envelope.area:.0f} sq ft, up to {category['max_storeys']} storeys")
        print(f"Mumty on the roof: up to {mumty_max_area(category, envelope.area):.0f} sq ft")

    draw_plot(plot, envelope, "output.png", title=f"{PLOT_WIDTH} x {PLOT_DEPTH} ft plot", verified=rules["verified"])
    print("Saved drawing to output.png")

    if (PLOT_WIDTH, PLOT_DEPTH) == (35, 70):  # the sample plan only fits this plot
        print()
        print(check_plan(sample_plan(), rules, HOUSE_TYPE))


if __name__ == "__main__":
    main()
