#!/usr/bin/env python3
"""
Second venue for the whole panel: the tokens that Bybit lists (10 of the 15), measured on Kraken and on Bybit in
the same way, from 1-minute prices. In each minute from 04:00 to 20:00 ET with at least one token trade, the
token's last price (Kraken: last trade; Bybit: kline close, USDT converted to USD at the USDC/USDT close of the
same minute), divided by the issuer's multiplier m, is compared with the share's close, high and low in that
minute (FirstRate 1-minute bars).

  basis = ln(P/m) - ln(close);  ORD = distance of P/m outside [low, high];  rich/cheap: ORD > 100 bp above/below

Stock-days are classified as in scripts/panel_analysis.py (output/panel/daily.csv: top 5% intraday range,
close-to-close sign). Needs data/bybit/klines/<SYM>XUSDT_daily_0400_2000.csv and USDCUSDT_daily_0400_2000.csv
(scripts/bybit_klines.py --days). Writes output/venues/panel_bybit.json and output/venues/panel_stockdays_<venue>.csv.

Usage: python3 -I scripts/venue_panel.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I drops the script folder from sys.path
from panel_analysis import (IssuerMultiplier, Multiplier, load_divs, load_issuer, load_splits,  # noqa: E402
                            load_stock, load_token, ols_cluster)

ET, BP, OUT = "America/New_York", 1e4, "output/venues"
KL = "data/bybit/klines"
TICKERS = ["NVDA", "CRCL", "SPCX", "HOOD", "COIN", "TSLA", "GOOGL", "AAPL", "META", "AMZN"]   # listed on Bybit
NS_MIN = 60_000_000_000

usdc = pd.read_csv(f"{KL}/USDCUSDT_daily_0400_2000.csv", parse_dates=["start_utc"])
usdc = pd.Series(usdc.close.values, index=usdc.start_utc.astype("int64") // NS_MIN).sort_index()
usdc = usdc[~usdc.index.duplicated()]


def minute_measures(px, bars, m):
    """px: token price per minute (index = UTC minute number), bars: share bars indexed the same way."""
    j = bars.join(px.rename("px"), how="inner")
    j = j[j.px > 0]
    x = j.px / m.reindex(j.index).values
    out = pd.DataFrame(index=j.index)
    out["date"] = j.date
    out["session"] = j.session
    out["basis"] = BP * np.log(x / j.close)
    ordv = BP * np.maximum.reduce([np.log(x / j.high), np.log(j.low / x), np.zeros(len(j))])
    out["ord"] = ordv
    out["rich"] = (x > j.high) & (ordv > 100)
    out["cheap"] = (x < j.low) & (ordv > 100)
    return out


def venue_minutes(t):
    s = load_stock(t)
    k = load_token(t)
    nodes = load_issuer(t)
    if nodes is not None:
        mult = IssuerMultiplier(nodes, load_divs(t), load_splits(t), s, "ex")
    else:
        mult = Multiplier(load_divs(t), load_splits(t), s, k.t.iloc[0].date(), s.date.max(), 0.30)
    s["mi"] = s.start.dt.tz_convert("UTC").astype("int64") // NS_MIN
    bars = s.set_index("mi")[["date", "session", "high", "low", "close"]]
    bars = bars[bars.session.isin(["pre", "regular", "post"])]
    m = pd.Series(mult(s.start), index=s.mi.values)
    m = m[~m.index.duplicated()]
    # Kraken: last trade and dollar volume in each minute
    k["mi"] = k.t.dt.tz_convert("UTC").astype("int64") // NS_MIN
    kg = k.groupby("mi").agg(px=("price", "last"), usd=("usd", "sum"))
    # Bybit: kline close and turnover (USDT) in minutes with trades, converted to USD
    y = pd.read_csv(f"{KL}/{t}XUSDT_daily_0400_2000.csv", parse_dates=["start_utc"])
    y = y[y.volume > 0].copy()
    y["mi"] = y.start_utc.astype("int64") // NS_MIN
    y = y.drop_duplicates("mi").set_index("mi")
    conv = usdc.reindex(y.index).ffill().bfill()
    yg = pd.DataFrame({"px": y.close / conv, "usd": y.turnover / conv})
    first = max(k.t.iloc[0].date(), pd.to_datetime(y.start_utc.min()).tz_convert(ET).date())
    out = {}
    for venue, g in (("kraken", kg), ("bybit", yg)):
        mm = minute_measures(g.px, bars, m)
        mm["usd"] = g.usd.reindex(mm.index).values
        mm["ticker"] = t
        out[venue] = mm[mm.date >= first]
    # cross-venue gap in minutes in which both venues traded
    jj = kg[["px"]].join(yg[["px"]], how="inner", lsuffix="_k", rsuffix="_y")
    jj = jj[jj.index.isin(bars.index)]
    gap = pd.DataFrame({"gap": BP * np.log(jj.px_k / jj.px_y), "date": bars.date.reindex(jj.index).values,
                        "session": bars.session.reindex(jj.index).values, "ticker": t})
    return out["kraken"], out["bybit"], gap[gap.date >= first]


def stockdays(mm):
    g = mm.assign(o100=mm.usd * (mm.ord > 100), r100=mm.usd * mm.rich, c100=mm.usd * mm.cheap) \
        .groupby(["ticker", "date"])
    return g.agg(usd=("usd", "sum"), usd_ord100=("o100", "sum"), usd_rich100=("r100", "sum"),
                 usd_cheap100=("c100", "sum"), minutes=("usd", "size")).reset_index()


def summarise(mm, sd):
    out = {"minutes": int(len(mm)), "usd_m": float(mm.usd.sum() / 1e6), "stock_days": int(len(sd))}
    for sess in ["pre", "regular", "post"]:
        x = mm[mm.session == sess]
        out[f"med_basis_{sess}"] = float(x.basis.median())
        out[f"mean_abs_basis_{sess}"] = float(x.basis.abs().mean())
    for nm, sel in [("normal", ~sd.extreme), ("extreme", sd.extreme), ("ext_dn", sd.ext_dn == 1), ("ext_up", sd.ext_up == 1)]:
        z = sd[sel]
        out[nm] = {"stock_days": int(len(z)), "ord100_pct": float(100 * z.usd_ord100.sum() / z.usd.sum()),
                   "rich_pct": float(100 * z.usd_rich100.sum() / z.usd.sum()),
                   "cheap_pct": float(100 * z.usd_cheap100.sum() / z.usd.sum())}
    out["all"] = {"ord100_pct": float(100 * sd.usd_ord100.sum() / sd.usd.sum()),
                  "rich_share_of_ord100": float(100 * sd.usd_rich100.sum() / sd.usd_ord100.sum())}
    d = sd[sd.usd > 0].copy()
    d["ord100_pct"] = 100 * d.usd_ord100 / d.usd
    d["rich100_pct"] = 100 * d.usd_rich100 / d.usd
    d["cheap100_pct"] = 100 * d.usd_cheap100 / d.usd
    cl = d.date.astype(str)
    out["reg_extreme"] = ols_cluster(d.ord100_pct, [d.extreme.astype(float)], cl, ["extreme"])
    out["reg_rich"] = ols_cluster(d.rich100_pct, [d.ext_dn, d.ext_up], cl, ["ext_dn", "ext_up"])
    out["reg_cheap"] = ols_cluster(d.cheap100_pct, [d.ext_dn, d.ext_up], cl, ["ext_dn", "ext_up"])
    stk = pd.concat([d.assign(y=d.rich100_pct, rich=1.0), d.assign(y=d.cheap100_pct, rich=0.0)], ignore_index=True)
    X = np.column_stack([np.ones(len(stk)), stk.rich, stk.ext_dn, stk.ext_up, stk.ext_dn * stk.rich, stk.ext_up * stk.rich])
    rs = sm.OLS(stk.y.values, X).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(stk.date.astype(str))[0]})
    tt = rs.t_test(np.array([[0, 0, 1, -1, 1, 0]]))      # rise of rich volume on down days - rise of cheap on up days
    out["dir_test"] = {"diff": float(np.squeeze(tt.effect)), "se": float(np.squeeze(tt.sd)), "p": float(np.squeeze(tt.pvalue))}
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", default=",".join(TICKERS))
    TICKERS = ap.parse_args().tickers.split(",")
    daily = pd.read_csv("output/panel/daily.csv", parse_dates=["date"])
    daily["date"] = daily.date.dt.date
    flags = daily[["ticker", "date", "extreme", "ret_bp"]]
    K, Y, G, per = [], [], [], {}
    for t in TICKERS:
        kmm, ymm, gap = venue_minutes(t)
        K.append(kmm); Y.append(ymm); G.append(gap)
        per[t] = {"kraken_usd_m": float(kmm.usd.sum() / 1e6), "bybit_usd_m": float(ymm.usd.sum() / 1e6),
                  "kraken_med_basis_regular": float(kmm[kmm.session == "regular"].basis.median()),
                  "bybit_med_basis_regular": float(ymm[ymm.session == "regular"].basis.median()),
                  "med_abs_gap_regular": float(gap[gap.session == "regular"].gap.abs().median())}
        print(f"{t}: Kraken {per[t]['kraken_usd_m']:.1f}m, Bybit {per[t]['bybit_usd_m']:.1f}m (04:00-20:00), "
              f"median basis regular {per[t]['kraken_med_basis_regular']:.1f} / {per[t]['bybit_med_basis_regular']:.1f} bp, "
              f"median |gap| {per[t]['med_abs_gap_regular']:.1f} bp", flush=True)
    K, Y, G = (pd.concat(x, ignore_index=False) for x in (K, Y, G))
    res = {"tickers": TICKERS, "per_ticker": per}
    sds = {}
    for venue, mm in (("kraken", K), ("bybit", Y)):
        sd = stockdays(mm).merge(flags, on=["ticker", "date"], how="inner")
        sds[venue] = sd
    # common stock-days (both venues traded) so that the two venues are compared on the same days
    common = sds["kraken"][["ticker", "date"]].merge(sds["bybit"][["ticker", "date"]], on=["ticker", "date"])
    for venue, mm in (("kraken", K), ("bybit", Y)):
        sd = sds[venue].merge(common, on=["ticker", "date"])
        sd["extreme"] = sd.extreme.astype(bool)
        sd["ext_dn"] = (sd.extreme & (sd.ret_bp < 0)).astype(float)
        sd["ext_up"] = (sd.extreme & (sd.ret_bp >= 0)).astype(float)
        keep = mm.set_index(["ticker", "date"]).index.isin(pd.MultiIndex.from_frame(common))
        res[venue] = summarise(mm[keep], sd)
        sds[venue] = sd
    gx = G.merge(flags, on=["ticker", "date"], how="inner")
    res["gap"] = {"minutes": int(len(gx)),
                  "med_abs_regular": float(gx[gx.session == "regular"].gap.abs().median()),
                  "med_abs_all": float(gx.gap.abs().median()),
                  "med_abs_normal": float(gx[~gx.extreme.astype(bool)].gap.abs().median()),
                  "med_abs_extreme": float(gx[gx.extreme.astype(bool)].gap.abs().median()),
                  "share_abs_gt100_normal": float((gx[~gx.extreme.astype(bool)].gap.abs() > 100).mean()),
                  "share_abs_gt100_extreme": float((gx[gx.extreme.astype(bool)].gap.abs() > 100).mean()),
                  "med_signed_all": float(gx.gap.median())}
    os.makedirs(OUT, exist_ok=True)
    for venue in ("kraken", "bybit"):                      # common stock-days with the extreme-day flags
        sds[venue].to_csv(f"{OUT}/panel_stockdays_{venue}.csv", index=False)
    json.dump(res, open(f"{OUT}/panel_bybit.json", "w"), indent=1, default=str)
    for venue in ("kraken", "bybit"):
        r = res[venue]
        print(f"\n{venue}: {r['usd_m']:.1f}m USD, {r['stock_days']} stock-days, median basis regular {r['med_basis_regular']:.1f} bp")
        for nm in ("normal", "extreme", "ext_dn", "ext_up"):
            print(f"  {nm:8s} days {r[nm]['stock_days']:5d}  ORD>100 {r[nm]['ord100_pct']:.2f}%  rich {r[nm]['rich_pct']:.2f}%  cheap {r[nm]['cheap_pct']:.2f}%")
        print(f"  extreme dummy on ORD>100%: {r['reg_extreme']['extreme']['b']:.2f} ({r['reg_extreme']['extreme']['se']:.2f})")
        print(f"  rich on ext_dn {r['reg_rich']['ext_dn']['b']:.2f} ({r['reg_rich']['ext_dn']['se']:.2f}), ext_up {r['reg_rich']['ext_up']['b']:.2f} ({r['reg_rich']['ext_up']['se']:.2f})")
        print(f"  cheap on ext_dn {r['reg_cheap']['ext_dn']['b']:.2f} ({r['reg_cheap']['ext_dn']['se']:.2f}), ext_up {r['reg_cheap']['ext_up']['b']:.2f} ({r['reg_cheap']['ext_up']['se']:.2f})")
        print(f"  difference test {r['dir_test']['diff']:.2f} ({r['dir_test']['se']:.2f}), p={r['dir_test']['p']:.3f}")
    print("\ncross-venue gap:", {k_: round(v, 3) for k_, v in res["gap"].items()})
