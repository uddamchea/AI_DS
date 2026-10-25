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

    if getattr(fig, "_backstory_done", False):   # drawn by a house helper (e.g. funnel_chart): already on-brand
        return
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


# ---------------------------------------------------------------- funnel helpers (exposed to AI code)

def _compact(v: float) -> str:
    a = abs(v)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return f"{v / div:.1f}{suf}"
    return f"{v:,.0f}"


def nice(name) -> str:
    """Column code -> plain label: "Channel_Used" -> "Channel used"."""
    t = str(name).replace("_", " ").strip()
    return t[:1].upper() + t[1:].lower() if not t.isupper() else t


def funnel_chart(stages, values, title="Funnel", ax=None):
    """Marketing funnel in the house slide style: a blue band per stage on the left (number, name, count,
    share of the TOP stage and of the previous stage) and a tapered orange funnel on the right, light at the
    top and darker toward the bottom. The funnel's shape is illustrative; the numbers carry the data."""
    import matplotlib.pyplot as plt
    from matplotlib.colors import to_rgb
    from matplotlib.patches import Polygon

    names, vals = [nice(x) for x in stages], [float(v) for v in values]
    n, top = len(names), (float(values[0]) or 1.0)
    row, gap = 1.0, 0.06
    H = n * row
    if ax is None:
        fig, ax = plt.subplots(figsize=(10.5, 1.05 * n + 1.1))
    fig = ax.figure
    ax.set_xlim(0, 12); ax.set_ylim(-0.15, H + 0.55); ax.axis("off")
    cx, w_top, w_bot = 9.0, 5.4, 1.5                     # funnel centre and widths at the top/bottom
    half = lambda y: (w_bot + (w_top - w_bot) * (y / H)) / 2   # half-width at height y (y = 0 is the bottom)
    light, dark = to_rgb("#fde4c8"), to_rgb("#e8711a")
    band = to_rgb("#1f4e8c")
    for i, (name, v) in enumerate(zip(names, vals)):
        y1, y0 = H - i * row, H - (i + 1) * row + gap        # stage occupies y0..y1
        t = i / max(n - 1, 1)
        col = tuple(light[k] + (dark[k] - light[k]) * t for k in range(3))
        # funnel slice
        ax.add_patch(Polygon([(cx - half(y1), y1), (cx + half(y1), y1), (cx + half(y0), y0), (cx - half(y0), y0)],
                             closed=True, facecolor=col, edgecolor="white", linewidth=1.5, zorder=2))
        # blue band running into the funnel's left edge
        ax.add_patch(Polygon([(0.55, y1), (cx - half(y1) + 0.25, y1), (cx - half(y0) + 0.25, y0), (0.55, y0)],
                             closed=True, facecolor=band, edgecolor="white", linewidth=1.5, zorder=1))
        ym = (y0 + y1) / 2
        ax.plot([0.55], [ym], marker="o", markersize=34, markerfacecolor=col, markeredgecolor="white", markeredgewidth=2.5, zorder=3)
        ax.text(0.55, ym, str(i + 1), ha="center", va="center", fontsize=12, fontweight="bold", color="#14181f", zorder=4)
        ax.text(1.15, ym + 0.13, name.upper(), ha="left", va="center", fontsize=12.5, fontweight="bold", color="white", zorder=4)
        main = f"{_compact(v)}  ·  {v / top:.1%} of {names[0].lower()}" if i else f"{_compact(v)}  ·  100% (starting point)"
        ax.text(1.15, ym - 0.2, main, ha="left", va="center", fontsize=9.5, color="white", zorder=4)
        if i:
            prev = vals[i - 1]
            ax.text(4.2, ym - 0.2, f"{v / prev:.1%} of the previous stage" if prev else "", ha="left", va="center",
                    fontsize=8.5, color="#c9d8ee", zorder=4)
        ax.text(cx, ym, f"{v / top:.1%}" if i else "100%", ha="center", va="center", fontsize=12, fontweight="bold",
                color="#14181f" if t < 0.6 else "white", zorder=4)
    ax.text(0.15, H + 0.38, title, ha="left", va="center", fontsize=13, fontweight="semibold", color=INK)
    fig._backstory_done = True
    return fig


def funnel_by(data, stages, group, title=None, max_groups=8):
    """Share of the top stage reached at each later stage, per group (e.g. channel): shows WHERE each group
    loses people. `stages` are column names in funnel order; values are summed per group."""
    import matplotlib.pyplot as plt
    import numpy as np

    g = data.groupby(group)[list(stages)].sum()
    g = g.loc[g[stages[0]].sort_values(ascending=False).index[:max_groups]]
    rates = g[stages[1:]].div(g[stages[0]], axis=0)
    fig, axes = plt.subplots(1, len(stages) - 1, figsize=(3.2 * (len(stages) - 1) + 1.5, 0.45 * len(g) + 1.6), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, st in zip(axes, stages[1:]):
        r = rates[st]
        ax.barh(range(len(r))[::-1], r.values, color=[PALETTE[1] if v < 0.9 * r.mean() else PALETTE[0] for v in r.values], height=0.6)
        ax.axvline(r.mean(), color=AXIS, linestyle="--", linewidth=1)
        for i, v in zip(range(len(r))[::-1], r.values):
            ax.text(v, i, f" {v:.2%}", va="center", fontsize=8, color=INK)
        ax.set_title(f"{nice(st)} as % of {nice(stages[0]).lower()}", loc="left", fontsize=10)
        ax.set_xticks([])
        ax.spines[["top", "right", "bottom"]].set_visible(False)
        ax.set_xlim(0, r.max() * 1.35 if r.max() else 1)
    axes[0].set_yticks(range(len(g))[::-1], [str(x) for x in g.index])
    fig.suptitle(title or f"Where each {nice(group).lower()} loses people (orange = more than 10% below average)",
                 x=0.01, ha="left", y=1.0)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    return fig
