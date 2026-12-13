#!/usr/bin/env python3
"""
Fourth round of referee-requested analyses for paper A (output/nvda_revision4/results.json).

  matched   the 15-minute matched comparison of nvda_revision3.py, recomputed with a vectorised bootstrap
            (same seed and draws, so the baseline interval must equal round 3), plus
            - the interval dropped by the |R| < 20% cap, and the estimate with it reinstated
            - Nvidia's weight units and its contribution to the weighted contrast
            - a bootstrap in which the calm means are re-estimated in every draw (dates drawn from all dates
              with an interval), next to the same draws with the calm means held fixed
Usage: python3 -I scripts/nvda_revision4.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nvda_revision import PANEL, load_trades   # noqa: E402
from nvda_revision2 import B, SEED              # noqa: E402

OUT = "output/nvda_revision4"
STRATA = ["ticker", "session", "hour", "qbin", "act"]


def intervals():
    iv = []
    for t in PANEL:
        x = load_trades(t)
        x["bin"] = x.t.dt.floor("15min")
        s_, b_ = x[x.side == "s"], x[x.side == "b"]
        g = pd.DataFrame({"usd": x.groupby("bin").usd.sum(), "s_usd": s_.groupby("bin").usd.sum(), "b_usd": b_.groupby("bin").usd.sum(),
                          "s_rich": s_[s_.rich].groupby("bin").usd.sum(), "b_cheap": b_[b_.cheap].groupby("bin").usd.sum(),
                          "date": x.groupby("bin").date.first(), "session": x.groupby("bin").session.first()}).fillna(0)
        sh = pd.read_parquet(f"data/firstrate/panel_1min/{t}_1min_UNADJUSTED_since2025-06-01.parquet", columns=["datetime_et", "close"])
        sh["bin"] = sh.datetime_et.dt.floor("15min")
        sb = sh.groupby("bin").close.last().to_frame()
        sb["d"] = sb.index.date
        sb["R"] = 100 * np.log(sb.close / sb.groupby("d").close.shift(1))
        g = g.join(sb[["R"]], how="inner").dropna(subset=["R"])
        g["lag_usd"] = g.groupby("date").usd.shift(1).fillna(0)
        g["ticker"] = t
        iv.append(g.reset_index())
    iv = pd.concat(iv, ignore_index=True)
    iv["sr"] = np.where(iv.s_usd > 0, 100 * iv.s_rich / iv.s_usd.where(iv.s_usd > 0), np.nan)
    iv["bc"] = np.where(iv.b_usd > 0, 100 * iv.b_cheap / iv.b_usd.where(iv.b_usd > 0), np.nan)
    return iv


def design(iv, cap=True):
    """Eligible large moves with cells and outcomes, and the calm intervals, as in nvda_revision3.py."""
    iv = iv[iv.R.abs() < 20].copy() if cap else iv.copy()
    iv["absR"] = iv.R.abs()
    iv["hour"] = iv["bin"].dt.hour
    iv["q"] = iv.groupby("ticker").absR.rank(pct=True)
    iv["act"] = iv.groupby("ticker").lag_usd.transform(lambda v: pd.qcut(v.rank(method="first"), 3, labels=False))
    large = iv[iv.q >= 0.98].copy()
    large["dir"] = np.where(large.R < 0, "down", "up")
    large["qbin"] = np.where(large.q >= 0.995, 2, 1)
    large["raw"] = np.where(large.dir == "down", large.sr, large.bc)
    large = large.dropna(subset=["raw"]).reset_index(drop=True)
    calm = iv[iv.q <= 0.5].reset_index(drop=True)
    return large, calm


def calm_means(calm, mult=None, dates=None):
    """Mean seller-rich and buyer-cheap shares of calm intervals by token and session (weighted by date multiplicity)."""
    w = np.ones(len(calm)) if mult is None else mult[dates.get_indexer(calm.date)]
    out = {}
    for col in ("sr", "bc"):
        ok = calm[col].notna().values & (w > 0)
        z = pd.DataFrame({"ticker": calm.ticker.values[ok], "session": calm.session.values[ok], "w": w[ok], "wy": w[ok] * calm[col].values[ok]})
        a = z.groupby(["ticker", "session"])[["w", "wy"]].sum()
        out[col] = (a.wy / a.w)
    return out


def outcomes(large, cm):
    key = pd.MultiIndex.from_arrays([large.ticker, large.session])
    base = np.where(large.dir == "down", cm["sr"].reindex(key).values, cm["bc"].reindex(key).values)
    return large.raw.values - base


def effect(cell, dn, y, w):
    """Weighted cell contrast with multiplicities w: sum min(n_dn, n_up) (mean_dn - mean_up) / sum min."""
    ok = np.isfinite(y) & (w > 0)
    k = cell.max() + 1
    nd = np.bincount(cell[ok & dn], weights=w[ok & dn], minlength=k)
    nu = np.bincount(cell[ok & ~dn], weights=w[ok & ~dn], minlength=k)
    sd = np.bincount(cell[ok & dn], weights=(w * y)[ok & dn], minlength=k)
    su = np.bincount(cell[ok & ~dn], weights=(w * y)[ok & ~dn], minlength=k)
    both = (nd > 0) & (nu > 0)
    if not both.any():
        return np.nan, None
    wt = np.minimum(nd, nu)[both]
    return float(np.sum(wt * (sd[both] / nd[both] - su[both] / nu[both])) / wt.sum()), (both, wt, sd, su, nd, nu)


def summary(draws, point):
    d = draws[np.isfinite(draws)]
    return {"effect": point, "ci": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))],
            "p": float(2 * min((d <= 0).mean(), (d >= 0).mean())), "draws": int(len(d))}


def main():
    os.makedirs(OUT, exist_ok=True)
    R = {}
    iv = intervals()
    out = iv[iv.R.abs() >= 20]
    R["dropped"] = [{"ticker": r.ticker, "bin": str(r.bin), "R": float(r.R), "session": r.session, "usd": float(r.usd),
                     "s_usd": float(r.s_usd), "b_usd": float(r.b_usd), "sr": None if np.isnan(r.sr) else float(r.sr),
                     "bc": None if np.isnan(r.bc) else float(r.bc)} for r in out.itertuples()]

    for lab, cap in (("baseline", True), ("outlier_reinstated", False)):
        large, calm = design(iv, cap)
        cm = calm_means(calm)
        y = outcomes(large, cm)
        cell = pd.MultiIndex.from_frame(large[STRATA]).factorize()[0]
        dn = (large.dir == "down").values
        eff, parts = effect(cell, dn, y, np.ones(len(large)))
        both, wt, sd, su, nd, nu = parts
        res = {"n_down": int(dn.sum()), "n_up": int((~dn).sum()), "cells": int(both.sum()), "weight_base": float(wt.sum())}
        # Nvidia: weight units and contribution to the weighted contrast
        cell_tok = pd.Series(large.ticker.values).groupby(cell).first().reindex(range(cell.max() + 1)).values[both]
        contrib = wt * (sd[both] / nd[both] - su[both] / nu[both])
        res["nvda_weight_units"] = float(wt[cell_tok == "NVDA"].sum())
        res["nvda_contribution_share"] = float(contrib[cell_tok == "NVDA"].sum() / contrib.sum())
        # bootstrap 1: dates with an eligible large move, calm means fixed (round-3 procedure)
        dts = pd.Index(sorted(large.date.unique()))
        di = dts.get_indexer(large.date)
        rr = np.random.default_rng(SEED)
        draws = []
        for _ in range(B):
            pick = rr.choice(np.arange(len(dts)), len(dts))
            m = np.bincount(pick, minlength=len(dts)).astype(float)
            draws.append(effect(cell, dn, y, m[di])[0])
        res["fixed_calm_eligible_dates"] = summary(np.array(draws), eff)
        res["fixed_calm_eligible_dates"]["dates"] = int(len(dts))
        if lab == "baseline":
            # bootstrap 2: all dates with an interval; calm means fixed or re-estimated in each draw (same draws)
            alld = pd.Index(sorted(set(large.date) | set(calm.date)))
            di2 = alld.get_indexer(large.date)
            rr = np.random.default_rng(SEED)
            d_fix, d_re = [], []
            for _ in range(B):
                pick = rr.choice(np.arange(len(alld)), len(alld))
                m = np.bincount(pick, minlength=len(alld)).astype(float)
                d_fix.append(effect(cell, dn, y, m[di2])[0])
                d_re.append(effect(cell, dn, outcomes(large, calm_means(calm, m, alld)), m[di2])[0])
            res["fixed_calm_all_dates"] = summary(np.array(d_fix), eff)
            res["recomputed_calm_all_dates"] = summary(np.array(d_re), eff)
            res["all_dates"] = int(len(alld))
        R[lab] = res
        print(lab, json.dumps(res)[:400])
    json.dump(R, open(f"{OUT}/results.json", "w"), indent=1)
    print("done")


if __name__ == "__main__":
    main()
