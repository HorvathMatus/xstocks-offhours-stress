#!/usr/bin/env python3
"""
Paper A tables after the second referee round (overwrites tables 4-7 and 9 of paper_nvda/tables_a, adds macros).

  Table 4  day by day, with "Dev." (dollar deviation beyond 10 bp) instead of "Money"
  Table 5  event windows split at the 8-K acceptance times and the share's jump: dollar and fill shares by side,
           and each venue's basis against the same share bar in the minutes in which both traded
  Table 6  5-minute drivers plus the pooled model with the 12 November interaction and the implied slope
  Table 7  non-overlapping persistence episodes and dollar deviations
  Table 9  the side-specific test with both denominators, placebo sides, rules, panels, bootstrap intervals over dates
           and weeks (9,999 draws), and the matched 15-minute comparison
Usage: python3 -I scripts/nvda_tables_rev2.py   (after nvda_tables_rev.py, nvda_revision.py, nvda_revision2.py)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nvda_tables as nt   # noqa: E402

OUT = "paper_nvda/tables_a"
Q2 = json.load(open("output/nvda_revision2/results.json"))
Q1 = json.load(open("output/nvda_revision/results.json"))
num, wrap, E = nt.num, nt.wrap, nt.E


def n_(x, d=1):
    return "" if x is None else num(x, d)


def table4():
    t = nt.table3().replace("3.5pt", "2.6pt").replace("Share & Range", "Share log & Range")
    t = t.replace("& Buyer & Money \\\\", "& Buyer & Dev. \\\\").replace("Money: profit left on the table after a 10~bp fee,",
                                                                         "Dev.: dollar deviation beyond 10~bp,")
    t = t.replace("Share return: close to close", "Share return: $100\\times$ log close-to-close return")
    return t


def table5():
    W = Q2["windows"]
    head = ["& Trades & USD & Med. & Rich & \\multicolumn{2}{c}{Seller rich} & Buyer & \\multicolumn{2}{c}{Kraken} & \\multicolumn{2}{c}{Bybit} & Paired \\\\",
            "\\cmidrule(lr){6-7}\\cmidrule(lr){9-10}\\cmidrule(lr){11-12}",
            "Window (ET) & & (th.) & $b$ & (\\%) & USD & fills & cheap & $b$ & $>$100 & $b$ & $>$100 & min. \\\\", "\\midrule"]

    def row(lab, z):
        v = z.get("venue", {}) or {}
        k, y = v.get("kraken", {}) or {}, v.get("bybit", {}) or {}
        return (f"{lab} & {z['trades']:,} & {num(z['usd_k'], 0)} & {num(z['med_b'], 0)} & {num(z['rich_pct'])} & "
                f"{n_(z.get('sell_rich_usd'))} & {n_(z.get('sell_rich_fills'))} & {n_(z.get('buy_cheap_usd'))} & "
                f"{n_(k.get('med_b'), 0)} & {n_(k.get('above_high_100_pct'), 0)} & {n_(y.get('med_b'), 0)} & {n_(y.get('above_high_100_pct'), 0)} & "
                f"{v.get('paired', '')} \\\\")
    a, b = W["2026-11-12"], W["2026-11-23"]
    body = head + ["\\multicolumn{13}{l}{\\textit{Panel A: 12 November (8-K accepted at 08:52 ET)}} \\\\"]
    for k in ("04:00-07:30", "07:30-08:52", "08:52-09:30", "09:30-11:00", "11:00-16:00", "16:00-20:00"):
        body.append(row(k.replace("-", "--"), a[k]))
    body.append(row("Day", a["day"]))
    body.append(row("\\textit{08:30--11:00, overlapping}", a["nested 08:30-11:00"]))
    body.append("\\multicolumn{13}{l}{\\textit{Panel B: 23 November (share's jump at 08:55, 8-K accepted at 08:57 ET)}} \\\\")
    for k in ("04:00-08:55", "08:55-09:30", "09:30-11:00", "11:00-16:00", "16:00-20:00"):
        body.append(row(k.replace("-", "--"), b[k]))
    body.append(row("\\textit{08:55--09:00, nested}", b["nested 08:55-09:00"]))
    body.append(row("\\textit{08:55--09:25, nested}", b["nested 08:55-09:25"]))
    body.append(row("Day", b["day"]))
    nd = W["normal_days"]
    body.append(f"\\multicolumn{{13}}{{l}}{{\\textit{{Panel C: normal days before 29 October ({nd['days']} days), same clock windows}}}} \\\\")
    for k in ("04:00-07:30", "07:30-08:52", "08:52-09:30", "09:30-11:00", "11:00-16:00"):
        z = nd[k]
        v = z.get("venue", {}) or {}
        body.append(f"{k.replace('-', '--')} & {z['trades']:,} & {num(z['usd_k'], 0)} & {num(z['med_b'], 1)} & {num(z['rich_pct'], 2)} & "
                    f"{n_(z.get('sell_rich_usd'), 2)} & {n_(z.get('sell_rich_fills'), 2)} & {n_(z.get('buy_cheap_usd'), 2)} & "
                    f"{n_(v.get('kraken_med_abs_b'), 1)}$^a$ & & {n_(v.get('bybit_med_abs_b'), 1)}$^a$ & & {v.get('paired', '')} \\\\")
    notes = ("Matched NVDAx trades on Kraken in non-overlapping windows covering 04:00--20:00 ET (overlapping or nested windows "
             "in italics). Rich: token dollar volume more than 100~bp above the share's same-minute high, in percent of all token "
             "volume. Seller rich: seller-initiated dollar volume (USD) or fills more than 100~bp above the high, in percent of "
             "seller-initiated dollars or fills. Buyer cheap: buyer-initiated dollars more than 100~bp below the share's low, in "
             "percent of buyer-initiated dollars. Kraken and Bybit: in each minute in which both venues traded, the last Kraken "
             "trade and Bybit's 1-minute close (converted from USDT at Bybit's USDC/USDT close), each divided by $m$ and "
             "compared with the same share bar: median basis $b$ (bp) and percent of paired minutes more than 100~bp above the "
             "share's high. Paired min.: number of such minutes. Only Kraken reports the aggressor side. $^a$ Median absolute "
             "basis, medians over the last 60 normal days. The 8-K acceptance times are from SEC EDGAR "
             "\\citep{NvidiaForm8K2026a,NvidiaForm8K2026b}, and the press releases came out at or before them.")
    return wrap("tab:windows", "Event windows: prices, sides and venues.", "lrrrrrrrrrrrr", "\n".join(body), notes, "\\scriptsize").replace("3.5pt", "2.2pt")


def table6():
    t = nt.table6()
    o = Q1["ofi"]
    extra = (f"\\midrule\n\\multicolumn{{7}}{{l}}{{Pooled model, the 303 days before 29 October and 12 November, lagged order flow, HAC (6 lags), {o['n']:,} intervals:}} \\\\\n"
             f"\\multicolumn{{7}}{{l}}{{\\quad order flow {num(o['ofi']['b'], 3)} ({num(o['ofi']['se'], 3)}), "
             f"$\\times$12 Nov.\\ {num(o['ofi:d12']['b'], 3)} ({num(o['ofi:d12']['se'], 3)}, $p={num(o['ofi:d12']['p'], 3)}$), "
             f"implied 12 Nov.\\ slope {num(o['implied_nov12']['b'], 3)} ({num(o['implied_nov12']['se'], 3)})}} \\\\\n\\bottomrule")
    return t.replace("\\bottomrule", extra, 1)


def table7():
    P = Q2["persist"]
    body = ["\\multicolumn{7}{l}{\\textit{Panel A: Share of episodes ended within (\\%, 95\\% interval)}} \\\\",
            "Threshold, period, side & Episodes & 1 min & 5 min & 15 min & At risk, 5 min & Trades \\\\", "\\midrule"]
    for thr in (50, 100):
        for lab, k in (("before 29 Oct.", "before"), ("5--27 Nov.", "stress")):
            for sd in ("rich", "cheap"):
                key = f"thr{thr}_{k}_{sd}"
                if key not in P:
                    continue
                z = P[key]
                c = z["clock"]
                cell = lambda h: f"{num(100 * c[h]['ended'], 0)} [{num(100 * c[h]['lo'], 0)}, {num(100 * c[h]['hi'], 0)}]"  # noqa: E731
                body.append(f"{thr}~bp, {lab}, {sd} & {z['n']} & {cell('1')} & {cell('5')} & {cell('15')} & {c['5']['at_risk']} & "
                            f"{n_(z['median_trades'], 0)} \\\\")
    t = Q1["trim"]
    body += ["\\midrule", "\\multicolumn{7}{l}{\\textit{Panel B: Dollar deviation beyond an assumed cost, 29 Oct.--27 Nov.}} \\\\",
             "Cost $c$ (bp) & Vol.\\ ORD$>c$ (th.) & Deviation (th.) & Premium (\\%) & 12 Nov.\\ (\\%) & & \\\\", "\\midrule"]
    for cc in ("10", "20", "50", "100"):
        z = E["episode_costs"][cc]
        body.append(f"{cc} & {num(z['usd_profitable_k'], 0)} & {num(z['money_k'])} & {num(100 * z['rich_share'], 0)} & {num(100 * z['nov12_share'], 0)} & & \\\\")
    body += [f"10, excl.\\ 10 largest trades & & {num(t['without_10_trades_k'])} & {num(100 * t['without_10_trades_rich'], 0)} & & & \\\\",
             f"10, excl.\\ 10 largest minutes & & {num(t['without_10_minutes_k'])} & {num(100 * t['without_10_minutes_rich'], 0)} & & & \\\\"]
    ex = P.get("example", [])
    path = ", ".join(f"{e['t']} {e['side']} {num(e['b'], 0)}" for e in ex[:3]) + (", \\ldots, " + f"{ex[-1]['t']} {ex[-1]['side']} {num(ex[-1]['b'], 0)}" if len(ex) > 3 else "")
    notes = ("Panel A: an episode starts with a token trade more than the threshold above the share's same-minute high (rich) "
             "or below its low (cheap), ends at the first later trade with $|b|\\leq 25$~bp, and a new episode can start only "
             "after the previous one ended. Episodes are censored at 60 minutes or at 20:00 ET. Kaplan--Meier shares with Greenwood "
             "95\\% intervals, the number of episodes still open after 5 minutes, and the median number of token trades until "
             "the end. Because the end is observed at the next token trade, clock durations are upper bounds. Example on 12 "
             f"November (time, aggressor, $b$ in bp): {path}. Panel B: $\\sum_j \\mathrm{{USD}}_j(\\mathrm{{ORD}}_j-c)^{{+}}$ over "
             "matched NVDAx trades, an ex post measure of how far executed prices lay beyond the share's same-minute range, not "
             "a profit anyone earned. $c$ = 10~bp is Kraken's historical taker fee \\citep{KrakenPro2025}, larger values are "
             f"scenarios. At 10~bp, {num(100 * t['seller_initiated_share'], 0)}\\% of the deviation is in seller-initiated trades.")
    return wrap("tab:persist", "How long the deviations lasted, and how large they were.", "lrcccrr", "\n".join(body), notes, "\\scriptsize").replace("3.5pt", "2.6pt")


def table9():
    S, M = Q2["side"], Q2["matched"]
    body = ["Specification & Est. & s.e. & $p$ & Dates 95\\% & Weeks 95\\% & Stock-days & Down/up & Tail \\\\", "\\midrule",
            "\\multicolumn{9}{l}{\\textit{Panel A: Stock-days, 15 tokens}} \\\\"]
    labels = [("dollars", "Seller rich vs.\\ buyer cheap, dollars (H3)"), ("fills", "Same, fills"),
              ("all_trades", "All trades: rich vs.\\ cheap (H2)"), ("other_sides", "Placebo: buyer rich vs.\\ seller cheap"),
              ("min_activity", "H3, both sides $\\geq$ USD 1,000 and 5 fills"), ("abs_return_rule", "H3, extreme = $|$return$|\\geq$5\\%"),
              ("pre_turnover_panel", "H3, panel by turnover before 29 Oct."), ("ex_nvda", "H3, without NVDA"),
              ("margin_post", "H3, margin pairs, from 20 Feb.\\ 2026"), ("other_post", "H3, other tokens, from 20 Feb.\\ 2026")]
    for k, lab in labels:
        z = S[k]
        body.append(f"{lab} & {num(z['point'], 2)} & {num(z['ols']['se'], 2)} & {num(z['ols']['p'], 3)} & "
                    f"[{num(z['ci_dates'][0], 2)}, {num(z['ci_dates'][1], 2)}] & [{num(z['ci_weeks'][0], 2)}, {num(z['ci_weeks'][1], 2)}] & "
                    f"{z['stock_days']:,} & {z['down_days']}/{z['up_days']} & {z['down_days_with_tail']}/{z['up_days_with_tail']} \\\\")
    for k, lab in (("side_minus_all", "H3 minus H2 (same draws)"), ("margin_minus_other", "Margin minus other (same draws)")):
        a, w = S[f"{k}_dates"], S[f"{k}_weeks"]
        body.append(f"{lab} & {num(a['point'], 2)} & & & [{num(a['ci'][0], 2)}, {num(a['ci'][1], 2)}] & [{num(w['ci'][0], 2)}, {num(w['ci'][1], 2)}] & & & \\\\")
    body += ["\\midrule", "\\multicolumn{9}{l}{\\textit{Panel B: Matched 15-minute intervals}} \\\\",
             "& Est. & & $p$ & Dates 95\\% & & Matched & Cells & Dates \\\\", "\\midrule"]
    for k, lab in (("all", "15 tokens"), ("ex_nvda", "Without NVDA")):
        z = M[k]
        body.append(f"{lab} & {num(z['effect'], 2)} & & {num(z['p'], 3)} & [{num(z['ci'][0], 2)}, {num(z['ci'][1], 2)}] & & "
                    f"{z['down_matched']}/{z['up_matched']} & {z['cells']} & {z['dates']} \\\\")
    notes = ("Panel A: stock-day means of two outcomes, the first on normal and extreme down days, the second on normal and "
             "extreme up days, equal weight per stock-day. Estimate: (rise of the first outcome on extreme down days) minus "
             "(rise of the second on extreme up days), in percentage points, each relative to its own normal-day mean, from a "
             "stacked OLS regression with six terms and standard errors clustered by date (three-decimal $p$). Percentile "
             f"intervals from {S['draws']:,} bootstrap draws (seed {S['seed']}) of dates, or of calendar weeks, with the same "
             "draws for every row and for the differences. Seller rich: seller-initiated dollars (or fills) more than 100~bp above "
             "the share's same-minute high in percent of seller-initiated dollars (fills). Buyer cheap: the mirror below the low. "
             "Days without seller or buyer volume are dropped from that outcome. With tail: down (up) days with any seller-rich "
             "(buyer-cheap) volume. Panel B: intervals whose share return is among a token's largest 2\\% in absolute value, "
             "each outcome measured relative to the token's calm intervals in the same session (absolute return below the "
             "median), and down and up moves compared within cells of token, session, hour, size of the move and tercile of "
             "the previous interval's token volume, weighted by the smaller count in each cell. 999 bootstrap draws of dates. "
             "The side-specific specification was developed between drafts of this paper and is examined in the same sample.")
    return wrap("tab:side", "Do sellers trade far above the share on down days more than buyers trade far below it on up days?",
                ">{\\raggedright\\arraybackslash}p{3.7cm}cccccccc", "\n".join(body), notes, "\\scriptsize").replace("3.5pt", "2.2pt")


def macros():
    W, S, M, P, o = Q2["windows"], Q2["side"], Q2["matched"], Q2["persist"], Q1["ofi"]
    a, b = W["2026-11-12"], W["2026-11-23"]
    m = {"OnsetMinute": Q2["onset"]["onset_minute"], "PreFilingRichShare": num(100 * Q2["onset"]["rich_usd_before_filing_share"], 1),
         "NewsMedB": num(a["08:52-09:30"]["med_b"], 0), "NewsRich": num(a["08:52-09:30"]["rich_pct"], 0),
         "NewsSellRichUsd": num(a["08:52-09:30"]["sell_rich_usd"], 0), "NewsSellRichFills": num(a["08:52-09:30"]["sell_rich_fills"], 0),
         "NewsKrakenB": num(a["08:52-09:30"]["venue"]["kraken"]["med_b"], 0), "NewsBybitB": num(a["08:52-09:30"]["venue"]["bybit"]["med_b"], 0),
         "NewsGap": num(a["08:52-09:30"]["venue"]["med_gap"], 0), "NewsPaired": str(a["08:52-09:30"]["venue"]["paired"]),
         "EarlyMedB": num(a["07:30-08:52"]["med_b"], 0), "EarlyRich": num(a["07:30-08:52"]["rich_pct"], 1),
         "OpenKrakenB": num(a["09:30-11:00"]["venue"]["kraken"]["med_b"], 0), "OpenBybitB": num(a["09:30-11:00"]["venue"]["bybit"]["med_b"], 0),
         "OpenGapTwo": num(a["09:30-11:00"]["venue"]["med_gap"], 0), "OpenPaired": str(a["09:30-11:00"]["venue"]["paired"]),
         "OpenSellRichUsd": num(a["09:30-11:00"]["sell_rich_usd"], 0), "OpenBuyRichUsd": num(a["09:30-11:00"]["buy_rich_usd"], 0),
         "OpenRichTwo": num(a["09:30-11:00"]["rich_pct"], 0), "OpenMedBTwo": num(a["09:30-11:00"]["med_b"], 0),
         "AfterGap": num(a["11:00-16:00"]["venue"]["med_gap"], 0), "AfterKrakenB": num(a["11:00-16:00"]["venue"]["kraken"]["med_b"], 0),
         "AfterBybitB": num(a["11:00-16:00"]["venue"]["bybit"]["med_b"], 0),
         "MorningMedB": num(a["nested 08:30-11:00"]["med_b"], 0), "DayRichUsdK": num(a["day"]["rich_usd_k"], 0),
         "ReinFiveRich": num(b["nested 08:55-09:00"]["rich_pct"], 0), "ReinFiveBuy": num(b["nested 08:55-09:00"]["buy_pct"], 0),
         "ReinFiveBuyRich": num(b["nested 08:55-09:00"]["buy_rich_usd"], 0), "ReinFiveKrakenB": num(b["nested 08:55-09:00"]["venue"]["kraken"]["med_b"], 0),
         "ReinFiveBybitB": num(b["nested 08:55-09:00"]["venue"]["bybit"]["med_b"], 0), "ReinOpenB": num(b["09:30-11:00"]["med_b"], 0),
         "ImpliedOfi": num(o["implied_nov12"]["b"], 2), "ImpliedOfiSE": num(o["implied_nov12"]["se"], 2),
         "OfiInterPthree": num(o["ofi:d12"]["p"], 3)}
    for k, tag in (("dollars", "D"), ("fills", "F"), ("all_trades", "All"), ("other_sides", "Plac"), ("min_activity", "Min"),
                   ("abs_return_rule", "Abs"), ("pre_turnover_panel", "Pre"), ("ex_nvda", "ExN"), ("margin_post", "Mar"), ("other_post", "Oth")):
        z = S[k]
        m[f"S{tag}"] = num(z["point"], 2)
        m[f"S{tag}SE"] = num(z["ols"]["se"], 2)
        m[f"S{tag}P"] = num(z["ols"]["p"], 3)
        m[f"S{tag}Lo"], m[f"S{tag}Hi"] = num(z["ci_dates"][0], 2), num(z["ci_dates"][1], 2)
        m[f"S{tag}WLo"], m[f"S{tag}WHi"] = num(z["ci_weeks"][0], 2), num(z["ci_weeks"][1], 2)
    m["SDDownTail"], m["SDUpTail"] = str(S["dollars"]["down_days_with_tail"]), str(S["dollars"]["up_days_with_tail"])
    m["SDDown"], m["SDUp"] = str(S["dollars"]["down_days"]), str(S["dollars"]["up_days"])
    m["SDTailTokens"] = str(S["dollars"]["tokens_with_tail_down"])
    m["SDRiseA"], m["SDRiseB"] = num(S["dollars"]["rise_a_down"], 2), num(S["dollars"]["rise_b_up"], 2)
    m["SDiffAll"] = num(S["side_minus_all_dates"]["point"], 2)
    m["SDiffAllLo"], m["SDiffAllHi"] = num(S["side_minus_all_dates"]["ci"][0], 2), num(S["side_minus_all_dates"]["ci"][1], 2)
    m["SMarDiff"] = num(S["margin_minus_other_dates"]["point"], 2)
    m["SMarDiffLo"], m["SMarDiffHi"] = num(S["margin_minus_other_dates"]["ci"][0], 2), num(S["margin_minus_other_dates"]["ci"][1], 2)
    m["MatchEff"], m["MatchP"] = num(M["all"]["effect"], 2), num(M["all"]["p"], 3)
    m["MatchLo"], m["MatchHi"] = num(M["all"]["ci"][0], 2), num(M["all"]["ci"][1], 2)
    m["MatchExN"], m["MatchExNP"] = num(M["ex_nvda"]["effect"], 2), num(M["ex_nvda"]["p"], 3)
    m["MatchDown"], m["MatchUp"], m["MatchCells"] = str(M["all"]["down_matched"]), str(M["all"]["up_matched"]), str(M["all"]["cells"])
    m["MatchDownAll"], m["MatchUpAll"] = str(M["all"]["down_total"]), str(M["all"]["up_total"])
    m["PBeforeFive"] = num(100 * P["thr50_before_rich"]["clock"]["5"]["ended"], 0)
    m["PStressFive"] = num(100 * P["thr50_stress_rich"]["clock"]["5"]["ended"], 0)
    m["PBeforeTrades"] = num(P["thr50_before_rich"]["median_trades"], 0)
    m["PStressTrades"] = num(P["thr50_stress_rich"]["median_trades"], 0)
    m["PStressTradesHundred"] = num(P["thr100_stress_rich"]["median_trades"], 0)
    m["PStressN"], m["PStressCheapN"] = str(P["thr50_stress_rich"]["n"]), str(P["thr50_stress_cheap"]["n"])
    with open("paper_nvda/numbers_a.tex", "a") as fh:
        fh.write("% added by scripts/nvda_tables_rev2.py\n" + "\n".join(f"\\newcommand{{\\nb{k}}}{{{v}}}" for k, v in m.items()) + "\n")


def main():
    for fn, f in (("table4.tex", table4), ("table5.tex", table5), ("table6.tex", table6), ("table7.tex", table7), ("table9.tex", table9)):
        open(f"{OUT}/{fn}", "w").write(f())
    macros()
    print("ok")


if __name__ == "__main__":
    main()
