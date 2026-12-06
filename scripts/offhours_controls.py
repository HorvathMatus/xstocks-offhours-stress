#!/usr/bin/env python3
"""
Off-hours controls for the closed-period results (Section 4.2): CME equity-index futures and Bitcoin.

Questions
  1. Weeknights: does the token return explain the share's overnight gap beyond the index-futures return over
     the same interval?   g = a + b r_tok + sum_i c_i 1{stock i} f + e   (stock-specific futures slopes)
  2. Weekends: does the pure-weekend token return carry information beyond what futures price once they reopen?
     g = a + b_W r_W + sum_i c_i 1{stock i} f_wkd + e     (f_wkd: futures, Friday close -> Monday cut-off)
     Market level: does the mean pure-weekend token return predict the futures' Sunday 18:00 opening gap?
     fgap_w = a + d mean_i(r_W,i,w) + e
  3. Bitcoin: crypto-linked tokens (MSTR, CRCL, HOOD, COIN) may simply follow BTC, which trades 24/7:
     pure-weekend WPC without them, and the regressions with stock-specific BTC slopes.

  4. Overnight lead-lag (1-minute FirstRate data only): correlation of token returns with lagged futures returns
     and vice versa, in the same way as the regular-hours lead-lag with the share in panel_analysis.py.

Cut-offs are those of panel_analysis.py: last share bar before 20:00 ET, first bar from 04:00 ET, Sunday 18:00 ET.
Futures bars are labelled by their start; the price at T is the close of the last bar that ended at or before T
(Friday: the 17:00 close); the Sunday reopening price is the open of the first bar from Sunday 18:00 ET.
Sources: FirstRate 1-minute continuous RATIO-ADJUSTED contracts (default; returns across rolls are correct) or the
preliminary Yahoo hourly continuous series (unadjusted, so closures within [-10, +3] days of a quarterly expiry are
dropped there).
Bitcoin: median of the last five Kraken XBT/USD trades before each cut-off, cached in data/kraken/btc_points.csv.

Inputs:  output/panel/closed_periods.csv (run panel_analysis.py first), data/firstrate/panel_1min/,
         data/firstrate/futures_1min/<SYM>_1min_contin_adj_ratio_since2025-06-01.parquet
         (firstrate_api.py download-file --file-url-id 23028 ..., then extract --tickers ES,NQ --since 2025-06-01
         --label 1min_contin_adj_ratio), or data/futures/yahoo_60m/<SYM>F_60m.csv (yahoo_futures_hourly.py)
Outputs: <out>/results.json, <out>/closures.csv, <out>/leadlag_overnight.csv
Usage:   python3 -I scripts/offhours_controls.py [--futures NQ|ES] [--source firstrate|yahoo] [--no-btc] [--out DIR]
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kraken_xstocks as kx      # noqa: E402  rate-limited Kraken public API call()
import panel_analysis as pa      # noqa: E402  PANEL, load_stock, at, wpc, ET

OUT = "output/offhours_controls"
CRYPTO = ["MSTR", "CRCL", "HOOD", "COIN"]
EXPIRIES = pd.to_datetime(["2025-09-19", "2025-12-19", "2026-03-20", "2026-06-19", "2026-09-18", "2026-12-18"])
BTC_CACHE = "data/kraken/btc_points.csv"


# ------------------------------------------------------------------ cut-off times (as in panel_analysis.py)
def cutoffs():
    out = []
    for t in pa.PANEL:
        s = pa.load_stock(t)
        ext = s[(s.mins >= 240) & (s.mins < 1200)]
        g = ext.groupby("date")
        d = pd.DataFrame({"t_last": g.end.last(), "t_first": g.start.first()}).reset_index()
        d["ticker"], d["date"] = t, d["date"].astype(str)
        out.append(d)
    return pd.concat(out, ignore_index=True)


# ------------------------------------------------------------------ futures
def load_futures(sym, source):
    """Bars with ts_utc (bar start), end, open, close; FirstRate 1-minute or Yahoo hourly."""
    if source == "firstrate":
        f = pd.read_parquet(f"data/firstrate/futures_1min/{sym}_1min_contin_adj_ratio_since2025-06-01.parquet")
        f = f.rename(columns={"datetime_utc": "ts_utc"}).sort_values("ts_utc", ignore_index=True)
        f["end"] = f.ts_utc + pd.Timedelta(minutes=1)
        return f
    f = pd.read_csv(f"data/futures/yahoo_60m/{sym}F_60m.csv", parse_dates=["ts_utc"])
    f = f.sort_values("ts_utc", ignore_index=True)
    nxt = f.ts_utc.shift(-1)
    f["end"] = np.minimum(f.ts_utc + pd.Timedelta(hours=1), nxt.fillna(f.ts_utc + pd.Timedelta(hours=1)))
    return f


def fut_close_at(f, T):
    """Close of the last bar that ended at or before T, and how stale it is (hours)."""
    i = np.searchsorted(f.end.values, T.tz_convert("UTC").to_datetime64(), side="right") - 1
    if i < 0:
        return np.nan, np.nan
    return float(f.close.iat[i]), (T - f.end.iat[i]).total_seconds() / 3600


def fut_open_from(f, T):
    """Open of the first bar starting at or after T, and its delay (hours)."""
    i = np.searchsorted(f.ts_utc.values, T.tz_convert("UTC").to_datetime64(), side="left")
    if i >= len(f):
        return np.nan, np.nan
    return float(f.open.iat[i]), (f.ts_utc.iat[i] - T).total_seconds() / 3600


def near_expiry(ts):
    d = pd.Timestamp(ts.date())
    return bool(((d >= EXPIRIES - pd.Timedelta(days=10)) & (d <= EXPIRIES + pd.Timedelta(days=3))).any())


# ------------------------------------------------------------------ bitcoin (Kraken XBT/USD)
def btc_before(T, k=5):
    """Median of the last k XBT/USD trades strictly before T (Kraken public Trades endpoint)."""
    t_end = T.timestamp()
    for back in (300, 3600):
        since, trades = str(int((T - pd.Timedelta(seconds=back)).value)), []
        while True:
            res = kx.call("Trades", {"pair": "XBTUSD", "since": since, "count": 1000})
            rows = next(v for key, v in res.items() if key != "last")
            trades += [(float(r[2]), float(r[0])) for r in rows]
            if not rows or float(rows[-1][2]) >= t_end or len(rows) < 1000:
                break
            since = res["last"]
        before = [p for ts, p in trades if ts < t_end]
        if len(before) >= k:
            return float(np.median(before[-k:]))
    return np.nan


def btc_prices(times):
    cache = pd.read_csv(BTC_CACHE) if os.path.exists(BTC_CACHE) else pd.DataFrame(columns=["t_utc", "price"])
    have = set(cache.t_utc)
    todo = sorted({t.tz_convert("UTC").isoformat() for t in times} - have)
    if todo:
        print(f"Kraken XBT/USD: {len(todo)} cut-offs to fetch (~{len(todo) * 1.1 / 60:.0f} min)", flush=True)
    for n, iso in enumerate(todo, 1):
        p = btc_before(pd.Timestamp(iso))
        pd.DataFrame({"t_utc": [iso], "price": [p]}).to_csv(BTC_CACHE, mode="a", index=False,
                                                            header=not os.path.exists(BTC_CACHE))
        if n % 50 == 0:
            print(f"  {n}/{len(todo)}", flush=True)
    cache = pd.read_csv(BTC_CACHE)
    return dict(zip(cache.t_utc, cache.price))


# ------------------------------------------------------------------ estimation helpers
def fit(formula, df):
    return smf.ols(formula, df).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(df["to"])[0]})


def coef(res, name):
    return {"b": float(res.params[name]), "se": float(res.bse[name]), "p": float(res.pvalues[name])}


def summary(res, key=None):
    out = {"n": int(res.nobs), "r2": float(res.rsquared)}
    if key:
        out[key] = coef(res, key)
    return out


def boot_wpc(df, xcol, B=2000, seed=7):
    """Same cluster bootstrap over dates as panel_analysis.py."""
    rng = np.random.default_rng(seed)
    groups = {k: v for k, v in df.groupby(df["to"].astype(str))}
    keys = list(groups)
    draws = [pa.wpc(*(lambda s: (s[xcol], s.gap))(pd.concat([groups[k] for k in rng.choice(keys, len(keys))])))
             for _ in range(B)]
    return [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]


# ------------------------------------------------------------------ overnight lead-lag (1-minute futures)
def overnight_leadlag(f, freq):
    """Token vs futures log returns in the overnight session (Sunday-Thursday 20:00-04:00 ET), consecutive
    intervals in which both traded; as the regular-hours token/share lead-lag in panel_analysis.py."""
    fc = f.set_index("ts_utc").close
    if freq != "1min":
        fc = fc.resample(freq).last().dropna()
    step = pd.Timedelta(freq)
    rows = []
    for t in pa.PANEL:
        k = pa.load_token(t)
        k = k[(pa.classify(k.t) == "overnight").values]
        bins = k.t.dt.tz_convert("UTC").dt.floor(freq)          # floor in UTC (no ambiguous DST hour)
        P = k.groupby(bins.values).price.last()
        P.index = pd.DatetimeIndex(P.index).tz_localize("UTC") if P.index.tz is None else P.index
        jj = pd.concat([P.rename("P"), fc.rename("F")], axis=1, join="inner").sort_index()
        ok = (jj.index.to_series().diff() == step).values
        rt = np.log(jj.P).diff().where(ok)
        rf = np.log(jj.F).diff().where(ok)
        okk = ok & np.r_[False, ok[:-1]]
        ll = pd.DataFrame({"rt": rt, "rf": rf, "rt1": rt.shift(1), "rf1": rf.shift(1)})[okk].dropna()
        rows.append({"ticker": t, "freq": freq, "n": len(ll), "corr0": ll.rt.corr(ll.rf),
                     "futures_leads": ll.rt.corr(ll.rf1), "token_leads": ll.rf.corr(ll.rt1)})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--futures", default="NQ", choices=["NQ", "ES"])
    ap.add_argument("--source", default="firstrate", choices=["firstrate", "yahoo"])
    ap.add_argument("--no-btc", action="store_true", help="skip the Bitcoin controls (no Kraken requests)")
    ap.add_argument("--out", default=None, help="default output/offhours_controls[_ES][_yahoo]")
    a = ap.parse_args()
    if a.out is None:
        a.out = OUT + ("" if a.futures == "NQ" else f"_{a.futures}") + ("" if a.source == "firstrate" else "_yahoo")
    os.makedirs(a.out, exist_ok=True)

    cp = pd.read_csv("output/panel/closed_periods.csv")
    cp = cp[cp.kind.isin(["weeknight", "weekend"])].copy()
    co = cutoffs()
    cp = cp.merge(co[["ticker", "date", "t_last"]].rename(columns={"date": "from"}), on=["ticker", "from"], how="left")
    cp = cp.merge(co[["ticker", "date", "t_first"]].rename(columns={"date": "to"}), on=["ticker", "to"], how="left")
    cp["sun18"] = [pa.at(pd.Timestamp(d) - pd.Timedelta(days=1), 18) if k == "weekend" else pd.NaT
                   for d, k in zip(cp["to"], cp["kind"])]

    # futures returns (%)
    f = load_futures(a.futures, a.source)
    F0 = [fut_close_at(f, t) for t in cp.t_last]
    F1 = [fut_close_at(f, t) for t in cp.t_first]
    cp["F0"], cp["stale0"] = [x[0] for x in F0], [x[1] for x in F0]
    cp["F1"], cp["stale1"] = [x[0] for x in F1], [x[1] for x in F1]
    FS = [fut_open_from(f, t) if t == t else (np.nan, np.nan) for t in cp.sun18]
    cp["FS"], cp["delayS"] = [x[0] for x in FS], [x[1] for x in FS]
    cp["f"] = 100 * np.log(cp.F1 / cp.F0)                       # whole closure
    cp["fgap"] = 100 * np.log(cp.FS / cp.F0)                    # weekends: Friday close -> Sunday reopening
    cp["roll"] = ([near_expiry(t0) or near_expiry(t1) for t0, t1 in zip(cp.t_last, cp.t_first)]
                  if a.source == "yahoo" else False)       # ratio-adjusted FirstRate series need no roll filter
    ok = (~cp.roll) & (cp.stale1 <= 1.5) & np.where(cp.kind == "weeknight", cp.stale0 <= 1.5, cp.stale0 <= 4.0)
    ok &= np.where(cp.kind == "weekend", cp.delayS.abs() <= 1.0, True)
    cp["fut_ok"] = ok & cp.f.notna()

    # bitcoin returns (%)
    if not a.no_btc:
        used = cp[((cp.kind == "weeknight") & (cp.n_tok >= 5)) | ((cp.kind == "weekend") & (cp.n_w >= 5))]
        times = list(used.t_last) + list(used.t_first) + [t for t in used.sun18 if t == t]
        px = btc_prices(times)
        get = lambda t: px.get(t.tz_convert("UTC").isoformat(), np.nan) if t == t else np.nan  # noqa: E731
        cp["B0"], cp["B1"], cp["BS"] = [cp[c].map(get) for c in ("t_last", "t_first", "sun18")]
        cp["btc"] = 100 * np.log(cp.B1 / cp.B0)
        cp["btc_w"] = 100 * np.log(cp.BS / cp.B0)

    # same units and filters as panel_analysis.py
    for c in ["gap", "r_tok", "r_w", "r_s", "r_s_indep"]:
        cp[c] = 100 * cp[c]
    cp = cp[(cp.gap.abs() < 50) & (cp.r_tok.abs() < 50)]
    cp.to_csv(f"{a.out}/closures.csv", index=False)
    R = {"futures": a.futures,
         "futures_source": ("FirstRate 1-minute continuous ratio-adjusted" if a.source == "firstrate"
                            else "Yahoo Finance continuous front month, hourly (preliminary)"),
         "expiry_window_days": [-10, 3] if a.source == "yahoo" else None}

    # 1. weeknights with at least five token trades
    wn = cp[(cp.kind == "weeknight") & (cp.n_tok >= 5) & cp.fut_ok].copy()
    R["weeknight"] = {"n": len(wn), "clusters": int(wn["to"].nunique()), "n_dropped_roll_or_stale":
                      int(((cp.kind == "weeknight") & (cp.n_tok >= 5) & ~cp.fut_ok).sum()),
                      "token_only": summary(fit("gap ~ r_tok", wn), "r_tok"),
                      "futures_only": summary(fit("gap ~ C(ticker):f", wn)),
                      "token_and_futures": summary(fit("gap ~ r_tok + C(ticker):f", wn), "r_tok"),
                      "corr_token_futures": float(np.corrcoef(wn.r_tok, wn.f)[0, 1])}
    R["weeknight"]["delta_r2_token_over_futures"] = (R["weeknight"]["token_and_futures"]["r2"]
                                                     - R["weeknight"]["futures_only"]["r2"])
    if not a.no_btc:
        wnb = wn.dropna(subset=["btc"])
        R["weeknight"]["token_futures_btc"] = summary(fit("gap ~ r_tok + C(ticker):f + C(ticker):btc", wnb), "r_tok")

    # 2. weekends with at least five token trades in the pure weekend
    wk_all = cp[(cp.kind == "weekend") & (cp.n_w >= 1)].dropna(subset=["r_w", "r_s"])
    act_all = wk_all[wk_all.n_w >= 5]
    act = act_all[act_all.fut_ok].copy()
    R["weekend"] = {"n": len(act), "clusters": int(act["to"].nunique()),
                    "n_dropped_roll_or_stale": int(len(act_all) - len(act)),
                    "split_baseline": summary(fit("gap ~ r_w + r_s", act), "r_w"),
                    "pure_only": summary(fit("gap ~ r_w", act), "r_w"),
                    "futures_only": summary(fit("gap ~ C(ticker):f", act)),
                    "pure_and_futures": summary(fit("gap ~ r_w + C(ticker):f", act), "r_w")}
    if not a.no_btc:
        actb = act.dropna(subset=["btc"])
        R["weekend"]["pure_futures_btc"] = summary(fit("gap ~ r_w + C(ticker):f + C(ticker):btc", actb), "r_w")
        R["weekend"]["pure_btc_only_controls"] = summary(fit("gap ~ r_w + C(ticker):btc", actb), "r_w")

    # market level: mean pure-weekend token return vs the futures' Sunday opening gap (one row per weekend)
    for label, sub in (("all_tokens", act), ("ex_crypto", act[~act.ticker.isin(CRYPTO)])):
        w = sub.groupby("to").agg(rbar_w=("r_w", "mean"), fgap=("fgap", "first"), n_tok=("ticker", "size"))
        if not a.no_btc:
            w = w.join(sub.groupby("to").btc_w.first())
        res = smf.ols("fgap ~ rbar_w", w).fit(cov_type="HC1")
        R.setdefault("weekend_market", {})[label] = {
            "n_weekends": len(w), "slope": coef(res, "rbar_w"), "r2": float(res.rsquared),
            "same_sign_share": float((np.sign(w.rbar_w) == np.sign(w.fgap)).mean()),
            "corr": float(np.corrcoef(w.rbar_w, w.fgap)[0, 1])}
        if not a.no_btc:
            wb = w.dropna(subset=["btc_w"])
            res2 = smf.ols("fgap ~ rbar_w + btc_w", wb).fit(cov_type="HC1")
            R["weekend_market"][label]["with_btc"] = {"rbar_w": coef(res2, "rbar_w"), "btc_w": coef(res2, "btc_w"),
                                                      "r2": float(res2.rsquared), "n_weekends": len(wb)}

    # 3. pure-weekend WPC without the crypto-linked tokens (full active sample, no futures needed)
    ex = act_all[~act_all.ticker.isin(CRYPTO)]
    cr = act_all[act_all.ticker.isin(CRYPTO)]
    R["wpc_pure_weekend"] = {"all": pa.wpc(act_all.r_w, act_all.gap), "n_all": len(act_all),
                             "ex_crypto": pa.wpc(ex.r_w, ex.gap), "ex_crypto_ci": boot_wpc(ex, "r_w"), "n_ex": len(ex),
                             "crypto_only": pa.wpc(cr.r_w, cr.gap), "crypto_only_ci": boot_wpc(cr, "r_w"),
                             "n_crypto": len(cr), "crypto_tickers_present": sorted(cr.ticker.unique())}

    # 4. overnight lead-lag between token and futures (needs 1-minute futures)
    if a.source == "firstrate":
        ll = pd.concat([overnight_leadlag(f, fr) for fr in ("1min", "5min")], ignore_index=True)
        ll.to_csv(f"{a.out}/leadlag_overnight.csv", index=False)
        R["leadlag_overnight"] = {fr: {"median_corr0": float(g.corr0.median()),
                                       "median_futures_leads": float(g.futures_leads.median()),
                                       "median_token_leads": float(g.token_leads.median()),
                                       "n_pairs": int(g.n.sum()), "n_stocks": int((g.n > 0).sum())}
                                  for fr, g in ll.groupby("freq")}

    json.dump(R, open(f"{a.out}/results.json", "w"), indent=1)
    print(json.dumps(R, indent=1))


if __name__ == "__main__":
    main()
