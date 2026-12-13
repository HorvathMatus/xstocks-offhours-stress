#!/usr/bin/env python3
"""
Third round of referee-requested analyses for paper A (output/nvda_revision3/results.json).

  windows   12 November anchored at the press release (GlobeNewswire, 08:48 ET), with the 8-K acceptance at 08:52:41
            as a sensitivity (exact trade timestamps on Kraken, first full minute for paired venue minutes); per venue
            in paired minutes: median signed basis, share above the high by more than 100 bp, volume, and the median of
            the paired gap; the same signed definitions on all 298 normal days before 29 October; seller-dollar shares
            without the largest inferred order clusters; the buyer share of the day's rich dollars
  side      H3 minus the reverse-side comparison within the same bootstrap draws (dates and weeks, 9,999 draws), a
            decomposition of each outcome into incidence (share of stock-days with any tail dollars) and the mean share
            given a positive day, on normal and extreme days, the distinct tokens and dates behind the tails, the
            overlap of premium executions on both sides, leave-one-date-out and leave-one-token-out ranges, and the
            eligibility counts that reconcile 4,066 with 4,063 stock-days and 2.98 with 2.91
  matched   the 15-minute matched comparison with the full set of design statistics and 9,999 date draws
Usage: python3 -I scripts/nvda_revision3.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nvda_revision import ET, PANEL, SCANDAL, load_trades, ts            # noqa: E402
from nvda_revision2 import (B, SEED, boot_weights, bybit_with_usd, contrast,   # noqa: E402
                            group_stats, shares)

OUT = "output/nvda_revision3"


def venue(tr, by, a, z):
    """Paired minutes from the first full minute at or after a: per-venue signed basis against the same share bar."""
    a_min = a.ceil("1min")
    k = tr[(tr.t >= a_min) & (tr.t < z)].copy()
    if k.empty:
        return {"paired": 0}
    k["minute"] = k.t.dt.floor("1min")
    kk = k.groupby("minute").agg(pk=("price", "last"), m=("m", "last"), S=("S", "last"), H=("high", "last"), usd_k=("usd", "sum"))
    j = kk.join(by[(by.index >= a_min) & (by.index < z)], how="inner").dropna()
    if j.empty:
        return {"paired": 0}
    out = {"paired": int(len(j)), "med_gap": float((1e4 * np.log(j.pk / j.px)).median())}
    for v, col, usd in (("kraken", "pk", "usd_k"), ("bybit", "px", "usd_y")):
        adj = j[col] / j.m
        out[v] = {"med_b": float((1e4 * np.log(adj / j.S)).median()),
                  "above100_pct": float(100 * (1e4 * np.log(adj / j.H) > 100).mean()), "usd_k": float(j[usd].sum())}
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    R = {}
    tr = load_trades("NVDA")
    by = bybit_with_usd()
    daily = pd.read_csv("output/panel/daily.csv").assign(date=lambda d: d.date.astype(str))
    nd = daily[daily.ticker == "NVDA"].set_index("date")
    normal_days = [d for d in sorted(tr.date.unique()) if d < SCANDAL and d in nd.index and not nd.extreme[d]]

    # ---- windows anchored at the release, with the filing as sensitivity
    d = "2026-11-12"
    rel, fil = ts(d, "08:48"), pd.Timestamp("2026-11-12 08:52:41", tz=ET)
    W = {"04:00-07:30": (ts(d, "04:00"), ts(d, "07:30")), "07:30-08:48": (ts(d, "07:30"), rel),
         "08:48-09:30": (rel, ts(d, "09:30")), "09:30-11:00": (ts(d, "09:30"), ts(d, "11:00")),
         "11:00-16:00": (ts(d, "11:00"), ts(d, "16:00")), "16:00-20:00": (ts(d, "16:00"), ts(d, "20:00")),
         "sens 07:30-08:52:41": (ts(d, "07:30"), fil), "sens 08:52:41-09:30": (fil, ts(d, "09:30"))}
    R["nov12"] = {}
    for k, (a, z) in W.items():
        x = tr[(tr.t >= a) & (tr.t < z)]
        R["nov12"][k] = {**shares(x), "venue": venue(tr, by, a, z)}
    # seller-dollar rich share without the largest inferred clusters (identical timestamps), 08:48-09:30
    x = tr[(tr.t >= rel) & (tr.t < ts(d, "09:30"))]
    s = x[x.side == "s"]
    cl = s.groupby("t").usd.sum().sort_values(ascending=False)
    R["nov12"]["clusters_0848_0930"] = {}
    for drop in (0, 1, 3, 5):
        keep = s[~s.t.isin(cl.index[:drop])]
        R["nov12"]["clusters_0848_0930"][str(drop)] = {"sell_rich_usd": float(100 * keep.usd[keep.rich].sum() / keep.usd.sum()),
                                                       "sell_rich_fills": float(100 * keep.rich.mean()), "sell_usd_k": float(keep.usd.sum() / 1e3)}
    day = tr[tr.date == d]
    R["nov12"]["buyer_share_of_rich_usd"] = float(100 * day.usd[day.rich & (day.side == "b")].sum() / day.usd[day.rich].sum())
    # normal days, same clock, signed definitions, all normal days
    nz = tr[tr.date.isin(normal_days)]
    hm = nz.t.dt.strftime("%H:%M")
    bench = {}
    for k, (h0, h1) in {"04:00-07:30": ("04:00", "07:30"), "07:30-08:48": ("07:30", "08:48"), "08:48-09:30": ("08:48", "09:30"),
                        "09:30-11:00": ("09:30", "11:00"), "11:00-16:00": ("11:00", "16:00")}.items():
        v_all = [venue(tr, by, ts(dd, h0), ts(dd, h1)) for dd in normal_days]
        ok = [v for v in v_all if v.get("paired", 0) > 0]
        pooled = {"paired": int(sum(v["paired"] for v in ok)), "days": len(ok)}
        if ok:
            pooled["med_gap"] = float(np.median([v["med_gap"] for v in ok]))
            for vv in ("kraken", "bybit"):
                pooled[vv] = {"med_b": float(np.median([v[vv]["med_b"] for v in ok])),
                              "above100_pct": float(np.mean([v[vv]["above100_pct"] for v in ok]))}
        bench[k] = {**shares(nz[(hm >= h0) & (hm < h1)]), "venue": pooled}
    R["normal_days"] = {"days": len(normal_days), **bench}
    # 23 November, first five minutes: venue figures and the Kraken dollar share
    e0 = ts("2026-11-23", "08:55")
    R["nov23_first5"] = {**shares(tr[(tr.t >= e0) & (tr.t < e0 + pd.Timedelta("5min"))]), "venue": venue(tr, by, e0, e0 + pd.Timedelta("5min"))}

    # ---- side test: decomposition, joint differences, influence
    rows = []
    for t in PANEL:
        x = load_trades(t)
        s_, b_ = x[x.side == "s"], x[x.side == "b"]
        g = pd.DataFrame({"usd": x.groupby("date").usd.sum(), "s_usd": s_.groupby("date").usd.sum(), "b_usd": b_.groupby("date").usd.sum(),
                          "s_rich": s_[s_.rich].groupby("date").usd.sum(), "b_cheap": b_[b_.cheap].groupby("date").usd.sum(),
                          "b_rich": b_[b_.rich].groupby("date").usd.sum(), "s_cheap": s_[s_.cheap].groupby("date").usd.sum(),
                          "rich": x[x.rich].groupby("date").usd.sum(), "cheap": x[x.cheap].groupby("date").usd.sum()}).fillna(0)
        g["ticker"] = t
        rows.append(g.reset_index())
    sd = pd.concat(rows, ignore_index=True)
    n_trade_days = len(sd)
    sd = sd.merge(daily[["ticker", "date", "extreme", "ret_bp"]], on=["ticker", "date"], how="inner")
    n_merged = len(sd)
    sd = sd[sd.usd > 0].copy()
    R["eligibility"] = {"panel_daily_rows": int(len(daily)), "stock_days_with_matched_trades_and_bar": int(n_trade_days),
                        "after_merge": int(n_merged), "after_positive_volume": int(len(sd)),
                        "daily_rows_without_bar_matched_trades": int(len(daily) - n_merged)}
    pc = lambda a, b: np.where(sd[b] > 0, 100 * sd[a] / sd[b].where(sd[b] > 0), np.nan)  # noqa: E731
    sd["sr"], sd["bc"], sd["br"], sd["sc"] = pc("s_rich", "s_usd"), pc("b_cheap", "b_usd"), pc("b_rich", "b_usd"), pc("s_cheap", "s_usd")
    sd["r"], sd["c"] = pc("rich", "usd"), pc("cheap", "usd")
    sd["dn"], sd["up"] = sd.extreme & (sd.ret_bp < 0), sd.extreme & (sd.ret_bp >= 0)
    nrm = ~sd.dn & ~sd.up
    dec = {}
    for nm, col, sel in (("seller_rich_down", "sr", sd.dn), ("seller_rich_normal", "sr", nrm), ("buyer_cheap_up", "bc", sd.up),
                         ("buyer_cheap_normal", "bc", nrm), ("buyer_rich_down", "br", sd.dn), ("seller_cheap_up", "sc", sd.up)):
        z = sd[sel].dropna(subset=[col])
        pos = z[z[col] > 0]
        dec[nm] = {"days": int(len(z)), "positive_days": int(len(pos)), "incidence_pct": float(100 * len(pos) / len(z)),
                   "mean_given_positive": float(pos[col].mean()) if len(pos) else None, "mean": float(z[col].mean()),
                   "tokens": sorted(pos.ticker.unique().tolist()), "dates": int(pos.date.nunique())}
    dec["overlap_down_both_sides_rich"] = int((sd.dn & (sd.s_rich > 0) & (sd.b_rich > 0)).sum())
    dec["overlap_up_both_sides_cheap"] = int((sd.up & (sd.b_cheap > 0) & (sd.s_cheap > 0)).sum())
    dec["down_any_rich"] = int((sd.dn & (sd.rich > 0)).sum())
    dec["up_any_cheap"] = int((sd.up & (sd.cheap > 0)).sum())
    R["decomposition"] = dec
    rng = np.random.default_rng(SEED)
    all_dates = pd.Index(sorted(sd.date.unique()))
    Wd, Ww = boot_weights(all_dates, rng), boot_weights(all_dates, rng, blocks=True)
    res = {}
    pts, mats = {}, {}
    for nm, ya, yb in (("h3", "sr", "bc"), ("reverse", "br", "sc"), ("h2", "r", "c")):
        dts, S = group_stats(sd, ya, yb, "dn", "up")
        idx = all_dates.get_indexer(dts)
        pts[nm], mats[nm] = float(contrast(S.sum(0))), (idx, S)
    for a_, b_ in (("h3", "reverse"), ("h3", "h2")):
        for lab, Wm in (("dates", Wd), ("weeks", Ww)):
            da = contrast(Wm[:, mats[a_][0]] @ mats[a_][1]) - contrast(Wm[:, mats[b_][0]] @ mats[b_][1])
            da = da[np.isfinite(da)]
            res[f"{a_}_minus_{b_}_{lab}"] = {"point": pts[a_] - pts[b_], "ci": [float(np.percentile(da, 2.5)), float(np.percentile(da, 97.5))],
                                             "p": float(2 * min((da <= 0).mean(), (da >= 0).mean()))}
    # leave one date out, leave one token out (point estimates)
    dts, S = group_stats(sd, "sr", "bc", "dn", "up")
    tot = S.sum(0)
    lodo = pd.Series([float(contrast(tot - S[i])) for i in range(len(dts))], index=dts).dropna()
    res["leave_one_date_out"] = {"min": float(lodo.min()), "max": float(lodo.max()), "most_influential_date": str((lodo - pts["h3"]).abs().idxmax()),
                                 "estimate_without_it": float(lodo[(lodo - pts["h3"]).abs().idxmax()])}
    loto = {t: float(contrast(group_stats(sd[sd.ticker != t], "sr", "bc", "dn", "up")[1].sum(0))) for t in PANEL}
    res["leave_one_token_out"] = {"min": float(min(loto.values())), "max": float(max(loto.values())),
                                  "min_token": min(loto, key=loto.get), "max_token": max(loto, key=loto.get)}
    res["points"] = pts
    R["side"] = res

    # ---- matched 15-minute design, full documentation
    iv = []
    for t in PANEL:
        x = load_trades(t)
        x["bin"] = x.t.dt.floor("15min")
        s_, b_ = x[x.side == "s"], x[x.side == "b"]
        g = pd.DataFrame({"usd": x.groupby("bin").usd.sum(), "s_usd": s_.groupby("bin").usd.sum(), "b_usd": b_.groupby("bin").usd.sum(),
                          "s_rich": s_[s_.rich].groupby("bin").usd.sum(), "b_cheap": b_[b_.cheap].groupby("bin").usd.sum(),
                          "date": x.groupby("bin").date.first(), "session": x.groupby("bin").session.first()}).fillna(0)
        sh = pd.read_parquet(f"data/firstrate/panel_1min/{t}_1min_UNADJUSTED_since2025-06-01.parquet", columns=["datetime_et", "close"])
        sh["bin"] = sh.datetime_et.dt.floor("15min")
        sb = sh.groupby("bin").close.last().to_frame()
        sb["d"] = sb.index.date
        sb["R"] = 100 * np.log(sb.close / sb.groupby("d").close.shift(1))
        n0 = len(g)
        g = g.join(sb[["R"]], how="inner")
        n1 = len(g)
        g = g.dropna(subset=["R"])
        g["lag_usd"] = g.groupby("date").usd.shift(1).fillna(0)
        g["ticker"] = t
        g.attrs["counts"] = (n0, n1, len(g))
        iv.append(g.reset_index())
    iv = pd.concat(iv, ignore_index=True)
    n_iv0 = len(iv)
    iv = iv[iv.R.abs() < 20]
    iv["absR"] = iv.R.abs()
    iv["hour"] = iv["bin"].dt.hour
    iv["q"] = iv.groupby("ticker").absR.rank(pct=True)
    iv["act"] = iv.groupby("ticker").lag_usd.transform(lambda v: pd.qcut(v.rank(method="first"), 3, labels=False))
    iv["sr"] = np.where(iv.s_usd > 0, 100 * iv.s_rich / iv.s_usd.where(iv.s_usd > 0), np.nan)
    iv["bc"] = np.where(iv.b_usd > 0, 100 * iv.b_cheap / iv.b_usd.where(iv.b_usd > 0), np.nan)
    large = iv[iv.q >= 0.98].copy()
    large["dir"] = np.where(large.R < 0, "down", "up")
    large["qbin"] = np.where(large.q >= 0.995, 2, 1)
    calm = iv[iv.q <= 0.5]
    base = calm.groupby(["ticker", "session"]).agg(sr0=("sr", "mean"), bc0=("bc", "mean"))
    large = large.join(base, on=["ticker", "session"])
    large["y"] = np.where(large.dir == "down", large.sr - large.sr0, large.bc - large.bc0)
    strata = ["ticker", "session", "hour", "qbin", "act"]
    elig = large.dropna(subset=["y"])
    design = {"intervals_with_trades_and_share_return": int(n_iv0), "after_abs_return_cap": int(len(iv)),
              "large_down": int((large.dir == "down").sum()), "large_up": int((large.dir == "up").sum()),
              "large_down_with_seller_volume": int(((elig.dir == "down")).sum()), "large_up_with_buyer_volume": int(((elig.dir == "up")).sum())}

    def cells(df):
        out = []
        for key, c in df.groupby(strata):
            dn_, up_ = c[c.dir == "down"], c[c.dir == "up"]
            if len(dn_) and len(up_):
                out.append({"key": key, "w": min(len(dn_), len(up_)), "n_dn": len(dn_), "n_up": len(up_), "a": dn_.y.mean(), "b": up_.y.mean(),
                            "absR_dn": dn_.absR.mean(), "absR_up": up_.absR.mean(), "lag_dn": dn_.lag_usd.mean(), "lag_up": up_.lag_usd.mean(),
                            "ticker": key[0], "dates": set(c.date)})
        return pd.DataFrame(out)

    def effect(df):
        c = cells(df)
        if c.empty:
            return np.nan
        return float(np.average(c.a - c.b, weights=c.w))

    R["matched"] = {}
    for lab, df in (("all", elig), ("ex_nvda", elig[elig.ticker != "NVDA"])):
        c = cells(df)
        w = c.w / c.w.sum()
        kept_idx = set()
        for key in c.key:
            kept_idx.update(df.groupby(strata).get_group(key).index)
        kept = df.loc[sorted(kept_idx)]
        excl = df.drop(index=list(kept_idx))
        dts = pd.Index(sorted(df.date.unique()))
        by_date = {dd: g for dd, g in df.groupby("date")}
        rr = np.random.default_rng(SEED)
        draws = []
        for _ in range(B):
            pick = rr.choice(dts, len(dts))
            draws.append(effect(pd.concat([by_date[p] for p in pick], ignore_index=True)))
        draws = np.array([v for v in draws if np.isfinite(v)])
        eff = float(np.average(c.a - c.b, weights=c.w))
        R["matched"][lab] = {
            "effect": eff, "component_seller_rich_excess_down": float(np.average(c.a, weights=c.w)),
            "component_buyer_cheap_excess_up": float(np.average(c.b, weights=c.w)),
            "ci": [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))],
            "p": float(2 * min((draws <= 0).mean(), (draws >= 0).mean())), "draws": int(len(draws)),
            "cells": int(len(c)), "sum_min_counts": int(c.w.sum()), "down_in_cells": int(c.n_dn.sum()), "up_in_cells": int(c.n_up.sum()),
            "eligible_down": int((df.dir == "down").sum()), "eligible_up": int((df.dir == "up").sum()),
            "max_cell_weight": float(w.max()), "top10_cells_weight": float(w.nlargest(10).sum()),
            "weight_by_token": {k: float(v) for k, v in (c.groupby("ticker").w.sum() / c.w.sum()).sort_values(ascending=False).head(5).items()},
            "balance_weighted": {"absR_down": float(np.average(c.absR_dn, weights=c.w)), "absR_up": float(np.average(c.absR_up, weights=c.w)),
                                 "lag_usd_down": float(np.average(c.lag_dn, weights=c.w)), "lag_usd_up": float(np.average(c.lag_up, weights=c.w))},
            "balance_unmatched": {"absR_down": float(df[df.dir == "down"].absR.mean()), "absR_up": float(df[df.dir == "up"].absR.mean())},
            "excluded": {"n": int(len(excl)), "absR_mean": float(excl.absR.mean()) if len(excl) else None,
                         "absR_mean_kept": float(kept.absR.mean()), "share_top_half_pct_excluded": float((excl.q >= 0.995).mean()) if len(excl) else None},
            "dates": int(len(dts))}
    R["matched"]["design"] = design
    json.dump(R, open(f"{OUT}/results.json", "w"), indent=1, default=str)
    print("done")




def clusters_and_onset():
    """Seller clusters in the release window and the timing of the first rich trades on 12 November; updates results.json."""
    R = json.load(open(f"{OUT}/results.json"))
    tr = load_trades("NVDA")
    d = "2026-11-12"
    rel = ts(d, "08:48")
    x = tr[(tr.t >= rel) & (tr.t < ts(d, "09:30"))]
    s = x[x.side == "s"]
    cl = s.groupby("t").agg(usd=("usd", "sum"), b=("b", "median"))
    big = cl[cl.usd > 10_000]
    top3 = cl.usd.nlargest(3).index
    rest = s[~s.t.isin(top3)]
    R["nov12"]["sellers_0848_0930"] = {"fills": int(len(s)), "clusters": int(len(cl)), "big_clusters": int(len(big)),
                                       "big_med_b": float(big.b.median()), "ex3_med_b": float(rest.b.median()),
                                       "largest_cluster_usd_k": float(cl.usd.max() / 1e3)}
    day = tr[(tr.t >= ts(d, "07:30")) & (tr.t < rel)]
    rich = day[day.rich]
    R["nov12"]["pre_release"] = {"first_rich": str(rich.t.min().strftime("%H:%M:%S")) if len(rich) else None,
                                 "rich_trades": int(len(rich)), "rich_usd_k": float(rich.usd.sum() / 1e3),
                                 "rich_buyer_usd_pct": float(100 * rich.usd[rich.side == "b"].sum() / rich.usd.sum()) if len(rich) else None,
                                 "rich_usd_0840_0848_k": float(rich[rich.t >= ts(d, "08:40")].usd.sum() / 1e3)}
    R["nov12"]["day_rich_usd_k"] = float(tr[(tr.date == d) & tr.rich].usd.sum() / 1e3)
    json.dump(R, open(f"{OUT}/results.json", "w"), indent=1, default=str)
    print(R["nov12"]["sellers_0848_0930"], R["nov12"]["pre_release"])


if __name__ == "__main__":
    clusters_and_onset() if sys.argv[1:] == ["clusters"] else main()
