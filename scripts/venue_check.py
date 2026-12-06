#!/usr/bin/env python3
"""
Second-venue check for the Nvidia case study: NVDAx on Bybit (1-minute klines, USDT converted to USD at Bybit's
USDC/USDT close in the same minute) and on Kraken (last trade in each minute) against the NVDA share (FirstRate
1-minute bars), with the issuer's multiplier m. Both venues are measured the same way: the token's last price in
minute t against the share's close, high and low in minute t.

Needs data/bybit/klines/NVDAXUSDT_<day>.csv and USDCUSDT_<day>.csv (scripts/bybit_klines.py).
Writes output/venues/nvda_bybit.json.  Usage: python3 -I scripts/venue_check.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I drops the script folder from sys.path
from panel_analysis import IssuerMultiplier, load_divs, load_issuer, load_splits, load_stock, load_token  # noqa: E402

ET, BP = "America/New_York", 1e4
OUT = "output/venues"
WINDOWS = [("2026-11-11", "16:00", "20:00"), ("2026-11-12", "08:30", "11:00"), ("2026-11-12", "09:30", "16:00"),
           ("2026-11-18", "09:30", "16:00"), ("2026-11-23", "08:30", "11:00"), ("2026-11-23", "09:30", "16:00"),
           ("2026-11-24", "09:30", "16:00")]

s = load_stock("NVDA")
mult = IssuerMultiplier(load_issuer("NVDA"), load_divs("NVDA"), load_splits("NVDA"), s, "ex")
bars = s.set_index("start")[["open", "high", "low", "close"]]
k = load_token("NVDA")
k = k[k.t >= pd.Timestamp("2026-11-10", tz=ET)].copy()          # avoids the 1 Nov DST fold when flooring
k["minute"] = k.t.dt.floor("1min")
kr = k.groupby("minute").agg(px=("price", "last"), usd=("usd", "sum"))


def bybit(day):
    tag = day.replace("-", "")
    b = pd.read_csv(f"data/bybit/klines/NVDAXUSDT_{tag}.csv", parse_dates=["start_utc"])
    u = pd.read_csv(f"data/bybit/klines/USDCUSDT_{tag}.csv", parse_dates=["start_utc"])
    b = b.merge(u[["start_utc", "close"]].rename(columns={"close": "usdc"}), on="start_utc", how="left")
    b["usdc"] = b.usdc.ffill().bfill()
    b["minute"] = b.start_utc.dt.tz_convert(ET)
    b = b[b.volume > 0].set_index("minute")
    return pd.DataFrame({"px": b.close / b.usdc, "usd": b.turnover / b.usdc})


def stats(tok, a, z):
    j = bars[(bars.index >= a) & (bars.index < z)].join(tok, how="inner").dropna()
    m = mult(j.index.to_series())
    x = j.px / m
    bas = BP * np.log(x / j.close)
    ordv = BP * np.maximum.reduce([np.log(x / j.high), np.log(j.low / x), np.zeros(len(j))])
    return {"minutes": int(len(j)), "usd": float(j.usd.sum()), "med_basis": float(bas.median()),
            "vw_basis": float(np.average(bas, weights=j.usd)), "pct_min_above_high": float(100 * (x > j.high).mean()),
            "pct_min_below_low": float(100 * (x < j.low).mean()),
            "ord100_vol_pct": float(100 * j.usd[ordv > 100].sum() / j.usd.sum()), "_px": j.px}


res = {}
for day, h0, h1 in WINDOWS:
    a, z = pd.Timestamp(f"{day} {h0}", tz=ET), pd.Timestamp(f"{day} {h1}", tz=ET)
    kk, yy = stats(kr, a, z), stats(bybit(day), a, z)
    both = pd.concat([kk.pop("_px").rename("k"), yy.pop("_px").rename("y")], axis=1, join="inner")
    res[f"{day} {h0}-{h1}"] = {"kraken": kk, "bybit": yy,
                                "kraken_minus_bybit_med_bp": float((BP * np.log(both.k / both.y)).median())}
os.makedirs(OUT, exist_ok=True)
json.dump(res, open(f"{OUT}/nvda_bybit.json", "w"), indent=1)
for w, r in res.items():
    print(f"{w}: Kraken med {r['kraken']['med_basis']:7.1f} bp, ORD>100 {r['kraken']['ord100_vol_pct']:5.1f}% | "
          f"Bybit med {r['bybit']['med_basis']:7.1f} bp, ORD>100 {r['bybit']['ord100_vol_pct']:5.1f}%, "
          f"USD {r['bybit']['usd'] / 1e6:.2f}m | Kraken-Bybit {r['kraken_minus_bybit_med_bp']:.1f} bp")
