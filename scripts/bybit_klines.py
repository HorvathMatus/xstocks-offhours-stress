#!/usr/bin/env python3
"""
1-minute spot klines from Bybit's public market-data API (no key), e.g. for xStocks quoted in USDT.

  python3 -I scripts/bybit_klines.py --symbol NVDAXUSDT --start "2026-11-12 04:00" --end "2026-11-12 20:00"
  python3 -I scripts/bybit_klines.py --symbol NVDAXUSDT --days --start 2025-08-12 --end 2026-11-27

Times are US/Eastern. Writes data/bybit/klines/<SYMBOL>_<YYYYMMDD>.csv (one row per minute: start in UTC,
open, high, low, close, base volume, quote turnover). Bybit returns at most 1,000 bars per call, newest first.
With --days, START and END are dates: every weekday's 04:00-20:00 ET window (960 bars, one call) is appended to
data/bybit/klines/<SYMBOL>_daily_0400_2000.csv; days already in the file are skipped, so the run can be resumed.
"""
import argparse
import json
import os
import time
import urllib.request

import pandas as pd

API = "https://api.bybit.com/v5/market/kline"
OUT = "data/bybit/klines"


def fetch(symbol, start_ms, end_ms):
    rows, cur_end = [], end_ms
    while cur_end > start_ms:
        url = f"{API}?category=spot&symbol={symbol}&interval=1&start={start_ms}&end={cur_end}&limit=1000"
        req = urllib.request.Request(url, headers={"User-Agent": "research-script/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.load(r)
        if d.get("retCode") != 0:
            raise RuntimeError(d)
        lst = d["result"]["list"]
        if not lst:
            break
        rows += lst
        oldest = min(int(x[0]) for x in lst)
        if oldest <= start_ms or len(lst) < 1000:
            break
        cur_end = oldest - 1
        time.sleep(0.2)
    df = pd.DataFrame(rows, columns=["start_ms", "open", "high", "low", "close", "volume", "turnover"]).astype(float)
    df = df.drop_duplicates("start_ms").sort_values("start_ms")
    df = df[(df.start_ms >= start_ms) & (df.start_ms < end_ms)]
    df.insert(0, "start_utc", pd.to_datetime(df.start_ms, unit="ms", utc=True))
    return df.drop(columns="start_ms")


def days_mode(symbol, d0, d1, sleep=0.15):
    """Append each weekday's 04:00-20:00 ET bars to one file per symbol (resumable)."""
    os.makedirs(OUT, exist_ok=True)
    path = f"{OUT}/{symbol}_daily_0400_2000.csv"
    done = set()
    if os.path.exists(path):
        done = set(pd.read_csv(path, usecols=["day"]).day.astype(str))
    n_new = 0
    for day in pd.bdate_range(d0, d1):
        tag = day.strftime("%Y-%m-%d")
        if tag in done:
            continue
        t0 = pd.Timestamp(f"{tag} 04:00", tz="America/New_York")
        t1 = pd.Timestamp(f"{tag} 20:00", tz="America/New_York")
        for attempt in range(5):
            try:
                df = fetch(symbol, int(t0.timestamp() * 1000), int(t1.timestamp() * 1000))
                break
            except Exception as e:                       # transient network / rate-limit errors: back off
                print(f"  {symbol} {tag}: {e!r}, retry {attempt + 1}", flush=True)
                time.sleep(2 * (attempt + 1))
        else:
            raise RuntimeError(f"{symbol} {tag}: giving up")
        df.insert(0, "day", tag)
        df.to_csv(path, mode="a", header=not os.path.exists(path), index=False)
        n_new += 1
        time.sleep(sleep)
    print(f"{path}: {n_new} new days", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--days", action="store_true", help="START/END are dates; fetch 04:00-20:00 ET of every weekday")
    a = ap.parse_args()
    if a.days:
        days_mode(a.symbol, a.start, a.end)
        raise SystemExit
    t0, t1 = (pd.Timestamp(x, tz="America/New_York") for x in (a.start, a.end))
    df = fetch(a.symbol, int(t0.timestamp() * 1000), int(t1.timestamp() * 1000))
    os.makedirs(OUT, exist_ok=True)
    path = f"{OUT}/{a.symbol}_{t0:%Y%m%d}.csv"
    df.to_csv(path, index=False)
    print(f"{path}: {len(df)} bars, turnover {df.turnover.sum():,.0f}")
