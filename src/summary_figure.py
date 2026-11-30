"""Render a statsmodels regression summary as a figure, with R-squared and p-values highlighted.

Used by ols_drivers.py and combine_forecasts.py so the report can show the regression output
the way analysts usually read it. The trailing "Notes:" block is left out of the picture
(the figure caption carries it).
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

FILL, EDGE, INK = "#fde68a", "#d4a017", "#111827"
FONT = "DejaVu Sans Mono"


def _char_width_px(fs, dpi):
    """Rendered advance of one monospace character, in pixels (Agg snaps advances to pixels)."""
    fig = plt.figure(figsize=(30, 1), dpi=dpi)
    t = fig.text(0, 0.5, "0" * 200, family=FONT, fontsize=fs)
    width = t.get_window_extent(fig.canvas.get_renderer()).width
    plt.close(fig)
    return width / 200


def render_summary(text, path, pcol="P>|z|", fs=7.5, dpi=220, row_labels=()):
    lines = text.rstrip("\n").splitlines()
    if "Notes:" in lines:
        lines = lines[:lines.index("Notes:")]
    while lines and not lines[-1].strip():
        lines.pop()
    cw = _char_width_px(fs, dpi)
    lh = 1.32 * fs * dpi / 72
    pad = 14 * dpi / 72
    W = max(len(l) for l in lines) * cw + 2 * pad
    H = len(lines) * lh + 2 * pad
    fig = plt.figure(figsize=(W / dpi, H / dpi), dpi=dpi)
    fig.patch.set_facecolor("white")

    def x(col):
        return (pad + col * cw) / W

    def y(row):                               # bottom of a text row, from the top
        return 1 - (pad + (row + 1) * lh) / H

    def box(row, c0, c1):
        fig.patches.append(Rectangle((x(c0) - 0.3 * cw / W, y(row) - 0.2 * lh / H),
                                     (c1 - c0 + 1.6) * cw / W, lh / H,
                                     transform=fig.transFigure, facecolor=FILL, edgecolor=EDGE,
                                     linewidth=0.5, zorder=0))

    for i, line in enumerate(lines):          # R-squared and adjusted R-squared, label to value
        for term in ("Adj. R-squared:", "R-squared:"):
            j = line.find(term)
            if j < 0 or (term == "R-squared:" and line[max(0, j - 5):j] == "Adj. "):
                continue
            box(i, j, len(line.rstrip()) - 1)
            break

    for i, line in enumerate(lines):          # whole rows, e.g. "R-squared" in a side-by-side table
        if any(line.strip().startswith(lab) for lab in row_labels):
            box(i, len(line) - len(line.lstrip()), len(line.rstrip()) - 1)

    hdr = next((i for i, l in enumerate(lines) if pcol and pcol in l), None)
    if hdr is not None:                       # the p-value column, header to end of table
        c0 = lines[hdr].find(pcol)
        end = next((k for k in range(hdr + 2, len(lines)) if lines[k].startswith("=")), len(lines))
        for k in range(hdr, end):
            if lines[k].startswith("-"):
                continue
            box(k, c0, c0 + len(pcol) - 1)

    for i, line in enumerate(lines):
        fig.text(x(0), y(i), line, family=FONT, fontsize=fs, va="bottom", ha="left", color=INK)
    fig.savefig(path, dpi=dpi, facecolor="white")
    plt.close(fig)
