#!/usr/bin/env python3
"""
How long do rich and cheap token prices last? (stress paper)

From the matched token trades of panel_analysis.py --save-trades, an out-of-range episode starts with a trade whose
multiplier-adjusted price is more than --threshold bp above the share's same-minute high (rich) or below its low
(cheap), when the previous trade of that token was not already in an episode on the same side. It ends at the first
later trade printed inside the share's same-minute range (ORD = 0). Episodes are censored when the trading day
(04:00-20:00 ET) ends first or after --cap minutes. Because the end is observed at the next token trade, durations
are upper bounds on how long the deviation itself lasted.

Reported, for rich and cheap episodes, on normal days, extreme down days and extreme up days (extreme as in
panel_analysis.py):
  * Kaplan-Meier probability that the episode has ended within 1, 5, 15, 30 and 60 minutes
  * median duration
  * a linear probability model of ending within 5 minutes on rich, extreme and their interaction, with token fixed
    effects and standard errors clustered by date

Inputs:  <panel>/trades/<T>.parquet, <panel>/daily.csv
Outputs: output/stress_persistence/episodes.csv, results.json
Usage:   python3 -I scripts/stress_persistence.py [--panel output/wide] [--threshold 50] [--cap 60]
"""
import argparse
import glob
import json
import os

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

OUT = "output/stress_persistence"
HORIZONS = [1, 5, 15, 30, 60]


def episodes(x, thr, cap):
    """Episodes of one token: start time, side, duration (min), censored flag."""
    x = x.dropna(subset=["high", "ord"]).sort_values("t").reset_index(drop=True)
    adj = (x.price / x.m).values
    state = np.where((adj > x.high.values) & (x.ord.values > thr), 1,
                     np.where((adj < x.low.values) & (x.ord.values > thr), -1, 0))
    inside = x.ord.values == 0
    t = x.t.values.astype("datetime64[ns]").astype("int64")
    day = x.date.values
    out = []
    i, n = 0, len(x)
    while i < n:
        if state[i] != 0 and (i == 0 or state[i - 1] != state[i] or day[i - 1] != day[i]):
            side = state[i]
            j = i + 1
            while j < n and day[j] == day[i] and not inside[j]:
                j += 1
            end_of_day = pd.Timestamp(str(day[i]) + " 20:00").tz_localize("America/New_York").value
            if j < n and day[j] == day[i]:
                dur, cens = (t[j] - t[i]) / 6e10, False
            else:
                dur, cens = (end_of_day - t[i]) / 6e10, True
            if dur > cap:
                dur, cens = cap, True
            out.append((x.t.iat[i], day[i], "rich" if side == 1 else "cheap", dur, cens, float(x.ord.iat[i]),
                        float(x.usd.iat[i]), x.session.iat[i]))
            i += 1
            while i < n and state[i] == side and day[i] == day[i - 1]:
                i += 1
            continue
        i += 1
    return pd.DataFrame(out, columns=["t", "date", "side", "dur", "censored", "ord0", "usd0", "session"])


def km(d, c, horizons):
    """Kaplan-Meier probability that the episode has ended by each horizon."""
    order = np.argsort(d)
    d, c = np.asarray(d)[order], np.asarray(c)[order]
    surv, at_risk, s = {}, len(d), 1.0
    times = np.unique(d)
    k = 0
    res = []
    for tt in times:
        m = d == tt
        ev = int((~c[m]).sum())
        if at_risk > 0:
            s *= 1 - ev / at_risk
        at_risk -= int(m.sum())
        res.append((tt, s))
    res = np.array(res)
    for h in horizons:
        idx = np.searchsorted(res[:, 0], h, side="right") - 1
        surv[h] = 1 - (res[idx, 1] if idx >= 0 else 1.0)
    return surv


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--panel", default="output/wide")
    ap.add_argument("--threshold", type=float, default=50.0)
    ap.add_argument("--cap", type=float, default=60.0)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    daily = pd.read_csv(f"{a.panel}/daily.csv")
    daily["date"] = daily.date.astype(str)
    lab = daily.set_index(["ticker", "date"])
    parts = []
    for f in sorted(glob.glob(f"{a.panel}/trades/*.parquet")):
        tk = os.path.basename(f)[:-8]
        e = episodes(pd.read_parquet(f), a.threshold, a.cap)
        e["ticker"] = tk
        parts.append(e)
    ep = pd.concat(parts, ignore_index=True)
    ep = ep.join(lab[["extreme", "ret_bp"]], on=["ticker", "date"])
    ep["extreme"] = ep.extreme.fillna(False).astype(bool)
    ep["daytype"] = np.where(~ep.extreme, "normal", np.where(ep.ret_bp < 0, "ext_down", "ext_up"))
    ep.to_csv(f"{OUT}/episodes.csv", index=False)

    R = {"threshold_bp": a.threshold, "cap_min": a.cap, "episodes": int(len(ep)), "tokens": int(ep.ticker.nunique())}
    for key, sel in [("all", slice(None)), ("normal", ep.daytype == "normal"), ("ext_down", ep.daytype == "ext_down"),
                     ("ext_up", ep.daytype == "ext_up"), ("regular", ep.session == "regular"),
                     ("pre_post", ep.session.isin(["pre", "post"]))]:
        z = ep[sel]
        R[key] = {}
        for side in ["rich", "cheap"]:
            zz = z[z.side == side]
            if len(zz) < 10:
                continue
            R[key][side] = {"n": int(len(zz)), "censored_share": float(zz.censored.mean()),
                            "ended_by": {str(h): float(v) for h, v in km(zz.dur, zz.censored, HORIZONS).items()},
                            "median_dur_min": float(zz.dur.median()), "mean_ord0": float(zz.ord0.mean())}
    # linear probability model: ended within 5 minutes
    ep["ended5"] = ((ep.dur <= 5) & ~ep.censored).astype(float)
    ep["rich"] = (ep.side == "rich").astype(float)
    ep["ext"] = ep.extreme.astype(float)
    ep["ext_down"] = (ep.daytype == "ext_down").astype(float)
    ep["ext_up"] = (ep.daytype == "ext_up").astype(float)
    m = smf.ols("ended5 ~ rich * ext_down + rich * ext_up + C(ticker)", ep).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(ep.date.astype(str))[0]})
    R["lpm_ended5"] = {k: {"b": float(m.params[k]), "se": float(m.bse[k]), "p": float(m.pvalues[k])}
                       for k in ["rich", "ext_down", "ext_up", "rich:ext_down", "rich:ext_up"]}
    R["lpm_ended5"]["n"] = int(m.nobs)
    json.dump(R, open(f"{OUT}/results.json", "w"), indent=1)
    print(json.dumps(R, indent=1))


if __name__ == "__main__":
    main()
