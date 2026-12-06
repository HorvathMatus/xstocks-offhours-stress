#!/usr/bin/env python3
"""
Hourly bars of CME equity-index futures (continuous front month) from Yahoo Finance's public chart endpoint.

PRELIMINARY data source for the futures control in scripts/offhours_controls.py: free, but an unofficial,
unlicensed feed of a continuous contract (Yahoo switches contracts around quarterly expiries, so returns that
span a roll are contaminated by the calendar spread; offhours_controls.py drops closures near expiries).
For the paper, replace it with licensed data (e.g. FirstRate futures or CME via Databento) in the same CSV format.

Writes data/futures/yahoo_60m/<SYM>_60m.csv with columns ts_utc (bar start, ISO), open, high, low, close, volume.
Usage: python3 -I scripts/yahoo_futures_hourly.py [--symbols NQ=F,ES=F] [--out data/futures/yahoo_60m]
"""
import argparse
import json
import os
import urllib.request

import pandas as pd

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=60m&range=730d&includePrePost=true"
UA = "Mozilla/5.0 (research-client)"


def fetch(sym):
    req = urllib.request.Request(URL.format(sym=sym), headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        res = json.load(resp)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    df = pd.DataFrame({"ts_utc": pd.to_datetime(res["timestamp"], unit="s", utc=True),
                       "open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"],
                       "volume": q["volume"]})
    df = df.dropna(subset=["open", "close"]).drop_duplicates("ts_utc").sort_values("ts_utc", ignore_index=True)
    return df, res["meta"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbols", default="NQ=F,ES=F")
    ap.add_argument("--out", default="data/futures/yahoo_60m")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for sym in a.symbols.split(","):
        df, meta = fetch(sym)
        path = os.path.join(a.out, f"{sym.replace('=', '')}_60m.csv")
        df.to_csv(path, index=False)
        print(f"{sym}: {len(df)} bars {df.ts_utc.iloc[0]} -> {df.ts_utc.iloc[-1]} "
              f"(granularity {meta.get('dataGranularity')}, contract {meta.get('symbol')}) -> {path}")


if __name__ == "__main__":
    main()
