"""Draw a plot and its buildable envelope with matplotlib."""

import matplotlib

matplotlib.use("Agg")  # draws to files; no window needed
import matplotlib.pyplot as plt
from shapely.geometry import Polygon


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
