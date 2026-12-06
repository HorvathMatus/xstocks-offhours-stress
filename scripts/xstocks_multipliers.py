#!/usr/bin/env python3
"""
Issuer multiplier histories of xStocks (shares per token after reinvested dividends and splits) from the public
xStocks API (no key):

  https://api.xstocks.fi/api/v2/public/assets/<SYM>x/multiplier/history?network=Solana&page=N&pageSize=50

Writes one JSON per token, {"symbol", "network", "retrieved", "until", "nodes": [...]}, with the node fields that
scripts/panel_analysis.py uses (id, reason, multiplier, previousMultiplier, activationDateTime).

--until drops steps activated after that date. Use the sample end: a step after it (e.g. the NVDA ex-date of
2 December 2026) would otherwise move the end-of-sample multiplier in Table 1 and the multiplier check in the text.
Steps are dated by on-chain activation; in 2025 the issuer activated dividend steps around the payment date, so
for a cutoff shortly after an ex-date check the dropped nodes printed by this script.

  python3 -I scripts/xstocks_multipliers.py --until 2026-11-27 --out data/xstocks/multipliers
  python3 -I scripts/xstocks_multipliers.py --tickers NVDA,AAPL --until 2026-11-27 --out /tmp/check
"""
import argparse
import datetime as dt
import json
import os
import time
import urllib.request

API = "https://api.xstocks.fi/api/v2/public/assets/{sym}x/multiplier/history?network=Solana&page={page}&pageSize={size}"
PANEL = ["MSTR", "NVDA", "CRCL", "SPCX", "HOOD", "COIN", "TSLA", "SNDK", "GOOGL", "SKHY",
         "AAPL", "INTC", "AMD", "META", "AMZN"]
KEEP = ["id", "reason", "multiplier", "previousMultiplier", "activationDateTime"]


def history(sym, size=50):
    nodes, page = [], 0
    while True:
        req = urllib.request.Request(API.format(sym=sym, page=page, size=size), headers={"User-Agent": "research-script/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.load(r)
        batch = d.get("nodes", [])
        nodes += batch
        if len(batch) < size:
            return nodes
        page += 1
        time.sleep(0.3)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", default=",".join(PANEL))
    ap.add_argument("--until", help="drop steps activated after this date (YYYY-MM-DD, UTC); use the sample end")
    ap.add_argument("--out", required=True, help="output folder (data/xstocks/multipliers for the paper)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for t in a.tickers.split(","):
        nodes = [{k: n.get(k) for k in KEEP} for n in history(t)]
        nodes.sort(key=lambda n: n["activationDateTime"], reverse=True)
        dropped = []
        if a.until:
            cut = a.until + "T23:59:59.999Z"
            dropped = [n for n in nodes if n["activationDateTime"] > cut]
            nodes = [n for n in nodes if n["activationDateTime"] <= cut]
        out = {"symbol": f"{t}x", "network": "Solana", "retrieved": dt.date.today().isoformat(), "until": a.until,
               "nodes": nodes}
        json.dump(out, open(f"{a.out}/{t}x.json", "w"), indent=1)
        print(f"{t}x: {len(nodes)} steps kept" + (f", {len(dropped)} after {a.until} dropped: "
              + ", ".join(f"{n['reason']} {n['activationDateTime'][:10]}" for n in dropped) if dropped else ""))
        time.sleep(0.3)
