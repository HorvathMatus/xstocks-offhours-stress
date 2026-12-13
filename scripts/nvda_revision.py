#!/usr/bin/env python3
"""
Analyses requested by the pre-submission referee report of paper A (Nvidia under stress).

  event      the share's largest 1-minute move between 04:00 and 11:00 ET on 12 and 23 November (the market's reaction
             minute), non-overlapping windows around it (07:30 to the event, event to 09:30, 09:30-11:00, 11:00-16:00)
             and fixed 5, 15 and 30 minutes after it, with the same clock windows on normal days before the scandal as
             a time-of-day benchmark: token trades, basis, rich and cheap volume, aggressor shares, and the paired
             Kraken-Bybit gap in minutes in which both venues traded
  side       side-specific test across the 15 tokens: seller-initiated volume printed more than 100 bp above the share's
             high on extreme down days against buyer-initiated volume printed more than 100 bp below its low on extreme
             up days, both relative to their normal-day levels, with the all-trade version of the letter; full sample,
             without 12 November, without NVDA, leaving each token out, and before and after margin trading started
             (20 February 2026) for the margin-eligible tokens and the others
  ofi        pooled 5-minute model with an interaction for 12 November, lagged order flow and HAC errors
  fills      seller-initiated fills on the morning of 12 November grouped into orders by identical timestamps
  trim       the dollar deviation statistic without the ten largest trade contributions and the ten largest minutes
  persist    episodes that end at the first later trade with |b| <= 25 bp (a fixed band), thresholds 50 and 100 bp,
             in clock minutes and in trades, Kaplan-Meier with Greenwood 95% intervals
  reconcile  how the matched NVDA trades split over the days of Table 3

Inputs: output/wide/trades/*.parquet, output/panel/daily.csv, data/firstrate/panel_1min/NVDA..., Bybit klines
Output: output/nvda_revision/results.json
Usage:  python3 -I scripts/nvda_revision.py
"""
import json
import os

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

ET, BP = "America/New_York", 1e4
OUT = "output/nvda_revision"
PANEL = ["MSTR", "NVDA", "CRCL", "SPCX", "HOOD", "COIN", "TSLA", "SNDK", "GOOGL", "SKHY", "AAPL", "INTC", "AMD", "META", "AMZN"]
MARGIN = {"MSTR", "NVDA", "CRCL", "HOOD", "TSLA", "GOOGL", "AAPL"}       # Kraken margin pairs among the 15 (Feb 2026)
SCANDAL, END = "2026-10-29", "2026-11-27"


def ts(d, hm):
    return pd.Timestamp(f"{d} {hm}", tz=ET)


def load_trades(t):
    x = pd.read_parquet(f"output/wide/trades/{t}.parquet").dropna(subset=["high", "ord"])
    x["date"] = x.date.astype(str)
    adj = x.price / x.m
    x["rich"] = (adj > x.high) & (x.ord > 100)
    x["cheap"] = (adj < x.low) & (x.ord > 100)
    return x


def win_stats(z):
    if z.empty:
        return {"trades": 0}
    usd = z.usd.sum()
    s, b = z[z.side == "s"], z[z.side == "b"]
    return {"trades": int(len(z)), "usd_k": float(usd / 1e3), "med_b": float(z.b.median()),
            "rich_pct": float(100 * z.usd[z.rich].sum() / usd), "cheap_pct": float(100 * z.usd[z.cheap].sum() / usd),
            "buy_pct": float(100 * b.usd.sum() / usd),
            "sell_above_high_pct": float(100 * ((s.price / s.m) > s.high).mean()) if len(s) else None,
            "buy_below_low_pct": float(100 * ((b.price / b.m) < b.low).mean()) if len(b) else None}


def bybit_minutes():
    b = pd.read_csv("data/bybit/klines/NVDAXUSDT_daily_0400_2000.csv", parse_dates=["start_utc"])
    u = pd.read_csv("data/bybit/klines/USDCUSDT_daily_0400_2000.csv", parse_dates=["start_utc"])
    b = b.merge(u[["start_utc", "close"]].rename(columns={"close": "usdc"}), on="start_utc", how="left")
    b["usdc"] = b.usdc.ffill().bfill()
    b = b[b.volume > 0]
    b["minute"] = b.start_utc.dt.tz_convert(ET)
    return b.set_index("minute").assign(px=lambda d: d.close / d.usdc)[["px"]]


def paired_gap(tr, by, a, z):
    k = tr[(tr.t >= a) & (tr.t < z)].copy()
    if k.empty:
        return {"minutes": 0}
    k["minute"] = k.t.dt.floor("1min")
    kk = k.groupby("minute").agg(px=("price", "last"), m=("m", "last"), S=("S", "last"))
    j = kk.join(by.rename(columns={"px": "py"}), how="inner").dropna()
    if j.empty:
        return {"minutes": 0}
    gap = BP * np.log(j.px / j.py)
    return {"minutes": int(len(j)), "med_gap": float(gap.median()), "p25": float(gap.quantile(.25)), "p75": float(gap.quantile(.75)),
            "kraken_med_b": float((BP * np.log(j.px / (j.m * j.S))).median()),
            "bybit_med_b": float((BP * np.log(j.py / (j.m * j.S))).median())}


def km_ci(d, c, horizons):
    """Kaplan-Meier share ended by each horizon with Greenwood 95% interval and the number still at risk."""
    d, c = np.asarray(d, float), np.asarray(c, bool)
    order = np.argsort(d)
    d, c = d[order], c[order]
    s, var, n = 1.0, 0.0, len(d)
    path = []
    for tt in np.unique(d):
        m = d == tt
        ev = int((~c[m]).sum())
        if n > 0 and ev:
            s *= 1 - ev / n
            if n - ev > 0:
                var += ev / (n * (n - ev))
        path.append((tt, s, var, n))
        n -= int(m.sum())
    out = {}
    for h in horizons:
        rows = [p for p in path if p[0] <= h]
        if rows:
            _, sh, vh, _ = rows[-1]
        else:
            sh, vh = 1.0, 0.0
        se = sh * np.sqrt(vh)
        at_risk = int((d > h).sum())
        out[str(h)] = {"ended": float(1 - sh), "lo": float(max(0, 1 - sh - 1.96 * se)), "hi": float(min(1, 1 - sh + 1.96 * se)),
                       "at_risk": at_risk}
    return out


def episodes_band(x, thr, band=25.0, cap=60.0):
    x = x.sort_values("t").reset_index(drop=True)
    adj = (x.price / x.m).values
    side = np.where((adj > x.high.values) & (x.ord.values > thr), 1, np.where((adj < x.low.values) & (x.ord.values > thr), -1, 0))
    inside = np.abs(x.b.values) <= band
    t = x.t.values.astype("datetime64[ns]").astype("int64")
    day = x.date.values
    rows, i, n = [], 0, len(x)
    while i < n:
        if side[i] != 0 and (i == 0 or side[i - 1] != side[i] or day[i - 1] != day[i]):
            j = i + 1
            while j < n and day[j] == day[i] and not inside[j]:
                j += 1
            eod = pd.Timestamp(f"{day[i]} 20:00", tz=ET).value
            if j < n and day[j] == day[i]:
                dur, ntr, cens = (t[j] - t[i]) / 6e10, j - i, False
            else:
                dur, ntr, cens = (eod - t[i]) / 6e10, (j - i), True
            if dur > cap:
                dur, cens = cap, True
            rows.append((day[i], "rich" if side[i] == 1 else "cheap", dur, ntr, cens))
            s0 = side[i]
            i += 1
            while i < n and side[i] == s0 and day[i] == day[i - 1]:
                i += 1
            continue
        i += 1
    return pd.DataFrame(rows, columns=["date", "side", "dur", "ntr", "censored"])


def side_test(df, label):
    """Stacked stock-day regression: side-specific (seller rich vs buyer cheap) and all-trade (rich vs cheap)."""
    out = {"label": label, "stock_days": int(len(df)), "dates": int(df.date.nunique()), "tokens": int(df.ticker.nunique()),
           "ext_dn_days": int(df.ext_dn.sum()), "ext_up_days": int(df.ext_up.sum())}
    for nm, ya, yb in (("side", "sell_rich_pct", "buy_cheap_pct"), ("all", "rich_pct", "cheap_pct")):
        st = pd.concat([df.assign(y=df[ya], a=1.0), df.assign(y=df[yb], a=0.0)], ignore_index=True).dropna(subset=["y"])
        X = np.column_stack([np.ones(len(st)), st.a, st.ext_dn, st.ext_up, st.a * st.ext_dn, st.a * st.ext_up])
        r = sm.OLS(st.y.values, X).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(st.date)[0]})
        L = np.array([[0, 0, 1, -1, 1, 0]])         # (rise of a on down days) - (rise of b on up days)
        tt = r.t_test(L)
        out[nm] = {"diff": float(np.squeeze(tt.effect)), "se": float(np.squeeze(tt.sd)), "p": float(np.squeeze(tt.pvalue)),
                   "rise_a_down": float(r.params[2] + r.params[4]), "rise_b_up": float(r.params[3]),
                   "normal_a": float(r.params[0] + r.params[1]), "normal_b": float(r.params[0])}
        # date-block bootstrap of the difference
        rng = np.random.default_rng(3)
        dates = st.date.unique()
        by = {d: g for d, g in st.groupby("date")}
        draws = []
        for _ in range(500):
            s = pd.concat([by[d] for d in rng.choice(dates, len(dates))], ignore_index=True)
            Xs = np.column_stack([np.ones(len(s)), s.a, s.ext_dn, s.ext_up, s.a * s.ext_dn, s.a * s.ext_up])
            try:
                bb = np.linalg.lstsq(Xs, s.y.values, rcond=None)[0]
                draws.append(bb[2] + bb[4] - bb[3])
            except Exception:
                pass
        out[nm]["boot_ci"] = [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    R = {}
    tr = load_trades("NVDA")
    s = pd.read_parquet("data/firstrate/panel_1min/NVDA_1min_UNADJUSTED_since2025-06-01.parquet",
                        columns=["datetime_et", "close"]).set_index("datetime_et").close
    by = bybit_minutes()

    # ---- event windows
    R["event"] = {}
    pre_days = sorted(d for d in tr.date.unique() if d < SCANDAL)
    daily = pd.read_csv("output/panel/daily.csv")
    nd = daily[daily.ticker == "NVDA"].assign(date=lambda d: d.date.astype(str)).set_index("date")
    normal_days = [d for d in pre_days if d in nd.index and not nd.extreme[d]]
    for d in ("2026-11-12", "2026-11-23"):
        ss = s[(s.index >= ts(d, "04:00")) & (s.index < ts(d, "11:00"))]
        r1 = np.log(ss).diff().abs()
        ev = r1.idxmax()
        E = {"event_minute": str(ev.strftime("%H:%M")), "event_move_pct": float(100 * np.log(ss[ev] / ss.shift(1)[ev]))}
        wins = {"pre": (ts(d, "07:30"), ev), "event_to_0930": (ev, ts(d, "09:30")), "0930_1100": (ts(d, "09:30"), ts(d, "11:00")),
                "1100_1600": (ts(d, "11:00"), ts(d, "16:00")), "post5": (ev, ev + pd.Timedelta("5min")),
                "post15": (ev, ev + pd.Timedelta("15min")), "post30": (ev, ev + pd.Timedelta("30min"))}
        for k, (a, z) in wins.items():
            z_ = tr[(tr.t >= a) & (tr.t < z)]
            E[k] = {**win_stats(z_), "venue": paired_gap(tr, by, a, z)}
        day = tr[tr.date == d]
        E["rich_usd_share_by_window"] = {k: float(tr[(tr.t >= a) & (tr.t < z) & tr.rich].usd.sum() / max(day.usd[day.rich].sum(), 1e-9))
                                         for k, (a, z) in wins.items() if not k.startswith("post")}
        R["event"][d] = E
    # time-of-day benchmark on normal days before the scandal (event at 08:50 as a placeholder clock time)
    bench = {}
    nz = tr[tr.date.isin(normal_days)]
    for k, (h0, h1) in {"pre": ("07:30", "08:50"), "event_to_0930": ("08:50", "09:30"), "0930_1100": ("09:30", "11:00"),
                        "1100_1600": ("11:00", "16:00")}.items():
        hm = nz.t.dt.strftime("%H:%M")
        bench[k] = win_stats(nz[(hm >= h0) & (hm < h1)])
    R["event"]["normal_day_benchmark"] = {"days": len(normal_days), **bench}

    # ---- side-specific test across the 15 tokens
    rows = []
    for t in PANEL:
        x = load_trades(t)
        g = x.groupby("date")
        dd = pd.DataFrame({"usd": g.usd.sum(), "sell_usd": x[x.side == "s"].groupby("date").usd.sum(),
                           "buy_usd": x[x.side == "b"].groupby("date").usd.sum(),
                           "sell_rich": x[(x.side == "s") & x.rich].groupby("date").usd.sum(),
                           "buy_cheap": x[(x.side == "b") & x.cheap].groupby("date").usd.sum(),
                           "rich": x[x.rich].groupby("date").usd.sum(), "cheap": x[x.cheap].groupby("date").usd.sum()}).fillna(0)
        dd["ticker"] = t
        rows.append(dd.reset_index())
    sd = pd.concat(rows, ignore_index=True)
    pdaily = daily.assign(date=lambda d: d.date.astype(str))[["ticker", "date", "extreme", "ret_bp"]]
    sd = sd.merge(pdaily, on=["ticker", "date"], how="inner")
    sd = sd[sd.usd > 0]
    sd["sell_rich_pct"] = np.where(sd.sell_usd > 0, 100 * sd.sell_rich / sd.sell_usd, np.nan)
    sd["buy_cheap_pct"] = np.where(sd.buy_usd > 0, 100 * sd.buy_cheap / sd.buy_usd, np.nan)
    sd["rich_pct"], sd["cheap_pct"] = 100 * sd.rich / sd.usd, 100 * sd.cheap / sd.usd
    sd["ext_dn"] = (sd.extreme & (sd.ret_bp < 0)).astype(float)
    sd["ext_up"] = (sd.extreme & (sd.ret_bp >= 0)).astype(float)
    R["side"] = {"full": side_test(sd, "full"),
                 "ex_nvda_nov12": side_test(sd[~((sd.ticker == "NVDA") & (sd.date == "2026-11-12"))], "without NVDA on 12 Nov"),
                 "ex_nvda": side_test(sd[sd.ticker != "NVDA"], "without NVDA")}
    loo = [side_test(sd[sd.ticker != t], t)["side"]["diff"] for t in PANEL]
    R["side"]["leave_one_out_side"] = {"min": float(min(loo)), "max": float(max(loo))}
    loo2 = [side_test(sd[sd.ticker != t], t)["all"]["diff"] for t in PANEL]
    R["side"]["leave_one_out_all"] = {"min": float(min(loo2)), "max": float(max(loo2))}
    post = sd.date >= "2026-02-20"
    R["side"]["margin_post"] = side_test(sd[post & sd.ticker.isin(MARGIN)], "margin pairs after 20 Feb 2026")
    R["side"]["nomargin_post"] = side_test(sd[post & ~sd.ticker.isin(MARGIN)], "other tokens after 20 Feb 2026")
    R["side"]["margin_pre"] = side_test(sd[~post & sd.ticker.isin(MARGIN)], "margin pairs before 20 Feb 2026")

    # ---- order flow: pooled model with an interaction for 12 November
    s1 = pd.read_parquet("data/firstrate/panel_1min/NVDA_1min_UNADJUSTED_since2025-06-01.parquet",
                         columns=["datetime_et", "high", "low", "close"])
    x = tr.copy()
    x["buy"] = np.where(x.side == "b", x.usd, 0.0)
    x["bw"] = x.b * x.usd
    x["bin"] = x.t.dt.floor("5min")
    g = x.groupby("bin").agg(usd=("usd", "sum"), buy=("buy", "sum"), bw=("bw", "sum"), date=("date", "first"))
    s1["bin"] = s1.datetime_et.dt.floor("5min")
    sb = s1.groupby("bin").agg(close=("close", "last"), hi=("high", "max"), lo=("low", "min"))
    sb["d"] = sb.index.date
    sb["R"] = 100 * np.log(sb.close / sb.groupby("d").close.shift(1))
    sb["rng"] = 100 * np.log(sb.hi / sb.lo)
    g = g.join(sb[["R", "rng"]], how="inner").dropna(subset=["R"])
    g["ofi"] = 100 * (2 * g.buy - g.usd) / g.usd
    g["ofi_lag"] = g.groupby("date").ofi.shift(1)
    g["vwb"] = g.bw / g.usd
    g["Rm"], g["Rp"], g["lusd"] = np.clip(-g.R, 0, None), np.clip(g.R, 0, None), np.log(g.usd)
    z = g[(g.date < SCANDAL) | (g.date == "2026-11-12")].dropna(subset=["ofi_lag"]).copy()
    z["d12"] = (z.date == "2026-11-12").astype(float)
    m = smf.ols("vwb ~ ofi + ofi:d12 + ofi_lag + ofi_lag:d12 + Rm + Rp + rng + lusd + d12", z).fit(cov_type="HAC", cov_kwds={"maxlags": 6})
    R["ofi"] = {k: {"b": float(m.params[k]), "se": float(m.bse[k]), "p": float(m.pvalues[k])}
                for k in ("ofi", "ofi:d12", "ofi_lag", "ofi_lag:d12", "Rm", "Rp")}
    R["ofi"]["n"] = int(m.nobs)
    R["ofi"]["hac_maxlags"] = 6
    imp = m.t_test("ofi + ofi:d12 = 0")
    R["ofi"]["implied_nov12"] = {"b": float(np.squeeze(imp.effect)), "se": float(np.squeeze(imp.sd)), "p": float(np.squeeze(imp.pvalue))}
    R["ofi"]["nov12_buy_usd_k"] = float(tr[tr.date == "2026-11-12"].query("side == 'b'").usd.sum() / 1e3)

    # ---- fills grouped into orders on the morning of 12 November
    w = tr[(tr.t >= ts("2026-11-12", "08:30")) & (tr.t < ts("2026-11-12", "11:00"))].copy()
    sells = w[w.side == "s"]
    orders = sells.groupby("t").agg(usd=("usd", "sum"), fills=("usd", "size"), b=("b", "median"))
    big = orders[orders.usd > 10_000].sort_values("usd", ascending=False)
    R["fills"] = {"sell_fills": int(len(sells)), "sell_orders": int(len(orders)), "orders_over_10k": int(len(big)),
                  "fills_over_10k_orders": int(big.fills.sum()), "big_orders_med_b": float(big.b.median()) if len(big) else None,
                  "big_orders_usd_k": float(big.usd.sum() / 1e3), "largest_order_k": float(big.usd.max() / 1e3) if len(big) else None}
    keep = sells[~sells.t.isin(big.index[:3])]
    R["fills"]["sellers_without_3_largest_orders"] = {"med_b": float(keep.b.median()),
                                                      "above_high_pct": float(100 * ((keep.price / keep.m) > keep.high).mean())}

    # ---- trimmed dollar deviation statistic, 29 October to 27 November, cost 10 bp
    ep = tr[(tr.date >= SCANDAL) & (tr.date <= END)].copy()
    ep["dev"] = ep.usd * np.clip(ep.ord - 10, 0, None) / 1e4
    ep["is_rich"] = (ep.price / ep.m) > ep.high
    ep["minute"] = ep.t.dt.floor("1min")
    tot = ep.dev.sum()
    a1 = ep.drop(ep.dev.nlargest(10).index)
    topmin = ep.groupby("minute").dev.sum().nlargest(10).index
    a2 = ep[~ep.minute.isin(topmin)]
    R["trim"] = {"total_k": float(tot / 1e3), "rich_share": float(ep.dev[ep.is_rich].sum() / tot),
                 "seller_initiated_share": float(ep.dev[ep.side == "s"].sum() / tot),
                 "without_10_trades_k": float(a1.dev.sum() / 1e3), "without_10_trades_rich": float(a1.dev[a1.is_rich].sum() / a1.dev.sum()),
                 "without_10_minutes_k": float(a2.dev.sum() / 1e3), "without_10_minutes_rich": float(a2.dev[a2.is_rich].sum() / a2.dev.sum())}

    # ---- persistence with a fixed band
    R["persist"] = {}
    for thr in (50, 100):
        e = episodes_band(tr, thr)
        for lab, sel in (("before", e.date < SCANDAL), ("stress", (e.date >= "2026-11-05") & (e.date <= END))):
            for sd_ in ("rich", "cheap"):
                q = e[sel & (e.side == sd_)]
                if len(q) >= 3:
                    R["persist"][f"thr{thr}_{lab}_{sd_}"] = {"n": int(len(q)), "censored": float(q.censored.mean()),
                                                             "clock": km_ci(q.dur, q.censored, [1, 5, 15, 60]),
                                                             "median_trades_to_end": float(q.ntr[~q.censored].median()) if (~q.censored).any() else None}

    # ---- reconciliation of trade counts
    days_all = tr.groupby("date").size()
    in_daily = days_all.index.isin(nd.index)
    R["reconcile"] = {"matched_trades": int(len(tr)), "days": int(len(days_all)),
                      "trades_on_days_without_daily_row": int(days_all[~in_daily].sum()),
                      "days_without_daily_row": [str(d) for d in days_all.index[~in_daily]][:20]}
    json.dump(R, open(f"{OUT}/results.json", "w"), indent=1, default=str)
    print(json.dumps(R, indent=1, default=str)[:9000])


if __name__ == "__main__":
    main()
