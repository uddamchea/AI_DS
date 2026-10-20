"""House chart style applied to every figure the analysis worker produces.

Palette follows the validated reference categorical order (fixed order, never cycled),
a one-hue blue sequential ramp, and a blue<->red diverging ramp with a gray midpoint.
Charts are rendered on a light surface, so the light-mode values are used.
"""
from __future__ import annotations

PALETTE = [
    "#2563eb",  # blue (primary, matches the app)
    "#ea7a1a",  # orange (complement)
    "#1baf7a",  # aqua
    "#eda100",  # yellow
    "#e87ba4",  # magenta
    "#008300",  # green
    "#6250d6",  # violet
    "#e34948",  # red
]

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_SECONDARY = "#52514e"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"

SEQUENTIAL = ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]
DIVERGING = ["#184f95", "#6da7ec", "#f0efec", "#f0908f", "#e34948"]


def apply() -> None:
    import matplotlib as mpl
    import seaborn as sns
    from cycler import cycler
    from matplotlib.colors import LinearSegmentedColormap

    rc = {
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "figure.figsize": (8, 4.8),
        "figure.dpi": 100,
        "savefig.dpi": 160,
        "font.size": 10,
        "text.color": INK,
        "axes.labelcolor": INK_SECONDARY,
        "axes.edgecolor": AXIS,
        "axes.linewidth": 1,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titlelocation": "left",
        "axes.titlesize": 12,
        "axes.titleweight": "semibold",
        "axes.titlepad": 12,
        "axes.grid": True,
        "axes.grid.axis": "y",
        "axes.axisbelow": True,
        "axes.prop_cycle": cycler(color=PALETTE),
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": INK_SECONDARY,
        "ytick.color": INK_SECONDARY,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "lines.linewidth": 2,
        "lines.markersize": 6,
        "patch.linewidth": 0,
        "legend.frameon": False,
        "legend.fontsize": 9,
        "image.cmap": "ds_seq",
    }
    for name, colors in (("ds_seq", SEQUENTIAL), ("ds_div", DIVERGING)):
        cmap = LinearSegmentedColormap.from_list(name, colors, N=256)
        try:
            mpl.colormaps.register(cmap)
            mpl.colormaps.register(cmap.reversed(), name=f"{name}_r")
        except ValueError:
            pass  # already registered
    sns.set_theme(style="white", palette=PALETTE, rc=rc)
    mpl.rcParams.update(rc)
