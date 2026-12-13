#!/usr/bin/env python3
"""
Figure 1 of paper A (paper_nvda/figures/Figure_1.pdf): the figure of scripts/fig_paper.py with the press releases
(dashed) and the 8-K acceptances (dotted) marked in panels (c) and (d). The FRL figure in paper/figures is not touched.
Usage: python3 -I scripts/nvda_figure1.py
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fig_paper as fp   # noqa: E402

MARKS = {"2026-11-12": [("08:48", "--", "08:48 release", 0.22), ("08:52:41", ":", "", None), ("09:30", "-", "09:30 open", 0.97)],
         "2026-11-23": [("08:55", "--", "08:55 release", 0.30), ("08:57:54", ":", "", None), ("09:30", "-", "09:30 open", 0.97)]}


def zoom(ax, st, tk, z0, z1, marks, title, hours):
    day = str(z0.date())
    sz = st[(st.index >= z0) & (st.index < z1)]
    tz_ = tk.price[(tk.index >= z0) & (tk.index < z1)].resample("1min").last().ffill(limit=5)
    for hm, ls, lab, yf in MARKS[day]:
        x = pd.Timestamp(f"{day} {hm}", tz=fp.ET)
        ax.axvline(x, color=fp.MUTED, lw=0.8, ls=ls)
        if lab:
            left = day == "2026-11-12" and ls == "--"
            ax.text(x + pd.Timedelta("-3min" if left else "3min"), yf, lab, transform=ax.get_xaxis_transform(), va="top",
                    ha="right" if left else "left", fontsize=8, color=fp.INK2)
    ax.plot(tz_.index, tz_.values, color=fp.TOKEN, lw=0.9, zorder=3)
    ax.plot(sz.index, sz.values, color=fp.STOCK, lw=1.2, zorder=4)
    ax.xaxis.set_major_locator(fp.mdates.HourLocator(byhour=hours))
    ax.xaxis.set_major_formatter(fp.mdates.DateFormatter("%H:%M"))
    ax.set_xlim(z0, z1)
    ax.set_ylabel("USD")
    ax.set_title(title)


if __name__ == "__main__":
    fp.zoom = zoom
    fp.OUT = "paper_nvda/figures"
    fp.figure1()
