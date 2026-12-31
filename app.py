"""The Plotwise screen: choose a plot and a style, see the house and its rule checks.

Run it with: python -m streamlit run app.py
Everything shown here is worked out by engine/. This file only asks, shows and explains.
"""

from io import BytesIO

import streamlit as st

from engine.checker import Report, Result, check_plan
from engine.design_check import check_design
from engine.drawing import draw_plan
from engine.layout import BEDROOM_CHOICES, LayoutError, RoomList, generate_house
from engine.plan import MUMTY
from engine.rules import SQ_FT_PER_SQ_YD, RulesError, load_rules, matching_categories

RULES_FILE = "cda_islamabad.json"
SIZES = [(25, 50), (30, 60), (35, 70), (40, 80), (50, 90), (60, 90)]  # feet: width along the road, depth
FIRST_CHOICE = 1  # 30 x 60 ft
OWN_SIZE = "My own size"

STYLES = {
    "lounge_hub": ("Lounge in the centre", "The main door opens into the TV lounge. Every room leads off it, on both floors."),
    "typical": ("Bedroom downstairs", "One bedroom on the ground floor. TV lounge and dining upstairs."),
    "bedrooms_upstairs": ("All bedrooms upstairs", "Guests and family downstairs, every bedroom upstairs."),
    "compact": ("Small plot house", "For narrow plots of about 5 marla. One bedroom downstairs, two upstairs, "
                "and a room with a washroom on the roof where the rules allow it."),
}
HOUSE_TYPES = {
    "terraced": "Terraced: neighbours touch it on both sides",
    "semi_detached": "Semi-detached: a neighbour touches it on one side",
    "detached": "Detached: open space on every side",
}
SPARE_ROOMS = ["Study", "Prayer room", "Home office", "Play room"]


def marlas(width: float, depth: float, rules: dict) -> float:
    return width * depth / rules["area_units"]["marla_sq_ft"]


@st.cache_data(max_entries=50, show_spinner="Drawing your house...")
def design(width: float, depth: float, house_type: str, side_1: str, wanted: RoomList,
           title: str) -> tuple[Report, list[Result], dict[str, bytes], bytes]:
    """Return the rule report, the design checks, a picture of each floor, and one of all floors."""
    rules = load_rules(RULES_FILE)
    plan = generate_house(width, depth, rules, house_type, side_1, wanted)

    def picture(level: str | None = None) -> bytes:
        png = BytesIO()
        draw_plan(plan, png, title=title if level is None else "", verified=rules["verified"], level=level)
        return png.getvalue()

    floors = {f.level: picture(f.level) for f in plan.floors}
    return check_plan(plan, rules, house_type, side_1), check_design(plan), floors, picture()


def ask_plot(rules: dict) -> tuple[float, float]:
    names = {f"{w} x {d} ft ({marlas(w, d, rules):.1f} marla)": (w, d) for w, d in SIZES}
    choice = st.selectbox("Plot size", [*names, OWN_SIZE], index=FIRST_CHOICE)
    if choice != OWN_SIZE:
        return names[choice]
    left, right = st.columns(2)
    width = left.number_input("Width along the road (ft)", 10.0, 300.0, 30.0, 1.0, format="%g")
    depth = right.number_input("Depth (ft)", 10.0, 500.0, 60.0, 1.0, format="%g")
    st.caption(f"{width * depth:,.0f} sq ft, {width * depth / SQ_FT_PER_SQ_YD:,.0f} sq yd, "
               f"{marlas(width, depth, rules):.1f} marla (one CDA marla is "
               f"{rules['area_units']['marla_sq_ft']:g} sq ft)")
    return width, depth


def ask_category(matches: list[dict]) -> dict:
    """Ask for the house type only when the rules allow more than one here."""
    if len(matches) == 1:
        st.caption(f"House type for this plot: {HOUSE_TYPES[matches[0]['house_type']]}.")
        return matches[0]
    by_type = {c["house_type"]: c for c in matches}
    return by_type[st.radio("House type", list(by_type), format_func=HOUSE_TYPES.get)]


def side_1_for(category: dict, small_side: str) -> str:
    """The engine wants the side of "side_1", which is the larger gap in some rows of the rules."""
    gaps = category["setbacks_ft"]
    if gaps["side_1"] <= gaps["side_2"]:
        return small_side
    return "right" if small_side == "left" else "left"


def ask_side(category: dict) -> str:
    """Ask which side has the smaller gap, if the rules make the two sides different."""
    gaps = category["setbacks_ft"]
    if gaps["side_1"] == gaps["side_2"]:
        return "left"
    small, large = sorted((gaps["side_1"], gaps["side_2"]))
    small_side = st.radio(
        f"Side with the smaller gap ({small:g} ft; the other gets {large:g} ft)", ["left", "right"],
        format_func=str.capitalize, horizontal=True,
        help="Stand on the road and face the plot. CDA wants the smaller gap on the south or west side.")
    return side_1_for(category, small_side)


def ask_rooms(fitting: list[str]) -> RoomList:
    """Offer only the styles that fit this plot."""
    style = st.radio("House style", fitting, format_func=lambda s: STYLES[s][0],
                     captions=[STYLES[s][1] for s in fitting])
    if len(fitting) < len(STYLES):
        hidden = ", ".join(STYLES[s][0] for s in STYLES if s not in fitting)
        st.caption(f"Not shown, because they do not suit this plot size: {hidden}.")
    choices = BEDROOM_CHOICES[style]
    if len(choices) == 1:
        bedrooms = choices[0]
        st.caption(f"This style always has {bedrooms} bedrooms.")
    else:
        bedrooms = st.radio("Bedrooms", choices, horizontal=True)
    spare = SPARE_ROOMS[0]
    if style == "bedrooms_upstairs" and bedrooms == 3:
        spare = st.selectbox("Use the extra room upstairs as", SPARE_ROOMS)
    return RoomList(bedrooms, style, spare)


def styles_that_fit(width: float, depth: float, rules: dict, house_type: str, side_1: str) -> list[str]:
    fitting = []
    for style in STYLES:
        try:
            generate_house(width, depth, rules, house_type, side_1, RoomList(BEDROOM_CHOICES[style][0], style))
        except LayoutError:
            continue
        fitting.append(style)
    return fitting


def show_checks(results: list[Result], source_name: str) -> None:
    st.dataframe(
        [{"Result": "✅ Pass" if r.passed else "❌ Fail", "Check": r.rule, "Found": r.detail, source_name: r.clause}
         for r in sorted(results, key=lambda r: r.passed)],
        hide_index=True, width="stretch")


def show_house(title: str, report: Report, comfort: list[Result], floors: dict[str, bytes], sheet: bytes) -> None:
    failed = [r for r in report.results if not r.passed]
    if failed:
        st.error(f"This design breaks {len(failed)} of the {len(report.results)} {report.authority} checks. "
                 "Do not use it as it is.")
    else:
        st.success(f"This design passes all {len(report.results)} {report.authority} checks the app can do.")
    if not report.verified:
        st.warning("These are demo rules, not real ones.")
    problems = [r for r in comfort if not r.passed]
    if problems:
        st.warning(f"{len(problems)} comfort checks need a look. See the list below.")

    names = ["Roof" if level == MUMTY else f"{level.capitalize()} floor" for level in floors]
    for tab, name, picture in zip(st.tabs(names), names, floors.values()):
        # The empty column keeps the drawing from filling a big screen; on a phone it drops away.
        tab.columns([3, 1])[0].image(picture, caption=f"{name}. Blue is a window, brown is a door.", width="stretch")
    st.download_button("Download all floors as a picture", sheet, f"{title}.png", "image/png")

    with st.expander(f"{report.authority} rule checks ({len(report.results)})", expanded=bool(failed)):
        show_checks(report.results, "Rule book clause")
    with st.expander(f"Comfort checks: daylight, doors and stairs ({len(comfort)})", expanded=bool(problems)):
        show_checks(comfort, "Source")
    with st.expander(f"What the app cannot check yet ({len(report.not_checked)})"):
        st.markdown("\n".join(f"- {item}" for item in report.not_checked))


def main() -> None:
    st.set_page_config(page_title="Plotwise", page_icon="🏠", layout="wide")
    rules = load_rules(RULES_FILE)
    st.title("Plotwise")
    st.write(f"See a two-storey house on your plot, checked against the {rules['authority']} building rules.")
    questions, answer = st.columns([1, 2], gap="large")

    with questions:
        width, depth = ask_plot(rules)
        matches = matching_categories(rules, width, depth)
        if matches:
            category = ask_category(matches)
            side_1 = ask_side(category)
            fitting = styles_that_fit(width, depth, rules, category["house_type"], side_1)
            if fitting:
                wanted = ask_rooms(fitting)

    with answer:
        if not matches:
            st.error(f"The {rules['authority']} table has no row for a {width:g} x {depth:g} ft plot, so the app "
                     "cannot say what is allowed there. Check the size, or ask the authority which rules apply.")
        elif not fitting:
            st.warning("No style fits this size yet. That is a limit of the app's designs, not a "
                       f"{rules['authority']} ban on building there.")
        else:
            house_type = category["house_type"]
            title = f"{width:g} x {depth:g} ft plot ({marlas(width, depth, rules):.1f} marla), {wanted.bedrooms} bedrooms"
            try:
                show_house(title, *design(width, depth, house_type, side_1, wanted, title))
            except (LayoutError, RulesError) as error:
                st.error(str(error))

    st.divider()
    st.caption(f"Preliminary design aid, not an approved drawing. A licensed architect and {rules['authority']} must "
               f"review any real house. Rules: {rules['source']['document']}. {rules['source']['note']} "
               f"{rules['applies_to']}")


if __name__ == "__main__":
    main()
