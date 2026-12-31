"""Draw plots and finished floor plans with matplotlib."""

from typing import BinaryIO

import matplotlib

matplotlib.use("Agg")  # draws to files; no window needed
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from shapely.geometry import Polygon

from engine.plan import MUMTY, Floor, Opening, Plan, Rect


def draw_plot(plot: Polygon, envelope: Polygon | None, output_path: str, title: str = "",
              verified: bool = False) -> None:
    """Save a PNG showing the plot outline and the buildable area inside it.

    Unless verified is True, a red DEMO RULES warning is drawn across it.
    """
    fig, ax = plt.subplots(figsize=(6, 8))

    px, py = plot.exterior.xy
    ax.fill(px, py, color="#eeeeee", edgecolor="black", linewidth=2, label="Plot")

    if envelope is not None:
        ex, ey = envelope.exterior.xy
        ax.fill(ex, ey, color="#9ecae1", edgecolor="#08519c", linewidth=2,
                label=f"Buildable area ({envelope.area:.0f} sq ft)")

    if not verified:
        ax.text(0.5, 0.5, "DEMO RULES\nNOT REAL", transform=ax.transAxes, ha="center", va="center",
                fontsize=28, color="red", alpha=0.6, rotation=30)
    fig.text(0.5, -0.06, "Preliminary design aid, not an approved drawing.", ha="center", fontsize=9)

    ax.set_aspect("equal")
    ax.set_xlabel("Width (ft)")
    ax.set_ylabel("Depth (ft): front (road) at the bottom")
    ax.set_title(title or "Plot and buildable area")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1))
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


COLOURS = {"habitable": "#fdf6e3", "kitchen": "#fde0c5", "bathroom": "#cfe8f3", "stairs": "#e3e3e3",
           "air_well": "#d5ecd0", "porch": "#ececec", "other": "#ffffff"}
WALL_COLOUR = "#333333"


def feet_inches(value: float) -> str:
    """12.75 becomes 12'9\"."""
    feet, inches = divmod(round(value * 12), 12)
    return f"{feet}'{inches}\"" if inches else f"{feet}'"


def draw_plan(plan: Plan, output: str | BinaryIO, title: str = "", verified: bool = False,
              level: str | None = None) -> None:
    """Save a PNG with every floor side by side, the road at the bottom.

    output is a file path or an open binary file. Give a level, such as
    "ground", to draw only that floor.
    """
    floors = [f for f in plan.floors if level in (None, f.level)]
    # One floor of a wide plot is drawn smaller, so its labels stay readable on a screen.
    feet_per_inch = 5 if level is None else max(5, plan.plot_width / 9)
    # A plain Figure, not pyplot: the web app may draw for several people at once.
    fig = Figure(figsize=(plan.plot_width / feet_per_inch * len(floors), plan.plot_depth / feet_per_inch + 1))
    axes = fig.subplots(1, len(floors), squeeze=False)
    for ax, floor in zip(axes[0], floors):
        _draw_floor(ax, plan, floor)
    if not verified:
        fig.text(0.5, 0.5, "DEMO RULES, NOT REAL", ha="center", va="center", fontsize=40, color="red",
                 alpha=0.6, rotation=30)
    fig.suptitle(title, fontsize=15)
    gap = " " if len(floors) > 1 else "\n"  # one floor is too narrow for a single line
    fig.text(0.5, 0.01, f"Room sizes are clear, inside the walls.{gap}"
             "Preliminary design aid, not an approved drawing.", ha="center", fontsize=10)
    fig.tight_layout(rect=(0, 0.03, 1, 0.98))
    fig.savefig(output, dpi=150, format="png")


def _fill(ax, rect: Rect, colour: str, **style) -> None:
    ax.add_patch(plt.Rectangle((rect.x, rect.y), rect.width, rect.depth, facecolor=colour, **style))


def _draw_floor(ax, plan: Plan, floor: Floor) -> None:
    _fill(ax, Rect(0, 0, plan.plot_width, plan.plot_depth), "#f3f7ee", edgecolor="black", linewidth=1.5)
    if floor.level == MUMTY:  # show the roof it stands on
        _fill(ax, plan.storeys[-1].outline, "#f7f7f7", edgecolor=WALL_COLOUR, linewidth=1)
        for well in (r.rect for r in plan.storeys[-1].rooms if r.kind == "air_well"):
            _fill(ax, well, COLOURS["air_well"], edgecolor=WALL_COLOUR, linewidth=1)
            ax.text(well.x + well.width / 2, well.y + well.depth / 2, "Air well\n(open)",
                    ha="center", va="center", fontsize=6)
    _fill(ax, floor.outline, WALL_COLOUR)
    for room in floor.rooms:
        r = room.rect
        _fill(ax, r, COLOURS[room.kind])
        if room.kind == "porch":  # no wall or gate on the road side
            _fill(ax, Rect(r.x, floor.outline.y, r.width, r.y - floor.outline.y), COLOURS["porch"])
        if room.kind == "stairs":
            foot_in_front = any(o.kind != "window" and o.horizontal and abs(o.y1 - r.y) < 1
                                and r.x <= o.x1 and o.x2 <= r.x + r.width for o in floor.openings)
            _draw_steps(ax, r, foot_in_front)
        size = f"{feet_inches(r.width)} x {feet_inches(r.depth)}"
        narrow = r.width < 5 and r.depth > r.width
        label = f"{room.name}  {size}" if narrow else f"{room.name.replace(' and ', chr(10) + 'and ')}\n{size}"
        ax.text(r.x + r.width / 2, r.y + r.depth / 2, label, ha="center", va="center",
                rotation=90 if narrow else 0, fontsize=6 if min(r.width, r.depth) < 8 else 8,
                bbox={"facecolor": COLOURS[room.kind], "edgecolor": "none", "pad": 0.5})
    for o in floor.openings:
        _draw_opening(ax, o)
    ax.set_title("Roof" if floor.level == MUMTY else f"{floor.level.capitalize()} floor")
    ax.set_xlim(-1, plan.plot_width + 1)
    ax.set_ylim(-4, plan.plot_depth + 1)
    ax.text(plan.plot_width / 2, -2.5, "ROAD", ha="center", va="center", fontsize=9, color="#666666")
    ax.set_aspect("equal")
    ax.axis("off")


def _draw_steps(ax, r: Rect, foot_in_front: bool = False) -> None:
    """Two flights side by side, turning at a landing at the front or right end, or the rear."""
    step, grey = 10 / 12, {"color": "#999999", "linewidth": 0.6}  # 10 inch steps
    middle_line = {"color": WALL_COLOUR, "linewidth": 1}
    right, rear, landing = r.x + r.width, r.y + r.depth, min(r.width, r.depth) / 2
    count = round((max(r.width, r.depth) - landing) // step)
    if foot_in_front:
        for i in range(count + 1):
            ax.plot([r.x, right], [rear - landing - i * step] * 2, **grey)
        ax.plot([r.x + r.width / 2] * 2, [r.y, rear - landing], **middle_line)
    elif r.depth >= r.width:
        for i in range(count + 1):
            ax.plot([r.x, right], [r.y + landing + i * step] * 2, **grey)
        ax.plot([r.x + r.width / 2] * 2, [r.y + landing, rear], **middle_line)
    else:
        for i in range(count + 1):
            ax.plot([right - landing - i * step] * 2, [r.y, rear], **grey)
        ax.plot([r.x, right - landing], [r.y + r.depth / 2] * 2, **middle_line)


def _draw_opening(ax, o: Opening) -> None:
    half = 0.38  # just over half a wall, so no dark line is left behind
    if o.horizontal:
        gap = Rect(o.x1, o.y1 - half, o.x2 - o.x1, 2 * half)
    else:
        gap = Rect(o.x1 - half, o.y1, 2 * half, o.y2 - o.y1)
    _fill(ax, gap, "#8cc7ea" if o.kind == "window" else "#ffffff")
    if o.kind == "window":
        ax.plot([o.x1, o.x2], [o.y1, o.y2], color="#1f5f8b", linewidth=1)
    elif o.kind == "door":
        ax.plot([o.x1, o.x2], [o.y1, o.y2], color="#b5651d", linewidth=2)
