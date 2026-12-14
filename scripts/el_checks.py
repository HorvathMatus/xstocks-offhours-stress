#!/usr/bin/env python3
"""
Checks for the Economics Letters version of paper A, specified in paper_el/checks_plan.md before estimation.

  check 1   12 November: seller and buyer premium shares of NVDAx on Kraken in 08:48-09:30 and 09:30-11:00 ET
            (a) as published, (b) in minutes with both sides, (c) with common minute weights min(seller $, buyer $),
            (d) against the highest share price in minutes t-1, t, t+1 on identical coverage
  check 2   matched 15-minute design on large moves with volume on both sides: seller rich on down moves minus
            buyer cheap on up moves (A), the reverse sides (B), and A - B with the same cells, weights and date draws
  R1        checks added after the first simulated EL report (addendum in paper_el/checks_plan.md):
            all-dollar shares and exact zeros (R1.1, R1.2), the within-direction gaps d and u on the matched sample
            (R1.3), the buyer-minus-seller transaction-price gap on 12 November against normal days (R1.4), and an
            internal consistency check of Kraken's side flag on trades that share a timestamp (R1.5)
  R2        checks added after the second simulated EL report: the sequence of the trades at the modal seller price
            (R2.1), pre-open estimates without them (R2.2), sample counts (R2.3), the SNDK split (R2.4)

Inputs: output/wide/trades/*.parquet, data/firstrate/panel_1min/*_UNADJUSTED_since2025-06-01.parquet
Output: output/el_checks/results.json
Usage:  python3 -I scripts/el_checks.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nvda_revision import PANEL, ET, load_trades   # noqa: E402
from nvda_revision2 import B, SEED                  # noqa: E402
from nvda_revision4 import STRATA, effect           # noqa: E402

OUT = "output/el_checks"
BARS = "data/firstrate/panel_1min/{}_1min_UNADJUSTED_since2025-06-01.parquet"


def ts(d, hm):
    return pd.Timestamp(f"{d} {hm}", tz=ET)


def side_shares(x, flag="rich"):
    out = {"all": float(100 * x.usd[x[flag]].sum() / x.usd.sum()) if x.usd.sum() > 0 else None}
    for sd in ("s", "b"):
        z = x[x.side == sd]
        out[sd] = float(100 * z.usd[z[flag]].sum() / z.usd.sum()) if z.usd.sum() > 0 else None
        out[sd + "_usd_k"] = float(z.usd.sum() / 1e3)
        out[sd + "_trades"] = int(len(z))
        out[sd + "_fills"] = float(100 * z[flag].mean()) if len(z) else None
    return out


def check1():
    tr = load_trades("NVDA")
    tr["minute"] = tr.t.dt.floor("1min")
    bars = pd.read_parquet(BARS.format("NVDA"), columns=["datetime_et", "high"]).set_index("datetime_et").high
    tr["H0"] = bars.reindex(tr.minute).values
    tr["Hm"] = bars.reindex(tr.minute - pd.Timedelta("1min")).values
    tr["Hp"] = bars.reindex(tr.minute + pd.Timedelta("1min")).values
    adj = tr.price / tr.m
    tr["rich3"] = 1e4 * np.log(adj / tr[["Hm", "H0", "Hp"]].max(axis=1)) > 100
    R = {"same_minute_high_matches_bar": float(np.nanmax(np.abs(tr.H0 - tr.high)))}
    W = {"nov12_0848_0930": ("2026-11-12", "08:48", "09:30"), "nov12_0930_1100": ("2026-11-12", "09:30", "11:00"),
         "nov23_0855_0930": ("2026-11-23", "08:55", "09:30"), "nov23_0930_1100": ("2026-11-23", "09:30", "11:00")}
    for k, (d, a, z) in W.items():
        x = tr[(tr.t >= ts(d, a)) & (tr.t < ts(d, z))].copy()
        r = {"a_published": side_shares(x)}
        # (b) minutes with both sides
        g = x.groupby(["minute", "side"]).usd.sum().unstack(fill_value=0.0)
        both = g.index[(g.get("s", 0) > 0) & (g.get("b", 0) > 0)]
        xb = x[x.minute.isin(both)]
        r["b_both_sides"] = side_shares(xb)
        r["b_both_sides"].update({"minutes": int(len(both)), "minutes_all": int(x.minute.nunique()),
                                  "s_cov_pct": float(100 * xb.usd[xb.side == "s"].sum() / x.usd[x.side == "s"].sum()),
                                  "b_cov_pct": float(100 * xb.usd[xb.side == "b"].sum() / x.usd[x.side == "b"].sum())})
        # (c) common weights
        if len(both):
            pm = xb.assign(ru=xb.usd * xb.rich).groupby(["minute", "side"])[["usd", "ru"]].sum()
            sh = (100 * pm.ru / pm.usd).unstack()
            w = g.loc[both, ["s", "b"]].min(axis=1)
            w = w / w.sum()
            r["c_common_weights"] = {"s": float((w * sh.s.reindex(w.index)).sum()), "b": float((w * sh.b.reindex(w.index)).sum()),
                                     "max_minute_weight_pct": float(100 * w.max())}
        # (d) three-minute high on identical coverage
        xc = x.dropna(subset=["Hm", "H0", "Hp"])
        r["d_coverage"] = {"trades": int(len(xc)), "trades_all": int(len(x)), "usd_pct": float(100 * xc.usd.sum() / x.usd.sum())}
        r["d_same_minute"] = side_shares(xc, "rich")
        r["d_three_minute"] = side_shares(xc, "rich3")
        R[k] = r
    # difference between the two sides' declines on 12 November
    a, z = R["nov12_0848_0930"], R["nov12_0930_1100"]
    R["nov12_decline_gap"] = {}
    for v in ("a_published", "b_both_sides", "c_common_weights", "d_same_minute", "d_three_minute"):
        if v in a and v in z:
            R["nov12_decline_gap"][v] = {"s_decline": a[v]["s"] - z[v]["s"], "b_decline": a[v]["b"] - z[v]["b"],
                                         "gap": (a[v]["s"] - z[v]["s"]) - (a[v]["b"] - z[v]["b"]),
                                         "buyer_minus_seller_0930": z[v]["b"] - z[v]["s"]}
    return R


def intervals():
    iv = []
    for t in PANEL:
        x = load_trades(t)
        x["bin"] = x.t.dt.floor("15min")
        s_, b_ = x[x.side == "s"], x[x.side == "b"]
        g = pd.DataFrame({"usd": x.groupby("bin").usd.sum(), "s_usd": s_.groupby("bin").usd.sum(), "b_usd": b_.groupby("bin").usd.sum(),
                          "s_rich": s_[s_.rich].groupby("bin").usd.sum(), "b_cheap": b_[b_.cheap].groupby("bin").usd.sum(),
                          "b_rich": b_[b_.rich].groupby("bin").usd.sum(), "s_cheap": s_[s_.cheap].groupby("bin").usd.sum(),
                          "date": x.groupby("bin").date.first(), "session": x.groupby("bin").session.first()}).fillna(0)
        sh = pd.read_parquet(BARS.format(t), columns=["datetime_et", "close"])
        sh["bin"] = sh.datetime_et.dt.floor("15min")
        sb = sh.groupby("bin").close.last().to_frame()
        sb["d"] = sb.index.date
        sb["R"] = 100 * np.log(sb.close / sb.groupby("d").close.shift(1))
        g = g.join(sb[["R"]], how="inner").dropna(subset=["R"])
        g["lag_usd"] = g.groupby("date").usd.shift(1).fillna(0)
        g["ticker"] = t
        iv.append(g.reset_index())
    iv = pd.concat(iv, ignore_index=True)
    for col, num, den in (("sr", "s_rich", "s_usd"), ("bc", "b_cheap", "b_usd"), ("br", "b_rich", "b_usd"), ("sc", "s_cheap", "s_usd")):
        iv[col] = np.where(iv[den] > 0, 100 * iv[num] / iv[den].where(iv[den] > 0), np.nan)
    return iv


def design(iv):
    """Thresholds, terciles and bins exactly as in nvda_revision4.design (cap |R| < 20), then both-side volume."""
    iv = iv[iv.R.abs() < 20].copy()
    iv["absR"] = iv.R.abs()
    iv["hour"] = iv["bin"].dt.hour
    iv["q"] = iv.groupby("ticker").absR.rank(pct=True)
    iv["act"] = iv.groupby("ticker").lag_usd.transform(lambda v: pd.qcut(v.rank(method="first"), 3, labels=False))
    large = iv[iv.q >= 0.98].copy()
    large["dir"] = np.where(large.R < 0, "down", "up")
    large["qbin"] = np.where(large.q >= 0.995, 2, 1)
    calm = iv[iv.q <= 0.5]
    return large, calm


def contrast_inputs(large, calm):
    cm = {c: calm.dropna(subset=[c]).groupby(["ticker", "session"])[c].mean() for c in ("sr", "bc", "br", "sc")}
    key = pd.MultiIndex.from_arrays([large.ticker, large.session])
    dn = (large.dir == "down").values
    C = {c: large[c].values - cm[c].reindex(key).values for c in ("sr", "bc", "br", "sc")}   # each net of its calm mean
    yA = np.where(dn, C["sr"], C["bc"])
    yB = np.where(dn, C["br"], C["sc"])
    yd = C["br"] - C["sr"]          # R1.3: buyer minus seller premium, used on down moves
    yu = C["sc"] - C["bc"]          # R1.3: seller minus buyer discount, used on up moves
    return dn, yA, yB, yd, yu


def within(cell, dn, y, w, down):
    """R1.3: sum_c min(n_dn, n_up) * mean of y over the down (or up) moves in c / sum_c min(n_dn, n_up), common cells."""
    k = cell.max() + 1
    nd = np.bincount(cell[dn], weights=w[dn], minlength=k)
    nu = np.bincount(cell[~dn], weights=w[~dn], minlength=k)
    both = (nd > 0) & (nu > 0)
    wt = np.minimum(nd, nu)[both]
    sel = dn if down else ~dn
    sy = np.bincount(cell[sel], weights=(w * y)[sel], minlength=k)
    return float(np.sum(wt * sy[both] / (nd if down else nu)[both]) / wt.sum())


def run_matched(large, calm, label):
    dn, yA, yB, yd, yu = contrast_inputs(large, calm)
    ok = np.isfinite(yA) & np.isfinite(yB)
    L, dn, yA, yB, yd, yu = large[ok].reset_index(drop=True), dn[ok], yA[ok], yB[ok], yd[ok], yu[ok]
    assert np.isfinite(yd).all() and np.isfinite(yu).all()
    cell = pd.MultiIndex.from_frame(L[STRATA]).factorize()[0]
    eA, pA = effect(cell, dn, yA, np.ones(len(L)))
    eB, _ = effect(cell, dn, yB, np.ones(len(L)))
    ed = within(cell, dn, yd, np.ones(len(L)), True)
    eu = within(cell, dn, yu, np.ones(len(L)), False)
    both, wt = pA[0], pA[1]
    in_common = both[cell]
    res = {"label": label, "n_down": int(dn.sum()), "n_up": int((~dn).sum()), "cells": int(both.sum()), "weight_base": float(wt.sum()),
           "down_in_common": int((dn & in_common).sum()), "up_in_common": int((~dn & in_common).sum()),
           "dates": int(L.date.nunique()), "A": eA, "B": eB, "A_minus_B": eA - eB,
           "d": ed, "u": eu, "u_minus_d": eu - ed, "identity_gap": abs((eu - ed) - (eA - eB))}
    dts = pd.Index(sorted(L.date.unique()))
    di = dts.get_indexer(L.date)
    rr = np.random.default_rng(SEED)
    dA, dB, dd, du = np.empty(B), np.empty(B), np.empty(B), np.empty(B)
    for i in range(B):
        m = np.bincount(rr.choice(np.arange(len(dts)), len(dts)), minlength=len(dts)).astype(float)[di]
        dA[i] = effect(cell, dn, yA, m)[0]
        dB[i] = effect(cell, dn, yB, m)[0]
        dd[i] = within(cell, dn, yd, m, True)
        du[i] = within(cell, dn, yu, m, False)
    res["identity_gap_draws"] = float(np.nanmax(np.abs((du - dd) - (dA - dB))))
    for k, d in (("A", dA), ("B", dB), ("A_minus_B", dA - dB), ("d", dd), ("u", du), ("u_minus_d", du - dd)):
        d = d[np.isfinite(d)]
        res[k + "_ci"] = [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))]
        res[k + "_p"] = float(2 * min((d <= 0).mean(), (d >= 0).mean()))
    res["draws"] = int(np.isfinite(dA - dB).sum())
    return res


def check2():
    iv = intervals()
    large, calm = design(iv)
    R = {"published_sample": {"down_with_seller": int(((large.dir == "down") & (large.s_usd > 0)).sum()),
                              "up_with_buyer": int(((large.dir == "up") & (large.b_usd > 0)).sum())}}
    L2 = large[(large.s_usd > 0) & (large.b_usd > 0)]
    C2 = calm[(calm.s_usd > 0) & (calm.b_usd > 0)]
    R["both_sides"] = {"large": int(len(L2)), "calm": int(len(C2)), "calm_all": int(len(calm))}
    R["all15"] = run_matched(L2, C2, "15 tokens")
    print(json.dumps(R["all15"])[:500], flush=True)
    R["ex_nvda"] = run_matched(L2[L2.ticker != "NVDA"], C2[C2.ticker != "NVDA"], "without NVDA")
    print(json.dumps(R["ex_nvda"])[:500], flush=True)
    return R


SCANDAL = "2026-10-29"


def normal_days(tr):
    nd = pd.read_csv("output/panel/daily.csv").assign(date=lambda d: d.date.astype(str))
    nd = nd[nd.ticker == "NVDA"].set_index("date")
    return [d for d in sorted(tr.date.unique()) if d < SCANDAL and d in nd.index and not nd.extreme[d]]


def zeros():
    """R1.2: numerators in USD and trades, not rounded shares."""
    tr = load_trades("NVDA")
    nds = normal_days(tr)
    def num(x, sd, flag):
        z = x[(x.side == sd) & x[flag]]
        return {"usd": float(z.usd.sum()), "trades": int(len(z)), "side_usd": float(x.usd[x.side == sd].sum())}
    R = {"normal_days": len(nds)}
    for a, z in (("08:48", "09:30"), ("09:30", "11:00")):
        x = pd.concat([tr[(tr.t >= ts(d, a)) & (tr.t < ts(d, z))] for d in nds])
        R[f"normal {a}-{z}"] = {"seller_premium": num(x, "s", "rich"), "buyer_premium": num(x, "b", "rich")}
    for d, a, z in (("2026-11-12", "07:30", "08:48"), ("2026-11-12", "11:00", "16:00")):
        x = tr[(tr.t >= ts(d, a)) & (tr.t < ts(d, z))]
        R[f"{d} {a}-{z}"] = {"seller_premium": num(x, "s", "rich")}
    for d, a, z in (("2026-11-23", "08:55", "09:30"), ("2026-11-23", "09:30", "11:00")):
        x = tr[(tr.t >= ts(d, a)) & (tr.t < ts(d, z))]
        R[f"{d} {a}-{z}"] = {"buyer_discount": num(x, "b", "cheap"), "seller_discount": num(x, "s", "cheap"),
                             "seller_premium": num(x, "s", "rich"), "buyer_premium": num(x, "b", "rich"),
                             "all_discount_pct": float(100 * x.usd[x.cheap].sum() / x.usd.sum())}
    return R


def wmed(v, w):
    o = np.argsort(v, kind="mergesort")
    v, w = v[o], w[o]
    return float(v[np.searchsorted(np.cumsum(w), 0.5 * w.sum())])   # lower weighted median


def side_gap(x):
    """R1.4: common-weight mean over two-sided minutes of 1e4 x (weighted median ln q, buyers - sellers)."""
    if x.empty:
        return None, 0
    x = x.assign(lq=np.log(x.price / x.m))
    rows = []
    for mi, z in x.groupby("minute"):
        s_, b_ = z[z.side == "s"], z[z.side == "b"]
        if len(s_) and len(b_):
            rows.append((1e4 * (wmed(b_.lq.values, b_.usd.values) - wmed(s_.lq.values, s_.usd.values)),
                         min(s_.usd.sum(), b_.usd.sum())))
    if not rows:
        return None, 0
    g, w = np.array(rows).T
    return float(np.sum(w * g) / w.sum()), len(rows)


def spread():
    tr = load_trades("NVDA")
    tr["minute"] = tr.t.dt.floor("1min")
    nds = normal_days(tr)
    W = (("08:48", "09:30"), ("09:30", "11:00"))
    def day(d):
        out = []
        for a, z in W:
            out.extend(side_gap(tr[(tr.t >= ts(d, a)) & (tr.t < ts(d, z))]))
        return out
    g1, n1, g2, n2 = day("2026-11-12")
    ev = {"G1": g1, "G2": g2, "change": g2 - g1, "minutes1": n1, "minutes2": n2}
    rows = []
    for d in nds:
        a1, m1, a2, m2 = day(d)
        if m1 >= 1 and m2 >= 1:
            rows.append({"date": d, "G1": a1, "G2": a2, "change": a2 - a1, "m1": m1, "m2": m2})
    nd = pd.DataFrame(rows)
    R = {"nov12": ev, "normal_days_all": len(nds)}
    for lab, sub in (("min1", nd), ("min5", nd[(nd.m1 >= 5) & (nd.m2 >= 5)])):
        r = {"days": int(len(sub))}
        for k in ("G1", "G2", "change"):
            r[k] = {"median": float(sub[k].median()), "p05": float(sub[k].quantile(.05)), "p95": float(sub[k].quantile(.95)),
                    "max": float(sub[k].max()), "share_ge_nov12": float((sub[k] >= ev[k]).mean())}
        R[lab] = r
    # R1.6 (added after seeing the above): unweighted median of the minute gaps, and the modal seller price before the open
    for k, (a, z) in zip(("med_minutes1", "med_minutes2"), W):
        x = tr[(tr.t >= ts("2026-11-12", a)) & (tr.t < ts("2026-11-12", z))].assign(lq=lambda d: np.log(d.price / d.m))
        gs = [1e4 * (wmed(g[g.side == "b"].lq.values, g[g.side == "b"].usd.values) - wmed(g[g.side == "s"].lq.values, g[g.side == "s"].usd.values))
              for _, g in x.groupby("minute") if (g.side == "b").any() and (g.side == "s").any()]
        R["nov12"][k] = float(np.median(gs))
    x = tr[(tr.t >= ts("2026-11-12", "08:48")) & (tr.t < ts("2026-11-12", "09:30"))]
    s_ = x[x.side == "s"]
    p0 = s_.price.mode().iat[0]
    z = s_[s_.price == p0]
    rest = s_[s_.price != p0]
    dz = 1e4 * np.log(z.price / z.m / z.high)
    R["modal_seller_price"] = {"price": float(p0), "trades": int(len(z)), "usd_k": float(z.usd.sum() / 1e3),
                               "share_of_seller_usd": float(100 * z.usd.sum() / s_.usd.sum()),
                               "share_of_seller_premium_usd": float(100 * z.usd.sum() / s_.usd[s_.rich].sum()),
                               "first": z.t.min().strftime("%H:%M:%S"), "last": z.t.max().strftime("%H:%M:%S"),
                               "above_high_min_bp": float(dz.min()), "above_high_max_bp": float(dz.max()),
                               "seller_premium_share_without": float(100 * rest.usd[rest.rich].sum() / rest.usd.sum()),
                               "after_open_usd_k": float(tr[(tr.t >= ts("2026-11-12", "09:30")) & (tr.t < ts("2026-11-12", "11:00"))
                                                            & (tr.side == "s") & (tr.price == p0)].usd.sum() / 1e3)}
    # 23 November, for the record
    R["nov23"] = dict(zip(("G1", "minutes1", "G2", "minutes2"),
                          side_gap(tr[(tr.t >= ts("2026-11-23", "08:55")) & (tr.t < ts("2026-11-23", "09:30"))])
                          + side_gap(tr[(tr.t >= ts("2026-11-23", "09:30")) & (tr.t < ts("2026-11-23", "11:00"))])))
    return R


def side_flag():
    """R1.5: trades with one timestamp come from one taker order: one side, prices moving against the taker."""
    R = {}
    for t in PANEL:
        x = pd.read_parquet(f"data/kraken/trades/{t}xUSD.parquet", columns=["trade_id", "time", "price", "side"]).sort_values("trade_id")
        g = x.groupby("time")
        n = g.size()
        multi = n[n > 1].index
        y = x[x.time.isin(multi)]
        gs = y.groupby("time")
        uni = gs.side.nunique() == 1
        first = gs.price.first()
        last = gs.price.last()
        side = gs.side.first()
        moved = uni & (first != last)
        right = ((side == "b") & (last > first)) | ((side == "s") & (last < first))
        mono = gs.price.apply(lambda v: v.is_monotonic_increasing or v.is_monotonic_decreasing)
        R[t] = {"groups": int(len(multi)), "one_side": int(uni.sum()), "moved": int(moved.sum()),
                "moved_right_way": int((moved & right).sum()), "moved_monotone": int((moved & mono).sum())}
    tot = {k: sum(v[k] for v in R.values()) for k in ("groups", "one_side", "moved", "moved_right_way", "moved_monotone")}
    R["total"] = tot
    return R


def window_stats(x):
    """Pooled and common-weight shares and the price gap for one window's trades (R2.2)."""
    r = {"pooled": side_shares(x)}
    g = x.groupby(["minute", "side"]).usd.sum().unstack(fill_value=0.0)
    both = g.index[(g.get("s", 0) > 0) & (g.get("b", 0) > 0)]
    xb = x[x.minute.isin(both)]
    pm = xb.assign(ru=xb.usd * xb.rich).groupby(["minute", "side"])[["usd", "ru"]].sum()
    sh = (100 * pm.ru / pm.usd).unstack()
    w = g.loc[both, ["s", "b"]].min(axis=1)
    w = w / w.sum()
    r["minutes"], r["minutes_all"] = int(len(both)), int(x.minute.nunique())
    r["s_usd_k"], r["b_usd_k"] = float(x.usd[x.side == "s"].sum() / 1e3), float(x.usd[x.side == "b"].sum() / 1e3)
    r["cw"] = {"s": float((w * sh.s.reindex(w.index)).sum()), "b": float((w * sh.b.reindex(w.index)).sum())}
    r["cw"]["gap"] = r["cw"]["b"] - r["cw"]["s"]
    r["pooled_gap"] = r["pooled"]["b"] - r["pooled"]["s"]
    r["price_gap"], _ = side_gap(x)
    return r


def cw_parts(x):
    """Minute weights and per-minute side shares for the common-weight comparison."""
    g = x.groupby(["minute", "side"]).usd.sum().unstack(fill_value=0.0)
    both = g.index[(g.get("s", 0) > 0) & (g.get("b", 0) > 0)]
    xb = x[x.minute.isin(both)]
    pm = xb.assign(ru=xb.usd * xb.rich).groupby(["minute", "side"])[["usd", "ru"]].sum()
    sh = (100 * pm.ru / pm.usd).unstack()
    w = g.loc[both, ["s", "b"]].min(axis=1)
    return w / w.sum(), sh.reindex(w.index)


def r3():
    tr = load_trades("NVDA")
    tr["minute"] = tr.t.dt.floor("1min")
    w1 = tr[(tr.t >= ts("2026-11-12", "08:48")) & (tr.t < ts("2026-11-12", "09:30"))]
    w2 = tr[(tr.t >= ts("2026-11-12", "09:30")) & (tr.t < ts("2026-11-12", "11:00"))]
    p0 = w1[w1.side == "s"].price.mode().iat[0]
    fm = w1.minute[(w1.side == "s") & (w1.price == p0)].unique()
    w, sh = cw_parts(w1)
    R = {"pre_weight_share_fill_minutes_pct": float(100 * w[w.index.isin(fm)].sum()),
         "pre_fill_minutes_two_sided": int(w.index.isin(fm).sum()),
         "pre_fill_minute_weights_pct": {m.strftime("%H:%M"): float(100 * v) for m, v in w[w.index.isin(fm)].items()}}
    w, sh = cw_parts(w2)
    gap = sh.b - sh.s
    loo = [float(((w.drop(m) * gap.drop(m)).sum()) / w.drop(m).sum()) for m in w.index]
    R["post_max_weight_pct"] = float(100 * w.max())
    R["post_max_weight_minute"] = w.idxmax().strftime("%H:%M")
    R["post_gap"] = float((w * gap).sum())
    R["post_loo_min"], R["post_loo_max"] = float(min(loo)), float(max(loo))
    R["post_minutes"] = int(len(w))
    return R


def r2():
    R = {}
    # ---- R2.1 sequence
    raw = pd.read_parquet("data/kraken/trades/NVDAxUSD.parquet")
    R["raw_duplicate_ids"] = int(raw.trade_id.duplicated().sum())
    R["raw_ids_increase_with_time"] = bool((raw.sort_values("trade_id").time.diff().dropna() >= 0).all())
    raw["t"] = raw.datetime_utc.dt.tz_convert(ET)
    day = raw[(raw.t >= ts("2026-11-12", "08:48")) & (raw.t < ts("2026-11-12", "09:30"))].sort_values(["time", "trade_id"]).reset_index(drop=True)
    tr = load_trades("NVDA")
    tr["minute"] = tr.t.dt.floor("1min")
    w1 = tr[(tr.t >= ts("2026-11-12", "08:48")) & (tr.t < ts("2026-11-12", "09:30"))]
    p0 = w1[w1.side == "s"].price.mode().iat[0]
    R["m_on_day"] = sorted(set(round(v, 6) for v in tr[tr.date == "2026-11-12"].m))
    R["utc_offset_hours"] = float(w1.t.iat[0].utcoffset().total_seconds() / 3600)
    R["raw_window_trades"], R["matched_window_trades"] = int(len(day)), int(len(w1))
    F = day[(day.side == "s") & (day.price == p0)]
    R["fills"] = int(len(F))
    R["fills_distinct_timestamps"] = int(F.time.nunique())
    R["fills_sharing_timestamp_with_other_trades"] = int(F.time.isin(day[~day.index.isin(F.index)].time).sum())
    R["fill_size_usd"] = {"min": float((F.price * F.volume).min()), "median": float((F.price * F.volume).median()), "max": float((F.price * F.volume).max())}
    R["fill_ord_type"] = F.ord_type.value_counts().to_dict()
    sep_before, sep_after = [], []
    lower_b = day[(day.side == "b") & (day.price < p0)]
    for _, f in F.iterrows():
        pre = lower_b[lower_b.time <= f.time]
        post = lower_b[lower_b.time >= f.time]
        if len(pre):
            sep_before.append(f.time - pre.time.iat[-1])
        if len(post):
            sep_after.append(post.time.iat[0] - f.time)
    R["sep_to_lower_buy_before_s"] = {"median": float(np.median(sep_before)), "max": float(np.max(sep_before))}
    R["sep_to_lower_buy_after_s"] = {"median": float(np.median(sep_after)), "max": float(np.max(sep_after))}
    span = day[(day.time >= F.time.min()) & (day.time <= F.time.max())]
    R["between_first_last_fill"] = {"trades": int(len(span)), "lower_price_buys": int(((span.side == "b") & (span.price < p0)).sum()),
                                    "lower_price_sells": int(((span.side == "s") & (span.price < p0)).sum()),
                                    "seconds": float(F.time.max() - F.time.min())}
    # episodes: runs of consecutive fills not interrupted by a buy at a lower price
    runs, cur = [], [F.index[0]]
    for i in F.index[1:]:
        between = day.loc[cur[-1] + 1:i - 1]
        if ((between.side == "b") & (between.price < p0)).any():
            runs.append(cur)
            cur = [i]
        else:
            cur.append(i)
    runs.append(cur)
    ep = []
    for rn in runs:
        first = day.loc[rn[0]]
        prev = day.loc[:rn[0] - 1]
        prev_b = prev[prev.side == "b"]
        sweep = prev_b[prev_b.time == prev_b.time.iat[-1]] if len(prev_b) else prev_b
        ep.append({"fills": len(rn), "usd_k": float((day.loc[rn].price * day.loc[rn].volume).sum() / 1e3),
                   "start": pd.Timestamp(first.time, unit="s", tz="UTC").tz_convert(ET).strftime("%H:%M:%S.%f")[:12],
                   "end": pd.Timestamp(day.loc[rn[-1]].time, unit="s", tz="UTC").tz_convert(ET).strftime("%H:%M:%S.%f")[:12],
                   "prev_buy_group_trades": int(len(sweep)), "prev_buy_group_max_price": float(sweep.price.max()) if len(sweep) else None,
                   "prev_buy_group_ord_type": sweep.ord_type.value_counts().to_dict() if len(sweep) else {},
                   "seconds_after_prev_buy_group": float(first.time - sweep.time.iat[0]) if len(sweep) else None})
    R["episodes"] = ep
    # ---- R2.2 pre-open estimates without the fills
    w2 = tr[(tr.t >= ts("2026-11-12", "09:30")) & (tr.t < ts("2026-11-12", "11:00"))]
    drop = (w1.side == "s") & (w1.price == p0)
    fill_minutes = w1.minute[drop].unique()
    R["pre_full"] = window_stats(w1)
    R["pre_without_fills"] = window_stats(w1[~drop])
    R["pre_without_fill_minutes"] = window_stats(w1[~w1.minute.isin(fill_minutes)])
    R["pre_without_fill_minutes"]["minutes_removed"] = int(len(fill_minutes))
    R["pre_without_fill_minutes"]["usd_retained_pct"] = float(100 * w1.usd[~w1.minute.isin(fill_minutes)].sum() / w1.usd.sum())
    R["post"] = window_stats(w2)
    # ---- R2.3 sample counts
    R["matched_trades_15"] = int(sum(len(load_trades(t)) for t in PANEL))
    nds = normal_days(tr)
    k = 0
    for d in nds:
        x = tr[(tr.t >= ts(d, "09:30")) & (tr.t < ts(d, "11:00"))]
        g = x.groupby(["minute", "side"]).size().unstack(fill_value=0)
        k += int(((g.get("s", 0) > 0) & (g.get("b", 0) > 0)).any()) if len(g) else 0
    R["normal_days_post_two_sided"] = k
    lv = [side_gap(tr[(tr.t >= ts(d, "09:30")) & (tr.t < ts(d, "11:00"))])[0] for d in nds]
    lv = np.array([v for v in lv if v is not None])
    G2 = side_gap(tr[(tr.t >= ts("2026-11-12", "09:30")) & (tr.t < ts("2026-11-12", "11:00"))])[0]
    R["post_level_all_days"] = {"days": int(len(lv)), "median": float(np.median(lv)), "p05": float(np.percentile(lv, 5)),
                                "p95": float(np.percentile(lv, 95)),
                                "max": float(lv.max()), "share_ge_nov12": float((lv >= G2).mean())}
    # ---- R2.4 SNDK split
    sd = load_trades("SNDK")
    dd = sd.groupby("date").agg(m=("m", "median"), med_b=("b", "median"), n=("b", "size"))
    daily = pd.read_csv("output/panel/daily.csv").assign(date=lambda d: d.date.astype(str))
    dsn = daily[daily.ticker == "SNDK"].set_index("date")[["ret_bp", "range_bp", "extreme"]]
    win = [d for d in dd.index if "2026-11-16" <= d <= "2026-11-25"]
    R["sndk"] = {d: {"m": float(dd.m[d]), "med_b": float(dd.med_b[d]), "trades": int(dd.n[d]),
                     "ret_bp": float(dsn.ret_bp.get(d, np.nan)), "extreme": bool(dsn.extreme.get(d, False))} for d in win}
    R["sndk_max_abs_ret_bp"] = float(dsn.ret_bp.abs().max())
    z = sd[sd.date.isin(["2026-11-19", "2026-11-20", "2026-11-23"])]
    R["sndk_split_days_abs_b_gt500_pct"] = float(100 * (z.b.abs() > 500).mean())
    return R


def main():
    os.makedirs(OUT, exist_ok=True)
    R = {"seed": SEED, "draws": B, "check1": check1()}
    print(json.dumps(R["check1"]["nov12_decline_gap"], indent=1), flush=True)
    R["r1_zeros"] = zeros()
    print(json.dumps(R["r1_zeros"], indent=1), flush=True)
    R["r1_spread"] = spread()
    print(json.dumps(R["r1_spread"], indent=1), flush=True)
    R["r1_side_flag"] = side_flag()
    print(json.dumps(R["r1_side_flag"]["total"]), flush=True)
    R["r2"] = r2()
    R["r3"] = r3()
    print(json.dumps(R["r3"], indent=1), flush=True)
    print(json.dumps(R["r2"], indent=1, default=str), flush=True)
    R["check2"] = check2()
    json.dump(R, open(f"{OUT}/results.json", "w"), indent=1)
    print("done")


if __name__ == "__main__":
    main()
