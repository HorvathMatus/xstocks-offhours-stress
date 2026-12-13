#!/usr/bin/env python3
"""
Tables and macros of paper A after the pre-submission referee report (paper_nvda/tables_a/, numbers_a.tex).

  Table 1  sample (letter's Table 1)                    Table 6  5-minute drivers (nvda_tables.table6)
  Table 2  who could sell NVDAx short, and how (dated)  Table 7  persistence with a fixed band, dollar deviations
  Table 3  tracking (letter's Table 2)                  Table 8  extreme days across 15 tokens (letter's Table 4)
  Table 4  the episode day by day                       Table 9  side-specific test and its robustness
  Table 5  event windows, aggressors and venues         Table 10 robustness (letter's Table 5 without weekends)

Inputs: output/nvda_episode/results.json, output/nvda_revision/results.json, output/venues/nvda_bybit.json
Usage:  python3 -I scripts/nvda_tables_rev.py
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nvda_tables as nt   # noqa: E402

OUT = "paper_nvda/tables_a"
Q = json.load(open("output/nvda_revision/results.json"))
num, wrap, E = nt.num, nt.wrap, nt.E


def table2():
    rows = [
        ("Creation and redemption", "Since launch (2025)", "Onboarded participants with KYC/AML checks, against shares bought or sold by the issuer's broker, weekdays only",
         "\\citet{xStocksIssuer2026}", "Who was onboarded, and how much was created or redeemed on each day"),
        ("Spot margin, long and short", "From 20 Feb.\\ 2026", "Ten pairs incl.\\ NVDAx/USD, up to 3x leverage, borrowing from Kraken's margin pools, fees every four hours, eligible non-US clients",
         "\\citet{KrakenMargin2026}", "Pool utilisation, borrowing fees and refusals on 12 Nov."),
        ("Margin position limits", "Page of 30 Oct.\\ 2026", "NVDAx/USD: 275 tokens long and 275 short per position, set by order book depth, plus pool exposure caps",
         "\\citet{KrakenMarginLimits2026}", "Aggregate borrowable supply"),
        ("Perpetual futures", "From 24 Feb.\\ 2026", "NVDA among the first contracts, up to 20x leverage, around the clock",
         "\\citet{KrakenPerps2026}", "Prices and positions, which do not deliver spot tokens"),
        ("Spot trading fees", "Sept.\\ 2025", "Kraken Pro xStocks: 0.10\\% taker, $-$0.02\\% maker (later schedules are tiered)",
         "\\citet{KrakenPro2025}", "Fees actually paid by each trader"),
        ("Second venue", "Throughout", "NVDAx also trades on Bybit, quoted in USDT", "\\citet{BybitData2026}", "Bybit's trade-level data and order book"),
    ]
    body = ["Feature & Date & What applied to NVDAx & Source & Not observed \\\\", "\\midrule"]
    for r in rows:
        body.append(" & ".join(r) + " \\\\")
    notes = ("Institutional features that bear on who could sell NVDAx when it traded above the share. Spot margin lets "
             "eligible clients borrow and sell the spot token, perpetual futures give synthetic short exposure without "
             "delivering tokens into the spot market, and only onboarded participants can turn shares into new tokens.")
    tex = wrap("tab:inst", "Who could sell NVDAx short, and how.", ">{\\raggedright\\arraybackslash}p{2.3cm}>{\\raggedright\\arraybackslash}p{1.8cm}>{\\raggedright\\arraybackslash}p{5.2cm}>{\\raggedright\\arraybackslash}p{2.0cm}>{\\raggedright\\arraybackslash}p{3.0cm}",
               "\n".join(body), notes, "\\scriptsize")
    return tex


def table5():
    ev12, ev23, bench = Q["event"]["2026-11-12"], Q["event"]["2026-11-23"], Q["event"]["normal_day_benchmark"]
    head = ["& Trades & USD & Median & Rich & Cheap & Buyer & Sellers & Kraken$-$Bybit \\\\",
            "Window (ET) & & (th.) & $b$ (bp) & (\\%) & (\\%) & (\\%) & above & paired gap \\\\",
            "& & & & & & & high (\\%) & (bp, minutes) \\\\", "\\midrule"]

    def row(lab, z, show_venue=True):
        v = z.get("venue", {})
        gap = f"{num(v['med_gap'], 0)} ({v['minutes']})" if show_venue and v.get("minutes") else ""
        if not z.get("trades"):
            return f"{lab} & 0 & & & & & & & {gap} \\\\"
        sa = num(z["sell_above_high_pct"], 0) if z.get("sell_above_high_pct") is not None else ""
        return (f"{lab} & {z['trades']:,} & {num(z['usd_k'], 0)} & {num(z['med_b'], 0)} & {num(z['rich_pct'])} & {num(z['cheap_pct'])} & "
                f"{num(z['buy_pct'], 0)} & {sa} & {gap} \\\\")
    body = head + ["\\multicolumn{9}{l}{\\textit{Panel A: 12 November (resignation)}} \\\\",
                   row("07:30--09:30, pre-market", ev12["pre"]), row("09:30--11:00", ev12["0930_1100"]), row("11:00--16:00", ev12["1100_1600"]),
                   "\\multicolumn{9}{l}{\\textit{Panel B: 23 November (reinstatement, share's jump at " + ev23["event_minute"] + ")}} \\\\",
                   row("07:30 to the jump", ev23["pre"]), row("First 5 minutes after", ev23["post5"]), row("First 30 minutes after", ev23["post30"]),
                   row("Jump to 09:30", ev23["event_to_0930"]), row("09:30--11:00", ev23["0930_1100"]), row("11:00--16:00", ev23["1100_1600"]),
                   "\\multicolumn{9}{l}{\\textit{Panel C: Normal days before 29 October (" + str(bench["days"]) + " days), same clock windows}} \\\\",
                   row("07:30--08:50", bench["pre"], False), row("08:50--09:30", bench["event_to_0930"], False),
                   row("09:30--11:00", bench["0930_1100"], False), row("11:00--16:00", bench["1100_1600"], False)]
    f = Q["fills"]
    fills_note = (f" Panel D (seller-initiated fills on 12 November, 08:30--11:00 ET): {f['sell_fills']} fills in {f['sell_orders']} orders, "
                  f"counting fills with an identical timestamp as one order, {f['orders_over_10k']} orders above USD 10,000 "
                  f"({f['fills_over_10k_orders']} fills, USD {num(f['big_orders_usd_k'], 0)} thousand, median $b$ {num(f['big_orders_med_b'], 0)}~bp). "
                  f"Without the three largest orders, sellers received a median {num(f['sellers_without_3_largest_orders']['med_b'], 0)}~bp, "
                  f"and {num(f['sellers_without_3_largest_orders']['above_high_pct'], 0)}\\% of their trades were above the share's high.")
    notes = ("Matched NVDAx trades on Kraken in non-overlapping windows. Rich (cheap): token volume more than 100~bp above the "
             "share's same-minute high (below its low), in percent of the window's token volume. Buyer: buyer-initiated share "
             "of token volume. Sellers above high: share of seller-initiated trades priced above the share's high in the same "
             "minute. Paired gap: median of $\\ln(P^{Kraken}/P^{Bybit})$ over the minutes in which both venues traded "
             "(Kraken's last trade, Bybit's 1-minute close converted from USDT at the USDC/USDT close), number of minutes in "
             "parentheses. On 12 November the share's largest 1-minute move between 04:00 and 11:00 came at the open, so the "
             "windows follow the sessions. On 23 November the share jumped " + num(ev23["event_move_pct"]) + "\\% (log) in the "
             + ev23["event_minute"] + " minute. Panel C pools all normal days before the scandal in the same clock windows. "
             "In the first minutes after a jump, $b$ is measured against a share close that is up to a minute old." + fills_note)
    return wrap("tab:windows", "Event windows: prices, aggressors and venues.", "lrrrrrrrr", "\n".join(body), notes, "\\scriptsize").replace("3.5pt", "2.5pt")


def table7():
    P = Q["persist"]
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
                mt = num(z["median_trades_to_end"], 0) if z["median_trades_to_end"] is not None else ""
                body.append(f"{thr}~bp, {lab}, {sd} & {z['n']} & {cell('1')} & {cell('5')} & {cell('15')} & {c['5']['at_risk']} & {mt} \\\\")
    t = Q["trim"]
    body += ["\\midrule", "\\multicolumn{7}{l}{\\textit{Panel B: Dollar deviations beyond an assumed cost, 29 Oct.--27 Nov.}} \\\\",
             "Cost $c$ (bp) & Vol.\\ ORD$>c$ (th.) & Deviation (th.) & Premium (\\%) & 12 Nov.\\ (\\%) & & \\\\", "\\midrule"]
    for cc in ("10", "20", "50", "100"):
        z = E["episode_costs"][cc]
        body.append(f"{cc} & {num(z['usd_profitable_k'], 0)} & {num(z['money_k'])} & {num(100 * z['rich_share'], 0)} & {num(100 * z['nov12_share'], 0)} & & \\\\")
    body += [f"10, excl.\\ 10 largest trades & & {num(t['without_10_trades_k'])} & {num(100 * t['without_10_trades_rich'], 0)} & & & \\\\",
             f"10, excl.\\ 10 largest minutes & & {num(t['without_10_minutes_k'])} & {num(100 * t['without_10_minutes_rich'], 0)} & & & \\\\"]
    notes = ("Panel A: an episode starts with a token trade more than the threshold above the share's same-minute high "
             "(rich) or below its low (cheap) and ends at the first later trade with $|b|\\leq 25$~bp, a fixed band that does "
             "not move with the share's range. Episodes are censored at 60 minutes or at 20:00 ET. Kaplan--Meier shares with "
             "Greenwood 95\\% intervals, the number of episodes still open after 5 minutes, and the median number of token "
             "trades until the end (trade time). Because the end is observed at the next token trade, clock durations are "
             "upper bounds. Panel B: $\\sum_j \\mathrm{USD}_j(\\mathrm{ORD}_j-c)^{+}$ over matched NVDAx trades. It measures "
             "how far executed prices lay beyond the share's same-minute range net of a cost, not profits that anyone earned: "
             "the share's high and low are ex post prices, and depth, financing, short-sale costs and exit risk are not "
             "observed. $c$ = 10~bp is Kraken's historical taker fee for xStocks \\citep{KrakenPro2025}, larger values are scenarios. "
             f"At 10~bp, {num(100 * t['seller_initiated_share'], 0)}\\% of the deviation is in seller-initiated trades (aggressive sellers) "
             "and the rest in buyer-initiated trades (passive sellers). Episodes: thresholds of 50 and 100~bp, ending at the first trade with $|b|\\leq 25$~bp. "
             "Trades: median number of token trades until the end.")
    return wrap("tab:persist", "How long the deviations lasted, and how large they were.", "lrcccrr", "\n".join(body), notes, "\\scriptsize").replace("3.5pt", "2.6pt")


def table9():
    S = Q["side"]
    body = ["& \\multicolumn{3}{c}{Side-specific} & \\multicolumn{2}{c}{All trades} & & \\\\",
            "\\cmidrule(lr){2-4}\\cmidrule(lr){5-6}",
            "Sample & Diff.\\ (s.e.) & Bootstrap 95\\% & $p$ & Diff.\\ (s.e.) & $p$ & Stock-days & Down/up \\\\", "\\midrule"]
    for k, lab in (("full", "15 tokens"), ("ex_nvda_nov12", "Without NVDA on 12 Nov."), ("ex_nvda", "Without NVDA"),
                   ("margin_post", "Margin pairs, from 20 Feb.\\ 2026"), ("nomargin_post", "Other tokens, from 20 Feb.\\ 2026"),
                   ("margin_pre", "Margin pairs, before 20 Feb.\\ 2026")):
        z = S[k]
        sd, al = z["side"], z["all"]
        body.append(f"{lab} & {num(sd['diff'], 2)} ({num(sd['se'], 2)}) & [{num(sd['boot_ci'][0], 2)}, {num(sd['boot_ci'][1], 2)}] & {num(sd['p'], 3)} & "
                    f"{num(al['diff'], 2)} ({num(al['se'], 2)}) & {num(al['p'], 3)} & {z['stock_days']:,} & {z['ext_dn_days']} / {z['ext_up_days']} \\\\")
    lo, la = S["leave_one_out_side"], S["leave_one_out_all"]
    body.append(f"Leaving one token out & {num(lo['min'], 2)} to {num(lo['max'], 2)} & & & {num(la['min'], 2)} to {num(la['max'], 2)} & & & \\\\")
    f = S["full"]["side"]
    extra = (f" For the 15 tokens, seller-initiated volume above the high rises by {num(f['rise_a_down'], 2)} percentage points on extreme down days "
             f"(normal days {num(f['normal_a'], 2)}\\%), and buyer-initiated volume below the low by {num(f['rise_b_up'], 2)} on extreme up days (normal days {num(f['normal_b'], 2)}\\%).")
    notes = ("Stock-day regressions stacking two outcomes with dummies for extreme down and extreme up days (top 5\\% of a "
             "token's intraday range, split by the sign of the share's close-to-close return). Side-specific: seller-initiated "
             "volume more than 100~bp above the share's same-minute high in percent of seller-initiated volume, against "
             "buyer-initiated volume more than 100~bp below the low in percent of buyer-initiated volume. All trades: the "
             "letter's test with all token volume. Difference: the rise of the first outcome on extreme down days minus the rise "
             "of the second on extreme up days, each relative to its own normal-day level. Standard errors clustered by date, "
             "and a 95\\% interval from 500 bootstrap draws of whole dates. Margin pairs: the seven of the 15 tokens that Kraken "
             "opened for margin trading on 20 February 2026 (Table~\\ref{tab:inst})." + extra)
    return wrap("tab:side", "Do sellers trade far above the share on down days more than buyers trade far below it on up days?",
                "lccccccc", "\n".join(body), notes, "\\scriptsize")


def macros():
    nt.macros()
    m = {}
    ev12, ev23 = Q["event"]["2026-11-12"], Q["event"]["2026-11-23"]
    m["PreMktMedB"] = num(ev12["pre"]["med_b"], 0)
    m["PreMktRich"] = num(ev12["pre"]["rich_pct"], 0)
    m["PreMktSellAbove"] = num(ev12["pre"]["sell_above_high_pct"], 0)
    m["PreMktRichShare"] = num(100 * ev12["rich_usd_share_by_window"]["pre"], 0)
    m["OpenRichShare"] = num(100 * ev12["rich_usd_share_by_window"]["0930_1100"], 0)
    m["OpenMedB"] = num(ev12["0930_1100"]["med_b"], 0)
    m["OpenRich"] = num(ev12["0930_1100"]["rich_pct"], 0)
    m["OpenSellAbove"] = num(ev12["0930_1100"]["sell_above_high_pct"], 0)
    m["OpenGap"] = num(ev12["0930_1100"]["venue"]["med_gap"], 0)
    m["PreMktGap"] = num(ev12["pre"]["venue"]["med_gap"], 0)
    m["AfternoonMedB"] = num(ev12["1100_1600"]["med_b"], 0)
    m["AfternoonGap"] = num(ev12["1100_1600"]["venue"]["med_gap"], 0)
    m["JumpMinute"] = ev23["event_minute"]
    m["PostFiveRich"] = num(ev23["post5"]["rich_pct"], 0)
    m["PostFiveBuy"] = num(ev23["post5"]["buy_pct"], 0)
    m["PostFiveSellAbove"] = num(ev23["post5"]["sell_above_high_pct"], 0)
    m["PostThirtyRich"] = num(ev23["post30"]["rich_pct"], 1)
    m["PostThirtyCheap"] = num(ev23["post30"]["cheap_pct"], 1)
    m["ReinOpenMedB"] = num(ev23["0930_1100"]["med_b"], 0)
    o = Q["ofi"]
    m["OfiInter"] = num(o["ofi:d12"]["b"], 2)
    m["OfiInterSE"] = num(o["ofi:d12"]["se"], 2)
    m["OfiInterP"] = num(o["ofi:d12"]["p"], 2)
    m["OfiBase"] = num(o["ofi"]["b"], 2)
    m["BuyUsdNovTwelve"] = num(o["nov12_buy_usd_k"] / 1e3, 2)
    m["BuyMultiple"] = num(o["nov12_buy_usd_k"] / E["pre_normal"]["usd_k"], 1)
    f = Q["fills"]
    m["SellFills"], m["SellOrders"], m["BigOrders"] = str(f["sell_fills"]), str(f["sell_orders"]), str(f["orders_over_10k"])
    m["BigOrderFills"] = str(f["fills_over_10k_orders"])
    m["BigOrderMedB"] = num(f["big_orders_med_b"], 0)
    m["SellersExThreeMedB"] = num(f["sellers_without_3_largest_orders"]["med_b"], 0)
    t = Q["trim"]
    m["TrimTrades"] = num(t["without_10_trades_k"], 0)
    m["TrimMinutes"] = num(t["without_10_minutes_k"], 0)
    m["TrimMinutesRich"] = num(100 * t["without_10_minutes_rich"], 0)
    m["TrimTradesRich"] = num(100 * t["without_10_trades_rich"], 0)
    m["AggSellShare"] = num(100 * t["seller_initiated_share"], 0)
    P = Q["persist"]
    m["BandBeforeFive"] = num(100 * P["thr50_before_rich"]["clock"]["5"]["ended"], 0)
    m["BandStressFive"] = num(100 * P["thr50_stress_rich"]["clock"]["5"]["ended"], 0)
    m["BandBeforeTrades"] = num(P["thr50_before_rich"]["median_trades_to_end"], 0)
    m["BandStressTrades"] = num(P["thr50_stress_rich"]["median_trades_to_end"], 0)
    m["BandStressTradesHundred"] = num(P["thr100_stress_rich"]["median_trades_to_end"], 0)
    m["BandStressCheapN"] = str(P["thr50_stress_cheap"]["n"])
    S = Q["side"]
    for k, tag in (("full", "Full"), ("ex_nvda_nov12", "ExTwelve"), ("ex_nvda", "ExNvda"), ("margin_post", "Margin"), ("nomargin_post", "NoMargin")):
        m[f"Side{tag}"] = num(S[k]["side"]["diff"], 1)
        m[f"Side{tag}SE"] = num(S[k]["side"]["se"], 1)
        m[f"Side{tag}P"] = num(S[k]["side"]["p"], 2)
        m[f"Side{tag}Lo"] = num(S[k]["side"]["boot_ci"][0], 1)
        m[f"Side{tag}Hi"] = num(S[k]["side"]["boot_ci"][1], 1)
    m["AllFull"] = num(S["full"]["all"]["diff"], 1)
    m["AllFullSE"] = num(S["full"]["all"]["se"], 1)
    m["AllFullP"] = num(S["full"]["all"]["p"], 2)
    m["SideLooMin"] = num(S["leave_one_out_side"]["min"], 1)
    m["SideLooMax"] = num(S["leave_one_out_side"]["max"], 1)
    m["SideRiseDown"] = num(S["full"]["side"]["rise_a_down"], 1)
    m["SideRiseUp"] = num(S["full"]["side"]["rise_b_up"], 1)
    m["MatchedNvda"] = f"{Q['reconcile']['matched_trades']:,}"
    with open("paper_nvda/numbers_a.tex", "a") as fh:
        fh.write("% added by scripts/nvda_tables_rev.py\n" + "\n".join(f"\\newcommand{{\\na{k}}}{{{v}}}" for k, v in m.items()) + "\n")


def main():
    os.makedirs(OUT, exist_ok=True)
    # day by day: label log returns
    t4 = nt.table3().replace("3.5pt", "2.6pt").replace("Share & Range", "Share log & Range").replace("ret.\\ (\\%) & (\\%)", "ret.\\ (\\%) & (\\%)")
    t4 = t4.replace("Share return: close to close", "Share return: $100\\times$ log close-to-close return")
    files = {"table2.tex": table2(), "table4.tex": t4, "table5.tex": table5(), "table6.tex": nt.table6(), "table7.tex": table7(),
             "table9.tex": table9()}
    for fn, tex in files.items():
        open(f"{OUT}/{fn}", "w").write(tex)
    shutil.copy("paper/tables/table1.tex", f"{OUT}/table1.tex")
    shutil.copy("paper/tables/table2.tex", f"{OUT}/table3.tex")
    shutil.copy("paper/tables/table4.tex", f"{OUT}/table8.tex")
    nt.figure2()
    macros()
    print("wrote", OUT)


if __name__ == "__main__":
    main()
