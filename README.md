# Plotwise

Generates floor plans for residential and commercial plots that follow the
building rules of the plot's housing society or authority.

> Output is a preliminary design aid, not an approved drawing. A licensed
> architect and the society's own review are still required.

## Status

- Phase 1, geometry core: done (plot polygon, setbacks, buildable envelope).
- Phase 2, rules engine: working for houses in CDA sectors. It picks the right
  row of the rules for a plot and checks a plan, citing the clause for each rule.
- Phase 3, room placement: working in three styles. It places a two-storey
  family house on plots with at least 29.75 x 42.75 ft of buildable area (47 ft deep for `lounge_hub`), then
  checks it against the rules and for daylight, doors and stacked stairs.

## Rules covered

| File | Covers | Source |
| --- | --- | --- |
| `cda_islamabad.json` | Houses in CDA sectors only | ICT Building Control Regulations 2020, amended by S.R.O. 1074(I)/2023 |
| `placeholder_society.json` | Nothing, demo numbers | None. Copy it to add a new authority |

Amendments after August 2023 have not been checked. Private housing schemes,
unplanned land and farm houses follow different tables that are not entered yet.

## Setup

```
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

## Run

```
python run_demo.py            # places the rooms, prints the checks, saves output.png
python -m pytest              # runs the tests
```

To try another house, change the plot size and `WANTED` at the top of
`run_demo.py`. There are three styles:

- `lounge_hub`: the main door opens into a TV lounge that leads to the kitchen,
  dining and two bedrooms, on both floors. Always 4 bedrooms.
- `typical`: one bedroom downstairs, a TV lounge and a dining room upstairs.
  3 or 4 bedrooms.
- `bedrooms_upstairs`: every bedroom upstairs, 3 or 4. With 3, the extra room can be
  called anything (`spare_room="Prayer room"`).

No style fits 25 ft wide plots yet.

## Structure

- `engine/`: the code
  - `geometry.py`, `rules.py`, `plan.py`: the plot, the rules, and what a plan is
  - `layout.py`: places the rooms
  - `checker.py`: checks a plan against the authority's rules
  - `design_check.py`: checks daylight, doors and stairs (good practice, not law)
  - `drawing.py`: saves the pictures
- `rules/`: one JSON file per authority; no rule value is written in the code
- `tests/`: pytest tests
