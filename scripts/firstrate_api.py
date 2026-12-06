#!/usr/bin/env python3
"""
FirstRate Data API helper (https://firstratedata.com/api/...).

The userid is read from $FIRSTRATE_USERID or ~/.config/firstrate/userid and is never
printed or written to the project folder.

Subcommands
  listing  --type stock|etf --out FILE         ticker listing (ticker,name,start,end) as CSV
  size     <data_file query params>            Content-Length of an archive without downloading
  download <data_file query params> --out DIR  download a zip archive (resumable via .part)
  download-file --file-url-id N --name F --out DIR
                                               a file from the customer download page by its fileUrlID
                                               (futures continuous 1-min ratio-adjusted: 23028)
  extract  --zip FILE [FILE ...] --tickers A,B --out DIR [--since YYYY-MM-DD [--append]]
                                               pull selected tickers out of archives (parquet with --since)
  meta     --type stock --kind dividends|splits --out FILE

Examples
  python3 -I scripts/firstrate_api.py listing --type stock --out data/firstrate/ticker_listing_stock.csv
  python3 -I scripts/firstrate_api.py size --type stock --period month --timeframe 1min --adjustment UNADJUSTED
  python3 -I scripts/firstrate_api.py size --type stock --period full --ticker-range N --timeframe 1min --adjustment UNADJUSTED
"""
import argparse
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

BASE = "https://firstratedata.com/api/"
UA = "python-research-client/1.0"


def userid():
    uid = os.environ.get("FIRSTRATE_USERID")
    if not uid:
        path = os.path.expanduser("~/.config/firstrate/userid")
        with open(path) as f:
            uid = f.read().strip()
    return uid


def build_url(endpoint, params):
    q = dict(params)
    q["userid"] = userid()
    return BASE + endpoint + "?" + urllib.parse.urlencode(q)


def redact(s):
    try:
        return str(s).replace(userid(), "<userid>")
    except Exception:
        return str(s)


def data_params(a):
    p = {"type": a.type, "period": a.period, "timeframe": a.timeframe, "adjustment": a.adjustment}
    if a.ticker_range:
        p["ticker_range"] = a.ticker_range
    return p


def open_url(url, method="GET", headers=None):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, method=method, headers=h)
    return urllib.request.urlopen(req, timeout=120)


def cmd_listing(a):
    url = build_url("ticker_listing", {"type": a.type})
    with open_url(url) as r:
        body = r.read()
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "wb") as f:
        f.write(body)
    lines = body.decode("utf-8", "replace").strip().splitlines()
    print(f"{len(lines)} lines -> {a.out}")
    print("\n".join(lines[:3]))


def cmd_size(a):
    url = build_url("data_file", data_params(a))
    try:
        with open_url(url, method="HEAD") as r:
            hdr = dict(r.headers)
            final = r.geturl()
    except urllib.error.HTTPError as e:
        if e.code not in (403, 405):
            raise
        with open_url(url) as r:  # fall back to GET, read headers only
            hdr = dict(r.headers)
            final = r.geturl()
    size = int(hdr.get("Content-Length", -1))
    print(f"{data_params(a)}  ->  {size / 1e6:,.1f} MB  "
          f"(type {hdr.get('Content-Type')}, served by {urllib.parse.urlparse(final).netloc})")


def fetch_to(url, dest):
    """Resumable download of url to dest (through dest.part); prints progress, never the URL."""
    part = dest + ".part"
    for attempt in range(6):
        done = os.path.getsize(part) if os.path.exists(part) else 0
        headers = {"Range": f"bytes={done}-"} if done else {}
        try:
            with open_url(url, headers=headers) as r:
                total = int(r.headers.get("Content-Length", -1)) + (done if r.status == 206 else 0)
                mode = "ab" if (done and r.status == 206) else "wb"
                if mode == "wb":
                    done = 0
                t0, last = time.time(), 0
                with open(part, mode) as f:
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        if time.time() - last > 15:
                            last = time.time()
                            print(f"  {done / 1e6:,.0f} / {total / 1e6:,.0f} MB "
                                  f"({done / 1e6 / (time.time() - t0 + 1e-9):.1f} MB/s)", flush=True)
            break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            print(f"  error {redact(e)!r}; retry {attempt + 1}", flush=True)
            time.sleep(10 * (attempt + 1))
    else:
        sys.exit("download failed")
    os.replace(part, dest)
    with zipfile.ZipFile(dest) as z:
        names = z.namelist()
    print(f"saved {dest} ({os.path.getsize(dest) / 1e6:,.1f} MB, {len(names)} files)")


def cmd_download(a):
    url = build_url("data_file", data_params(a))
    os.makedirs(a.out, exist_ok=True)
    p = data_params(a)
    name = "_".join([p["type"], p["period"]] + ([p["ticker_range"]] if "ticker_range" in p else [])
                    + [p["timeframe"], p["adjustment"]]) + ".zip"
    fetch_to(url, os.path.join(a.out, name))


def cmd_download_file(a):
    """A file from the customer download page by its fileUrlID (e.g. the continuous futures archives)."""
    url = BASE + "data_file2/?" + urllib.parse.urlencode({"userID": userid(), "fileUrlID": a.file_url_id})
    os.makedirs(a.out, exist_ok=True)
    fetch_to(url, os.path.join(a.out, a.name))


def cmd_meta(a):
    """Splits or dividends file (zip or text) for an instrument type."""
    url = build_url("meta_file", {"type": a.type, "metafile_type": a.kind})
    with open_url(url) as r:
        body = r.read()
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "wb") as f:
        f.write(body)
    print(f"saved {a.out} ({len(body) / 1e3:,.0f} kB, zip={body[:2] == b'PK'})")


def to_parquet_since(src, since, dest, append=False):
    """Stream a FirstRate 1-min text file, keep rows with date >= since, write parquet.
    With append=True an existing parquet at dest is extended (duplicate bars: the new file wins)."""
    import pandas as pd
    rows = []
    for raw in src:
        line = raw.decode("ascii", "replace").strip()
        if line[:10] >= since and line[:1].isdigit():
            rows.append(line.split(","))
    df = pd.DataFrame(rows, columns=["dt", "open", "high", "low", "close", "volume"])
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c])
    et = pd.to_datetime(df.pop("dt")).dt.tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT")
    df.insert(0, "datetime_et", et)
    df.insert(1, "datetime_utc", et.dt.tz_convert("UTC"))
    df = df.dropna(subset=["datetime_et"])
    if append and os.path.exists(dest):
        df = (pd.concat([pd.read_parquet(dest), df], ignore_index=True)
              .drop_duplicates("datetime_utc", keep="last").sort_values("datetime_utc", ignore_index=True))
    df.to_parquet(dest, index=False)
    return len(df)


def cmd_extract(a):
    wanted = {t.strip().upper() for t in a.tickers.split(",") if t.strip()}
    os.makedirs(a.out, exist_ok=True)
    found = set()
    for zpath in a.zip:
        with zipfile.ZipFile(zpath) as z:
            for n in z.namelist():
                base = os.path.basename(n)
                tick = base.split("_")[0].upper()
                if tick not in wanted:
                    continue
                with z.open(n) as src:
                    if a.since:
                        dest = os.path.join(a.out, f"{tick}_{a.label}_since{a.since}.parquet")
                        k = to_parquet_since(src, a.since, dest, append=a.append)
                        print(f"  {base} -> {os.path.basename(dest)} ({k:,} bars)", flush=True)
                    else:
                        with open(os.path.join(a.out, base), "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        print(f"  {base}", flush=True)
                found.add(tick)
    missing = sorted(wanted - found)
    print(f"extracted {len(found)} tickers; missing: {missing or 'none'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("listing")
    s.add_argument("--type", default="stock")
    s.add_argument("--out", required=True)
    for name in ("size", "download"):
        s = sub.add_parser(name)
        s.add_argument("--type", default="stock")
        s.add_argument("--period", default="month", choices=["full", "month", "week", "day"])
        s.add_argument("--ticker-range", dest="ticker_range")
        s.add_argument("--timeframe", default="1min")
        s.add_argument("--adjustment", default="UNADJUSTED")
        if name == "download":
            s.add_argument("--out", required=True)
    s = sub.add_parser("download-file")
    s.add_argument("--file-url-id", dest="file_url_id", required=True, help="fileUrlID from the customer download page")
    s.add_argument("--name", required=True, help="file name to save as (e.g. futures_full_1min_contin_adj_ratio.zip)")
    s.add_argument("--out", required=True)
    s = sub.add_parser("extract")
    s.add_argument("--zip", required=True, nargs="+", help="one or more archives")
    s.add_argument("--tickers", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--since", help="YYYY-MM-DD: keep rows from this date and write parquet instead of txt")
    s.add_argument("--append", action="store_true", help="with --since: extend existing parquet files")
    s.add_argument("--label", default="1min_UNADJUSTED", help="middle part of the parquet name (futures: 1min_contin_adj_ratio)")
    s = sub.add_parser("meta")
    s.add_argument("--type", default="stock")
    s.add_argument("--kind", default="dividends", choices=["dividends", "splits"])
    s.add_argument("--out", required=True)
    a = ap.parse_args()
    try:
        {"listing": cmd_listing, "size": cmd_size, "download": cmd_download, "download-file": cmd_download_file,
         "extract": cmd_extract, "meta": cmd_meta}[a.cmd](a)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {redact(e.reason)}")
    except urllib.error.URLError as e:
        sys.exit(f"network error: {redact(e)}")


if __name__ == "__main__":
    main()
