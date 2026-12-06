#!/usr/bin/env python3
"""
Kraken xStocks (tokenized stocks) downloader - public REST API, no API key.

Subcommands
  rank    daily OHLC for every tokenized asset on Kraken + liquidity ranking
  trades  complete tick-level trade history for selected pairs (resumable)
  check   completeness / quality report for the downloaded trade files

Examples (run from the project root)
  python3 -I scripts/kraken_xstocks.py rank   --out data/kraken
  python3 -I scripts/kraken_xstocks.py trades --out data/kraken --pairs NVDAxUSD,TSLAxUSD
  python3 -I scripts/kraken_xstocks.py trades --out data/kraken --pairs-file data/kraken/download_order.txt
  python3 -I scripts/kraken_xstocks.py check  --out data/kraken
  python3 -I scripts/kraken_xstocks.py trades --out data/kraken --pairs-file data/kraken/download_order.txt \
      --until 2026-11-28T01:00:00Z --extend      # continue completed pairs to a later cutoff

API notes (verified 2026-11-21)
  * Tokenized assets need asset_class=tokenized_asset on Ticker/OHLC/Trades
    (AssetPairs uses aclass_base=tokenized_asset instead).
  * Every xStock has two AssetPairs keys (e.g. NVDAxUSD and NVDASPVUSD) that
    are the same order book (identical trade ids). The SPV key returns volumes
    with full 8-decimal precision, so trades are downloaded through it.
  * Trades returns <= 1000 trades per call. Pagination uses the `last` cursor
    (ns timestamp); `since` is inclusive, so duplicates are dropped by trade id.
    Trade ids are sequential per pair, which is used to verify completeness.
"""
import argparse
import csv
import datetime as dt
from decimal import Decimal
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.kraken.com/0/public/"
USER_AGENT = "python-research-client/1.0"
MIN_INTERVAL = 1.05  # seconds between requests (Kraken public limit ~1 req/s)
_last_call = [0.0]

TRADE_FIELDS = ["trade_id", "time", "price", "volume", "side", "ord_type", "misc"]


def log(*args):
    print(dt.datetime.now().strftime("%H:%M:%S"), *args, flush=True)


def call(endpoint, params, max_retries=12):
    url = API + endpoint + "?" + urllib.parse.urlencode(params)
    backoff = 5.0
    for _ in range(max_retries):
        wait = MIN_INTERVAL - (time.time() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                # parse_float=str keeps trade timestamps exactly as Kraken sends them
                data = json.loads(resp.read().decode("utf-8"), parse_float=str)
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            log(f"  network error ({e!r}); retry in {backoff:.0f}s")
            time.sleep(backoff)
            backoff = min(backoff * 2, 300)
            continue
        errors = data.get("error") or []
        if errors:
            transient = ("Too many requests", "Rate limit", "Unavailable", "Busy", "Timeout")
            if any(t in e for e in errors for t in transient):
                log(f"  API busy / rate limited {errors}; retry in {backoff:.0f}s")
                time.sleep(backoff)
                backoff = min(backoff * 2, 300)
                continue
            raise RuntimeError(f"{endpoint} {params} -> {errors}")
        return data["result"]
    raise RuntimeError(f"giving up after {max_retries} attempts: {url}")


def result_rows(res):
    return res[next(k for k in res if k != "last")]


def tokenized_pairs():
    """Return (raw AssetPairs result, {altname: info}) for tokenized assets."""
    raw = call("AssetPairs", {"aclass_base": "tokenized_asset"})
    by_alt = {}
    for key, v in raw.items():
        e = by_alt.setdefault(v["altname"], {"altname": v["altname"], "base": v["base"],
                                             "quote": v["quote"], "status": v.get("status"),
                                             "keys": []})
        e["keys"].append(key)
    for e in by_alt.values():
        spv = [k for k in e["keys"] if k != e["altname"]]
        e["download_key"] = spv[0] if spv else e["altname"]
    return raw, by_alt


def utc_day(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d")


# --------------------------------------------------------------------------- rank
def cmd_rank(args):
    out = args.out
    ohlc_dir = os.path.join(out, "ohlc_daily")
    os.makedirs(ohlc_dir, exist_ok=True)
    raw, pairs = tokenized_pairs()
    with open(os.path.join(out, "asset_pairs_tokenized.json"), "w") as f:
        json.dump(raw, f, indent=1)
    with open(os.path.join(out, "pair_keys.json"), "w") as f:
        json.dump(pairs, f, indent=1)

    now = time.time()
    today0 = int(now // 86400 * 86400)  # start of current UTC day; that candle is incomplete
    rows = []
    alts = sorted(pairs)
    log(f"{len(alts)} tokenized assets; downloading daily OHLC")
    for i, alt in enumerate(alts, 1):
        candles = result_rows(call("OHLC", {"pair": alt, "interval": 1440,
                                            "asset_class": "tokenized_asset"}))
        with open(os.path.join(ohlc_dir, f"{alt}.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["date_utc", "open", "high", "low", "close", "vwap", "volume", "n_trades"])
            for c in candles:
                w.writerow([utc_day(c[0])] + list(c[1:8]))
        complete = [c for c in candles if c[0] < today0]

        def agg(days=None):
            sel = [c for c in complete if days is None or c[0] >= today0 - days * 86400]
            usd = sum(float(c[5]) * float(c[6]) for c in sel)
            return usd, sum(int(c[7]) for c in sel), sum(1 for c in sel if int(c[7]) > 0)

        traded = [c for c in candles if int(c[7]) > 0]
        v_all, n_all, d_all = agg()
        v30, n30, d30 = agg(30)
        v90, n90, d90 = agg(90)
        rows.append({
            "altname": alt, "base": pairs[alt]["base"], "status": pairs[alt]["status"],
            "first_trade_day": utc_day(traded[0][0]) if traded else "",
            "usd_vol_30d": round(v30), "n_trades_30d": n30, "active_days_30d": d30,
            "usd_vol_90d": round(v90), "n_trades_90d": n90, "active_days_90d": d90,
            "usd_vol_total": round(v_all), "n_trades_total": n_all, "active_days_total": d_all,
            "ohlc_truncated": len(candles) >= 720,
        })
        if i % 25 == 0 or i == len(alts):
            log(f"  OHLC {i}/{len(alts)}")

    rows.sort(key=lambda r: r["usd_vol_90d"], reverse=True)
    for rank, r in enumerate(rows, 1):
        r["rank_90d"] = rank
    path = os.path.join(out, "liquidity_ranking.csv")
    cols = ["rank_90d"] + [c for c in rows[0] if c != "rank_90d"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    total = sum(r["n_trades_total"] for r in rows)
    log(f"ranking written to {path}; total trades in history (OHLC counts): {total:,}")


# ------------------------------------------------------------------------- trades
def last_trade_id_in_csv(path):
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - 65536))
        lines = f.read().decode("utf-8", "replace").strip().splitlines()
    for line in reversed(lines):
        head = line.split(",", 1)[0]
        if head.isdigit():
            return int(head)
    return 0


def last_trade_time_in_csv(path):
    """Kraken timestamp (string, seconds) of the last trade row in a trades CSV, or None."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - 65536))
        lines = f.read().decode("utf-8", "replace").strip().splitlines()
    for line in reversed(lines):
        parts = line.split(",")
        if parts and parts[0].isdigit() and len(parts) > 1:
            return parts[1]
    return None


def save_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def to_parquet(csv_path, pq_path):
    import pandas as pd
    df = pd.read_csv(csv_path, keep_default_na=False,
                     dtype={"trade_id": "int64", "time": "float64", "price": "float64",
                            "volume": "float64", "side": "string", "ord_type": "string",
                            "misc": "string"})
    df.insert(2, "datetime_utc", pd.to_datetime(df["time"], unit="s", utc=True))
    df.to_parquet(pq_path, index=False)
    return len(df)


def download_pair(alt, key, tdir, until_ts, extend=False):
    csv_path = os.path.join(tdir, f"{alt}.csv")
    state_path = os.path.join(tdir, f"{alt}.state.json")
    state = {"pair": alt, "download_key": key, "cursor": "0", "until_ts": until_ts, "done": False}
    if os.path.exists(state_path):
        with open(state_path) as f:
            state.update(json.load(f))
    if extend and state.get("done") and until_ts > state["until_ts"] and os.path.exists(csv_path):
        # The saved cursor can point past the old cutoff (the last page was cut there), so restart
        # 1 microsecond before the last written trade; `since` is inclusive and ids are deduplicated.
        t_last = last_trade_time_in_csv(csv_path)
        start_ns = int(Decimal(t_last) * 10 ** 9) - 1000 if t_last else int(state["until_ts"] * 10 ** 9)
        log(f"{alt}: extending cutoff {dt.datetime.fromtimestamp(state['until_ts'], dt.timezone.utc)} -> "
            f"{dt.datetime.fromtimestamp(until_ts, dt.timezone.utc)}")
        state.update(until_ts=until_ts, done=False, cursor=str(start_ns))
    if state.get("done"):
        log(f"{alt}: already complete ({state.get('n_trades', '?')} trades), skipping")
        return
    until_ts = state["until_ts"]  # keep the cutoff fixed across restarts
    new_file = not os.path.exists(csv_path)
    last_id = 0 if new_file else last_trade_id_in_csv(csv_path)
    cursor = state["cursor"]
    gaps = state.get("id_gaps", 0)
    n_req, t0 = 0, time.time()
    log(f"{alt}: start (key {key}, resume from trade id {last_id})")
    with open(csv_path, "a", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(TRADE_FIELDS)
        while True:
            res = call("Trades", {"pair": key, "since": cursor, "count": 1000,
                                  "asset_class": "tokenized_asset"})
            n_req += 1
            trades, new_cursor = result_rows(res), res["last"]
            batch, reached_end = [], False
            for t in trades:
                tid = int(t[6])
                if tid <= last_id:
                    continue
                if float(t[2]) >= until_ts:
                    reached_end = True
                    break
                if last_id and tid != last_id + 1:
                    gaps += tid - last_id - 1
                batch.append([tid, t[2], t[0], t[1], t[3], t[4], t[5]])
                last_id = tid
            w.writerows(batch)
            f.flush()
            stalled = int(new_cursor) <= int(cursor)
            cursor = new_cursor
            state.update(cursor=cursor, last_trade_id=last_id, id_gaps=gaps)
            save_json_atomic(state_path, state)
            if n_req % 50 == 0 and batch:
                log(f"  {alt}: {last_id:,} trades, at {utc_day(float(batch[-1][1]))}, "
                    f"{n_req / (time.time() - t0):.2f} req/s")
            if reached_end or not trades or (stalled and not batch):
                break
    n = to_parquet(csv_path, os.path.join(tdir, f"{alt}.parquet"))
    state.update(done=True, n_trades=n)
    save_json_atomic(state_path, state)
    log(f"{alt}: done, {n:,} trades, {n_req} requests, id gaps {gaps}, "
        f"{(time.time() - t0) / 60:.1f} min")


def cmd_trades(args):
    tdir = os.path.join(args.out, "trades")
    os.makedirs(tdir, exist_ok=True)
    keys_path = os.path.join(args.out, "pair_keys.json")
    if os.path.exists(keys_path):
        with open(keys_path) as f:
            pairs = json.load(f)
    else:
        pairs = tokenized_pairs()[1]
    if args.pairs_file:
        with open(args.pairs_file) as f:
            wanted = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    else:
        wanted = [p.strip() for p in args.pairs.split(",") if p.strip()]
    if args.until:
        until_ts = dt.datetime.fromisoformat(args.until.replace("Z", "+00:00")).timestamp()
    else:
        until_ts = float(int(time.time() // 86400 * 86400))  # start of today, UTC
    log(f"{len(wanted)} pairs, cutoff {dt.datetime.fromtimestamp(until_ts, dt.timezone.utc)}")
    failed = []
    for i, alt in enumerate(wanted, 1):
        if alt not in pairs:
            log(f"{alt}: unknown pair, skipping")
            failed.append(alt)
            continue
        log(f"[{i}/{len(wanted)}]")
        try:
            download_pair(alt, pairs[alt]["download_key"], tdir, until_ts, extend=args.extend)
        except Exception as e:  # keep going with the remaining pairs
            log(f"{alt}: FAILED {e!r}")
            failed.append(alt)
    log(f"finished; failed: {failed or 'none'}")


# -------------------------------------------------------------------------- check
def cmd_check(args):
    import pandas as pd
    tdir = os.path.join(args.out, "trades")
    rows = []
    for name in sorted(os.listdir(tdir)):
        if not name.endswith(".parquet"):
            continue
        alt = name[:-8]
        df = pd.read_parquet(os.path.join(tdir, name))
        ids = df["trade_id"]
        until_ts = None
        sp = os.path.join(tdir, f"{alt}.state.json")
        if os.path.exists(sp):
            with open(sp) as f:
                until_ts = json.load(f).get("until_ts")
        # cross-check against daily OHLC trade counts on full UTC days before the cutoff day
        ohlc_n = n_cmp = None
        op = os.path.join(args.out, "ohlc_daily", f"{alt}.csv")
        if os.path.exists(op) and until_ts:
            o = pd.read_csv(op)
            cutoff_day = utc_day(until_ts)
            ohlc_n = int(o.loc[o["date_utc"] < cutoff_day, "n_trades"].sum())
            n_cmp = int((df["datetime_utc"] < pd.Timestamp(cutoff_day, tz="UTC")).sum())
        rows.append({
            "pair": alt, "n_trades": len(df),
            "first_utc": df["datetime_utc"].min(), "last_utc": df["datetime_utc"].max(),
            "first_id": int(ids.min()) if len(df) else None,
            "last_id": int(ids.max()) if len(df) else None,
            "missing_ids": int(ids.max() - ids.min() + 1 - ids.nunique()) if len(df) else 0,
            "duplicate_ids": int(ids.duplicated().sum()),
            "time_not_monotonic": int((df["time"].diff() < 0).sum()),
            "nonpositive_price_or_vol": int(((df["price"] <= 0) | (df["volume"] <= 0)).sum()),
            "usd_volume": round(float((df["price"] * df["volume"]).sum())),
            "ohlc_trade_count": ohlc_n,
            "diff_vs_ohlc": (n_cmp - ohlc_n) if ohlc_n is not None else None,
        })
    rep = pd.DataFrame(rows).sort_values("usd_volume", ascending=False)
    path = os.path.join(args.out, "trades_check.csv")
    rep.to_csv(path, index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.max_rows", 300):
        print(rep.to_string(index=False))
    print(f"\nwritten to {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("rank")
    p.add_argument("--out", required=True)
    p = sub.add_parser("trades")
    p.add_argument("--out", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--pairs", help="comma-separated altnames, e.g. NVDAxUSD,TSLAxUSD")
    g.add_argument("--pairs-file", help="text file with one altname per line")
    p.add_argument("--until", help="UTC cutoff, ISO format (default: start of today UTC)")
    p.add_argument("--extend", action="store_true",
                   help="continue already completed pairs up to a later --until cutoff")
    p = sub.add_parser("check")
    p.add_argument("--out", required=True)
    args = ap.parse_args()
    {"rank": cmd_rank, "trades": cmd_trades, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    main()
