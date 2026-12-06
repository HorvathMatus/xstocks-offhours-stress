#!/usr/bin/env python3
"""
Token (Kraken xStock trades) vs. underlying stock (FirstRate 1-min bars, US/Eastern).

1) Trade-level basis: every token trade vs. the close of the latest completed stock 1-min bar
   (bar must have ended <= 2 min before the trade), summarised by US session.
2) Closed-exchange periods: token move while the exchange is closed (20:00 -> 04:00 ET,
   incl. weekends) vs. the stock's gap over the same period (last post-market bar -> first
   pre-market bar), plus regular close -> regular open.
3) 1-min panel and 5-min event-window tables.

Usage
  python3 -I scripts/compare_token_vs_stock.py --token data/kraken/trades/NVDAxUSD.parquet \
      --stock data/firstrate/stock_1min_unadj_month/NVDA_1min_UNADJUSTED.txt \
      --out output/nvda_compare --start 2026-10-22 --end 2026-11-21 \
      --event "2026-11-11 15:30,2026-11-11 18:30" --event "2026-11-12 07:30,2026-11-12 11:00" \
      --event "2026-11-17 15:30,2026-11-17 18:00"
"""
import argparse
import json
import os

import numpy as np
import pandas as pd

ET = "America/New_York"
SESSIONS = ["regular", "pre", "post", "overnight", "weekend"]


def classify(ts_et):
    dow = ts_et.dt.dayofweek
    mins = ts_et.dt.hour * 60 + ts_et.dt.minute
    return pd.Series(np.select(
        [dow == 5, (dow == 6) & (mins < 1200), (dow == 4) & (mins >= 1200),
         (dow <= 4) & (mins >= 570) & (mins < 960),
         (dow <= 4) & (mins >= 240) & (mins < 570),
         (dow <= 4) & (mins >= 960) & (mins < 1200)],
        ["weekend", "weekend", "weekend", "regular", "pre", "post"], default="overnight"),
        index=ts_et.index)


def at(day, hh, mm=0):
    return pd.Timestamp(year=day.year, month=day.month, day=day.day, hour=hh, minute=mm).tz_localize(ET)


def load_stock(path):
    df = pd.read_csv(path, header=None, names=["dt", "open", "high", "low", "close", "volume"])
    if not str(df.dt.iloc[0])[:1].isdigit():  # header line present
        df = df.iloc[1:]
    start = pd.to_datetime(df.dt).dt.tz_localize(ET, ambiguous="NaT", nonexistent="NaT")
    df = df.assign(start=start).dropna(subset=["start"])
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c])
    df["end"] = df.start + pd.Timedelta(minutes=1)
    return df[["start", "end", "open", "high", "low", "close", "volume"]].sort_values("start").reset_index(drop=True)


def dividend_multiplier(divs_zip, ticker, token_ohlc, since, until, withholding):
    """Shares per token implied by reinvesting net dividends since token launch.

    xStocks reinvest dividends, so 1 token ~ m shares with m = prod(1 + (1-wht) * div_i / P_i)
    over ex-dates in (since, until]. P_i = token daily close before the ex-date (~ stock price).
    """
    import zipfile
    with zipfile.ZipFile(divs_zip) as z:
        name = next(n for n in z.namelist() if os.path.basename(n).upper() == f"{ticker.upper()}_DIVS.TXT")
        lines = z.read(name).decode().strip().splitlines()
    o = pd.read_csv(token_ohlc)
    o = o[o.n_trades > 0].set_index("date_utc").close
    m, used = 1.0, []
    for ln in sorted(lines):
        d, amt = ln.split(",")[:2]
        if since < d <= until:
            px = float(o.loc[:d].iloc[-1]) if len(o.loc[:d]) else np.nan
            if px == px:
                m *= 1 + (1 - withholding) * float(amt) / px
                used.append(f"{d} ${float(amt):g}")
    return m, used


def last_before(times, values, ts):
    i = times.searchsorted(ts, side="left") - 1
    return (values[i], times[i]) if i >= 0 else (np.nan, pd.NaT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--token", required=True)
    ap.add_argument("--stock", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", default="2026-10-22")
    ap.add_argument("--end", default="2026-11-21")
    ap.add_argument("--event", action="append", default=[], help="'YYYY-MM-DD HH:MM,YYYY-MM-DD HH:MM' (ET)")
    ap.add_argument("--divs-zip", help="FirstRate dividends archive; enables the dividend-multiplier adjustment")
    ap.add_argument("--issuer-json", help="xStocks multiplier history (data/xstocks/multipliers/<T>x.json); preferred over --divs-zip")
    ap.add_argument("--ticker")
    ap.add_argument("--token-ohlc", help="Kraken daily OHLC of the token (prices at ex-dates)")
    ap.add_argument("--token-launch", default="2025-08-12")
    ap.add_argument("--withholding", type=float, default=0.30)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pd.set_option("display.width", 230)
    pd.set_option("display.max_columns", 25)
    start, end = pd.Timestamp(a.start, tz=ET), pd.Timestamp(a.end, tz=ET)

    st = load_stock(a.stock)
    st = st[(st.start >= start - pd.Timedelta(days=3)) & (st.start < end)].reset_index(drop=True)
    mult = 1.0
    if a.issuer_json:
        nodes = json.load(open(a.issuer_json))["nodes"]
        acts = sorted((pd.Timestamp(n["activationDateTime"]), n["multiplier"]) for n in nodes)
        before = [mlt for ts, mlt in acts if ts <= start.tz_convert("UTC")]
        inside = [ts for ts, _ in acts if start.tz_convert("UTC") < ts < end.tz_convert("UTC")]
        mult = before[-1] if before else 1.0
        print(f"issuer multiplier at window start: {mult:.6f} = {1e4 * (mult - 1):.1f} bp"
              + (f"  WARNING: {len(inside)} multiplier change(s) inside the window" if inside else ""))
        for c in ["open", "high", "low", "close"]:
            st[c] = st[c] * mult
    elif a.divs_zip:
        mult, used = dividend_multiplier(a.divs_zip, a.ticker, a.token_ohlc, a.token_launch, a.start, a.withholding)
        print(f"dividend multiplier (net of {a.withholding:.0%} withholding, ex-dates {', '.join(used)}): "
              f"{mult:.5f} = {1e4 * (mult - 1):.1f} bp  -> stock prices scaled by it")
        for c in ["open", "high", "low", "close"]:
            st[c] = st[c] * mult
    st["session"] = classify(st.start)
    tk = pd.read_parquet(a.token)
    tk["t_et"] = tk.datetime_utc.dt.tz_convert(ET)
    tk = tk[(tk.t_et >= start - pd.Timedelta(days=3)) & (tk.t_et < end + pd.Timedelta(days=2))]
    tk = tk.sort_values("t_et").reset_index(drop=True)
    tk["usd"] = tk.price * tk.volume
    tk["session"] = classify(tk.t_et)

    hours = st.groupby(st.start.dt.date).start.agg(["min", "max"])
    print(f"stock bars: {len(st):,}; typical first/last bar of day (ET): "
          f"{hours['min'].dt.strftime('%H:%M').mode().iat[0]} / {hours['max'].dt.strftime('%H:%M').mode().iat[0]}")

    # ---------------------------------------------------------------- 1) trade-level basis
    win = tk[(tk.t_et >= start) & (tk.t_et < end)]
    bars = st[["end", "close"]].rename(columns={"end": "bar_end", "close": "stock_px"})
    m = pd.merge_asof(win, bars, left_on="t_et", right_on="bar_end", direction="backward",
                      tolerance=pd.Timedelta(minutes=2))
    m["basis_bp"] = 1e4 * (m.price / m.stock_px - 1)
    mm = m.dropna(subset=["basis_bp"])
    rows = []
    for s in SESSIONS:
        x, xm = m[m.session == s], mm[mm.session == s]
        if not len(x):
            continue
        ab = xm.basis_bp.abs()
        rows.append({"session": s, "token_trades": len(x), "matched_%": round(100 * len(xm) / len(x), 1),
                     "median_bp": round(xm.basis_bp.median(), 1) if len(xm) else None,
                     "mean_abs_bp": round(ab.mean(), 1) if len(xm) else None,
                     "p95_abs_bp": round(ab.quantile(.95), 1) if len(xm) else None,
                     "trades_|b|>50bp_%": round(100 * (ab > 50).mean(), 1) if len(xm) else None,
                     "trades_|b|>100bp_%": round(100 * (ab > 100).mean(), 1) if len(xm) else None,
                     "usd_vol_|b|>100bp": round(xm.loc[ab > 100, "usd"].sum()) if len(xm) else None})
    bs = pd.DataFrame(rows)
    bs.to_csv(os.path.join(a.out, "basis_by_session.csv"), index=False)
    m[["t_et", "trade_id", "price", "volume", "side", "session", "bar_end", "stock_px", "basis_bp"]].to_csv(
        os.path.join(a.out, "trade_level_basis.csv"), index=False)
    print("\n=== 1) Token trade price vs. latest NVDA 1-min close (stock bar ended <= 2 min before trade) ===")
    print(bs.to_string(index=False))

    # ---------------------------------------------------------- 2) closed-exchange periods
    stimes, sclose, sopen = st.start.values, st.close.values, st.open.values
    s_start = pd.DatetimeIndex(st.start)
    t_times = pd.DatetimeIndex(tk.t_et)
    t_px = tk.price.values
    days = sorted(d for d in st.start.dt.date.unique() if start.date() <= d < end.date())
    reg_days = [d for d in days if ((st.start.dt.date == d) & (st.session == "regular")).any()]
    out = []
    for d, d2 in zip(reg_days[:-1], reg_days[1:]):
        day_bars = st[st.start.dt.date == d]
        nxt_bars = st[st.start.dt.date == d2]
        reg_close = day_bars[day_bars.start < at(d, 16)].close.iloc[-1]
        post_last = day_bars[day_bars.start < at(d, 20)].iloc[-1]
        pre_first = nxt_bars[nxt_bars.start >= at(d2, 4)].iloc[0]
        reg_open = nxt_bars[nxt_bars.start >= at(d2, 9, 30)].open.iloc[0]
        tok_close_end = last_before(t_times, t_px, post_last.end)[0]   # token when stock stops
        tok_pre_start = last_before(t_times, t_px, pre_first.start)[0]  # token when stock restarts
        tok_16 = last_before(t_times, t_px, at(d, 16))[0]
        tok_0930 = last_before(t_times, t_px, at(d2, 9, 30))[0]
        n_closed = int(((t_times >= post_last.end) & (t_times < pre_first.start)).sum())
        out.append({
            "from": d, "to": d2, "weekend": (d2 - d).days > 1,
            "stock_last_ext_bar": post_last.start.strftime("%a %H:%M"),
            "stock_first_ext_bar": pre_first.start.strftime("%a %H:%M"),
            "stock_gap_closed_%": 100 * (pre_first.open / post_last.close - 1),
            "token_move_closed_%": 100 * (tok_pre_start / tok_close_end - 1),
            "token_trades_closed": n_closed,
            "stock_close_to_open_%": 100 * (reg_open / reg_close - 1),
            "token_16_to_0930_%": 100 * (tok_0930 / tok_16 - 1),
            "basis_at_16h_bp": 1e4 * (tok_16 / reg_close - 1),
            "basis_at_ext_close_bp": 1e4 * (tok_close_end / post_last.close - 1),
            "basis_at_ext_open_bp": 1e4 * (tok_pre_start / pre_first.open - 1),
        })
    gaps = pd.DataFrame(out)
    gaps.to_csv(os.path.join(a.out, "closed_period_gaps.csv"), index=False)
    print("\n=== 2) While the exchange is closed (last extended-hours bar -> first next-day bar) ===")
    print(gaps.round(2).to_string(index=False))
    g = gaps.dropna(subset=["stock_gap_closed_%", "token_move_closed_%"])
    if len(g) > 2:
        x, y = g["token_move_closed_%"].values, g["stock_gap_closed_%"].values
        b, c = np.polyfit(x, y, 1)
        r = np.corrcoef(x, y)[0, 1]
        hit = np.mean(np.sign(x) == np.sign(y))
        print(f"\nstock gap = {c:.2f} + {b:.2f} * token move while closed;  corr {r:.2f}, R2 {r * r:.2f}, "
              f"same sign {100 * hit:.0f}% (n={len(g)})")
        rest = 1e4 * (g["stock_gap_closed_%"] - g["token_move_closed_%"]) / 100
        print(f"stock gap minus token move: mean {rest.mean():.0f} bp, mean |.| {rest.abs().mean():.0f} bp")

    # ------------------------------------- 2b) weekends split at Sunday 18:00 ET (CME futures reopen)
    wrows = []
    for d, d2 in zip(reg_days[:-1], reg_days[1:]):
        if (d2 - d).days < 3 or pd.Timestamp(d).dayofweek != 4:
            continue
        day_bars, nxt_bars = st[st.start.dt.date == d], st[st.start.dt.date == d2]
        s_fri = day_bars[day_bars.start < at(d, 20)].iloc[-1]
        s_mon = nxt_bars[nxt_bars.start >= at(d2, 4)].iloc[0]
        sun18 = at(d2 - pd.Timedelta(days=1), 18)
        p_fri = last_before(t_times, t_px, s_fri.end)[0]
        p_sun = last_before(t_times, t_px, sun18)[0]
        p_mon = last_before(t_times, t_px, s_mon.start)[0]
        gap = s_mon.open / s_fri.close - 1
        wrows.append({"friday": d, "stock_gap_%": 100 * gap,
                      "token_Fri20_Sun18_%": 100 * (p_sun / p_fri - 1),
                      "token_Sun18_Mon04_%": 100 * (p_mon / p_sun - 1),
                      "priced_before_Sun18_%_of_gap": 100 * (p_sun / p_fri - 1) / gap if abs(gap) > 0.003 else np.nan,
                      "token_trades_Fri20_Sun18": int(((t_times >= s_fri.end) & (t_times < sun18)).sum())})
    wk = pd.DataFrame(wrows)
    wk.to_csv(os.path.join(a.out, "weekend_split.csv"), index=False)
    print("\n=== 2b) Weekends: token before vs. after CME futures reopen (Sun 18:00 ET) ===")
    print(wk.round(2).to_string(index=False))

    # --------------------------------------------------------------- 3) minute panel/events
    grid = pd.date_range(start, end, freq="1min", inclusive="left")
    sc = st.set_index("end").close.reindex(grid)
    tclose = tk.set_index("t_et").price.resample("1min", label="right", closed="left").last()
    tcount = tk.set_index("t_et").price.resample("1min", label="right", closed="left").size()
    tlast = tclose.reindex(grid).ffill(limit=5)
    panel = pd.DataFrame({"stock_close": sc, "token_last": tlast,
                          "token_trades": tcount.reindex(grid).fillna(0).astype(int)})
    panel["basis_bp"] = 1e4 * (panel.token_last / panel.stock_close - 1)
    panel.index.name = "minute_end_et"
    panel.to_csv(os.path.join(a.out, "minute_panel.csv"))
    for ev in a.event:
        e0, e1 = [pd.Timestamp(s.strip(), tz=ET) for s in ev.split(",")]
        p = panel.loc[e0:e1]
        p5 = pd.DataFrame({"stock_close": p.stock_close.resample("5min", label="right", closed="right").last(),
                           "token_last": p.token_last.resample("5min", label="right", closed="right").last(),
                           "token_trades": p.token_trades.resample("5min", label="right", closed="right").sum()})
        p5["stock_ret_%"] = 100 * p5.stock_close.ffill().pct_change()
        p5["token_ret_%"] = 100 * p5.token_last.ffill().pct_change()
        p5["basis_bp"] = 1e4 * (p5.token_last / p5.stock_close - 1)
        name = e0.strftime("%Y%m%d_%H%M")
        p5.to_csv(os.path.join(a.out, f"event_{name}_5min.csv"))
        print(f"\n=== 3) Event window {e0:%a %Y-%m-%d %H:%M} - {e1:%H:%M} ET (5-min, label = bar end) ===")
        print(p5.round(2).to_string())
    print(f"\nCSV files in {a.out}")


if __name__ == "__main__":
    main()
