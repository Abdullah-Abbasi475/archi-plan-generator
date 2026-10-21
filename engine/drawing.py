"""Draw a plot and its buildable envelope with matplotlib."""

import matplotlib

matplotlib.use("Agg")  # draws to files; no window needed
import matplotlib.pyplot as plt
from shapely.geometry import Polygon


def draw_plot(plot: Polygon, envelope: Polygon | None, output_path: str, title: str = "") -> None:
    """Save a PNG showing the plot outline and the buildable area inside it."""
    fig, ax = plt.subplots(figsize=(6, 8))

    px, py = plot.exterior.xy
    ax.fill(px, py, color="#eeeeee", edgecolor="black", linewidth=2, label="Plot")

    if envelope is not None:
        ex, ey = envelope.exterior.xy
        ax.fill(ex, ey, color="#9ecae1", edgecolor="#08519c", linewidth=2,
                label=f"Buildable area ({envelope.area:.0f} sq ft)")

    ax.set_aspect("equal")
    ax.set_xlabel("Width (ft)")
    ax.set_ylabel("Depth (ft): front (road) at the bottom")
    ax.set_title(title or "Plot and buildable area")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1))
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
