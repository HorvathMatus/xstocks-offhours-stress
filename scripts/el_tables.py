#!/usr/bin/env python3
"""
Tables and number macros for the Economics Letters version of paper A (paper_el/).

Every number is read from saved results, never typed:
  output/nvda_revision2/results.json   23 November windows, daily side tests
  output/nvda_revision3/results.json   12 November windows, normal days, pre-release trades, decomposition, H3 minus reverse
  output/nvda_revision4/results.json   published matched estimate
  output/el_checks/results.json        same-minute and three-minute checks, matched test with both sides
Writes paper_el/numbers_el.tex, paper_el/tables/table1.tex, paper_el/tables/table2.tex.
Usage: python3 -I scripts/el_tables.py
"""
import json
import os

Q2 = json.load(open("output/nvda_revision2/results.json"))
Q3 = json.load(open("output/nvda_revision3/results.json"))
Q4 = json.load(open("output/nvda_revision4/results.json"))
E = json.load(open("output/el_checks/results.json"))
OUT = "paper_el"


def f(x, d=1):
    s = f"{x:,.{d}f}"
    if s.lstrip("-").strip("0.,") == "":      # no negative zero
        s = s.lstrip("-")
    return s.replace("-", "$-$")


def ci(c, d=2):
    return f"[{f(c[0], d)}, {f(c[1], d)}]"


M = {}
# ---------------------------------------------------------------- event
n12, n23, nd = Q3["nov12"], Q2["windows"]["2026-11-23"], Q3["normal_days"]
c1 = E["check1"]
M["NormDays"] = str(nd["days"])
M["PreFirst"] = Q3["nov12"]["pre_release"]["first_rich"]
M["PreTrades"] = str(Q3["nov12"]["pre_release"]["rich_trades"])
M["PreUsd"] = f(Q3["nov12"]["pre_release"]["rich_usd_k"], 1)
w1, w2 = n12["08:48-09:30"], n12["09:30-11:00"]
M["SelA"], M["BuyA"] = f(w1["sell_rich_usd"]), f(w1["buy_rich_usd"])
M["SelB"], M["BuyB"] = f(w2["sell_rich_usd"]), f(w2["buy_rich_usd"])
M["MedA"], M["MedB"] = f(w1["med_b"], 0), f(w2["med_b"], 0)
M["GapB"], M["PairB"] = f(w2["venue"]["med_gap"], 0), str(w2["venue"]["paired"])
M["GapA"], M["PairA"] = f(w1["venue"]["med_gap"], 0), str(w1["venue"]["paired"])
M["BybitAboveB"] = f(w2["venue"]["bybit"]["above100_pct"], 0)
M["KrakenAboveB"] = f(w2["venue"]["kraken"]["above100_pct"], 0)
g = c1["nov12_decline_gap"]
M["DeclGap"] = f(g["a_published"]["gap"])
M["DeclGapCW"] = f(g["c_common_weights"]["gap"])
M["BmsB"] = f(g["a_published"]["buyer_minus_seller_0930"])
M["BmsBCW"] = f(g["c_common_weights"]["buyer_minus_seller_0930"])
M["BmsBThree"] = f(g["d_three_minute"]["buyer_minus_seller_0930"])
cwA, cwB = c1["nov12_0848_0930"], c1["nov12_0930_1100"]
M["SelBCW"], M["BuyBCW"] = f(cwB["c_common_weights"]["s"]), f(cwB["c_common_weights"]["b"])
M["SelACW"], M["BuyACW"] = f(cwA["c_common_weights"]["s"]), f(cwA["c_common_weights"]["b"])
M["MinA"], M["MinAall"] = str(cwA["b_both_sides"]["minutes"]), str(cwA["b_both_sides"]["minutes_all"])
M["MinB"], M["MinBall"] = str(cwB["b_both_sides"]["minutes"]), str(cwB["b_both_sides"]["minutes_all"])
M["CovSB"], M["CovBB"] = f(cwB["b_both_sides"]["s_cov_pct"], 0), f(cwB["b_both_sides"]["b_cov_pct"], 0)
M["SelBThree"], M["BuyBThree"] = f(cwB["d_three_minute"]["s"]), f(cwB["d_three_minute"]["b"])
M["SelAThree"], M["BuyAThree"] = f(cwA["d_three_minute"]["s"]), f(cwA["d_three_minute"]["b"])
v23a, v23b = n23["08:55-09:30"], n23["09:30-11:00"]
M["BuyC"], M["SelC"] = f(v23a["buy_rich_usd"]), f(v23a["sell_rich_usd"])
M["MedC"], M["MedD"] = f(v23a["med_b"], 0), f(v23b["med_b"], 0)

# ---------------------------------------------------------------- panel
S = Q2["side"]
d, a, o, pt, xn = S["dollars"], S["all_trades"], S["other_sides"], S["pre_turnover_panel"], S["ex_nvda"]
hr = Q3["side"]["h3_minus_reverse_dates"]
dec = Q3["decomposition"]
M["SideEst"], M["SideCI"] = f(d["point"], 2), ci(d["ci_dates"])
M["RiseSel"], M["RiseBuy"] = f(d["rise_a_down"], 2), f(d["rise_b_up"], 2)
M["AllEst"], M["AllCI"] = f(a["point"], 2), ci(a["ci_dates"])
M["RevEst"], M["RevCI"] = f(o["point"], 2), ci(o["ci_dates"])
M["DiffEst"], M["DiffCI"] = f(hr["point"], 2), ci(hr["ci"])
M["XnEst"], M["XnCI"] = f(xn["point"], 2), ci(xn["ci_dates"])
M["TurnEst"], M["TurnCI"] = f(pt["point"], 2), ci(pt["ci_dates"])
M["StockDays"], M["Dates"] = f(d["stock_days"], 0), str(d["dates"])
M["DownDays"], M["UpDays"] = str(d["down_days"]), str(d["up_days"])
sr_dn, sr_no, bc_up, bc_no = dec["seller_rich_down"], dec["seller_rich_normal"], dec["buyer_cheap_up"], dec["buyer_cheap_normal"]
M["IncSelDn"], M["IncSelNo"] = f(sr_dn["incidence_pct"]), f(sr_no["incidence_pct"])
M["IncBuyUp"], M["IncBuyNo"] = f(bc_up["incidence_pct"]), f(bc_no["incidence_pct"])
M["TailSelDn"], M["DaysSelDn"] = str(sr_dn["positive_days"]), str(sr_dn["days"])
M["TailBuyUp"], M["DaysBuyUp"] = str(bc_up["positive_days"]), str(bc_up["days"])
M["TokSelDn"], M["TokBuyUp"] = str(len(sr_dn["tokens"])), str(len(bc_up["tokens"]))
# incidence part of the side estimate (Panel C of paper A's side table, midpoint rule)
p1, p0, m1, m0 = sr_dn["incidence_pct"], sr_no["incidence_pct"], sr_dn["mean_given_positive"], sr_no["mean_given_positive"]
q1, q0, n1, n0 = bc_up["incidence_pct"], bc_no["incidence_pct"], bc_up["mean_given_positive"], bc_no["mean_given_positive"]
inc = ((p1 - p0) * (m1 + m0) / 2 - (q1 - q0) * (n1 + n0) / 2) / 100
M["DecInc"] = f(inc, 2)
pub = Q4["baseline"]["fixed_calm_eligible_dates"]
M["MatchPub"], M["MatchPubCI"] = f(pub["effect"], 2), ci(pub["ci"])
c2, c2x = E["check2"]["all15"], E["check2"]["ex_nvda"]
for k, r in (("", c2), ("Xn", c2x)):
    M[f"Mat{k}A"], M[f"Mat{k}ACI"] = f(r["A"], 2), ci(r["A_ci"])
    M[f"Mat{k}B"], M[f"Mat{k}BCI"] = f(r["B"], 2), ci(r["B_ci"])
    M[f"Mat{k}D"], M[f"Mat{k}DCI"] = f(r["A_minus_B"], 2), ci(r["A_minus_B_ci"])
M["MatDown"], M["MatUp"], M["MatCells"] = str(c2["n_down"]), str(c2["n_up"]), str(c2["cells"])
M["MatDownC"], M["MatUpC"] = str(c2["down_in_common"]), str(c2["up_in_common"])
M["Draws"] = f(E["draws"], 0)
# sample size of the 15-token panel, from paper A's generated macros
import re
M["NTrades"] = re.search(r"\\newcommand\{\\nNTrades\}\{([^}]*)\}", open("paper_nvda/numbers.tex").read()).group(1)
v23a = Q2["windows"]["2026-11-23"]["08:55-09:30"]
M["BuyCheapC"], M["SelCheapC"] = f(v23a["buy_cheap_usd"]), f(v23a["sell_cheap_usd"])
v23b = Q2["windows"]["2026-11-23"]["09:30-11:00"]
M["BuyCheapD"], M["SelCheapD"] = f(v23b["buy_cheap_usd"]), f(v23b["sell_cheap_usd"])
# R1: pooled shares, fills, same minutes, exact zeros, price gap, modal seller price, side flag, d and u
M["AllA"], M["AllB"] = f(cwA["a_published"]["all"]), f(cwB["a_published"]["all"])
M["FillsA"] = f(cwA["a_published"]["s_fills"])
M["SelASame"], M["BuyASame"] = f(cwA["b_both_sides"]["s"]), f(cwA["b_both_sides"]["b"])
M["SelBSame"], M["BuyBSame"] = f(cwB["b_both_sides"]["s"]), f(cwB["b_both_sides"]["b"])
M["BmsACW"] = f(cwA["c_common_weights"]["b"] - cwA["c_common_weights"]["s"])
M["BmsBSame"] = f(cwB["b_both_sides"]["b"] - cwB["b_both_sides"]["s"])
Z = E["r1_zeros"]
M["ZeroBuyNormTrades"] = str(Z["normal 09:30-11:00"]["buyer_premium"]["trades"])
M["ZeroBuyNormUsd"] = f(Z["normal 09:30-11:00"]["buyer_premium"]["usd"], 0)
SP = E["r1_spread"]
M["SprA"], M["SprB"] = f(SP["nov12"]["G1"], 0), f(SP["nov12"]["G2"], 0)
M["SprChange"] = f(SP["nov12"]["change"], 0)
M["SprMedMinA"], M["SprMedMinB"] = f(SP["nov12"]["med_minutes1"], 0), f(SP["nov12"]["med_minutes2"], 0)
M["SprNormDays"], M["SprNormAll"] = str(SP["min1"]["days"]), str(SP["normal_days_all"])
M["SprNormMedB"], M["SprNormPfiveB"] = f(SP["min1"]["G2"]["median"], 0), f(SP["min1"]["G2"]["p95"], 0)
M["SprNormMaxB"] = f(SP["min1"]["G2"]["max"], 0)
M["SprNormMaxChange"] = f(SP["min1"]["change"]["max"], 0)
M["SprNormFiveDays"], M["SprNormFiveMaxB"] = str(SP["min5"]["days"]), f(SP["min5"]["G2"]["max"], 0)
M["SprNovTwThA"], M["SprNovTwThB"] = f(SP["nov23"]["G1"], 0), f(SP["nov23"]["G2"], 0)
MS = SP["modal_seller_price"]
M["ModPrice"], M["ModTrades"], M["ModUsd"] = f"{MS['price']:.2f}", str(MS["trades"]), f(MS["usd_k"], 0)
M["ModShare"], M["ModSharePrem"] = f(MS["share_of_seller_usd"]), f(MS["share_of_seller_premium_usd"])
M["ModFirst"], M["ModLast"] = MS["first"][:5], MS["last"][:5]
M["ModAboveMin"], M["ModAboveMax"] = f(MS["above_high_min_bp"], 0), f(MS["above_high_max_bp"], 0)
M["ModWithout"] = f(MS["seller_premium_share_without"])
SF = E["r1_side_flag"]["total"]
M["FlagGroups"], M["FlagMoved"] = f(SF["groups"], 0), f(SF["moved"], 0)
M["FlagOneSide"], M["FlagRight"] = f(SF["one_side"], 0), f(SF["moved_right_way"], 0)
R2 = E["r2"]
M["AmsB"] = f(cwB["a_published"]["all"] - cwB["a_published"]["s"])
M["NMatched"] = f(R2["matched_trades_15"], 0)
for k, key in (("Xw", "pre_without_fills"), ("Xm", "pre_without_fill_minutes")):
    r = R2[key]
    M[f"Pre{k}Sel"], M[f"Pre{k}Buy"], M[f"Pre{k}All"] = f(r["pooled"]["s"]), f(r["pooled"]["b"]), f(r["pooled"]["all"])
    M[f"Pre{k}Gap"], M[f"Pre{k}CwSel"], M[f"Pre{k}CwBuy"] = f(r["pooled_gap"]), f(r["cw"]["s"]), f(r["cw"]["b"])
    M[f"Pre{k}CwGap"], M[f"Pre{k}Pg"] = f(r["cw"]["gap"]), f(r["price_gap"], 0)
    M[f"Pre{k}Min"], M[f"Pre{k}MinAll"] = str(r["minutes"]), str(r["minutes_all"])
M["PreXmRemoved"], M["PreXmUsd"] = str(R2["pre_without_fill_minutes"]["minutes_removed"]), f(R2["pre_without_fill_minutes"]["usd_retained_pct"], 0)
M["PreXwTrades"] = f(R2["pre_without_fills"]["pooled"]["s_trades"] + R2["pre_without_fills"]["pooled"]["b_trades"], 0)
M["LvlDays"], M["LvlMed"] = str(R2["post_level_all_days"]["days"]), f(R2["post_level_all_days"]["median"], 0)
M["LvlPfive"], M["LvlMax"] = f(R2["post_level_all_days"]["p95"], 0), f(R2["post_level_all_days"]["max"], 0)
ep = R2["episodes"]
M["ModRuns"] = str(len(ep))
M["ModDistinctTs"] = str(R2["fills_distinct_timestamps"])
M["ModLimit"], M["ModMarket"] = str(R2["fill_ord_type"].get("l", 0)), str(R2["fill_ord_type"].get("m", 0))
M["ModSepBefore"], M["ModSepAfter"] = f(R2["sep_to_lower_buy_before_s"]["median"], 0), f(R2["sep_to_lower_buy_after_s"]["median"], 0)
M["ModLowerBuys"] = str(R2["between_first_last_fill"]["lower_price_buys"])
M["ModSweepA"], M["ModSweepB"] = f(ep[2]["seconds_after_prev_buy_group"]), f(ep[3]["seconds_after_prev_buy_group"])
for i, e in zip("abcd", ep):
    M[f"Ep{i}N"], M[f"Ep{i}Start"], M[f"Ep{i}End"] = str(e["fills"]), e["start"][:8], e["end"][:8]
M["ModSharedTs"] = str(R2["fills_sharing_timestamp_with_other_trades"])
M["ModSizeMin"], M["ModSizeMed"], M["ModSizeMax"] = f(R2["fill_size_usd"]["min"], 0), f(R2["fill_size_usd"]["median"], 0), f(R2["fill_size_usd"]["max"], 0)
M["ModSepBeforeMax"], M["ModSepAfterMax"] = f(R2["sep_to_lower_buy_before_s"]["max"], 0), f(R2["sep_to_lower_buy_after_s"]["max"], 0)
M["MultNov"] = f"{R2['m_on_day'][0]:.6f}"
M["RawWindow"], M["MatchedWindow"] = str(R2["raw_window_trades"]), str(R2["matched_window_trades"])
M["DupIds"] = str(R2["raw_duplicate_ids"])
sn = R2["sndk"]
M["SndkBTw"], M["SndkBTwTh"] = f(sn["2026-11-20"]["med_b"], 0), f(sn["2026-11-23"]["med_b"], 0)
M["SndkRet"] = f(sn["2026-11-20"]["ret_bp"] / 100)
M["SndkMBefore"], M["SndkMAfter"] = f(sn["2026-11-19"]["m"], 0), f(sn["2026-11-20"]["m"], 0)
M["SndkBigB"] = f(R2["sndk_split_days_abs_b_gt500_pct"], 1)
M["LvlMaxB"] = f(R2["post_level_all_days"]["max"], 0)
R3 = E["r3"]
M["PreWFive"] = f(R3["pre_weight_share_fill_minutes_pct"])
M["PreFiveTwoSided"] = str(R3["pre_fill_minutes_two_sided"])
M["PostMaxW"], M["PostMaxWMin"] = f(R3["post_max_weight_pct"]), R3["post_max_weight_minute"]
M["PostLooMin"], M["PostLooMax"] = f(R3["post_loo_min"]), f(R3["post_loo_max"])
M["DeclCWFull"] = f(R2["post"]["cw"]["gap"] - R2["pre_full"]["cw"]["gap"])
M["DeclCWXw"] = f(R2["post"]["cw"]["gap"] - R2["pre_without_fills"]["cw"]["gap"])
M["DeclCWStrict"] = f(R2["post"]["cw"]["gap"] - R2["pre_without_fill_minutes"]["cw"]["gap"])
M["DeclCWStrictInt"] = f(R2["post"]["cw"]["gap"] - R2["pre_without_fill_minutes"]["cw"]["gap"], 0)
M["PreXmTrades"] = f(R2["pre_without_fill_minutes"]["pooled"]["s_trades"] + R2["pre_without_fill_minutes"]["pooled"]["b_trades"], 0)
for k, r in (("", c2), ("Xn", c2x)):
    M[f"Mat{k}Dd"], M[f"Mat{k}DdCI"] = f(r["d"], 2), ci(r["d_ci"])
    M[f"Mat{k}Uu"], M[f"Mat{k}UuCI"] = f(r["u"], 2), ci(r["u_ci"])
    M[f"Mat{k}Ddp"], M[f"Mat{k}Uup"] = f(r["d_p"], 3), f(r["u_p"], 3)

os.makedirs(f"{OUT}/tables", exist_ok=True)
with open(f"{OUT}/numbers_el.tex", "w") as fh:
    fh.write("% generated by scripts/el_tables.py; do not edit\n")
    for k, v in M.items():
        fh.write(f"\\newcommand{{\\el{k}}}{{{v}}}\n")


# ---------------------------------------------------------------- Table 1
def row(lab, w, d=1):
    return (f"{lab} & {f(w['trades'], 0)} & {f(w['med_b'], 0 if d == 1 else 1)} & {f(w['rich_pct'], d)} & "
            f"{f(w['sell_rich_usd'], d)} & {f(w['buy_rich_usd'], d)} \\\\")


t1 = [r"\begin{table}[!t]", r"\centering", r"\caption{NVDAx on Kraken around the two press releases.}", r"\label{tab:event}",
      r"\footnotesize", r"\setlength{\tabcolsep}{5pt}", r"\begin{tabular}{lrrrrr}", r"\toprule",
      r"& & Median & \multicolumn{3}{c}{Premium executions (\% of dollars)} \\", r"\cmidrule(lr){4-6}",
      r"Window (ET) & Trades & $b$ (bp) & All & Seller-init. & Buyer-init. \\", r"\midrule",
      r"\multicolumn{6}{l}{\textit{Panel A: 12 November, release at 08:48}} \\"]
for k in ("07:30-08:48", "08:48-09:30", "09:30-11:00", "11:00-16:00"):
    t1.append(row(k.replace("-", "--"), n12[k]))
t1.append(r"\multicolumn{6}{l}{\textit{Panel B: 23 November, release at 08:55}} \\")
for k in ("08:55-09:30", "09:30-11:00"):
    t1.append(row(k.replace("-", "--"), n23[k]))
t1.append(rf"\multicolumn{{6}}{{l}}{{\textit{{Panel C: {nd['days']} normal days before 29 October, trades pooled}}}} \\")
for k in ("08:48-09:30", "09:30-11:00"):
    t1.append(row(k.replace("-", "--"), nd[k], 2))
t1.append(r"\multicolumn{6}{l}{\textit{Panel D: 12 November, same minutes and wider share range}} \\")
for lab, key, fld in (("same minutes", "b_both_sides", None), ("same minutes, common weights", "c_common_weights", None),
                      ("high over $t\\pm 1$", "d_three_minute", None)):
    for wl, k in (("08:48--09:30", "nov12_0848_0930"), ("09:30--11:00", "nov12_0930_1100")):
        r = c1[k][key]
        t1.append(f"{wl}, {lab} & & & & {f(r['s'])} & {f(r['b'])} \\\\")
xw, xm = E["r2"]["pre_without_fills"], E["r2"]["pre_without_fill_minutes"]
t1.append(rf"\multicolumn{{6}}{{l}}{{\textit{{Panel E: 12 November, 08:48--09:30, removing the {E['r2']['fills']} seller-initiated trades at USD {M['ModPrice']}}}}} \\")
t1.append(f"Without the trades & {M['PreXwTrades']} & & {f(xw['pooled']['all'])} & {f(xw['pooled']['s'])} & {f(xw['pooled']['b'])} \\\\")
t1.append(f"Without the trades, common weights & & & & {f(xw['cw']['s'])} & {f(xw['cw']['b'])} \\\\")
t1.append(f"Without their {xm['minutes_removed']} minutes & {M['PreXmTrades']} & & {f(xm['pooled']['all'])} & {f(xm['pooled']['s'])} & {f(xm['pooled']['b'])} \\\\")
t1.append(f"Without their {xm['minutes_removed']} minutes, common weights & & & & {f(xm['cw']['s'])} & {f(xm['cw']['b'])} \\\\")
t1 += [r"\bottomrule", r"\end{tabular}", r"\begin{minipage}{\textwidth}\footnotesize\smallskip",
       r"\textit{Notes:} NVDAx trades on Kraken matched to a share bar completed at most 60 seconds earlier and to the bar of "
       r"their own minute. Premium executions: dollars more than 100~bp above the share's high in the trade's minute, in percent "
       r"of all dollars and of seller-initiated and buyer-initiated dollars. Panel D: the "
       rf"{M['MinA']} of {M['MinAall']} and {M['MinB']} of {M['MinBall']} Kraken minutes with both kinds of trade, pooled and with "
       r"common weights (each share computed by minute, minutes weighted by the smaller kind's dollars), and the threshold applied "
       r"to the share's highest price over the trade's minute and its two neighbours. On 23 November, discount executions (more "
       rf"than 100~bp below the share's low) were {M['BuyCheapC']}\% of buyer-initiated and {M['SelCheapC']}\% of seller-initiated "
       rf"dollars in 08:55--09:30, and {M['BuyCheapD']}\% and {M['SelCheapD']}\% in 09:30--11:00. Differences in the text use "
       r"unrounded estimates.",
       r"\end{minipage}", r"\end{table}"]
open(f"{OUT}/tables/table1.tex", "w").write("\n".join(t1) + "\n")

# ---------------------------------------------------------------- Table 2
t2 = [r"\begin{table}[!t]", r"\centering", r"\caption{Premium and discount executions after large moves, 15 tokens, by initiating side.}", r"\label{tab:panel}",
      r"\footnotesize", r"\setlength{\tabcolsep}{4pt}", r"\begin{tabular}{>{\raggedright\arraybackslash}p{10.9cm}rc}", r"\toprule",
      r"& Estimate (pp) & 95\% interval \\", r"\midrule",
      rf"\multicolumn{{3}}{{l}}{{\textit{{Panel A: Stock-days, extreme minus normal ({M['StockDays']} stock-days, {M['DownDays']} down, {M['UpDays']} up)}}}} \\",
      rf"(1) All trades: premium on down days minus discount on up days & {M['AllEst']} & {M['AllCI']} \\",
      rf"(2) Seller premium on down days minus buyer discount on up days & {M['SideEst']} & {M['SideCI']} \\",
      rf"(3) Buyer premium on down days minus seller discount on up days & {M['RevEst']} & {M['RevCI']} \\",
      rf"(2) $-$ (3), same draws & {M['DiffEst']} & {M['DiffCI']} \\",
      rf"(2) without NVDA & {M['XnEst']} & {M['XnCI']} \\",
      rf"(2) with tokens ranked by turnover before 29 October & {M['TurnEst']} & {M['TurnCI']} \\",
      rf"\multicolumn{{3}}{{l}}{{\textit{{Panel B: Matched 15-minute moves with trades of both kinds ({M['MatDown']} down, {M['MatUp']} up, {M['MatCells']} cells)}}}} \\",
      rf"(4) Seller premium on down moves minus buyer discount on up moves & {M['MatA']} & {M['MatACI']} \\",
      rf"(5) Buyer premium on down moves minus seller discount on up moves & {M['MatB']} & {M['MatBCI']} \\",
      rf"(4) $-$ (5), same draws & {M['MatD']} & {M['MatDCI']} \\",
      rf"(6) Buyer minus seller premium on down moves & {M['MatDd']} & {M['MatDdCI']} \\",
      rf"(7) Seller minus buyer discount on up moves & {M['MatUu']} & {M['MatUuCI']} \\",
      r"\bottomrule", r"\end{tabular}", r"\begin{minipage}{\textwidth}\footnotesize\smallskip",
      r"\textit{Notes:} Premium (discount): dollars more than 100~bp above the share's same-minute high (below its low), "
      r"in percent of the dollars of that kind of trade. Panel A: extreme stock-days are each token's top 5\% of daily log ranges "
      r"of the share price (04:00--20:00 ET). Each row is the rise of the first share from its mean over all normal stock-days "
      r"minus the rise of the second. Panel B: each share is net of its mean in the token's calm intervals (absolute return at "
      r"or below the token's median) of the same session. All rows use the same cells and weights (the smaller count of down "
      r"and up moves in a cell), so (4) $-$ (5) equals (7) $-$ (6). Intervals: percentiles of "
      rf"{M['Draws']} bootstrap draws of dates, each keeping all tokens on a drawn date, the same draws within a panel. In Panel B "
      r"the cell weights are recomputed in each draw, and the return cutoffs and calm means stay fixed.",
      r"\end{minipage}", r"\end{table}"]
open(f"{OUT}/tables/table2.tex", "w").write("\n".join(t2) + "\n")
print(len(M), "macros")
for k in ("SelA", "BuyA", "SelB", "BuyB", "AllA", "AllB", "SelBCW", "BuyBCW", "BmsACW", "BmsB", "BmsBCW", "BmsBSame", "BmsBThree", "SprA", "SprB",
          "SprNormMedB", "SprNormMaxB", "ModShare", "ModWithout", "MatDd", "MatDdCI", "MatUu", "MatUuCI", "MatD", "MatDCI"):
    print(k, M[k])

# ---------------------------------------------------------------- Online Appendix Table A.3: check 1 in detail
t3 = [r"\begin{table}[!t]", r"\centering", r"\caption{Timing checks for the side shares on 12 and 23 November.}", r"\label{tab:timing}",
      r"\footnotesize", r"\setlength{\tabcolsep}{4pt}", r"\begin{tabular}{lrrrr}", r"\toprule",
      r"& \multicolumn{2}{c}{12 November} & \multicolumn{2}{c}{23 November} \\", r"\cmidrule(lr){2-3}\cmidrule(lr){4-5}",
      r"& 08:48--09:30 & 09:30--11:00 & 08:55--09:30 & 09:30--11:00 \\", r"\midrule"]
K = ("nov12_0848_0930", "nov12_0930_1100", "nov23_0855_0930", "nov23_0930_1100")
def line(lab, fn):
    return lab + " & " + " & ".join(fn(c1[k]) for k in K) + r" \\"
t3 += [r"\multicolumn{5}{l}{\textit{Panel A: Published shares (all trades in the window)}} \\",
       line("Seller premium share (\\%)", lambda r: f(r["a_published"]["s"])),
       line("Buyer premium share (\\%)", lambda r: f(r["a_published"]["b"])),
       line("Seller / buyer trades", lambda r: f"{r['a_published']['s_trades']:,} / {r['a_published']['b_trades']:,}"),
       r"\multicolumn{5}{l}{\textit{Panel B: Minutes with trades on both sides}} \\",
       line("Minutes retained / all", lambda r: f"{r['b_both_sides']['minutes']} / {r['b_both_sides']['minutes_all']}"),
       line("Seller / buyer dollars retained (\\%)", lambda r: f"{f(r['b_both_sides']['s_cov_pct'], 0)} / {f(r['b_both_sides']['b_cov_pct'], 0)}"),
       line("Seller premium share, dollar-weighted (\\%)", lambda r: f(r["b_both_sides"]["s"])),
       line("Buyer premium share, dollar-weighted (\\%)", lambda r: f(r["b_both_sides"]["b"])),
       line("Seller premium share, common weights (\\%)", lambda r: f(r["c_common_weights"]["s"])),
       line("Buyer premium share, common weights (\\%)", lambda r: f(r["c_common_weights"]["b"])),
       line("Largest minute weight (\\%)", lambda r: f(r["c_common_weights"]["max_minute_weight_pct"])),
       r"\multicolumn{5}{l}{\textit{Panel C: Share's high over minutes $t-1$, $t$, $t+1$}} \\",
       line("Trades covered / all", lambda r: f"{r['d_coverage']['trades']:,} / {r['d_coverage']['trades_all']:,}"),
       line("Seller premium share (\\%)", lambda r: f(r["d_three_minute"]["s"])),
       line("Buyer premium share (\\%)", lambda r: f(r["d_three_minute"]["b"])),
       r"\bottomrule", r"\end{tabular}", r"\begin{minipage}{\textwidth}\footnotesize\smallskip",
       r"\textit{Notes:} NVDAx trades on Kraken. Premium share: dollars initiated by the side more than 100~bp above the "
       r"share's high in the trade's minute, in percent of that side's dollars. Panel B: minutes with seller- and buyer-initiated "
       r"dollars. Dollar-weighted shares pool the retained trades. Common weights: each side's share is computed by minute, and "
       r"the minutes are weighted by the smaller of the two sides' dollars, normalised to sum to one. Panel C: the threshold is "
       r"applied to the highest share price over the trade's minute and the minutes before and after it, for the trades with "
       r"all three bars. The specification was fixed before estimation (paper\_el/checks\_plan.md in the code repository).",
       r"\end{minipage}", r"\end{table}"]
open(f"{OUT}/tables/tableA3.tex", "w").write("\n".join(t3) + "\n")
c2 = E["check2"]
with open(f"{OUT}/numbers_el.tex", "a") as fh:
    for k, v in {"BothLarge": f(c2["both_sides"]["large"], 0), "BothCalm": f(c2["both_sides"]["calm"], 0),
                 "CalmAll": f(c2["both_sides"]["calm_all"], 0), "PubDown": f(c2["published_sample"]["down_with_seller"], 0),
                 "PubUp": f(c2["published_sample"]["up_with_buyer"], 0), "MatXnDown": str(c2["ex_nvda"]["n_down"]),
                 "MatXnUp": str(c2["ex_nvda"]["n_up"]), "MatXnCells": str(c2["ex_nvda"]["cells"]),
                 "MatWeight": f(c2["all15"]["weight_base"], 0), "MatDates": str(c2["all15"]["dates"]),
                 "MatAp": f(c2["all15"]["A_p"], 3), "MatDp": f(c2["all15"]["A_minus_B_p"], 3),
                 "MatXnDp": f(c2["ex_nvda"]["A_minus_B_p"], 3)}.items():
        fh.write(f"\\newcommand{{\\el{k}}}{{{v}}}\n")

# ---------------------------------------------------------------- Online Appendix Table A.4: price gap between the kinds of trade (R1.4)
SP = E["r1_spread"]
def gl(r, k):
    return f"{f(r[k]['median'], 0)} & {f(r[k]['p05'], 0)} & {f(r[k]['p95'], 0)} & {f(r[k]['max'], 0)} & {f(100 * r[k]['share_ge_nov12'], 0)}"
t4 = [r"\begin{table}[!t]", r"\centering", r"\caption{Gap between the prices of buyer- and seller-initiated NVDAx trades in the same minute (bp).}",
      r"\label{tab:gap}", r"\footnotesize", r"\setlength{\tabcolsep}{5pt}", r"\begin{tabular}{lrrrrrr}", r"\toprule",
      r"& 12 November & \multicolumn{5}{c}{Normal days before 29 October} \\", r"\cmidrule(lr){3-7}",
      r"& & Median & 5th pct. & 95th pct. & Max. & $\geq$ 12 Nov. (\%) \\", r"\midrule",
      rf"\multicolumn{{7}}{{l}}{{\textit{{Panel A: {SP['min1']['days']} of {SP['normal_days_all']} normal days with at least one minute with both kinds of trade in each window}}}} \\",
      rf"08:48--09:30 & {f(SP['nov12']['G1'], 0)} & {gl(SP['min1'], 'G1')} \\",
      rf"09:30--11:00 & {f(SP['nov12']['G2'], 0)} & {gl(SP['min1'], 'G2')} \\",
      rf"Change & {f(SP['nov12']['change'], 0)} & {gl(SP['min1'], 'change')} \\",
      rf"\multicolumn{{7}}{{l}}{{\textit{{Panel B: {SP['min5']['days']} normal days with at least five such minutes in each window}}}} \\",
      rf"08:48--09:30 & {f(SP['nov12']['G1'], 0)} & {gl(SP['min5'], 'G1')} \\",
      rf"09:30--11:00 & {f(SP['nov12']['G2'], 0)} & {gl(SP['min5'], 'G2')} \\",
      rf"Change & {f(SP['nov12']['change'], 0)} & {gl(SP['min5'], 'change')} \\",
      rf"\multicolumn{{7}}{{l}}{{\textit{{Panel C: {E['r2']['post_level_all_days']['days']} normal days with at least one such minute in 09:30--11:00 (added later)}}}} \\",
      rf"09:30--11:00 & {f(SP['nov12']['G2'], 0)} & {f(E['r2']['post_level_all_days']['median'], 0)} & {f(E['r2']['post_level_all_days']['p05'], 0)} & {f(E['r2']['post_level_all_days']['p95'], 0)} & {f(E['r2']['post_level_all_days']['max'], 0)} & {f(100 * E['r2']['post_level_all_days']['share_ge_nov12'], 0)} \\",
      r"\bottomrule", r"\end{tabular}", r"\begin{minipage}{\textwidth}\footnotesize\smallskip",
      r"\textit{Notes:} In each minute with buyer- and seller-initiated NVDAx trades on Kraken, 10,000 times the dollar-weighted "
      r"(lower) median of $\ln(P/m)$ over buyer-initiated trades minus the same over seller-initiated trades. Each window's value "
      r"weights these minutes by the smaller of the two kinds' dollars, as in Panel D of Table 1 in the letter. Change: 09:30--11:00 "
      r"minus 08:48--09:30. Last column: percent of the normal days with a value at least as large as on 12 November. The trades "
      r"compared within a minute can be seconds apart, so the gap is not a quoted spread. Panels A and B were fixed before estimation (paper\_el/checks\_plan.md, "
      r"R1.4), Panel C after seeing the count of days (R2.3).",
      r"\end{minipage}", r"\end{table}"]
open(f"{OUT}/tables/tableA4.tex", "w").write("\n".join(t4) + "\n")

# ---------------------------------------------------------------- Online Appendix Table A.5: pre-open without the trades at the modal price (R2.2)
R2 = E["r2"]
cols = (("pre_full", "All trades"), ("pre_without_fills", f"Without the {R2['fills']} trades"), ("pre_without_fill_minutes", f"Without their {R2['pre_without_fill_minutes']['minutes_removed']} minutes"), ("post", "09:30--11:00"))
def rr(lab, fn):
    return lab + " & " + " & ".join(fn(R2[k]) for k, _ in cols) + r" \\"
t5 = [r"\begin{table}[!t]", r"\centering", rf"\caption{{12 November before the open, with and without the seller-initiated trades at USD {M['ModPrice']}.}}",
      r"\label{tab:modal}", r"\footnotesize", r"\setlength{\tabcolsep}{4pt}", r"\begin{tabular}{>{\raggedright\arraybackslash}p{5.4cm}rrrr}", r"\toprule",
      r"& \multicolumn{3}{c}{08:48--09:30} & 09:30-- \\", r"\cmidrule(lr){2-4}",
      r"& All & Without the & Without their & 11:00 \\", rf"& trades & {R2['fills']} trades & {R2['pre_without_fill_minutes']['minutes_removed']} minutes & \\", r"\midrule",
      rr("Seller-initiated / buyer-initiated dollars (USD th.)", lambda r: f"{f(r['s_usd_k'], 0)} / {f(r['b_usd_k'], 0)}"),
      rr("Minutes with both kinds / all", lambda r: f"{r['minutes']} / {r['minutes_all']}"),
      rr(r"Premium share, all dollars (\%)", lambda r: f(r["pooled"]["all"])),
      rr(r"Premium share, seller-initiated (\%)", lambda r: f(r["pooled"]["s"])),
      rr(r"Premium share, buyer-initiated (\%)", lambda r: f(r["pooled"]["b"])),
      rr("Buyer minus seller, pooled (pp)", lambda r: f(r["pooled_gap"])),
      rr(r"Seller-initiated, common weights (\%)", lambda r: f(r["cw"]["s"])),
      rr(r"Buyer-initiated, common weights (\%)", lambda r: f(r["cw"]["b"])),
      rr("Buyer minus seller, common weights (pp)", lambda r: f(r["cw"]["gap"])),
      rr("Price gap, buyer minus seller (bp)", lambda r: f(r["price_gap"], 0)),
      r"\bottomrule", r"\end{tabular}", r"\begin{minipage}{\textwidth}\footnotesize\smallskip",
      rf"\textit{{Notes:}} NVDAx trades on Kraken. The second column drops the {R2['fills']} seller-initiated trades at USD {M['ModPrice']} "
      r"between " + M["ModFirst"] + " and " + M["ModLast"] + r", the third every trade of either kind in the minutes that contain one of them. "
      r"Minutes and weights are recomputed after each removal. The last column repeats the window after the open for comparison. "
      r"Differences use unrounded estimates. "
      r"Specified before estimation (paper\_el/checks\_plan.md, R2.2).",
      r"\end{minipage}", r"\end{table}"]
open(f"{OUT}/tables/tableA5.tex", "w").write("\n".join(t5) + "\n")
