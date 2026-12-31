# Plotwise

Generates floor plans for residential and commercial plots that follow the
building rules of the plot's housing society or authority.

> Output is a preliminary design aid, not an approved drawing. A licensed
> architect and the society's own review are still required.

## Status

- Phase 1, geometry core: done (plot polygon, setbacks, buildable envelope).
- Phase 2, rules engine: working for houses in CDA sectors. It picks the right
  row of the rules for a plot and checks a plan, citing the clause for each rule.
- Phase 3, room placement: working in four styles. It places a two-storey
  family house on plots with at least 29.75 x 42.75 ft of buildable area (47 ft deep for `lounge_hub`,
  25 x 37.5 ft for `compact`), then
  checks it against the rules and for daylight, doors and stacked stairs.
- Phase 4, web app: a first screen that runs on your own computer. It is not online yet.

## Rules covered

| File | Covers | Source |
| --- | --- | --- |
| `cda_islamabad.json` | Houses in CDA sectors only | ICT Building Control Regulations 2020, amended by S.R.O. 1074(I)/2023 |
| `placeholder_society.json` | Nothing, demo numbers | None. Copy it to add a new authority |

Amendments after August 2023 have not been checked. Private housing schemes,
unplanned land and farm houses follow different tables that are not entered yet.

## Open the app on Windows

Double-click `start_app.bat`. The first start installs what the app needs, so it
takes a few minutes and needs internet. Then the app opens in your browser. Keep the black window
open while you use the app, and close it to stop.

It needs Python 3.11 or newer from [python.org](https://www.python.org/downloads/).

## Setup by hand

```
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

## Run

```
python -m streamlit run app.py    # opens the app in your browser
python run_demo.py            # places the rooms, prints the checks, saves output.png
python -m pytest              # runs the tests
```

To try another house, change the plot size and `WANTED` at the top of
`run_demo.py`. There are four styles:

- `lounge_hub`: the main door opens into a TV lounge that leads to the kitchen,
  dining and two bedrooms, on both floors. Always 4 bedrooms.
- `typical`: one bedroom downstairs, a TV lounge and a dining room upstairs.
  3 or 4 bedrooms.
- `bedrooms_upstairs`: every bedroom upstairs, 3 or 4. With 3, the extra room can be
  called anything (`spare_room="Prayer room"`).

- `compact`: for narrow plots of about 5 marla, such as 25 x 50 ft. One bedroom
  downstairs, two upstairs, a TV lounge on both floors, always 3 bedrooms. The stair
  tower holds a roof room with a washroom when its size limit allows (it does on 25 x 50 ft).

### Letting people choose

Without any choice, `RoomList` gives the general design. On top of a style, set:

- `homes=2`: a family on each floor, each with its own kitchen and front door
  (`compact` up to 33.5 ft wide, `typical` from 33.5 ft of buildable width). CDA allows
  two homes only on plots of 488 sq yd or more that Schedule-I lists for two
  (clause 4.1.6), so on smaller plots the checker reports a broken rule.
- `stairs` (`compact` only): `inside`, `by_door` (beside the main door, so a
  partition can split the house later) or `own_door` (a separate door from the porch).
  They always stay inside the building: clause 2.12.3 does not allow the main
  stairs in the setback.
- `roof_room=False` (`compact` only): no room on the roof.
- `uses`: rename rooms, such as `(("first", "Dining room", "Prayer room"),)`.
- `sizes`: move inside walls, in order, such as `(("ground", "Kitchen", "front", 2),)`
  for a kitchen 2 ft longer towards the road. The rooms across the wall give the space.
  Walls beside the stairs and air well stay, and a move that breaks a rule, darkens a
  room or leaves no space for a door is refused with the reason. So in the styles
  `typical` and `bedrooms_upstairs` the ground floor kitchen cannot change size on plots of 35 ft width or more.

No style fits plots under 25 ft wide, or 25 x 45 ft, yet.

## Structure

- `app.py`: the screen; it only asks, shows and explains, the engine does the work
- `engine/`: the code
  - `geometry.py`, `rules.py`, `plan.py`: the plot, the rules, and what a plan is
  - `layout.py`: places the rooms
  - `checker.py`: checks a plan against the authority's rules
  - `room_uses.py`: lets the family change what a room is used for
  - `room_sizes.py`: lets the family move inside walls
  - `design_check.py`: checks daylight, doors and stairs (good practice, not law)
  - `drawing.py`: saves the pictures
- `rules/`: one JSON file per authority; no rule value is written in the code
- `tests/`: pytest tests
