#!/usr/bin/env python3
"""
Figure 1 of the Economics Letters version of paper A: NVDAx trade prices on Kraken outside the share's
same-minute range, by initiating side, 07:30-11:00 ET on 12 and 23 November 2026.
Each marker is one minute and one side: the dollar-weighted median of the signed out-of-range deviation,
10,000 ln(P / (m H)) above the high, -10,000 ln(m L / P) below the low, zero inside the range.
Output: paper_el/figures/Figure_1.pdf (and .png for checking)
Usage:  python3 -I scripts/el_figure.py
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt   # noqa: E402
import numpy as np                # noqa: E402
import pandas as pd               # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nvda_revision import ET, load_trades   # noqa: E402

OUT = "paper_el/figures"
SELL, BUY, INK, MUTED = "#257de0", "#f47230", "#222222", "#8a8a8a"   # validated pair (dataviz validator, light mode)


def wmedian(v, w):
    o = np.argsort(v)
    v, w = v[o], w[o]
    c = np.cumsum(w)
    return v[np.searchsorted(c, 0.5 * c[-1])]


def minute_medians(x):
    q = x.price / x.m
    y = np.where(q > x.high, 1e4 * np.log(q / x.high), np.where(q < x.low, -1e4 * np.log(x.low / q), 0.0))
    x = x.assign(y=y, minute=x.t.dt.floor("1min"))
    rows = [(mn, sd, wmedian(g.y.values, g.usd.values)) for (mn, sd), g in x.groupby(["minute", "side"])]
    return pd.DataFrame(rows, columns=["minute", "side", "y"])


def main():
    os.makedirs(OUT, exist_ok=True)
    tr = load_trades("NVDA")
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.linewidth": 0.6, "xtick.major.width": 0.6,
                         "ytick.major.width": 0.6, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 2, figsize=(7.48, 3.0), sharey=True)
    days = (("2026-11-12", "08:48", "(a) 12 November: resignation"), ("2026-11-23", "08:55", "(b) 23 November: reinstatement"))
    lo, hi = -200, 450
    clip_total = {}
    for ax, (d, rel, title) in zip(axes, days):
        a, z = pd.Timestamp(f"{d} 07:30", tz=ET), pd.Timestamp(f"{d} 11:00", tz=ET)
        mm = minute_medians(tr[(tr.t >= a) & (tr.t < z)])
        tt = lambda s: (s - a).dt.total_seconds() / 60 if hasattr(s, "dt") else (s - a).total_seconds() / 60   # noqa: E731
        clipped = 0
        top = hi + 45                      # band above the axis break for medians beyond hi
        for sd, col, mk, lab in (("b", BUY, "^", "Buyer-initiated"), ("s", SELL, "o", "Seller-initiated")):
            g = mm[mm.side == sd]
            out = (g.y > hi).values
            clipped += int(out.sum())
            kw = dict(s=9, marker=mk, facecolors="none" if mk == "^" else col, edgecolors=col, linewidths=0.7, zorder=3)
            ax.scatter(tt(g.minute[~out]), g.y[~out], label=lab, **kw)
            if out.any():                  # outward arrows: the median lies above the axis range
                ax.scatter(tt(g.minute[out]), np.full(out.sum(), top), **kw)
                ax.scatter(tt(g.minute[out]), np.full(out.sum(), top + 40), s=16, marker=6, color=col, linewidths=0, zorder=3)
        if clipped:
            ax.axhline(hi + 20, color=MUTED, lw=0.5, ls=(0, (1, 1.5)), zorder=1)
            ax.text(208, top, f"> {hi} bp", va="center", ha="right", color=MUTED, fontsize=7)
        clip_total[d] = clipped
        print(d, "minutes", mm.minute.nunique(), "clipped", clipped, "range", round(mm.y.min()), round(mm.y.max()))
        ax.axhline(0, color=MUTED, lw=0.6, zorder=1)
        ax.axhline(100, color=MUTED, lw=0.6, ls=(0, (4, 3)), zorder=1)
        ax.axhline(-100, color=MUTED, lw=0.6, ls=(0, (4, 3)), zorder=1)
        for t0, ls, lab, ha, dx in ((pd.Timestamp(f"{d} {rel}", tz=ET), (0, (4, 3)), f"Release {rel}", "right", -2),
                                    (pd.Timestamp(f"{d} 09:30", tz=ET), (0, (1, 2)), "Open 09:30", "left", 2)):
            ax.axvline(tt(t0), color=INK, lw=0.7, ls=ls, zorder=2)
            ax.text(tt(t0) + dx, 1.005, lab, va="bottom", ha=ha, color=INK, fontsize=7,
                    transform=ax.get_xaxis_transform())
        ax.text(2, 104, "+100 bp", va="bottom", ha="left", color=MUTED, fontsize=7)
        ax.text(2, -104, "$-$100 bp", va="top", ha="left", color=MUTED, fontsize=7)
        ticks = [0, 30, 60, 90, 120, 150, 180, 210]
        ax.set_xticks(ticks)
        ax.set_xticklabels([(a + pd.Timedelta(minutes=m)).strftime("%H:%M") for m in ticks])
        ax.set_xlim(0, 210)
        ax.set_ylim(lo - 15, hi + 100)
        ax.set_title(title, loc="left", fontsize=8.5, pad=13)
        ax.set_xlabel("Time (ET)")
        ax.set_yticks(range(-200, hi + 1, 100))
        ax.grid(axis="y", color="#e6e6e6", lw=0.5, zorder=0)
    axes[0].set_ylabel("Token price outside the share's\nsame-minute range (bp)")
    axes[1].legend(loc="upper right", bbox_to_anchor=(1.0, 0.9), frameon=False, fontsize=7, handletextpad=0.3, borderaxespad=0.2)
    fig.tight_layout(w_pad=1.2)
    fig.savefig(f"{OUT}/Figure_1.pdf")
    fig.savefig(f"{OUT}/Figure_1.png", dpi=200)
    with open("paper_el/figure_el.tex", "w") as fh:
        fh.write("% generated by scripts/el_figure.py\n")
        fh.write(f"\\newcommand{{\\elFigClip}}{{{clip_total['2026-11-12']}}}\n\\newcommand{{\\elFigTop}}{{{hi}}}\n")
    print("saved")


if __name__ == "__main__":
    main()
