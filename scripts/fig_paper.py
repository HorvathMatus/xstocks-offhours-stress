#!/usr/bin/env python3
"""
Figures for the paper (English), saved as separate vector PDFs (+ 300 dpi PNG) in paper/figures/.

  Figure_1  Nvidia case study (22 Oct - 27 Nov 2026): price paths, adjusted basis, 12 Nov and 23 Nov mornings
  Figure_2  Panel: stock gap vs. token move while the exchange is closed (weeknights, weekends)

Usage: python3 -I scripts/fig_paper.py [--only 1|2]
"""
import argparse
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ET = "America/New_York"
STOCK, TOKEN = "#2a78d6", "#eb6834"          # dataviz reference palette, slots 1-2
INK, INK2, MUTED, GRID, AXIS, CLOSED = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7", "#efeeea"
OUT = "paper/figures"

plt.rcParams.update({
    "font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 9,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titlesize": 9, "axes.titleweight": "bold", "axes.titlecolor": INK,
    "axes.titlelocation": "left", "legend.frameon": False, "timezone": ET, "pdf.fonttype": 42,
    "lines.solid_capstyle": "round",
})


def at(day, hh, mm=0):
    return pd.Timestamp(year=day.year, month=day.month, day=day.day, hour=hh, minute=mm).tz_localize(ET)


def shade_closed(ax, start, end):
    day = start.normalize()
    while day < end:
        d = day.date()
        if day.dayofweek >= 5:
            ax.axvspan(day, day + pd.Timedelta(days=1), color=CLOSED, lw=0, zorder=0)
        else:
            ax.axvspan(at(d, 0), at(d, 4), color=CLOSED, lw=0, zorder=0)
            ax.axvspan(at(d, 20), at(d + pd.Timedelta(days=1), 0), color=CLOSED, lw=0, zorder=0)
        day = at(d + pd.Timedelta(days=1), 0)


def broken(series, max_gap="20min"):
    idx = series.index
    gaps = np.where(np.diff(idx.asi8) > pd.Timedelta(max_gap).value)[0]
    if not len(gaps):
        return series
    return pd.concat([series, pd.Series(np.nan, index=idx[gaps] + pd.Timedelta("1min"))]).sort_index()


def zoom(ax, st, tk, z0, z1, marks, title, hours):
    """1-minute share closes and token last trades (forward-filled up to 5 min) between z0 and z1."""
    sz = st[(st.index >= z0) & (st.index < z1)]
    tz_ = tk.price[(tk.index >= z0) & (tk.index < z1)].resample("1min").last().ffill(limit=5)
    for t, lab, yf in marks:
        x = pd.Timestamp(t, tz=ET)
        ax.axvline(x, color=MUTED, lw=0.7)
        ax.text(x + pd.Timedelta("3min"), yf, lab, transform=ax.get_xaxis_transform(), va="top", fontsize=8, color=INK2)
    ax.plot(tz_.index, tz_.values, color=TOKEN, lw=0.9, zorder=3)
    ax.plot(sz.index, sz.values, color=STOCK, lw=1.2, zorder=4)
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=hours))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax.set_xlim(z0, z1)
    ax.set_ylabel("USD")
    ax.set_title(title)


def figure1():
    start, end = pd.Timestamp("2026-10-22", tz=ET), pd.Timestamp("2026-11-27 20:00", tz=ET)
    st = pd.read_parquet("data/firstrate/panel_1min/NVDA_1min_UNADJUSTED_since2025-06-01.parquet")
    st = st[(st.datetime_et >= start) & (st.datetime_et < end)].set_index("datetime_et").close
    tk = pd.read_parquet("data/kraken/trades/NVDAxUSD.parquet")
    tk["t"] = tk.datetime_utc.dt.tz_convert(ET)
    tk = tk[(tk.t >= start) & (tk.t < end)].set_index("t")
    tb = pd.read_csv("output/nvda_compare/trade_level_basis.csv")
    tb["t"] = pd.to_datetime(tb.t_et, utc=True).dt.tz_convert(ET)
    basis = broken(tb.dropna(subset=["basis_bp"]).set_index("t").basis_bp.resample("15min").median().dropna(), "40min")

    fig = plt.figure(figsize=(6.6, 7.6))
    gs = fig.add_gridspec(3, 2, height_ratios=[1.2, 0.85, 1], hspace=0.5, wspace=0.25)
    events = [("2026-10-29 00:00", "29 Oct: NYT report", 0.98, "left"), ("2026-11-08 12:00", "8 Nov: board probe", 0.74, "left"),
              ("2026-11-12 00:00", "12 Nov: CEO resigns", 0.98, "left"), ("2026-11-17 16:20", "17 Nov: Q3 results", 0.86, "right"),
              ("2026-11-23 08:55", "23 Nov: CEO reinstated", 0.62, "right")]

    ax = fig.add_subplot(gs[0, :])
    shade_closed(ax, start, end)
    tok15 = tk.price.resample("15min").median().dropna()   # median: robust to single off-market weekend prints
    st15 = broken(st.resample("15min").last().dropna())
    ax.plot(tok15.index, tok15.values, color=TOKEN, lw=1.1, label="NVDAx token (Kraken, 24/7)", zorder=3)
    ax.plot(st15.index, st15.values, color=STOCK, lw=1.4, label="NVDA share (04:00-20:00 ET)", zorder=4)
    for t, lab, yf, ha in events:
        x = pd.Timestamp(t, tz=ET)
        ax.axvline(x, color=MUTED, lw=0.7, zorder=1)
        ax.text(x, yf, (" " + lab) if ha == "left" else (lab + " "), transform=ax.get_xaxis_transform(), va="top",
                ha=ha, fontsize=8, color=INK2, bbox=dict(facecolor="white", edgecolor="none", pad=0.6, alpha=0.85))
    ax.set_ylabel("USD")
    ax.set_title("(a) Price paths")
    ax.legend(loc="lower left", fontsize=8)
    ax.set_xticks([pd.Timestamp(d, tz=ET) for d in ["2026-10-22", "2026-10-26", "2026-10-29", "2026-11-02", "2026-11-05",
                                                       "2026-11-09", "2026-11-12", "2026-11-16", "2026-11-19", "2026-11-23", "2026-11-26"]])
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
    ax.set_xlim(start, end)

    ax = fig.add_subplot(gs[1, :])
    shade_closed(ax, start, end)
    ax.axhline(0, color=AXIS, lw=0.8)
    ax.plot(basis.index, basis.values, color=INK2, lw=0.9, zorder=3)
    for t, _, _, _ in events:
        ax.axvline(pd.Timestamp(t, tz=ET), color=MUTED, lw=0.7, zorder=1)
    ax.set_ylabel("basis (bp)")
    ax.set_title("(b) Dividend-adjusted basis, 15-min median")
    ax.set_xticks([pd.Timestamp(d, tz=ET) for d in ["2026-10-22", "2026-10-29", "2026-11-05", "2026-11-12", "2026-11-19",
                                                       "2026-11-26"]])
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
    ax.set_xlim(start, end)

    zoom(fig.add_subplot(gs[2, 0]), st, tk, pd.Timestamp("2026-11-12 07:30", tz=ET), pd.Timestamp("2026-11-12 11:00", tz=ET),
         [("2026-11-12 09:30", "09:30 open", 0.97)], "(c) 12 Nov, 1-min prices", [8, 9, 10, 11])
    zoom(fig.add_subplot(gs[2, 1]), st, tk, pd.Timestamp("2026-11-23 08:30", tz=ET), pd.Timestamp("2026-11-23 11:00", tz=ET),
         [("2026-11-23 08:55", "08:55 news", 0.3), ("2026-11-23 09:30", "09:30 open", 0.97)], "(d) 23 Nov, 1-min prices",
         [9, 10, 11])
    os.makedirs(OUT, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(f"{OUT}/Figure_1.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print("Figure_1 saved")


def figure2():
    cp = pd.read_csv("output/panel/closed_periods.csv")
    R = json.load(open("output/panel/results.json"))
    for c in ["gap", "r_tok", "r_w", "r_s"]:
        cp[c] = 100 * cp[c]
    wn = cp[(cp.kind == "weeknight") & (cp.n_tok >= 5)]
    wk = cp[(cp.kind == "weekend") & (cp.n_w >= 5)].dropna(subset=["r_w"])
    lim = 8
    fig, axes = plt.subplots(1, 3, figsize=(6.6, 2.9), sharey=True)
    panels = [(axes[0], wn.r_tok, wn.gap, "(a) Weeknights, 20:00-04:00 ET", "token return, 20:00-04:00 (%)"),
              (axes[1], wk.r_w, wk.gap, "(b) Weekends, before futures open", "token return, Fri 20:00-Sun 18:00 (%)"),
              (axes[2], wk.r_tok, wk.gap, "(c) Weekends, full closure", "token return, Fri 20:00-Mon 04:00 (%)")]
    for ax, x, y, title, xl in panels:
        ok = (x.abs() < lim) & (y.abs() < lim)
        ax.plot([-lim, lim], [-lim, lim], color=AXIS, lw=0.8, zorder=1)
        ax.scatter(x[ok], y[ok], s=5, color=INK2, alpha=0.28, lw=0, zorder=2)
        q = pd.qcut(x, 20, duplicates="drop")
        bm = pd.DataFrame({"x": x, "y": y}).groupby(q, observed=True).mean()
        ax.plot(bm.x, bm.y, "o", ms=3.6, color=STOCK, mec="white", mew=0.6, zorder=3)
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-lim, lim)
        ax.set_title(title, fontsize=8.6)
        ax.set_xlabel(xl, fontsize=8.2)
        b, c0 = np.polyfit(x, y, 1)
        r2 = np.corrcoef(x, y)[0, 1] ** 2
        ax.text(0.04, 0.96, f"slope {b:.2f}\nR² {r2:.2f}\nn = {len(x):,}", transform=ax.transAxes,
                va="top", fontsize=8.2, color=INK2)
    axes[0].set_ylabel("share gap (%)", fontsize=8.4)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(f"{OUT}/Figure_2.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print("Figure_2 saved")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["1", "2"])
    a = ap.parse_args()
    if a.only in (None, "1"):
        figure1()
    if a.only in (None, "2"):
        figure2()
