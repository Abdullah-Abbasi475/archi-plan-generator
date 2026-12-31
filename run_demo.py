"""Demo: place the rooms of a family house on a plot, check it, and draw it."""

from engine.checker import check_plan
from engine.design_check import check_design
from engine.drawing import draw_plan
from engine.layout import LayoutError, RoomList, generate_house
from engine.rules import RulesError, load_rules

RULES_FILE = "cda_islamabad.json"
PLOT_WIDTH = 30    # feet, along the road
PLOT_DEPTH = 60    # feet
HOUSE_TYPE = None  # or "terraced", "semi_detached", "detached" when more than one fits
# Or style="typical" or "bedrooms_upstairs", with 3 or 4 bedrooms,
# or style="compact" with 3 bedrooms for a plot such as 25 x 50.
WANTED = RoomList(bedrooms=4, style="lounge_hub")


def main():
    rules = load_rules(RULES_FILE)
    try:
        plan = generate_house(PLOT_WIDTH, PLOT_DEPTH, rules, HOUSE_TYPE, wanted=WANTED)
    except (RulesError, LayoutError) as error:
        print(error)
        return

    marlas = PLOT_WIDTH * PLOT_DEPTH / rules["area_units"]["marla_sq_ft"]
    title = f"{PLOT_WIDTH} x {PLOT_DEPTH} ft plot ({marlas:.1f} marla), {WANTED.bedrooms} bedrooms"
    print(title)
    print()
    print(check_plan(plan, rules, HOUSE_TYPE))
    print()
    print("Good-design checks (common sense, not law):")
    for r in check_design(plan):
        print(f"[{'PASS' if r.passed else 'FAIL'}] {r.rule}: {r.detail}")

    draw_plan(plan, "output.png", title=title, verified=rules["verified"])
    print("\nSaved drawing to output.png")


if __name__ == "__main__":
    main()
