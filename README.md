# Plotwise

Generates floor plans for residential and commercial plots that follow the
building rules of the plot's housing society or authority.

> Output is a preliminary design aid, not an approved drawing. A licensed
> architect and the society's own review are still required.

## Status

Phase 1: geometry core (plot polygon, setbacks, buildable envelope).

## Setup

```
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

## Run

```
python run_demo.py            # prints areas, saves output.png
python -m pytest              # runs the tests
```

## Structure

- `engine/`: the code (geometry, rules loading, drawing)
- `rules/`: one JSON file per society; values in the placeholder file are demo only
- `tests/`: pytest tests
