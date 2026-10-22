"""House chart style applied to every figure the analysis worker produces.

Backstory colors: blue first, orange (its complement) second, then their tints and shades; a one-hue
blue sequential ramp and a blue<->orange diverging ramp with a gray midpoint. Charts are rendered on a
light surface. restyle() (the "chart stylist") re-applies this to every finished chart.
"""
from __future__ import annotations

PALETTE = [   # Backstory: blue (primary) and orange (complement), then their tints and shades
    "#2563eb",  # blue
    "#ea7a1a",  # orange
    "#7aa2f7",  # light blue
    "#f4a259",  # light orange
    "#1e3a8a",  # navy
    "#b45309",  # burnt orange
    "#94a3b8",  # slate
    "#fcd9b0",  # sand
]

SURFACE = "#ffffff"
INK = "#14181f"
INK_SECONDARY = "#5c6672"
GRID = "#eceef1"
AXIS = "#cfd5dc"

SEQUENTIAL = ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]
DIVERGING = ["#1e3a8a", "#7aa2f7", "#f1f1ef", "#f4a259", "#b45309"]   # blue <-> orange


def apply() -> None:
    import matplotlib as mpl
    import seaborn as sns
    from cycler import cycler
    from matplotlib.colors import LinearSegmentedColormap

    rc = {
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "figure.figsize": (8, 4.4),
        "figure.dpi": 100,
        "savefig.dpi": 130,
        "font.size": 9,
        "font.family": "sans-serif",
        "font.sans-serif": ["Inter", "Helvetica Neue", "Helvetica", "Arial", "Liberation Sans", "DejaVu Sans"],
        "text.color": INK,
        "axes.labelcolor": INK_SECONDARY,
        "axes.edgecolor": AXIS,
        "axes.linewidth": 1,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titlelocation": "left",
        "axes.titlesize": 11.5,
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
        "legend.fontsize": 8.5,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "axes.labelsize": 9,
        "errorbar.capsize": 0,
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


# ---------------------------------------------------------------- chart stylist
# Runs on every finished figure, after the analysis code, so charts match Backstory even when the code
# picked its own colors ("red", "viridis", a seaborn palette...). Deterministic; no AI involved.

_DIVERGING_CMAPS = {"rdbu", "rdbu_r", "coolwarm", "bwr", "seismic", "rdylbu", "rdylgn", "piyg", "prgn", "brbg", "puor",
                    "rdgy", "spectral", "icefire", "vlag", "coolwarm_r", "bwr_r", "rdylbu_r", "rdylgn_r", "spectral_r"}


def _neutral(rgba) -> bool:
    """Grays, black and white keep their color (gridlines, reference lines, outlines)."""
    r, g, b = rgba[:3]
    return max(r, g, b) - min(r, g, b) < 0.08


def restyle(fig) -> None:
    from matplotlib.collections import Collection, PathCollection
    from matplotlib.colors import to_hex, to_rgba
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch, Rectangle

    mapping: dict[str, str] = {}   # reset per panel, so each chart starts with blue, then orange

    def recolor(c):
        """Same input color -> same house color, in order of first appearance; neutrals untouched."""
        try:
            rgba = to_rgba(c)
        except (TypeError, ValueError):
            return c
        if rgba[3] == 0 or _neutral(rgba):
            return c
        key = to_hex(rgba)
        if key in PALETTE:   # already a house color (also: the stylist's own output)
            return c
        if key not in mapping:
            mapping[key] = PALETTE[len(mapping) % len(PALETTE)]
        return (*to_rgba(mapping[key])[:3], rgba[3])

    def first_seen(ax):
        """Assign house colors in drawing order (bars before the line drawn after them, etc.)."""
        for art in ax.get_children():
            for getter in ("get_facecolor", "get_color"):
                if isinstance(art, (Line2D, Rectangle, Collection)) and hasattr(art, getter):
                    try:
                        v = getattr(art, getter)()
                        v = v[0] if getattr(v, "ndim", 1) == 2 and len(v) else v
                        if not (isinstance(art, Collection) and art.get_array() is not None):
                            recolor(v)
                    except (TypeError, ValueError, IndexError):
                        pass
                    break

    fig.set_facecolor(SURFACE)
    for ax in fig.axes:
        mapping.clear()
        if ax.get_label() != "<colorbar>":
            first_seen(ax)
        if ax.get_label() == "<colorbar>":
            ax.tick_params(colors=INK_SECONDARY, length=0)
            for sp in ax.spines.values():
                sp.set_visible(False)
            continue
        ax.set_facecolor(SURFACE)
        for name, sp in ax.spines.items():
            sp.set_visible(name in ("left", "bottom"))
            sp.set_color(AXIS)
        ax.tick_params(colors=INK_SECONDARY, length=0)
        ax.title.set_color(INK)
        ax.title.set_fontweight("semibold")
        for lab in (ax.xaxis.label, ax.yaxis.label):
            if lab.get_fontsize() > 11:
                lab.set_fontsize(9)
        for t in ax.get_xticklabels() + ax.get_yticklabels():
            if t.get_fontsize() > 10:
                t.set_fontsize(8.5)
        if ax.get_title(loc="center") and not ax.get_title(loc="left"):   # titles sit on the left
            ax.set_title(ax.get_title(loc="center"), loc="left", fontsize=12, fontweight="semibold", color=INK)
            ax.set_title("", loc="center")
        ax.xaxis.label.set_color(INK_SECONDARY)
        ax.yaxis.label.set_color(INK_SECONDARY)
        for line in ax.get_lines():
            if isinstance(line, Line2D) and _neutral(to_rgba(line.get_color())) and sum(to_rgba(line.get_color())[:3]) < 0.6:
                line.set_color(INK_SECONDARY)   # black error bars and reference lines -> soft gray
                continue
            if isinstance(line, Line2D):
                line.set_color(recolor(line.get_color()))
                line.set_markerfacecolor(recolor(line.get_markerfacecolor()))
                line.set_markeredgecolor(recolor(line.get_markeredgecolor()))
        for p in ax.patches:
            if isinstance(p, (Rectangle, Patch)):
                p.set_facecolor(recolor(p.get_facecolor()))
                p.set_edgecolor(SURFACE if isinstance(p, Rectangle) else recolor(p.get_edgecolor()))
        for coll in ax.collections:
            if not isinstance(coll, Collection):
                continue
            if coll.get_array() is not None and coll.get_cmap() is not None:   # colour-mapped (heatmap, hexbin…)
                name = coll.get_cmap().name.lower()
                if not name.startswith("ds_"):
                    coll.set_cmap("ds_div" if name in _DIVERGING_CMAPS else "ds_seq")
                continue
            fc = coll.get_facecolor()
            if len(fc):
                coll.set_facecolor([recolor(c) for c in fc])
            if isinstance(coll, PathCollection):
                coll.set_edgecolor(SURFACE)
            elif coll.__class__.__name__ == "LineCollection":   # error bars drawn as line collections
                ec = coll.get_edgecolor()
                if len(ec) and _neutral(ec[0]) and sum(ec[0][:3]) < 0.6:
                    coll.set_edgecolor(INK_SECONDARY)
        for im in ax.get_images():
            name = (im.get_cmap().name or "").lower()
            if not name.startswith("ds_"):
                im.set_cmap("ds_div" if name in _DIVERGING_CMAPS else "ds_seq")
        for txt in ax.texts:
            try:
                if not _neutral(to_rgba(txt.get_color())):
                    txt.set_color(INK)
            except ValueError:
                pass
        leg = ax.get_legend()
        if leg is not None:
            leg.set_frame_on(False)
            for h in getattr(leg, "legend_handles", None) or getattr(leg, "legendHandles", []):
                try:
                    if isinstance(h, Line2D):
                        h.set_color(recolor(h.get_color()))
                    elif hasattr(h, "get_facecolor"):
                        fc = h.get_facecolor()
                        h.set_facecolor(recolor(fc[0] if getattr(fc, "ndim", 1) == 2 else fc))
                except (TypeError, ValueError, IndexError):
                    pass
            for t in leg.get_texts():
                t.set_color(INK_SECONDARY)
    if fig._suptitle is not None:   # a figure title: left-aligned, same look as panel titles
        st = fig._suptitle
        st.set_color(INK)
        st.set_fontsize(12)
        st.set_fontweight("semibold")
        st.set_horizontalalignment("left")
        st.set_x(0.01)
    for t in fig.texts:   # a title drawn with fig.text near the top: treat it like a figure title
        if t is fig._suptitle or not t.get_text() or t.get_position()[1] < 0.85:
            continue
        if float(t.get_fontsize()) >= 12 or t.get_fontweight() in ("bold", "semibold", 600, 700):
            t.set_color(INK)
            t.set_fontsize(12)
            t.set_fontweight("semibold")
            t.set_horizontalalignment("left")
            t.set_x(0.01)
