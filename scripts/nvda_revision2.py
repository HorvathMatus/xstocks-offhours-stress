#!/usr/bin/env python3
"""
Second round of referee-requested analyses for paper A (output/nvda_revision2/results.json).

  windows   12 and 23 November in non-overlapping windows covering 04:00-20:00 ET, split at the SEC acceptance times of
            Nvidia's 8-K filings (08:52 ET on 12 November, 08:57 ET on 23 November) and at the share's jump (08:55 on
            23 November), with nested windows after the jump labelled as such, the morning window 08:30-11:00, and the
            same clock windows on normal days before 29 October. Shares are reported in dollars and in fills, by side.
            Window sums are checked against the day totals.
  onset     first minute from 04:00 on 12 November in which more than half of the token volume of the last 15 minutes
            printed more than 100 bp above the share's high, and the share of the day's premium-side dollar deviation
            (beyond 10 bp) before the filing time
  venues    in every minute in which both venues traded, each venue's last price against the same share bar: signed and
            absolute basis, share of minutes more than 100 bp above the high, volume and coverage, with normal days
  side      the stock-day test of H3 with dollar and fill denominators, buyer-rich and seller-cheap shares, a minimum
            activity rule, the absolute-return rule for extreme days, a panel chosen on turnover before 29 October, and
            the margin-pair contrast, with 9,999 bootstrap draws (seed 20261212) over dates and over weekly blocks, the
            same draws for every paired comparison, percentile intervals
  matched   the same contrast in 15-minute intervals: large down and up moves of the share (top 2% of a token's absolute
            15-minute returns) matched within token, session, hour and lagged activity, each against the token's calm
            intervals (absolute return below the median)
  persist   non-overlapping episodes (a new episode can start only after the previous one ended) and a worked example
  ofi       the implied 12 November order-flow slope (normal slope plus interaction) with its own HAC standard error

Usage: python3 -I scripts/nvda_revision2.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nvda_revision import (ET, MARGIN, PANEL, SCANDAL, bybit_minutes, km_ci, load_trades, ts)   # noqa: E402

OUT = "output/nvda_revision2"
SEED, B = 20261212, 9999
FILING = {"2026-11-12": "08:52", "2026-11-23": "08:57"}


def shares(z):
    """Dollar and fill shares by side, basis and volume for a set of matched trades."""
    if z.empty:
        return {"trades": 0}
    s, b = z[z.side == "s"], z[z.side == "b"]
    usd = z.usd.sum()

    def frac(x, mask, dollars=True):
        if len(x) == 0:
            return None
        return float(100 * (x.usd[mask].sum() / x.usd.sum() if dollars else mask.mean()))
    return {"trades": int(len(z)), "usd_k": float(usd / 1e3), "med_b": float(z.b.median()),
            "rich_pct": float(100 * z.usd[z.rich].sum() / usd), "cheap_pct": float(100 * z.usd[z.cheap].sum() / usd),
            "rich_usd_k": float(z.usd[z.rich].sum() / 1e3), "buy_pct": float(100 * b.usd.sum() / usd),
            "sell_rich_usd": frac(s, s.rich), "sell_rich_fills": frac(s, s.rich, False),
            "buy_cheap_usd": frac(b, b.cheap), "buy_cheap_fills": frac(b, b.cheap, False),
            "buy_rich_usd": frac(b, b.rich), "sell_cheap_usd": frac(s, s.cheap),
            "sell_above_high_any": float(100 * ((s.price / s.m) > s.high).mean()) if len(s) else None}


def venue_minutes(tr, by, a, z):
    k = tr[(tr.t >= a) & (tr.t < z)].copy()
    if k.empty:
        return {"paired": 0}
    k["minute"] = k.t.dt.floor("1min")
    kk = k.groupby("minute").agg(pk=("price", "last"), m=("m", "last"), S=("S", "last"), H=("high", "last"),
                                 L=("low", "last"), usd_k=("usd", "sum"))
    yy = by[(by.index >= a) & (by.index < z)]
    j = kk.join(yy, how="inner").dropna()
    if j.empty:
        return {"paired": 0, "kraken_minutes": int(len(kk)), "bybit_minutes": int(len(yy))}
    out = {"paired": int(len(j)), "kraken_minutes": int(len(kk)), "bybit_minutes": int(len(yy)),
           "med_gap": float((1e4 * np.log(j.pk / j.px)).median())}
    for v, col in (("kraken", "pk"), ("bybit", "px")):
        adj = j[col] / j.m
        bas = 1e4 * np.log(adj / j.S)
        ordh = 1e4 * np.log(adj / j.H)
        out[v] = {"med_b": float(bas.median()), "med_abs_b": float(bas.abs().median()),
                  "above_high_100_pct": float(100 * (ordh > 100).mean())}
    out["kraken"]["usd_k"] = float(j.usd_k.sum())
    out["bybit"]["usd_k"] = float(j.usd_y.sum())
    return out


def bybit_with_usd():
    b = pd.read_csv("data/bybit/klines/NVDAXUSDT_daily_0400_2000.csv", parse_dates=["start_utc"])
    u = pd.read_csv("data/bybit/klines/USDCUSDT_daily_0400_2000.csv", parse_dates=["start_utc"])
    b = b.merge(u[["start_utc", "close"]].rename(columns={"close": "usdc"}), on="start_utc", how="left")
    b["usdc"] = b.usdc.ffill().bfill()
    b = b[b.volume > 0]
    b["minute"] = b.start_utc.dt.tz_convert(ET)
    return b.set_index("minute").assign(px=lambda d: d.close / d.usdc, usd_y=lambda d: d.turnover / d.usdc / 1e3)[["px", "usd_y"]]


# ------------------------------------------------------------------ bootstrap of saturated group means
def group_stats(df, ya, yb, dn, up):
    """Per-date sums and counts for: a on normal, a on down, b on normal, b on up."""
    d = df.copy()
    d["g_a_n"], d["g_a_d"] = (~d[dn] & ~d[up] & d[ya].notna()), (d[dn] & d[ya].notna())
    d["g_b_n"], d["g_b_u"] = (~d[dn] & ~d[up] & d[yb].notna()), (d[up] & d[yb].notna())
    rows = []
    for date, x in d.groupby("date"):
        rows.append([x.loc[x.g_a_n, ya].sum(), x.g_a_n.sum(), x.loc[x.g_a_d, ya].sum(), x.g_a_d.sum(),
                     x.loc[x.g_b_n, yb].sum(), x.g_b_n.sum(), x.loc[x.g_b_u, yb].sum(), x.g_b_u.sum()])
    return pd.Index(sorted(d.date.unique())), np.array(rows, float)


def contrast(M):
    """M: (..., 8) sums/counts -> (rise of a on down days) - (rise of b on up days)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return (M[..., 2] / M[..., 3] - M[..., 0] / M[..., 1]) - (M[..., 6] / M[..., 7] - M[..., 4] / M[..., 5])


def boot_weights(dates, rng, blocks=False):
    D = len(dates)
    if not blocks:
        return rng.multinomial(D, np.ones(D) / D, size=B).astype(float)
    wk = pd.to_datetime(dates).to_period("W").astype(str)
    codes, uniq = pd.factorize(wk)
    K = len(uniq)
    Wb = rng.multinomial(K, np.ones(K) / K, size=B).astype(float)
    return Wb[:, codes]


def side_block(df, ya, yb, dn, up, dates_ref=None):
    dates, S = group_stats(df, ya, yb, dn, up)
    point = float(contrast(S.sum(0)))
    return dates, S, point


def main():
    os.makedirs(OUT, exist_ok=True)
    R = {}
    tr = load_trades("NVDA")
    by = bybit_with_usd()
    daily = pd.read_csv("output/panel/daily.csv").assign(date=lambda d: d.date.astype(str))
    nd = daily[daily.ticker == "NVDA"].set_index("date")
    normal_days = [d for d in sorted(tr.date.unique()) if d < SCANDAL and d in nd.index and not nd.extreme[d]]

    # ---- windows
    R["windows"] = {}
    W12 = [("04:00", "07:30"), ("07:30", "08:52"), ("08:52", "09:30"), ("09:30", "11:00"), ("11:00", "16:00"), ("16:00", "20:00")]
    W23 = [("04:00", "08:55"), ("08:55", "09:30"), ("09:30", "11:00"), ("11:00", "16:00"), ("16:00", "20:00")]
    NEST23 = [("08:55", "09:00"), ("08:55", "09:25")]
    for d, wins, nest in (("2026-11-12", W12, [("08:30", "11:00")]), ("2026-11-23", W23, NEST23)):
        day = tr[tr.date == d]
        E = {"day": shares(day)}
        tot_rich = 0.0
        for h0, h1 in wins:
            z = tr[(tr.t >= ts(d, h0)) & (tr.t < ts(d, h1))]
            E[f"{h0}-{h1}"] = {**shares(z), "venue": venue_minutes(tr, by, ts(d, h0), ts(d, h1))}
            tot_rich += z.usd[z.rich].sum()
        for h0, h1 in nest:
            z = tr[(tr.t >= ts(d, h0)) & (tr.t < ts(d, h1))]
            E[f"nested {h0}-{h1}"] = {**shares(z), "venue": venue_minutes(tr, by, ts(d, h0), ts(d, h1))}
        E["check_rich_usd_k"] = {"windows_sum": float(tot_rich / 1e3), "day_total": float(day.usd[day.rich].sum() / 1e3)}
        R["windows"][d] = E
    bench = {}
    nz = tr[tr.date.isin(normal_days)]
    hm = nz.t.dt.strftime("%H:%M")
    for h0, h1 in [("04:00", "07:30"), ("07:30", "08:52"), ("08:52", "09:30"), ("09:30", "11:00"), ("11:00", "16:00")]:
        z = nz[(hm >= h0) & (hm < h1)]
        bv = {}
        sub = []
        for dd in normal_days[-60:]:                      # venue benchmark: the last 60 normal days before the scandal
            sub.append(venue_minutes(tr, by, ts(dd, h0), ts(dd, h1)))
        ok = [v for v in sub if v.get("paired", 0) > 0]
        if ok:
            bv = {"paired": int(sum(v["paired"] for v in ok)),
                  "kraken_med_abs_b": float(np.median([v["kraken"]["med_abs_b"] for v in ok])),
                  "bybit_med_abs_b": float(np.median([v["bybit"]["med_abs_b"] for v in ok])),
                  "med_gap": float(np.median([v["med_gap"] for v in ok]))}
        bench[f"{h0}-{h1}"] = {**shares(z), "venue": bv}
    R["windows"]["normal_days"] = {"days": len(normal_days), **bench}

    # ---- onset
    d12 = tr[(tr.date == "2026-11-12")].set_index("t").sort_index()
    rich_usd = (d12.usd * d12.rich).resample("1min").sum()
    all_usd = d12.usd.resample("1min").sum()
    roll = rich_usd.rolling(15, min_periods=1).sum() / all_usd.rolling(15, min_periods=1).sum()
    onset = roll[(roll > 0.5) & (all_usd.rolling(15, min_periods=1).sum() > 0)].index.min()
    dev = (d12.usd * np.clip(d12.ord - 10, 0, None) / 1e4)[d12.rich]
    fil = ts("2026-11-12", "08:52")
    first_trade = d12.index.min()
    R["onset"] = {"first_token_trade": str(first_trade.strftime("%H:%M")), "onset_minute": str(onset.strftime("%H:%M")) if onset == onset else None,
                  "premium_dev_before_filing_share": float(dev[dev.index < fil].sum() / dev.sum()),
                  "rich_usd_before_filing_share": float((d12.usd * d12.rich)[d12.index < fil].sum() / (d12.usd * d12.rich).sum()),
                  "med_b_before_0730": float(d12[d12.index < ts("2026-11-12", "07:30")].b.median()) if (d12.index < ts("2026-11-12", "07:30")).any() else None}

    # ---- side test on stock-days, extended
    rows = []
    for t in sorted(f[:-8] for f in os.listdir("output/wide/trades") if f.endswith(".parquet")):
        x = load_trades(t)
        s, b = x[x.side == "s"], x[x.side == "b"]
        g = pd.DataFrame({
            "usd": x.groupby("date").usd.sum(), "n": x.groupby("date").size(),
            "s_usd": s.groupby("date").usd.sum(), "s_n": s.groupby("date").size(),
            "b_usd": b.groupby("date").usd.sum(), "b_n": b.groupby("date").size(),
            "s_rich_usd": s[s.rich].groupby("date").usd.sum(), "s_rich_n": s[s.rich].groupby("date").size(),
            "b_cheap_usd": b[b.cheap].groupby("date").usd.sum(), "b_cheap_n": b[b.cheap].groupby("date").size(),
            "b_rich_usd": b[b.rich].groupby("date").usd.sum(), "s_cheap_usd": s[s.cheap].groupby("date").usd.sum(),
            "rich_usd": x[x.rich].groupby("date").usd.sum(), "cheap_usd": x[x.cheap].groupby("date").usd.sum(),
            "pre_usd": x[x.date < SCANDAL].groupby("date").usd.sum()}).fillna(0)
        g["ticker"] = t
        rows.append(g.reset_index())
    sd = pd.concat(rows, ignore_index=True)
    wdaily = pd.read_csv("output/wide/daily.csv").assign(date=lambda d: d.date.astype(str))[["ticker", "date", "extreme", "ret_bp"]]
    sd = sd.merge(wdaily, on=["ticker", "date"], how="inner")
    sd = sd[sd.usd > 0].copy()
    pct = lambda num, den: np.where(sd[den] > 0, 100 * sd[num] / sd[den].where(sd[den] > 0), np.nan)  # noqa: E731
    sd["sr_usd"], sd["bc_usd"] = pct("s_rich_usd", "s_usd"), pct("b_cheap_usd", "b_usd")
    sd["sr_n"], sd["bc_n"] = pct("s_rich_n", "s_n"), pct("b_cheap_n", "b_n")
    sd["br_usd"], sd["sc_usd"] = pct("b_rich_usd", "b_usd"), pct("s_cheap_usd", "s_usd")
    sd["r_usd"], sd["c_usd"] = pct("rich_usd", "usd"), pct("cheap_usd", "usd")
    sd["dn"] = sd.extreme & (sd.ret_bp < 0)
    sd["up"] = sd.extreme & (sd.ret_bp >= 0)
    sd["dn_cc"] = sd.ret_bp <= -500
    sd["up_cc"] = sd.ret_bp >= 500
    panel15 = sd[sd.ticker.isin(PANEL)]
    pre_turn = sd[sd.date < SCANDAL].groupby("ticker").usd.sum().sort_values(ascending=False)
    panel_pre = sd[sd.ticker.isin(pre_turn.index[:15])]
    rng = np.random.default_rng(SEED)
    variants = {
        "dollars": (panel15, "sr_usd", "bc_usd", "dn", "up"),
        "fills": (panel15, "sr_n", "bc_n", "dn", "up"),
        "all_trades": (panel15, "r_usd", "c_usd", "dn", "up"),
        "other_sides": (panel15, "br_usd", "sc_usd", "dn", "up"),
        "min_activity": (panel15[(panel15.s_usd >= 1000) & (panel15.b_usd >= 1000) & (panel15.s_n >= 5) & (panel15.b_n >= 5)], "sr_usd", "bc_usd", "dn", "up"),
        "abs_return_rule": (panel15, "sr_usd", "bc_usd", "dn_cc", "up_cc"),
        "pre_turnover_panel": (panel_pre, "sr_usd", "bc_usd", "dn", "up"),
        "ex_nvda": (panel15[panel15.ticker != "NVDA"], "sr_usd", "bc_usd", "dn", "up"),
        "margin_post": (panel15[(panel15.date >= "2026-02-20") & panel15.ticker.isin(MARGIN)], "sr_usd", "bc_usd", "dn", "up"),
        "other_post": (panel15[(panel15.date >= "2026-02-20") & ~panel15.ticker.isin(MARGIN)], "sr_usd", "bc_usd", "dn", "up"),
    }
    all_dates = pd.Index(sorted(sd.date.unique()))
    Wd = boot_weights(all_dates, rng)
    Wb = boot_weights(all_dates, rng, blocks=True)
    R["side"] = {"draws": B, "seed": SEED, "pre_turnover_panel_tokens": list(pre_turn.index[:15])}
    draws = {}
    for nm, (df, ya, yb, dn, up) in variants.items():
        dts, S, point = side_block(df, ya, yb, dn, up)
        idx = all_dates.get_indexer(dts)
        res = {"point": point, "stock_days": int(len(df)), "dates": int(df.date.nunique()), "tokens": int(df.ticker.nunique()),
               "down_days": int(df[dn].sum()), "up_days": int(df[up].sum()),
               "down_days_with_tail": int((df[dn] & (df[ya] > 0)).sum()), "up_days_with_tail": int((df[up] & (df[yb] > 0)).sum()),
               "tokens_with_tail_down": int(df[df[dn] & (df[ya] > 0)].ticker.nunique()),
               "zero_denominator_days": int(df[ya].isna().sum() + df[yb].isna().sum()),
               "rise_a_down": float(S[:, 2].sum() / S[:, 3].sum() - S[:, 0].sum() / S[:, 1].sum()),
               "rise_b_up": float(S[:, 6].sum() / S[:, 7].sum() - S[:, 4].sum() / S[:, 5].sum())}
        for lab, W in (("dates", Wd), ("weeks", Wb)):
            dr = contrast(W[:, idx] @ S)
            draws[(nm, lab)] = dr
            dr_ok = dr[np.isfinite(dr)]
            res[f"ci_{lab}"] = [float(np.percentile(dr_ok, 2.5)), float(np.percentile(dr_ok, 97.5))]
            res[f"se_{lab}"] = float(np.std(dr_ok))
            res[f"p_{lab}"] = float(2 * min((dr_ok <= 0).mean(), (dr_ok >= 0).mean()))
        # clustered OLS on the stacked saturated model, for the three-decimal p-value
        st = pd.concat([df.assign(y=df[ya], a=1.0), df.assign(y=df[yb], a=0.0)], ignore_index=True).dropna(subset=["y"])
        st["dnf"], st["upf"] = st[dn].astype(float), st[up].astype(float)
        m = smf.ols("y ~ a * dnf + a * upf", st).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(st.date)[0]})
        tt = m.t_test("dnf + a:dnf - upf = 0")
        res["ols"] = {"b": float(np.squeeze(tt.effect)), "se": float(np.squeeze(tt.sd)), "p": float(np.squeeze(tt.pvalue)),
                      "terms": 6, "weighting": "equal weight per stock-day"}
        R["side"][nm] = res
    for (x, y, lab) in (("dollars", "all_trades", "side_minus_all"), ("margin_post", "other_post", "margin_minus_other")):
        for bl in ("dates", "weeks"):
            dd_ = draws[(x, bl)] - draws[(y, bl)]
            ok = dd_[np.isfinite(dd_)]
            R["side"][f"{lab}_{bl}"] = {"point": R["side"][x]["point"] - R["side"][y]["point"],
                                        "ci": [float(np.percentile(ok, 2.5)), float(np.percentile(ok, 97.5))],
                                        "p": float(2 * min((ok <= 0).mean(), (ok >= 0).mean()))}

    # ---- matched 15-minute intervals
    iv = []
    for t in PANEL:
        x = load_trades(t)
        x["bin"] = x.t.dt.floor("15min")
        s, b = x[x.side == "s"], x[x.side == "b"]
        g = pd.DataFrame({"usd": x.groupby("bin").usd.sum(), "s_usd": s.groupby("bin").usd.sum(), "b_usd": b.groupby("bin").usd.sum(),
                          "s_rich": s[s.rich].groupby("bin").usd.sum(), "b_cheap": b[b.cheap].groupby("bin").usd.sum(),
                          "date": x.groupby("bin").date.first(), "session": x.groupby("bin").session.first()}).fillna(0)
        sh = pd.read_parquet(f"data/firstrate/panel_1min/{t}_1min_UNADJUSTED_since2025-06-01.parquet", columns=["datetime_et", "close"])
        sh["bin"] = sh.datetime_et.dt.floor("15min")
        sb = sh.groupby("bin").close.last().to_frame()
        sb["d"] = sb.index.date
        sb["R"] = 100 * np.log(sb.close / sb.groupby("d").close.shift(1))
        g = g.join(sb[["R"]], how="inner").dropna(subset=["R"])
        g["lag_usd"] = g.groupby("date").usd.shift(1).fillna(0)
        g["ticker"] = t
        iv.append(g.reset_index())
    iv = pd.concat(iv, ignore_index=True)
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

    def matched_effect(df):
        cells = []
        for _, c in df.dropna(subset=["y"]).groupby(strata):
            dn_, up_ = c[c.dir == "down"], c[c.dir == "up"]
            if len(dn_) and len(up_):
                cells.append((dn_.y.mean() - up_.y.mean(), min(len(dn_), len(up_)), len(dn_), len(up_)))
        if not cells:
            return np.nan, 0, 0, 0
        c = np.array(cells)
        return float(np.average(c[:, 0], weights=c[:, 1])), int(len(c)), int(c[:, 2].sum()), int(c[:, 3].sum())

    R["matched"] = {}
    for lab, df in (("all", large), ("ex_nvda", large[large.ticker != "NVDA"])):
        eff, ncell, ndn, nup = matched_effect(df)
        dts = pd.Index(sorted(df.date.unique()))
        by_date = {d: g for d, g in df.groupby("date")}
        rr = np.random.default_rng(SEED)
        bd = []
        for _ in range(999):
            pick = rr.choice(dts, len(dts))
            bd.append(matched_effect(pd.concat([by_date[p] for p in pick], ignore_index=True))[0])
        bd = np.array([v for v in bd if np.isfinite(v)])
        R["matched"][lab] = {"effect": eff, "cells": ncell, "down_matched": ndn, "up_matched": nup,
                             "down_total": int((df.dir == "down").sum()), "up_total": int((df.dir == "up").sum()),
                             "ci": [float(np.percentile(bd, 2.5)), float(np.percentile(bd, 97.5))],
                             "p": float(2 * min((bd <= 0).mean(), (bd >= 0).mean())), "dates": int(len(dts))}
        R["matched"][lab]["balance"] = {"absR_down": float(df[df.dir == "down"].absR.mean()), "absR_up": float(df[df.dir == "up"].absR.mean()),
                                        "lag_usd_down": float(df[df.dir == "down"].lag_usd.mean()), "lag_usd_up": float(df[df.dir == "up"].lag_usd.mean())}

    # ---- persistence without overlapping episodes, with a worked example
    def episodes(x, thr, band=25.0, cap=60.0):
        x = x.sort_values("t").reset_index(drop=True)
        adj = (x.price / x.m).values
        side = np.where((adj > x.high.values) & (x.ord.values > thr), 1, np.where((adj < x.low.values) & (x.ord.values > thr), -1, 0))
        inside = np.abs(x.b.values) <= band
        t = x.t.values.astype("datetime64[ns]").astype("int64")
        day = x.date.values
        rows, i, n, example = [], 0, len(x), None
        while i < n:
            if side[i] != 0:
                j = i + 1
                while j < n and day[j] == day[i] and not inside[j]:
                    j += 1
                eod = pd.Timestamp(f"{day[i]} 20:00", tz=ET).value
                if j < n and day[j] == day[i]:
                    dur, cens = (t[j] - t[i]) / 6e10, False
                else:
                    dur, cens = (eod - t[i]) / 6e10, True
                if dur > cap:
                    dur, cens = cap, True
                rows.append((day[i], "rich" if side[i] == 1 else "cheap", dur, j - i, cens))
                if example is None and day[i] == "2026-11-12" and side[i] == 1 and not cens and 5 <= j - i <= 12:
                    example = [{"t": str(x.t.iat[k].strftime("%H:%M:%S")), "b": round(float(x.b.iat[k]), 1),
                                "ord": round(float(x.ord.iat[k]), 1), "side": x.side.iat[k]} for k in range(i, j + 1)]
                i = j if (j < n and day[j] == day[i]) else j      # next episode only after this one ended
                continue
            i += 1
        return pd.DataFrame(rows, columns=["date", "side", "dur", "ntr", "censored"]), example

    R["persist"] = {}
    for thr in (50, 100):
        e, ex = episodes(tr, thr)
        if ex and "example" not in R["persist"]:
            R["persist"]["example"] = ex
        for lab, sel in (("before", e.date < SCANDAL), ("stress", (e.date >= "2026-11-05") & (e.date <= "2026-11-27"))):
            for sd_ in ("rich", "cheap"):
                q = e[sel & (e.side == sd_)]
                if len(q) >= 3:
                    R["persist"][f"thr{thr}_{lab}_{sd_}"] = {"n": int(len(q)), "censored": float(q.censored.mean()),
                                                             "clock": km_ci(q.dur, q.censored, [1, 5, 15, 60]),
                                                             "median_trades": float(q.ntr[~q.censored].median()) if (~q.censored).any() else None}

    # ---- order flow: implied slope on 12 November
    R["ofi"] = json.load(open("output/nvda_revision/results.json"))["ofi"]
    json.dump(R, open(f"{OUT}/results.json", "w"), indent=1, default=str)
    print("done")


if __name__ == "__main__":
    main()
