#!/usr/bin/env python3
"""
LaTeX tables (booktabs, no vertical rules) for the paper from output/panel/*.
Writes paper/tables/table{1..4}.tex and paper/numbers.tex (macros for numbers quoted in the text).

Usage: python3 -I scripts/make_tables.py
"""
import json
import os

import numpy as np
import pandas as pd

P, T = "output/panel", "paper/tables"
os.makedirs(T, exist_ok=True)
R = json.load(open(f"{P}/results.json"))
info = pd.read_csv(f"{P}/stock_info.csv")
basis = pd.read_csv(f"{P}/basis_by_stock_session.csv")
daily = pd.read_csv(f"{P}/daily.csv")
rank = pd.read_csv("data/kraken/liquidity_ranking.csv")
rank["ticker"] = rank.altname.str.replace("xUSD", "", regex=False)
order = list(info.ticker)


def f(x, d=1):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "--"
    txt = f"{abs(x):,.{d}f}"
    return ("$-$" + txt) if (x < 0 and txt.strip("0.,") != "") else txt


def star(p):
    return "^{***}" if p < 0.01 else ("^{**}" if p < 0.05 else ("^{*}" if p < 0.1 else ""))


# ------------------------------------------------------------------ Table 1: sample
t1 = info.merge(rank[["ticker", "usd_vol_90d"]], on="ticker").sort_values("usd_vol_90d", ascending=False)
rows = []
for r in t1.itertuples():
    closed = 100 * (r.share_overnight + r.share_weekend)
    wk_mark = "$^{\\dagger}$" if r.share_weekend > 0.001 else ""          # trades at weekends (24/7 on Kraken)
    rows.append(f"{r.ticker}{wk_mark} & {r.launch} & {f(r.n_trades / 1e3)} & {f(r.usd_vol / 1e6)} & {f(closed)} & "
                f"{f(r.multiplier_end_bp)} \\\\")
tot_n, tot_v = t1.n_trades.sum(), t1.usd_vol.sum()
tot_closed = 100 * np.average(t1.share_overnight + t1.share_weekend, weights=t1.usd_vol)
table1 = r"""\begin{table}[!t]
\centering
\caption{Sample of tokenized stocks.}
\label{tab:sample}
\footnotesize
\setlength{\tabcolsep}{5pt}
\begin{tabular}{lccccc}
\toprule
 & First & Trades & Volume & Exchange & Multiplier \\
Ticker & token trade & (000s) & (USD m) & closed (\% vol.) & (bp) \\
\midrule
""" + "\n".join(rows) + rf"""
\midrule
Panel & & {f(tot_n / 1e3)} & {f(tot_v / 1e6)} & {f(tot_closed)} & \\
\bottomrule
\end{{tabular}}
\begin{{minipage}}{{0.95\textwidth}}\footnotesize\smallskip
\textit{{Notes:}} Kraken xStocks against USD, all trades from the first trade to 28 November 2026, 01:00 UTC (27 November, 20:00 ET), sorted by 90-day dollar volume to 20 November 2026. \textit{{Exchange closed}} is the share of token dollar volume traded on weeknights (20:00--04:00 ET) or weekends (Friday 20:00 to Sunday 20:00 ET). \textit{{Multiplier}} is the issuer's published number of shares per token from reinvested dividends (xStocks API), minus one, at the end of the sample (in bp). SNDK's token absorbed an 8-for-1 share split on 20 November 2026 (one token = eight shares). $^{{\dagger}}$Token also trades at weekends.
\end{{minipage}}
\end{{table}}
"""
open(f"{T}/table1.tex", "w").write(table1)

# ------------------------------------------------------------------ Table 2: tracking
pooled_rows = []
for sess, lab in [("pre", "Pre-market"), ("regular", "Regular"), ("post", "Post-market")]:
    x = basis[basis.session == sess]
    w = x.n_trades
    pooled_rows.append(
        f"{lab} & {f(x.n_trades.sum() / 1e3)} & {f(np.average(x.med_b_raw, weights=w))} & {f(np.average(x.med_b, weights=w))} & "
        f"{f(np.average(x.mean_abs_b, weights=w))} & {f(np.average(x.mean_abs_r1_stock, weights=w))} & "
        f"{f(100 * x.usd_ord100.sum() / x.usd_vol.sum(), 2)} & {f(100 * x.usd_ord200.sum() / x.usd_vol.sum(), 2)} \\\\")
stock_rows = []
for t in t1.ticker:
    x = basis[basis.ticker == t]
    xr = x[x.session == "regular"]
    i = info[info.ticker == t].iloc[0]
    stock_rows.append(
        f"{t} & {f(x.n_trades.sum() / 1e3)} & {f(np.average(x.med_b_raw, weights=x.n_trades))} & {f(np.average(x.med_b, weights=x.n_trades))} & "
        f"{f(xr.mean_abs_b.iloc[0]) if len(xr) else '--'} & {f(xr.mean_abs_r1_stock.iloc[0]) if len(xr) else '--'} & "
        f"{f(100 * x.usd_ord100.sum() / x.usd_vol.sum(), 2)} & {f(i.half_life_min, 2)} \\\\")
table2 = r"""\begin{table}[!t]
\centering
\caption{Tracking quality: basis and out-of-range trades.}
\label{tab:tracking}
\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabular}{lrrrrrrr}
\toprule
\multicolumn{8}{l}{\textit{Panel A: Pooled by session}} \\
 & Trades & Median & Median & Mean & Mean & ORD & ORD \\
 & (000s) & raw & adj. & $|$adj.$|$ & $|r^{1m}|$ & $>$100 bp & $>$200 bp \\
 & & basis & basis & basis & of share & (\% vol.) & (\% vol.) \\
\midrule
""" + "\n".join(pooled_rows) + r"""
\midrule
\multicolumn{8}{l}{\textit{Panel B: By stock (all sessions; mean absolute values in regular hours)}} \\
 & Trades & Median & Median & Mean & Mean & ORD & Half- \\
 & (000s) & raw & adj. & $|$adj.$|$ & $|r^{1m}|$ & $>$100 bp & life \\
 & & basis & basis & basis & of share & (\% vol.) & (min) \\
\midrule
""" + "\n".join(stock_rows) + r"""
\bottomrule
\end{tabular}
\begin{minipage}{0.95\textwidth}\footnotesize\smallskip
\textit{Notes:} Token trades between 04:00 and 20:00 ET matched to the latest 1-minute share bar that ended at most 60 seconds earlier. Basis in basis points (bp): raw $=\ln P - \ln S$, adjusted $=\ln P - \ln(mS)$ with the issuer's multiplier $m$ (Eq.~\ref{eq:mult}). Mean $|r^{1m}|$ is the mean absolute 1-minute log return of the share in the same session, a benchmark for the timing noise in the basis. ORD is the out-of-range deviation (Eq.~\ref{eq:ord}): the distance of the adjusted token price outside the share's high--low range in the same minute. The columns report the share of token dollar volume with ORD above the threshold. Half-life from an AR(1) of the day-demeaned basis averaged over 5-minute intervals in regular hours, which limits the downward bias from noise in 1-minute prices.
\end{minipage}
\end{table}
"""
open(f"{T}/table2.tex", "w").write(table2)

# ------------------------------------------------------------------ Table 3: closed periods
cols = ["weeknight", "weeknight_active", "weekend_total_active", "weekend_split", "weekend_split_active"]
samp = ["All", "Active", "Active", "Any trade", "Active"]


def cell(reg, key):
    if key not in R[reg]:
        return "", ""
    v = R[reg][key]
    return f"${v['b']:.3f}{star(v['p'])}$", f"$({v['se']:.3f})$"


lines = []
for key, lab in [("r_tok", "\\quad Whole closure ($r$)"), ("r_w", "\\quad Pure weekend ($r^{W}$)"),
                 ("r_s", "\\quad Sunday evening ($r^{S}$)"), ("const", "Constant")]:
    c = [cell(reg, key) for reg in cols]
    if all(x == "" for x, _ in c):
        continue
    lines.append(lab + " & " + " & ".join(x for x, _ in c) + r" \\")
    lines.append(" & " + " & ".join(y for _, y in c) + r" \\")
lines.append(r"\midrule")
lines.append("$R^2$ & " + " & ".join(f"{R[reg]['r2']:.3f}" for reg in cols) + r" \\")
lines.append("Observations & " + " & ".join(f"{R[reg]['n']:,}" for reg in cols) + r" \\")
lines.append("Date clusters & " + " & ".join(f"{R[reg]['clusters']:,}" for reg in cols) + r" \\")
W, CI = R["wpc"], R["wpc_ci"]
ci = lambda k: f"[{CI[k][0]:.2f}, {CI[k][1]:.2f}]"
lines.append(r"\midrule")
lines.append(r"WPC of token return & " + " & ".join([
    f"{W['weeknight_token']:.2f}", f"{W['weeknight_token_active']:.2f}", f"{W['weekend_token_total_active']:.2f}",
    f"{W['weekend_pure']:.2f}", f"{W['weekend_pure_active']:.2f}"]) + r" \\")
lines.append(r"\quad 95\% interval & & " + ci("weeknight_token_active") + " & " + ci("weekend_token_total_active")
             + " & & " + ci("weekend_pure_active") + r" \\")
revs = [("reversal_active", "Shared Sunday 18:00 price"), ("reversal_indep_active", "Independent Sunday price"),
        ("reversal_placebo", "Placebo split, Saturday 12:00")]
rev_lines = []
for key, lab in revs:
    v = R[key]["r_w"]
    rev_lines.append(f"{lab} & ${v['b']:.3f}{star(v['p'])}$ & $({v['se']:.3f})$ & {R[key]['n']:,} & {R[key]['clusters']:,} & \\\\")
# Panel C: controls for index futures (FirstRate E-mini Nasdaq-100, 1-min, ratio-adjusted) and Bitcoin
# (scripts/offhours_controls.py; ES as robustness in the note). Without these files Panel C is left out.
OC, OCE = "output/offhours_controls/results.json", "output/offhours_controls_ES/results.json"
panel_c, note_c, OCR, OCRE = "", "", None, None
if os.path.exists(OC):
    OCR = json.load(open(OC))
    OCRE = json.load(open(OCE)) if os.path.exists(OCE) else None
    wn_, wk_, mk_ = OCR["weeknight"], OCR["weekend"], OCR["weekend_market"]["all_tokens"]

    def crow(lab, d, key, n, cl):
        b = f"${d[key]['b']:.3f}{star(d[key]['p'])}$ & $({d[key]['se']:.3f})$" if key else " & "
        return f"{lab} & {b} & {d['r2']:.3f} & {n:,} & {cl} \\\\"

    rows_c = [crow("Weeknights: futures only", wn_["futures_only"], None, wn_["n"], wn_["clusters"]),
              crow(r"\quad + token return $r$", wn_["token_and_futures"], "r_tok", wn_["n"], wn_["clusters"]),
              crow(r"\quad + token return $r$ and Bitcoin", wn_["token_futures_btc"], "r_tok", wn_["n"], wn_["clusters"]),
              crow("Weekends: futures only", wk_["futures_only"], None, wk_["n"], wk_["clusters"]),
              crow(r"\quad + pure-weekend return $r^{W}$", wk_["pure_and_futures"], "r_w", wk_["n"], wk_["clusters"]),
              crow(r"\quad + $r^{W}$ and Bitcoin", wk_["pure_futures_btc"], "r_w", wk_["n"], wk_["clusters"]),
              f"Futures' Sunday opening gap on mean $r^{{W}}$ & ${mk_['slope']['b']:.3f}{star(mk_['slope']['p'])}$ & "
              f"$({mk_['slope']['se']:.3f})$ & {mk_['r2']:.3f} & {mk_['n_weekends']} & \\\\"]
    panel_c = ("\n\\midrule\n\\multicolumn{6}{l}{\\textit{Panel C: Controls for index futures and Bitcoin "
               "(samples of columns 2 and 5)}} \\\\\n & Token & (s.e.) & $R^2$ & Obs. & Clusters \\\\\n\\midrule\n"
               + "\n".join(rows_c))
    LL = OCR["leadlag_overnight"]["1min"]
    es = (f" With E-mini S\\&P~500 futures instead, the token coefficients are "
          f"{OCRE['weeknight']['token_and_futures']['r_tok']['b']:.3f} and {OCRE['weekend']['pure_and_futures']['r_w']['b']:.3f}, "
          f"and the last slope is {OCRE['weekend_market']['all_tokens']['slope']['b']:.3f} "
          f"($R^2$ {OCRE['weekend_market']['all_tokens']['r2']:.3f}).") if OCRE else ""
    note_c = (" Panel C adds the log return of E-mini Nasdaq-100 futures over the same interval (continuous ratio-adjusted "
              "1-minute bars, at weekends from the Friday 17:00 close) and of Bitcoin (median of the last five Kraken XBT/USD "
              "trades before each cut-off), each interacted with stock dummies. \\textit{Futures only} has no token return, "
              "and weekend rows use $r^{W}$ only, because $r^{S}$ is measured after futures reopen. The last row regresses, "
              "across weekends, the futures' log return from the Friday close to the Sunday 18:00 reopening on the mean "
              "$r^{W}$ of the active tokens (heteroskedasticity-robust standard error)." + es +
              f" In the overnight session the median correlation, across the 15 stocks, of 1-minute token returns with the "
              f"previous minute's futures return is {LL['median_futures_leads']:.2f}, against "
              f"{LL['median_token_leads']:.2f} for the reverse.")
table3 = r"""\begin{table}[!tp]   % with Panel C the table is close to a full page: allow a float page
\centering
\caption{Price discovery while the exchange is closed.}
\label{tab:closed}
\footnotesize
\setlength{\tabcolsep}{3pt}
\begin{tabular}{lccccc}
\toprule
\multicolumn{6}{l}{\textit{Panel A: Share gap $g$ on token returns}} \\
 & \multicolumn{2}{c}{Weeknights} & \multicolumn{3}{c}{Weekends} \\
\cmidrule(lr){2-3}\cmidrule(lr){4-6}
 & (1) & (2) & (3) & (4) & (5) \\
Sample & """ + " & ".join(samp) + r""" \\
\midrule
\textit{Token return over:} & & & & & \\
""" + "\n".join(lines) + r"""
\midrule
\multicolumn{6}{l}{\textit{Panel B: Reversal of pure-weekend token moves (active weekends)}} \\
 & Slope & (s.e.) & Obs. & Clusters & \\
\midrule
""" + "\n".join(rev_lines) + panel_c + r"""
\bottomrule
\end{tabular}
\begin{minipage}{0.95\textwidth}\footnotesize\smallskip
\textit{Notes:} One observation per stock and closure. $g$ is the share's log return from the last bar before 20:00 ET to the first bar after 04:00 ET of the next trading day, and $r$ is the token's log return over the same interval net of any change in the multiplier. Weekend token returns are split at Sunday 18:00 ET into $r^{W}$ and $r^{S}$. Token prices are medians of the last five trades before each cut-off. All returns in percent. \textit{Active} requires at least five token trades during the closure (weeknights) or the pure weekend (weekends), and \textit{any trade} requires one. WPC is the weighted price contribution, $\sum_n \mathrm{sign}(g_n)\, x_n / \sum_n |g_n|$, of the token return $x$ in the column ($r^{W}$ in columns 4--5), with 95\% intervals from 2,000 bootstrap draws of dates. Panel B regresses $r^{S}$ on $r^{W}$. With a shared Sunday 18:00 price, noise in that price enters both returns with opposite signs. The independent version measures the Sunday price for $r^{S}$ from the first five trades after 18:00, and the placebo splits the weekend at Saturday 12:00, when no market reopens.""" + note_c + r""" Standard errors are clustered by date. $^{*}$, $^{**}$, $^{***}$ denote significance at 10\%, 5\% and 1\%.
\end{minipage}
\end{table}
"""
open(f"{T}/table3.tex", "w").write(table3)

# ------------------------------------------------------------------ Table 4: extreme days
E = R["extreme"]
n_, e_ = E["extreme_no"], E["extreme_yes"]
er, eb, rr = R["extreme_reg"], R["extreme_reg_b"], R["range_reg"]
rows4 = [
    ("Stock-days", f"{n_['stock_days']:,}", f"{e_['stock_days']:,}", ""),
    ("Mean intraday range (bp)", f(n_["mean_range_bp"], 0), f(e_["mean_range_bp"], 0), ""),
    ("Mean $|$adj.\\ basis$|$ (bp)", f(n_["mean_abs_b"]), f(e_["mean_abs_b"]),
     f"${eb['extreme']['b']:.1f}{star(eb['extreme']['p'])}$ $({eb['extreme']['se']:.1f})$"),
    ("Mean $|r^{1m}|$ of share (bp)", f(n_["mean_abs_r1_stock"]), f(e_["mean_abs_r1_stock"]), ""),
    ("Volume with ORD $>$ 100 bp (\\%)", f(100 * n_["usd_ord100_share"], 2), f(100 * e_["usd_ord100_share"], 2),
     f"${er['extreme']['b']:.2f}{star(er['extreme']['p'])}$ $({er['extreme']['se']:.2f})$"),
    ("Volume with ORD $>$ 200 bp (\\%)", f(100 * n_["usd_ord200_share"], 2), f(100 * e_["usd_ord200_share"], 2), ""),
    ("\\quad of which above share's high (\\%)$^{a}$", f(100 * n_["rich_share_of_ord100"]), f(100 * e_["rich_share_of_ord100"]), ""),
    ("\\quad of which buyer-initiated (\\%)$^{a}$", f(100 * n_["buyer_share_of_ord100"]), f(100 * e_["buyer_share_of_ord100"]), ""),
    ("\\quad of which seller-initiated above high (\\%)$^{a}$", f(100 * n_["sell_rich_share_of_ord100"]),
     f(100 * e_["sell_rich_share_of_ord100"]), ""),
    ("Token volume (USD m)", f(n_["usd_total"] / 1e6), f(e_["usd_total"] / 1e6), ""),
    ("ORD $>$ 100 bp volume (\\%) on log range", "", "",
     f"${rr['log_range']['b']:.2f}{star(rr['log_range']['p'])}$ $({rr['log_range']['se']:.2f})$"),
]
top = R["ord100_concentration"]["top10"][:5]
# Panel B: direction of ORD > 100 bp volume on extreme days split by the sign of the share's return
DP, DR, DT = R["extreme_dir"], R["extreme_dir_reg"], R["extreme_dir_test"]
D0, Dd, Du = DP["normal"], DP["ext_dn"], DP["ext_up"]
cellc = lambda r_, k_: f"${r_[k_]['b']:.2f}{star(r_[k_]['p'])}$ $({r_[k_]['se']:.2f})$"
rows4b = [
    ("Stock-days", f"{D0['stock_days']:,}", f"{Dd['stock_days']:,}", f"{Du['stock_days']:,}"),
    ("Token above the share's high (\\%)", f(D0["rich_pct"], 2), f(Dd["rich_pct"], 2), f(Du["rich_pct"], 2)),
    ("\\quad difference to normal days (s.e.)", "", cellc(DR["rich100_pct"], "ext_dn"), cellc(DR["rich100_pct"], "ext_up")),
    ("Token below the share's low (\\%)", f(D0["cheap_pct"], 2), f(Dd["cheap_pct"], 2), f(Du["cheap_pct"], 2)),
    ("\\quad difference to normal days (s.e.)", "", cellc(DR["cheap100_pct"], "ext_dn"), cellc(DR["cheap100_pct"], "ext_up")),
]
toprows = [f"{x['ticker']} & {x['date']} & {f(x['ret_bp'] / 100, 1)} & {f(x['usd'] / 1e3, 0)} \\\\" for x in top]
table4 = r"""\begin{table}[!t]
\centering
\caption{Mispricing on extreme days.}
\label{tab:extreme}
\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabular}{>{\raggedright\arraybackslash}p{7.4cm}ccc}
\toprule
\multicolumn{4}{l}{\textit{Panel A: Normal versus extreme stock-days}} \\
 & Normal & Extreme & Difference (s.e.) \\
\midrule
""" + "\n".join(" & ".join(r_) + r" \\" for r_ in rows4) + r"""
\midrule
\multicolumn{4}{l}{\textit{Panel B: Volume with ORD $>$ 100 bp by direction (\% of token volume)}} \\
 & Normal & Extreme, & Extreme, \\
 & days & share down & share up \\
\midrule
""" + "\n".join(" & ".join(r_) + r" \\" for r_ in rows4b) + r"""
\midrule
\multicolumn{4}{l}{\textit{Panel C: Stock-days with most volume at ORD $>$ 100 bp}} \\
Ticker & Date & Return & ORD $>$100 bp volume \\
 & & (\%) & (USD 000s) \\
\midrule
""" + "\n".join(toprows) + rf"""
\bottomrule
\end{{tabular}}
\begin{{minipage}}{{0.95\textwidth}}\footnotesize\smallskip
\textit{{Notes:}} Extreme stock-days are those in the top 5\% of each stock's distribution of the intraday high--low range between 04:00 and 20:00 ET over its token sample. Basis and ORD as in Table~\ref{{tab:tracking}}. $^{{a}}$Shares of the dollar volume with ORD $>$ 100 bp. The difference column reports the coefficient on an extreme-day dummy from stock-day regressions with standard errors clustered by date. The basis regression controls for the share's mean absolute 1-minute return, and the last row reports the slope on the log of the intraday range instead. Panel B splits extreme days by the sign of the share's close-to-close return and the volume with ORD $>$ 100 bp by whether the token traded above the share's same-minute high or below its low. The differences are coefficients on the two extreme-day dummies from the same stock-day regressions. The rise above the high on down days exceeds the rise below the low on up days by {f(DT['diff'], 2)} percentage points (s.e.\ {f(DT['se'], 2)}, $p={DT['p']:.2f}$, stacked regression). The top-five stock-days in Panel C account for {f(100 * sum(x['usd'] for x in top) / R['ord100_concentration']['total_usd'], 0)}\% of all panel token volume traded at ORD $>$ 100 bp.
\end{{minipage}}
\end{{table}}
"""
open(f"{T}/table4.tex", "w").write(table4)

# ------------------------------------------------------------------ numbers for the text
pool = R["pooled_by_session"]
reg = basis[basis.session == "regular"]
C, NV = R["ord100_composition"], R["nvda_nov12"]
rv = lambda k: R[k]["r_w"]
nums = {
    "NTrades": f"{int(info.n_trades.sum()):,}",
    "PanelVolume": f(info.usd_vol.sum() / 1e6, 0),
    "ClosedShare": f(tot_closed, 0),
    "MedAdjReg": f(np.average(reg.med_b, weights=reg.n_trades), 1),
    "MedRawReg": f(np.average(reg.med_b_raw, weights=reg.n_trades), 1),
    "MeanAbsReg": f(np.average(reg.mean_abs_b, weights=reg.n_trades), 0),
    "MeanAbsRone": f(np.average(reg.mean_abs_r1_stock, weights=reg.n_trades), 0),
    "OrdHundredReg": f(100 * reg.usd_ord100.sum() / reg.usd_vol.sum(), 1),
    "HalfLifeMed": f(info.half_life_min.median(), 1),
    "WeeknightSlope": f"{R['weeknight_active']['r_tok']['b']:.2f}", "WeeknightRtwo": f"{R['weeknight_active']['r2']:.2f}",
    "LeadStock": f"{info.ll_stock_leads.median():.2f}", "LeadToken": f"{info.ll_token_leads.median():.2f}",
    "CorrZero": f"{info.ll_corr0.median():.2f}",
    "WeeknightWPC": f"{R['wpc']['weeknight_token_active']:.2f}",
    "WeekendActSlope": f"{R['weekend_total_active']['r_tok']['b']:.2f}", "WeekendActRtwo": f"{R['weekend_total_active']['r2']:.2f}",
    "BetaW": f"{R['weekend_split_active']['r_w']['b']:.2f}", "BetaS": f"{R['weekend_split_active']['r_s']['b']:.2f}",
    "SplitRtwo": f"{R['weekend_split_active']['r2']:.2f}",
    "WPCPure": f"{100 * R['wpc']['weekend_pure']:.0f}", "WPCPureAct": f"{100 * R['wpc']['weekend_pure_active']:.0f}",
    "WPCPureActLo": f"{100 * R['wpc_ci']['weekend_pure_active'][0]:.0f}", "WPCPureActHi": f"{100 * R['wpc_ci']['weekend_pure_active'][1]:.0f}",
    "WPCBig": f"{100 * R['wpc']['weekend_pure_bigGap']:.0f}" if R['wpc']['weekend_pure_bigGap'] is not None else "--",
    "RevShared": f"{rv('reversal_active')['b']:.2f}", "RevSharedSE": f"{rv('reversal_active')['se']:.2f}",
    "RevIndep": f"{rv('reversal_indep_active')['b']:.2f}", "RevIndepSE": f"{rv('reversal_indep_active')['se']:.2f}",
    "RevPlacebo": f"{rv('reversal_placebo')['b']:.2f}", "RevPlaceboSE": f"{rv('reversal_placebo')['se']:.2f}",
    "NWeekend": f"{R['wpc']['n_weekend']:,}", "NWeekendAct": f"{R['wpc']['n_weekend_active']:,}",
    "OrdNormal": f(100 * n_["usd_ord100_share"], 1), "OrdExtreme": f(100 * e_["usd_ord100_share"], 1),
    "RichAll": f(100 * C["rich_share"], 0), "BuyerAll": f(100 * C["buyer_share"], 0), "SellRichAll": f(100 * C["sell_rich_share"], 0),
    "RichExt": f(100 * e_["rich_share_of_ord100"], 0), "SellRichExt": f(100 * e_["sell_rich_share_of_ord100"], 0),
    "AbsBNormal": f(n_["mean_abs_b"], 0), "AbsBExtreme": f(e_["mean_abs_b"], 0),
    "LogRangeSlope": f"{rr['log_range']['b']:.2f}",
    "TopFiveShare": f(100 * sum(x['usd'] for x in top) / R['ord100_concentration']['total_usd'], 0),
    "NovMedBuys": f(NV["med_b_buys"], 0), "NovMedSells": f(NV["med_b_sells"], 0),
    "NovSellsAbove": f(100 * NV["sells_above_high_share"], 0), "NovUSDSells": f(NV["usd_sells"] / 1e6, 1),
    "NovUSDSellsHundred": f(NV["usd_sells_b100"] / 1e6, 1),
}
payers_ = info[(info.n_exdiv > 0) & (info.multiplier_end_bp > 5)]
nums["MultMin"], nums["MultMax"] = f(payers_.multiplier_end_bp.min(), 0), f(payers_.multiplier_end_bp.max(), 0)
nums["ImpliedNet"] = f(100 * info.implied_net_ratio.dropna().mean(), 0)
# multiplier validation: unadjusted regular-hours basis after the last ex-date vs. predicted multiplier
payers = info[info.n_exdiv > 0].sort_values("multiplier_end_bp", ascending=False)
sgn = lambda v: (f"${v:.0f}$" if round(v) < 0 else f"{v:.0f}")
nums["DivPayers"] = ", ".join(f"{r.ticker} {sgn(r.late_med_b_raw)} vs.\\ {sgn(r.multiplier_end_bp)}~bp" for r in payers.itertuples())
non = info[info.n_exdiv == 0]
nums["NonPayersAbsLate"] = f(non.late_med_b_raw.abs().mean(), 1)
nums["DivPayersMaxDev"] = str(int(np.ceil((payers.late_med_b_raw - payers.multiplier_end_bp).abs().max())))   # "within X bp": largest gap raw basis vs. m-1, rounded up
nums["NPayers"] = str(len(payers))
# weekend coverage
wk_tok = info[info.share_weekend > 0.001]
nums["NWeekendTokens"] = str(len(wk_tok))
nums["WeekendTokens"] = ", ".join(wk_tok.ticker)
# univariate pure-weekend relation on active weekends (Fig. 2b)
cpw = pd.read_csv(f"{P}/closed_periods.csv")
cpw = cpw[(cpw.kind == "weekend") & (cpw.n_w >= 5)].dropna(subset=["r_w"])
cpw = cpw[(cpw.gap.abs() < 0.5) & (cpw.r_tok.abs() < 0.5)]
sl, _ = np.polyfit(cpw.r_w, cpw.gap, 1)
nums["PureSlope"] = f"{sl:.2f}"
nums["PureRtwo"] = f"{np.corrcoef(cpw.r_w, cpw.gap)[0, 1] ** 2:.2f}"
# Nvidia decline (regular close 28 Oct -> 20 Nov 2026)
st = pd.read_parquet("data/firstrate/panel_1min/NVDA_1min_UNADJUSTED_since2025-06-01.parquet")
reg_ = st[(st.datetime_et.dt.hour * 60 + st.datetime_et.dt.minute >= 570) & (st.datetime_et.dt.hour < 16)]
c = reg_.groupby(reg_.datetime_et.dt.date).close.last()
c0, c1 = c.loc[pd.Timestamp("2026-10-28").date()], c.loc[pd.Timestamp("2026-11-20").date()]
nums.update({"NvdaCloseA": f(c0, 2), "NvdaCloseB": f(c1, 2), "NvdaDrop": f(100 * (1 - c1 / c0), 0)})
if "nvda_nov12" in R:
    nv = R["nvda_nov12"]
    nums.update({"NovMedB": f(nv["med_b"], 0), "NovVWB": f(nv["vw_b"], 0), "NovUSD": f(nv["usd"] / 1e6, 1),
                 "NovOrdUSD": f(nv["usd_ord100"] / 1e3, 0), "NovShare": f(100 * nv["share_of_nvda_ord100_all"], 0),
                 "NovBuy": f(100 * nv["buyer_share"], 0)})
    if "window" in nv:
        nums.update({"NovOrdPct": f(100 * nv["window"]["vol_share_ord100"], 0),
                     "NovOverpay": f(nv["window"]["overpay_fair_usd"] / 1e3, 0),
                     "NovOverpayHigh": f(nv["window"]["overpay_high_usd"] / 1e3, 0),
                     "NovRegMedB": f(nv["regular"]["med_b"], 0), "NovRegOrd": f(100 * nv["regular"]["vol_share_ord100"], 0)})
# direction of out-of-range volume on extreme days (Table 4, Panel B)
nums.update({"RichDn": f(DR["rich100_pct"]["ext_dn"]["b"], 1), "RichDnSE": f(DR["rich100_pct"]["ext_dn"]["se"], 1),
             "CheapUp": f(DR["cheap100_pct"]["ext_up"]["b"], 1), "CheapUpSE": f(DR["cheap100_pct"]["ext_up"]["se"], 1),
             "DirDiffP": f"{DT['p']:.2f}", "RichDnPool": f(Dd["rich_pct"], 1), "CheapUpPool": f(Du["cheap_pct"], 1)})
# second venue for the panel: tokens listed on both Kraken and Bybit, 1-minute prices (scripts/venue_panel.py)
if os.path.exists("output/venues/panel_bybit.json"):
    VP = json.load(open("output/venues/panel_bybit.json"))
    for tag, v in (("K", VP["kraken"]), ("Y", VP["bybit"])):
        nums.update({f"V{tag}usd": f(v["usd_m"], 0), f"V{tag}med": f(v["med_basis_regular"], 1),
                     f"V{tag}ordN": f(v["normal"]["ord100_pct"], 2), f"V{tag}ordE": f(v["extreme"]["ord100_pct"], 2),
                     f"V{tag}richDn": f(v["reg_rich"]["ext_dn"]["b"], 2), f"V{tag}richDnSE": f(v["reg_rich"]["ext_dn"]["se"], 2),
                     f"V{tag}cheapUp": f(v["reg_cheap"]["ext_up"]["b"], 2), f"V{tag}cheapUpSE": f(v["reg_cheap"]["ext_up"]["se"], 2),
                     f"V{tag}richDnStar": star(v["reg_rich"]["ext_dn"]["p"]).replace("^", "").replace("{", "").replace("}", ""),
                     f"V{tag}cheapUpStar": star(v["reg_cheap"]["ext_up"]["p"]).replace("^", "").replace("{", "").replace("}", ""),
                     f"V{tag}days": f"{v['stock_days']:,}", f"V{tag}richShare": f(v["all"]["rich_share_of_ord100"], 0)})
    nums.update({"VNtok": str(len(VP["tickers"])), "VGapMed": f(VP["gap"]["med_abs_regular"], 0),
                 "VVolRatio": f(VP["bybit"]["usd_m"] / VP["kraken"]["usd_m"], 0)})
# second venue: NVDAx on Bybit (scripts/venue_check.py)
if os.path.exists("output/venues/nvda_bybit.json"):
    V = json.load(open("output/venues/nvda_bybit.json"))
    v12, v23 = V["2026-11-12 08:30-11:00"], V["2026-11-23 08:30-11:00"]
    nums.update({"BybitNovMed": f(v12["bybit"]["med_basis"], 0), "KrakenNovMedMin": f(v12["kraken"]["med_basis"], 0),
                 "KrakenBybitNov": f(v12["kraken_minus_bybit_med_bp"], 0), "BybitNovUSD": f(v12["bybit"]["usd"] / 1e6, 1),
                 "BybitNovOrd": f(v12["bybit"]["ord100_vol_pct"], 0), "BybitReinMed": f(v23["bybit"]["med_basis"], 0),
                 "KrakenReinMedMin": f(v23["kraken"]["med_basis"], 0)})
# Nvidia reinstatement (announced Mon 23 Nov 2026 before the open): regular closes and token tracking
if "nvda_nov23" in R:
    r3 = R["nvda_nov23"]
    d_ = lambda x: pd.Timestamp(x).date()
    c20, c23, c24 = c.loc[d_("2026-11-20")], c.loc[d_("2026-11-23")], c.loc[d_("2026-11-24")]
    nums.update({"ReinCloseC": f(c23, 2), "ReinRise": f(100 * (c23 / c20 - 1), 0), "ReinFall": f(100 * (1 - c24 / c23), 1),
                 "ReinMedB": f(r3["regular"]["med_b"], 0), "ReinMedBSells": f(r3["regular"]["med_b_sells"], 0),
                 "ReinBelowLow": f(100 * r3["regular"]["share_below_low"], 0),
                 "ReinOrd": f(100 * r3["regular"]["vol_share_ord100"], 1),
                 "ReinTueMedB": f(r3["nov24_regular"]["med_b"], 0),
                 "ReinTueOrd": f(100 * r3["nov24_regular"]["vol_share_ord100"], 1)})
    if "jump" in r3:
        nums.update({"ReinJumpShare": f(100 * r3["jump"]["share_ret"], 1), "ReinJumpToken": f(100 * r3["jump"]["token_ret"], 1),
                     "ReinJumpTrades": str(r3["jump"]["token_trades_in_minute"])})
    if "morning" in r3:                                   # same 08:30-11:00 window as 12 Nov
        nums.update({"ReinMornMedB": f(r3["morning"]["med_b"], 0), "ReinMornOrd": f(100 * r3["morning"]["vol_share_ord100"], 0)})
    if "weekend" in r3:
        nums.update({"ReinWkPure": f(100 * r3["weekend"]["r_w"], 1), "ReinWkGap": f(100 * r3["weekend"]["gap"], 1),
                     "ReinWkShare": f(100 * r3["weekend"]["share_pure"], 0)})
# controls for index futures and Bitcoin (Table 3, Panel C; scripts/offhours_controls.py)
if OCR is not None:
    LL = OCR["leadlag_overnight"]["1min"]
    nums.update({"FutOnlyRtwo": f"{OCR['weeknight']['futures_only']['r2']:.2f}",
                 "FutBothRtwo": f"{OCR['weeknight']['token_and_futures']['r2']:.2f}",
                 "FutTokB": f"{OCR['weeknight']['token_and_futures']['r_tok']['b']:.2f}",
                 "FutTokSE": f"{OCR['weeknight']['token_and_futures']['r_tok']['se']:.2f}",
                 "FutBtcTokB": f"{OCR['weeknight']['token_futures_btc']['r_tok']['b']:.2f}",
                 "WkFutB": f"{OCR['weekend']['pure_and_futures']['r_w']['b']:.2f}",
                 "WkFutBtcB": f"{OCR['weekend']['pure_futures_btc']['r_w']['b']:.2f}",
                 "WkFutBtcSE": f"{OCR['weekend']['pure_futures_btc']['r_w']['se']:.2f}",
                 "MktSlope": f"{OCR['weekend_market']['all_tokens']['slope']['b']:.2f}",
                 "MktRtwo": f"{OCR['weekend_market']['all_tokens']['r2']:.2f}",
                 "MktN": str(OCR["weekend_market"]["all_tokens"]["n_weekends"]),
                 "MktSameSign": f(100 * OCR["weekend_market"]["all_tokens"]["same_sign_share"], 0),
                 "LeadFut": f"{LL['median_futures_leads']:.2f}", "LeadTokFut": f"{LL['median_token_leads']:.2f}",
                 "WPCExCrypto": f(100 * OCR["wpc_pure_weekend"]["ex_crypto"], 0),
                 "WPCExCryptoLo": f(100 * OCR["wpc_pure_weekend"]["ex_crypto_ci"][0], 0),
                 "WPCExCryptoHi": f(100 * OCR["wpc_pure_weekend"]["ex_crypto_ci"][1], 0)})
# persistence of the basis: median AR(1) coefficient on 5-minute averages (the half-life in Table 2 is derived from it)
nums["PhiMed"] = f"{info.phi.median():.2f}"
# composition of out-of-range volume on normal stock-days (Table 4, Panel A)
nums.update({"RichNormal": f(100 * n_["rich_share_of_ord100"], 0), "SellRichNormal": f(100 * n_["sell_rich_share_of_ord100"], 0)})
# gap measured to the 09:30 open instead of the first bar after 04:00 (scripts/robust_open.py)
RO_ = f"{P}/robust_open.json"
if os.path.exists(RO_):
    RO = json.load(open(RO_))
    wno, wko = RO["weeknight_active"]["gap0930"], RO["weekend_active"]["gap0930_total"]
    nums.update({"OpenWnSlope": f"{wno['b'][0]:.2f}", "OpenWnSE": f"{wno['se'][0]:.2f}", "OpenWnRtwo": f"{wno['r2']:.2f}",
                 "OpenWkSlope": f"{wko['b'][0]:.2f}", "OpenWkSE": f"{wko['se'][0]:.2f}", "OpenWkRtwo": f"{wko['r2']:.2f}",
                 "OpenWkPureSlope": f"{RO['weekend_active']['gap0930_split']['b'][0]:.2f}"})
with open("paper/numbers.tex", "w") as fh:
    fh.write("% generated by scripts/make_tables.py - numbers quoted in the text\n")
    for k, v in nums.items():
        v = ("$-$" + v[1:]) if isinstance(v, str) and len(v) > 1 and v[0] == "-" and v[1].isdigit() else v
        fh.write(f"\\newcommand{{\\n{k}}}{{{v}}}\n")
print(json.dumps(nums, indent=1))
