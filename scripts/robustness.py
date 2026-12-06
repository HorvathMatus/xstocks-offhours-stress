#!/usr/bin/env python3
"""
Robustness checks on output/panel (run after panel_analysis.py; baseline = issuer multipliers, ex-date timing):
  * multiplier variants for the dividend payers: constructed from dividends with 0/15/30% withholding,
    and the issuer's multipliers at their on-chain activation times
  * weekend activity thresholds (>= 10, >= 20 pure-weekend token trades)
  * extreme days excluding Nvidia; close-to-close definition (|r| >= 5%)
Writes output/panel/robustness.json and paper/numbers_rob.tex
"""
import json
import subprocess
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm

P = "output/panel"
info = pd.read_csv(f"{P}/stock_info.csv")
payers = list(info[info.n_exdiv > 0].ticker)
out = {}


def payer_stats(d):
    b = pd.read_csv(f"{d}/basis_by_stock_session.csv")
    r = b[(b.session == "regular") & b.ticker.isin(payers)]
    i = pd.read_csv(f"{d}/stock_info.csv")
    i = i[i.ticker.isin(payers)]
    return {"payers_med_adj_regular": float(np.average(r.med_b, weights=r.n_trades)),
            "late_minus_mult": {t.ticker: float(t.late_med_b_raw - t.multiplier_end_bp) for t in i.itertuples()},
            "mult_end_bp": {t.ticker: float(t.multiplier_end_bp) for t in i.itertuples()}}


variants = {"w0": ["--multiplier", "constructed", "--withholding", "0"],
            "w15": ["--multiplier", "constructed", "--withholding", "0.15"],
            "w30": ["--multiplier", "constructed", "--withholding", "0.30"],
            "issuer_activation": ["--multiplier", "issuer", "--timing", "activation"]}
for name, args in variants.items():
    d = f"output/panel_{name}"
    subprocess.run([sys.executable, "-I", "scripts/panel_analysis.py", "--tickers", ",".join(payers), "--out", d] + args,
                   check=True, capture_output=True)
    out[name] = payer_stats(d)
out["issuer"] = payer_stats(P)


def ols(y, X, g):
    res = sm.OLS(np.asarray(y), sm.add_constant(np.column_stack(X))).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(g)[0]})
    return {"b": [float(v) for v in res.params[1:]], "se": [float(v) for v in res.bse[1:]], "r2": float(res.rsquared),
            "n": int(res.nobs)}


# --- weekend thresholds
cp = pd.read_csv(f"{P}/closed_periods.csv")
for c in ["gap", "r_tok", "r_w", "r_s", "r_s_indep"]:
    cp[c] = 100 * cp[c]
wk = cp[(cp.kind == "weekend")].dropna(subset=["r_w"])
wk = wk[(wk.gap.abs() < 50) & (wk.r_tok.abs() < 50)]
for th in (10, 20):
    x = wk[wk.n_w >= th]
    xi = x.dropna(subset=["r_s_indep"])
    out[f"weekend_min{th}"] = {"split": ols(x.gap, [x.r_w, x.r_s], x["to"]), "total": ols(x.gap, [x.r_tok], x["to"]),
                               "wpc_pure": float(np.sum(np.sign(x.gap) * x.r_w) / np.sum(np.abs(x.gap))),
                               "reversal_indep": ols(xi.r_s_indep, [xi.r_w], xi["to"])}

# --- extreme days without Nvidia, and close-to-close definition
d = pd.read_csv(f"{P}/daily.csv")
d = d[d.usd > 0]
for name, sub, col in [("ex_nvda", d[d.ticker != "NVDA"], "extreme"), ("close_to_close", d, "extreme_cc")]:
    e, n = sub[sub[col]], sub[~sub[col]]
    out[f"extreme_{name}"] = {"ord100_extreme": float(e.usd_ord100.sum() / e.usd.sum()),
                              "ord100_normal": float(n.usd_ord100.sum() / n.usd.sum()),
                              "absb_extreme": float(np.average(e.mean_abs_b, weights=e.n)),
                              "absb_normal": float(np.average(n.mean_abs_b, weights=n.n))}
json.dump(out, open(f"{P}/robustness.json", "w"), indent=1)
print(json.dumps(out, indent=1))

def f(v, k=1):
    r = round(v, k) + 0.0          # + 0.0 turns -0.0 into 0.0
    return f"$-${abs(r):.{k}f}" if r < 0 else f"{r:.{k}f}"
gap_ = lambda key: float(np.mean(list(out[key]["late_minus_mult"].values())))
m = {"RobMedAdjIssuer": f(out["issuer"]["payers_med_adj_regular"]),
     "RobMedAdjActivation": f(out["issuer_activation"]["payers_med_adj_regular"]),
     "RobMedAdjWzero": f(out["w0"]["payers_med_adj_regular"]), "RobMedAdjWfifteen": f(out["w15"]["payers_med_adj_regular"]),
     "RobMedAdjWthirty": f(out["w30"]["payers_med_adj_regular"]),
     "RobLateGapIssuer": f(gap_("issuer")), "RobLateGapWzero": f(gap_("w0")), "RobLateGapWfifteen": f(gap_("w15")),
     "RobLateGapWthirty": f(gap_("w30")),
     "RobWPCten": f(100 * out["weekend_min10"]["wpc_pure"], 0), "RobWPCtwenty": f(100 * out["weekend_min20"]["wpc_pure"], 0),
     "RobRevIndepTen": f(out["weekend_min10"]["reversal_indep"]["b"][0], 2),
     "RobRevIndepTenSE": f(out["weekend_min10"]["reversal_indep"]["se"][0], 2),
     "RobRevIndepTwenty": f(out["weekend_min20"]["reversal_indep"]["b"][0], 2),
     "RobRevIndepTwentySE": f(out["weekend_min20"]["reversal_indep"]["se"][0], 2),
     "RobOrdExNvdaE": f(100 * out["extreme_ex_nvda"]["ord100_extreme"]), "RobOrdExNvdaN": f(100 * out["extreme_ex_nvda"]["ord100_normal"]),
     "RobOrdCCE": f(100 * out["extreme_close_to_close"]["ord100_extreme"]), "RobOrdCCN": f(100 * out["extreme_close_to_close"]["ord100_normal"])}
with open("paper/numbers_rob.tex", "w") as fh:
    fh.write("% generated by scripts/robustness.py\n")
    for k, v in m.items():
        fh.write(f"\\newcommand{{\\n{k}}}{{{v}}}\n")
