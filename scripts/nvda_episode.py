#!/usr/bin/env python3
"""
The Nvidia episode, day by day and trade by trade (paper A: Nvidia under stress).

Inputs (run first): panel_analysis.py --save-trades (output/wide/trades/NVDA.parquet and output/wide/daily.csv;
NVDA's numbers do not depend on which other tokens are in the run), stress_persistence.py (episodes.csv),
output/panel/daily.csv (the 15-token panel of the letter, for percentiles).

  1. days:      every trading day from 22 October to 27 November 2026, and averages over NVDA's normal and extreme
                days before 29 October, of share return and range, token trades and volume, median and mean
                absolute basis, rich and cheap volume (ORD > 100 bp, percent of token dollar volume), the buyer
                share of token volume, and the money left on the table after a 10 bp fee
  2. who:       12 November, 08:30-11:00 ET: token volume by aggressor side and trade size, its median basis and
                the share printed above the share's high
  3. persist:   rich and cheap out-of-range episodes (> 50 bp) of NVDA from 5 to 27 November against NVDA before
                29 October: share ended within 1, 5, 15 and 60 minutes (Kaplan-Meier)
  4. ranks:     where NVDA's 12 November ranks among all 15-token stock-days in out-of-range and rich volume

Outputs: output/nvda_episode/days.csv, results.json
Usage:   python3 -I scripts/nvda_episode.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stress_persistence import km   # noqa: E402

OUT = "output/nvda_episode"
START, END, SCANDAL = "2026-10-22", "2026-11-27", "2026-10-29"
FEE = 10.0


def day_stats(z):
    adj = z.price / z.m
    rich = (adj > z.high) & (z.ord > 100)
    cheap = (adj < z.low) & (z.ord > 100)
    usd = z.usd.sum()
    return {"trades": len(z), "usd_k": usd / 1e3, "med_b": z.b.median(), "mean_abs_b": z.b.abs().mean(),
            "rich_pct": 100 * z.usd[rich].sum() / usd if usd else np.nan,
            "cheap_pct": 100 * z.usd[cheap].sum() / usd if usd else np.nan,
            "buy_pct": 100 * z.usd[z.side == "b"].sum() / usd if usd else np.nan,
            "money_k": (z.usd * np.clip(z.ord - FEE, 0, None)).sum() / 1e4 / 1e3}


def main():
    os.makedirs(OUT, exist_ok=True)
    tr = pd.read_parquet("output/wide/trades/NVDA.parquet").dropna(subset=["high", "ord"])
    tr["date"] = tr.date.astype(str)
    daily = pd.read_csv("output/wide/daily.csv")
    nd = daily[daily.ticker == "NVDA"].copy()
    nd["date"] = nd.date.astype(str)
    nd = nd.set_index("date")
    R = {}

    # 1. day by day
    rows = []
    for d, z in tr[(tr.date >= START) & (tr.date <= END)].groupby("date"):
        r = {"date": d, "ret_pct": nd.ret_bp.get(d, np.nan) / 100, "range_pct": nd.range_bp.get(d, np.nan) / 100,
             "extreme": bool(nd.extreme.get(d, False)), **day_stats(z)}
        rows.append(r)
    days = pd.DataFrame(rows)
    days.to_csv(f"{OUT}/days.csv", index=False)
    pre = tr[tr.date < SCANDAL]
    pre_days = nd[nd.index < SCANDAL]
    for lab, ext in (("pre_normal", False), ("pre_extreme", True)):
        sel = pre_days.index[pre_days.extreme == ext]
        per_day = pd.DataFrame([day_stats(z) for _, z in pre[pre.date.isin(sel)].groupby("date")])
        R[lab] = {"days": int(len(sel)), **{k: float(per_day[k].mean()) for k in per_day},
                  "ret_abs_pct": float(pre_days.loc[sel].ret_bp.abs().mean() / 100),
                  "range_pct": float(pre_days.loc[sel].range_bp.mean() / 100)}
    R["days"] = days.to_dict(orient="records")
    ep = tr[(tr.date >= SCANDAL) & (tr.date <= END)]
    R["episode_money_k"] = float((ep.usd * np.clip(ep.ord - FEE, 0, None)).sum() / 1e7)
    R["episode_rich_money_share"] = float((ep.usd * np.clip(ep.ord - FEE, 0, None))[(ep.price / ep.m) > ep.high].sum()
                                          / (ep.usd * np.clip(ep.ord - FEE, 0, None)).sum())
    R["nov12_money_share_of_episode"] = float(days.set_index("date").money_k["2026-11-12"] / days.money_k.sum())
    R["all_sample_money_k"] = float((tr.usd * np.clip(tr.ord - FEE, 0, None)).sum() / 1e7)
    rich_ep = (ep.price / ep.m) > ep.high
    R["episode_costs"] = {}
    for c in (10, 20, 50, 100):
        prof = ep.usd * np.clip(ep.ord - c, 0, None) / 1e4
        R["episode_costs"][str(c)] = {"money_k": float(prof.sum() / 1e3), "rich_share": float(prof[rich_ep].sum() / prof.sum()),
                                      "nov12_share": float(prof[ep.date == "2026-11-12"].sum() / prof.sum()),
                                      "usd_profitable_k": float(ep.usd[ep.ord > c].sum() / 1e3)}
    # who earned it on 12 November: profit split by the aggressor's side (seller-initiated rich trades are arbitrage)
    n12 = ep[ep.date == "2026-11-12"]
    prof12 = n12.usd * np.clip(n12.ord - FEE, 0, None) / 1e4
    R["nov12_profit_seller_initiated_share"] = float(prof12[n12.side == "s"].sum() / prof12.sum())

    # 2. who traded on the morning of 12 November
    w = tr[(tr.t >= pd.Timestamp("2026-11-12 08:30", tz="America/New_York")) &
           (tr.t < pd.Timestamp("2026-11-12 11:00", tz="America/New_York"))].copy()
    w["size"] = pd.cut(w.usd, [0, 1_000, 10_000, np.inf], labels=["<1k", "1k-10k", ">10k"])
    w["above"] = (w.price / w.m) > w.high
    who = []
    for (side, size), z in w.groupby(["side", "size"], observed=True):
        who.append({"side": "buy" if side == "b" else "sell", "size": str(size), "trades": len(z),
                    "usd_share": float(z.usd.sum() / w.usd.sum()), "med_b": float(z.b.median()),
                    "above_high_share": float(z.above.mean())})
    R["nov12_who"] = who
    R["nov12_window"] = {"trades": len(w), "usd_k": float(w.usd.sum() / 1e3), "buy_share": float(w.usd[w.side == "b"].sum() / w.usd.sum()),
                         "largest_trade_k": float(w.usd.max() / 1e3), "median_trade_usd": float(w.usd.median())}

    # 3. persistence of out-of-range episodes
    eps = pd.read_csv("output/stress_persistence/episodes.csv")
    eps = eps[eps.ticker == "NVDA"]
    eps["date"] = eps.date.astype(str)
    R["persist"] = {}
    for lab, sel in (("before", eps.date < SCANDAL), ("stress", (eps.date >= "2026-11-05") & (eps.date <= END))):
        for side in ("rich", "cheap"):
            z = eps[sel & (eps.side == side)]
            if len(z) >= 5:
                R["persist"][f"{lab}_{side}"] = {"n": int(len(z)), "ended_by": {str(h): float(v) for h, v in
                                                                                 km(z.dur, z.censored, [1, 5, 15, 60]).items()}}

    # 5. what drove the premium: 5-minute intervals, basis and net rich volume on order flow and the share's moves
    import statsmodels.formula.api as smf
    s = pd.read_parquet("data/firstrate/panel_1min/NVDA_1min_UNADJUSTED_since2025-06-01.parquet",
                        columns=["datetime_et", "high", "low", "close"])
    x = tr.copy()
    adj = x.price / x.m
    x["rich"] = np.where((adj > x.high) & (x.ord > 100), x.usd, 0.0)
    x["cheap"] = np.where((adj < x.low) & (x.ord > 100), x.usd, 0.0)
    x["buy"] = np.where(x.side == "b", x.usd, 0.0)
    x["bw"] = x.b * x.usd
    x["bin"] = x.t.dt.floor("5min")
    g = x.groupby("bin").agg(usd=("usd", "sum"), rich=("rich", "sum"), cheap=("cheap", "sum"), buy=("buy", "sum"),
                             bw=("bw", "sum"), date=("date", "first"))
    s["bin"] = s.datetime_et.dt.floor("5min")
    sb = s.groupby("bin").agg(close=("close", "last"), hi=("high", "max"), lo=("low", "min"))
    sb["d"] = sb.index.date
    sb["R"] = 100 * np.log(sb.close / sb.groupby("d").close.shift(1))
    sb["rng"] = 100 * np.log(sb.hi / sb.lo)
    g = g.join(sb[["R", "rng"]], how="inner").dropna(subset=["R"])
    g["ofi"] = 100 * (2 * g.buy - g.usd) / g.usd
    g["vwb"] = g.bw / g.usd
    g["net"] = 100 * (g.rich - g.cheap) / g.usd
    g["Rm"], g["Rp"], g["lusd"] = np.clip(-g.R, 0, None), np.clip(g.R, 0, None), np.log(g.usd)
    R["intervals"] = {}
    for lab, sel, fe in (("pre", g.date < SCANDAL, " + C(date)"), ("stress", (g.date >= "2026-11-05") & (g.date <= END), " + C(date)"),
                         ("nov12", g.date == "2026-11-12", "")):
        z = g[sel]
        R["intervals"][lab] = {"n": int(len(z)), "corr_vwb_ofi": float(z.vwb.corr(z.ofi))}
        for yv in ("vwb", "net"):
            m = smf.ols(f"{yv} ~ ofi + Rm + Rp + rng + lusd{fe}", z).fit(cov_type="HC1")
            R["intervals"][lab][yv] = {k: {"b": float(m.params[k]), "se": float(m.bse[k]), "p": float(m.pvalues[k])}
                                       for k in ("ofi", "Rm", "Rp", "rng")}
            R["intervals"][lab][yv]["r2"] = float(m.rsquared)

    # 4. ranks of 12 November among the 15-token stock-days of the letter's panel
    pdaily = pd.read_csv("output/panel/daily.csv")
    pdaily["ord_share"] = pdaily.usd_ord100 / pdaily.usd
    pdaily["rich_usd"] = pdaily.usd_rich100
    x = pdaily[(pdaily.ticker == "NVDA") & (pdaily.date.astype(str) == "2026-11-12")].iloc[0]
    R["rank_nov12"] = {"stock_days": int(len(pdaily)),
                       "rank_usd_ord100": int((pdaily.usd_ord100 > x.usd_ord100).sum() + 1),
                       "rank_ord_share": int((pdaily.ord_share > x.ord_share).sum() + 1),
                       "share_of_panel_ord100_usd": float(x.usd_ord100 / pdaily.usd_ord100.sum())}
    json.dump(R, open(f"{OUT}/results.json", "w"), indent=1, default=str)
    print(days[["date", "ret_pct", "range_pct", "trades", "usd_k", "med_b", "mean_abs_b", "rich_pct", "cheap_pct", "buy_pct", "money_k"]].round(1).to_string(index=False))
    print(json.dumps({k: v for k, v in R.items() if k != "days"}, indent=1, default=str)[:4000])


if __name__ == "__main__":
    main()
