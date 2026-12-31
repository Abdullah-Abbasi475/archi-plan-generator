"""The Plotwise screen: choose a plot and a style, see the house and its rule checks.

Run it with: python -m streamlit run app.py
Everything shown here is worked out by engine/. This file only asks, shows and explains.
"""

import re
from dataclasses import replace
from io import BytesIO

import streamlit as st

from engine.checker import Report, Result, check_plan, max_homes
from engine.design_check import check_design
from engine.drawing import draw_plan, feet_inches
from engine.layout import BEDROOM_CHOICES, STAIRS_CHOICES, LayoutError, RoomList, generate_house
from engine.plan import MUMTY, Plan, Room
from engine.room_sizes import Reach, add_change, open_walls, rooms_to_resize, wall_reach
from engine.room_uses import bedroom_count, uses_for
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
FAMILIES = {1: "One family uses the whole house", 2: "Two families, one on each floor"}
STAIRS = {
    "inside": ("Inside the house", "The stairs start from the middle of the home."),
    "by_door": ("Inside, beside the main door", "A partition by the stairs can separate the floors."),
    "own_door": ("With their own outside door", "The stairs have a separate door from the car porch."),
}

WALLS = {"left": "Width, moving the left wall", "right": "Width, moving the right wall",
         "front": "Length, moving the wall on the road side", "rear": "Length, moving the wall on the back side"}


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


@st.cache_data(max_entries=500, show_spinner="Measuring how far the walls can move...")
def reach(width: float, depth: float, house_type: str, side_1: str, wanted: RoomList,
          level: str, room: str, side: str) -> Reach:
    rules = load_rules(RULES_FILE)
    before = generate_house(width, depth, rules, house_type, side_1, replace(wanted, sizes=(), uses=()))
    return wall_reach(before, wanted.sizes, level, room, side, rules, house_type, side_1)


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


def floor_name(level: str) -> str:
    return "Roof" if level == MUMTY else f"{level.capitalize()} floor"


def ask_families(rules: dict, category: dict, width: float, depth: float) -> int:
    families = st.radio("Who will live here?", list(FAMILIES), format_func=FAMILIES.get)
    if families > max_homes(rules, category, width, depth):
        st.warning(f"{rules['authority']} allows only one home on this plot, and two kitchens with two separate "
                   "floors count as two homes. You can still see the design, but it breaks that rule.")
    return families


def ask_rooms(fitting: dict[str, list[str]], homes: int) -> RoomList:
    """Offer only the styles and stairs that fit this plot."""
    style = st.radio("House style", list(fitting), format_func=lambda s: STYLES[s][0],
                     captions=[STYLES[s][1] for s in fitting])
    if len(fitting) < len(STYLES):
        hidden = ", ".join(STYLES[s][0] for s in STYLES if s not in fitting)
        reason = "this plot size" if homes == 1 else "this plot size or two families"
        st.caption(f"Not shown, because they do not suit {reason}: {hidden}.")
    choices = BEDROOM_CHOICES[style]
    if len(choices) == 1:
        bedrooms = choices[0]
        st.caption(f"This style comes with {bedrooms} bedrooms. You can change the rooms below.")
    else:
        bedrooms = st.radio("Bedrooms", choices, horizontal=True)
    stairs = fitting[style][0]
    if len(fitting[style]) > 1:
        stairs = st.radio("Stairs", fitting[style], format_func=lambda s: STAIRS[s][0],
                          captions=[STAIRS[s][1] for s in fitting[style]])
    return RoomList(bedrooms, style, homes=homes, stairs=stairs)


def forget_room_choices() -> None:
    for key in [k for k in st.session_state if str(k).startswith("use|")]:
        del st.session_state[key]


def ask_uses(plan: Plan, wanted: RoomList) -> RoomList:
    """Let people change what each room is for. Leaving it alone gives the general design."""
    # A new house style has other rooms, so its questions must start fresh.
    house = f"use|{wanted.style}|{wanted.bedrooms}|{wanted.homes}|{wanted.stairs}"
    changes, level_shown = [], None
    with st.expander("Choose what each room is used for (optional)"):
        st.caption("Leave this alone for our general design, which suits most families. "
                   "This changes only the use of a room, not its size.")
        roof_room = True
        if any(r.name == "Roof room" for f in plan.floors for r in f.rooms):
            roof_room = st.checkbox("Build a room with a washroom on the roof", True, key=f"{house}|roof")
        for (level, room), uses in uses_for(plan).items():
            if level == MUMTY and not roof_room:
                continue
            if level != level_shown:
                st.markdown(f"**{floor_name(level)}**")
                level_shown = level
            use = st.selectbox(room, uses, key=f"{house}|{level}|{room}")
            if use != room:
                changes.append((level, room, use))
        st.button("Back to the general design", on_click=forget_room_choices)
    return replace(wanted, roof_room=roof_room, uses=tuple(changes))


def set_sizes(house: str, sizes: tuple) -> None:
    st.session_state[house] = sizes


def move_wall(house: str, sizes: tuple, wall: tuple[str, str, str], slider: str) -> None:
    set_sizes(house, add_change(sizes, (*wall, st.session_state[slider])))


def size_text(room: Room) -> str:
    return f"{feet_inches(room.rect.width)} x {feet_inches(room.rect.depth)}"


def ask_sizes(width: float, depth: float, rules: dict, house_type: str, side_1: str, wanted: RoomList) -> RoomList:
    """Let people move the inside walls of one room at a time."""
    def build(wanted: RoomList) -> Plan:
        return generate_house(width, depth, rules, house_type, side_1, wanted)

    # Every house remembers its own walls, so a move never lands on a plan it was not made for.
    house = f"sizes|{width}|{depth}|{house_type}|{side_1}|{replace(wanted, uses=(), sizes=())}"
    sizes = st.session_state.get(house, ())
    original, plain = build(wanted), build(replace(wanted, uses=()))
    # The engine knows a room by its first name; people see the use they chose.
    shown = {(f.level, a.name): b.name for f, g in zip(plain.floors, original.floors) for a, b in zip(f.rooms, g.rooms)}
    wanted = replace(wanted, sizes=sizes)
    current = build(replace(wanted, uses=()))
    now = {(f.level, r.name): r for f in current.floors for r in f.rooms}

    with st.expander("Make a room bigger or smaller (optional)"):
        st.caption("The outside of the house stays the same, so when one room grows, the room behind the wall shrinks. "
                   "Each slider stops where a building rule, a door or a window would no longer work.")
        rooms = rooms_to_resize(plain)
        level, room = st.selectbox("Room to change", rooms, key=f"{house}|room",
                                   format_func=lambda r: f"{floor_name(r[0])}: {shown[r]}")

        def rename(text: str) -> str:
            names = sorted((n for f, n in shown if f == level), key=len, reverse=True)
            return re.sub("|".join(map(re.escape, names)), lambda m: shown[level, m[0]], text)

        st.markdown(f"**{shown[level, room]}** is now {size_text(now[level, room])} (width x length).")
        stuck = []
        # A move can line a wall up with the stairs, so ask the house as it stands now.
        sides = open_walls(current, sizes, level, room)
        if not sides:
            st.caption("Its walls now line up with the stairs or the air well, so they must stay. Undo a change to free them.")
        for side in sides:
            wall = reach(width, depth, house_type, side_1, replace(wanted, uses=()), level, room, side)
            across = ", ".join(shown[level, n] for n in wall.neighbours)
            if len(wall.feet) == 1:
                stuck.append(f"{side} wall (shared with {across}): {rename(wall.why_not_bigger)}")
                continue
            # The name changes with every move, so the slider starts again from the new size.
            slider = f"{house}|{sizes}|{level}|{room}|{side}"
            labels = dict(zip(wall.feet, map(feet_inches, wall.sizes)))
            st.select_slider(f"{WALLS[side]} (shared with {across})", wall.feet, 0.0, format_func=labels.get, key=slider,
                             on_change=move_wall, args=(house, sizes, (level, room, side), slider))
            st.caption(f"Smallest {labels[wall.feet[0]]}: any less and {rename(wall.why_not_smaller)}.  \n"
                       f"Biggest {labels[wall.feet[-1]]}: any more and {rename(wall.why_not_bigger)}.")
        if stuck:
            st.caption("No space to move:\n" + "\n".join(f"- {text}" for text in stuck))

        before = {(f.level, r.name): r for f in plain.floors for r in f.rooms}
        moved = [f"- {floor_name(k[0])}, {shown[k]}: {size_text(before[k])}, now {size_text(r)}"
                 for k, r in now.items() if size_text(r) != size_text(before[k])]
        if moved:
            st.markdown("**Changed from the general design**\n" + "\n".join(moved))
        undo, reset = st.columns(2)
        undo.button("Undo last change", disabled=not sizes, on_click=set_sizes, args=(house, sizes[:-1]))
        reset.button("Back to the general sizes", disabled=not sizes, on_click=set_sizes, args=(house, ()))
        st.caption("Walls beside the stairs and the air well stay in place, because those must line up on every "
                   "floor. After you move a wall, ask an engineer to check the beams: a wall upstairs may no "
                   "longer stand on one below.")
    return wanted


def styles_that_fit(width: float, depth: float, rules: dict, house_type: str, side_1: str,
                    homes: int) -> dict[str, list[str]]:
    """The styles that fit this plot, each with the kinds of stairs that fit."""
    fitting = {}
    for style in STYLES:
        for stairs in STAIRS_CHOICES.get((style, homes), ()):
            wanted = RoomList(BEDROOM_CHOICES[style][0], style, homes=homes, stairs=stairs)
            try:
                generate_house(width, depth, rules, house_type, side_1, wanted)
            except LayoutError:
                continue
            fitting.setdefault(style, []).append(stairs)
    return fitting


def show_checks(results: list[Result], source_name: str) -> None:
    st.dataframe(
        [{"Result": "✅ Pass" if r.passed else "❌ Fail", "Check": r.rule, "Found": r.detail, source_name: r.clause}
         for r in sorted(results, key=lambda r: r.passed)],
        hide_index=True, width="stretch")


def show_house(title: str, report: Report, comfort: list[Result], floors: dict[str, bytes], sheet: bytes) -> None:
    failed = [r for r in report.results if not r.passed]
    if failed:
        st.error(f"This design breaks {len(failed)} of the {len(report.results)} {report.authority} checks: "
                 f"{'; '.join(f'{r.rule} ({r.detail})' for r in failed)}. Do not use it as it is.")
    else:
        st.success(f"This design passes all {len(report.results)} {report.authority} checks the app can do.")
    if not report.verified:
        st.warning("These are demo rules, not real ones.")
    problems = [r for r in comfort if not r.passed]
    if problems:
        st.warning(f"{len(problems)} comfort checks need a look. See the list below.")

    names = [floor_name(level) for level in floors]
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
            homes = ask_families(rules, category, width, depth)
            fitting = styles_that_fit(width, depth, rules, category["house_type"], side_1, homes)
            if fitting:
                wanted = ask_rooms(fitting, homes)
                plan = generate_house(width, depth, rules, category["house_type"], side_1, wanted)
                wanted = ask_uses(plan, wanted)
                wanted = ask_sizes(width, depth, rules, category["house_type"], side_1, wanted)
                bedrooms = bedroom_count(generate_house(width, depth, rules, category["house_type"], side_1, wanted))

    with answer:
        if not matches:
            st.error(f"The {rules['authority']} table has no row for a {width:g} x {depth:g} ft plot, so the app "
                     "cannot say what is allowed there. Check the size, or ask the authority which rules apply.")
        elif not fitting:
            st.warning(f"No {'two-family ' if homes == 2 else ''}style fits this size yet. That is a limit of the app's designs, not a "
                       f"{rules['authority']} ban on building there.")
        else:
            house_type = category["house_type"]
            title = f"{width:g} x {depth:g} ft plot ({marlas(width, depth, rules):.1f} marla), {bedrooms} bedroom{'s' * (bedrooms != 1)}"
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
