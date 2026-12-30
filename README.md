# Plotwise

Generates floor plans for residential and commercial plots that follow the
building rules of the plot's housing society or authority.

> Output is a preliminary design aid, not an approved drawing. A licensed
> architect and the society's own review are still required.

## Status

- Phase 1, geometry core: done (plot polygon, setbacks, buildable envelope).
- Phase 2, rules engine: working for houses in CDA sectors. It picks the right
  row of the rules for a plot and checks a plan, citing the clause for each rule.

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
python run_demo.py            # prints areas and a rule check, saves output.png
python -m pytest              # runs the tests
```

## Structure

- `engine/`: the code (geometry, rules, plan, checker, drawing)
- `rules/`: one JSON file per authority; no rule value is written in the code
- `tests/`: pytest tests
