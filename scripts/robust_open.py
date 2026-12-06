#!/usr/bin/env python3
"""
Robustness of the closed-period results to the end point of the share gap.

The baseline gap g (panel_analysis.py) runs from the last share bar before 20:00 ET to the first bar after
04:00 ET, where pre-market trading is thin. Here the gap is extended to the opening price of the first
regular-session bar (09:30 ET) of the same day, while the token return still ends at the 04:00 cut-off:
    g_open = g + ln(O_0930 / O_first)
so the regressions ask how much of the move to the regular open the token had priced before pre-market trading.
Same samples as Table 3 (active weeknights: >= 5 token trades, active weekends: >= 5 pure-weekend trades).

Input:  output/panel/closed_periods.csv, data/firstrate/panel_1min (via panel_analysis.load_stock)
Output: output/panel/robust_open.json
Usage:  python3 -I scripts/robust_open.py   (after panel_analysis.py)
"""
import json
import os
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from panel_analysis import load_stock  # noqa: E402

P = "output/panel"
cp = pd.read_csv(f"{P}/closed_periods.csv", parse_dates=["from", "to"])
rows = []
for t, g in cp.groupby("ticker"):
    s = load_stock(t)
    ext = s[(s.mins >= 240) & (s.mins < 1200)]
    first_open = ext.groupby("date").open.first()
    reg = s[s.session == "regular"]
    reg_open = reg.groupby("date").open.first()
    first_reg_start = reg.groupby("date").mins.first()
    for r in g.itertuples():
        d2 = r.to.date()
        if d2 not in reg_open.index or d2 not in first_open.index or first_reg_start[d2] != 570:
            continue                                # no 09:30 bar (e.g. no regular session that day)
        rows.append({"ticker": t, "to": str(d2), "extra": float(np.log(reg_open[d2] / first_open[d2]))})
ex = pd.DataFrame(rows)
cp["to_s"] = cp["to"].dt.date.astype(str)
cp = cp.merge(ex, left_on=["ticker", "to_s"], right_on=["ticker", "to"], how="inner", suffixes=("", "_x"))
cp["gap_open"] = cp.gap + cp.extra
for c in ["gap", "gap_open", "r_tok", "r_w", "r_s"]:
    cp[c] = 100 * cp[c]
cp = cp[(cp.gap.abs() < 50) & (cp.r_tok.abs() < 50) & (cp.gap_open.abs() < 50)]


def ols(y, X, g):
    res = sm.OLS(np.asarray(y), sm.add_constant(np.column_stack(X))).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(g)[0]})
    return {"b": [float(v) for v in res.params[1:]], "se": [float(v) for v in res.bse[1:]],
            "r2": float(res.rsquared), "n": int(res.nobs), "clusters": int(pd.Series(g).nunique())}


def wpc(x, gap):
    return float(np.sum(np.sign(gap) * x) / np.sum(np.abs(gap)))


wna = cp[(cp.kind == "weeknight") & (cp.n_tok >= 5)]
wk = cp[(cp.kind == "weekend") & (cp.n_w >= 1)].dropna(subset=["r_w", "r_s"])
act = wk[wk.n_w >= 5]
out = {"weeknight_active": {"gap04": ols(wna.gap, [wna.r_tok], wna.to_s), "gap0930": ols(wna.gap_open, [wna.r_tok], wna.to_s),
                            "wpc04": wpc(wna.r_tok, wna.gap), "wpc0930": wpc(wna.r_tok, wna.gap_open)},
       "weekend_active": {"gap04_total": ols(act.gap, [act.r_tok], act.to_s),
                          "gap0930_total": ols(act.gap_open, [act.r_tok], act.to_s),
                          "gap0930_split": ols(act.gap_open, [act.r_w, act.r_s], act.to_s),
                          "wpc_pure04": wpc(act.r_w, act.gap), "wpc_pure0930": wpc(act.r_w, act.gap_open),
                          "wpc_total0930": wpc(act.r_tok, act.gap_open)},
       "note": "token returns end at the first share bar after 04:00 ET in both columns; gap0930 ends at the 09:30 open"}
json.dump(out, open(f"{P}/robust_open.json", "w"), indent=1)
print(json.dumps(out, indent=1))
